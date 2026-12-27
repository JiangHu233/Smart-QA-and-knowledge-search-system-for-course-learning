"""回填存量资料的片段向量（ADR-11）。

用法（在 backend/ 下，需已启用 QA_SEMANTIC_ENABLED=true）：
    .venv/Scripts/python.exe scripts/backfill_embeddings.py            # 全部课程
    .venv/Scripts/python.exe scripts/backfill_embeddings.py --course 1 # 指定课程

- 只处理 available 资料的片段；同模型名的已有向量跳过（幂等，可重复执行）。
- 模型首次运行会下载到 EMBEDDING_CACHE_DIR（默认 data/embedding_cache）；
  HuggingFace 不可达时可先设置环境变量 HF_ENDPOINT=https://hf-mirror.com。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.common.config import get_settings  # noqa: E402
from app.common.database import SessionLocal  # noqa: E402
from app.models.entities import Material, MaterialEmbedding, MaterialSegment  # noqa: E402
from app.search_engine.vector import (  # noqa: E402
    embed_documents,
    vector_to_bytes,
)


def backfill(course_id: int | None) -> int:
    settings = get_settings()
    if not settings.qa_semantic_enabled:
        print("QA_SEMANTIC_ENABLED=false，请先在后端 .env 启用后再回填。")
        return 1

    db = SessionLocal()
    written = skipped = 0
    try:
        query = (
            select(MaterialSegment.id, MaterialSegment.material_id, Material.course_id, MaterialSegment.content)
            .join(Material, Material.id == MaterialSegment.material_id)
            .where(Material.status == "available")
            .order_by(MaterialSegment.material_id, MaterialSegment.seq)
        )
        if course_id is not None:
            query = query.where(Material.course_id == course_id)

        rows = db.execute(query).all()
        existing = set(
            db.execute(
                select(MaterialEmbedding.segment_id).where(
                    MaterialEmbedding.model_name == settings.embedding_model_name
                )
            ).scalars()
        )
        pending = [r for r in rows if r[0] not in existing]
        print(f"片段总数 {len(rows)}，已有向量 {len(existing)}，待回填 {len(pending)}")

        batch = 64
        for start in range(0, len(pending), batch):
            chunk = pending[start : start + batch]
            vectors = embed_documents([r[3] for r in chunk])
            if vectors is None:
                print("嵌入模型不可用，中止。")
                return 1
            for (segment_id, material_id, cid, _), vector in zip(chunk, vectors):
                db.merge(
                    MaterialEmbedding(
                        segment_id=segment_id,
                        material_id=material_id,
                        course_id=cid,
                        dim=len(vector),
                        model_name=settings.embedding_model_name,
                        embedding=vector_to_bytes(vector),
                    )
                )
            db.commit()
            written += len(chunk)
            print(f"  已回填 {written}/{len(pending)}")
        skipped = len(rows) - len(pending)
        print(f"完成：新写入 {written}，跳过 {skipped}。")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="回填片段向量（ADR-11）")
    parser.add_argument("--course", type=int, default=None, help="仅回填指定课程")
    raise SystemExit(backfill(parser.parse_args().course))
