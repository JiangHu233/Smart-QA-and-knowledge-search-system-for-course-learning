"""语义召回（ADR-11）：本地 fastembed 嵌入 + SQLite 向量全量余弦 + RRF 混合。

- 嵌入器懒加载单例：首次调用下载/加载模型（bge-small-zh-v1.5，ONNX CPU）；
  任何初始化/推理异常都按“语义不可用”降级（返回空/None），不阻断问答主链路。
- 查询侧加 bge 中文查询指令前缀（v1.5 官方建议，仅查询侧加，文档侧不加）。
- 演示规模（≤2 万片段）全量余弦即可，不引入 ANN 索引。
"""

from __future__ import annotations

import threading
from dataclasses import replace
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.config import get_settings
from app.common.logging import get_logger
from app.models.entities import Material, MaterialEmbedding, MaterialSegment
from app.search_engine.base import SearchHit

logger = get_logger(__name__)

# bge-*-zh-* 系列查询侧指令前缀（仅查询，不用于文档片段）
_QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："

_lock = threading.Lock()
_embedder: Any = None
_embedder_failed = False


def _get_embedder() -> Any:
    """懒加载 fastembed TextEmbedding 单例；失败只尝试一次（进程内记忆化）。"""
    global _embedder, _embedder_failed
    if _embedder is not None or _embedder_failed:
        return _embedder
    with _lock:
        if _embedder is not None or _embedder_failed:
            return _embedder
        settings = get_settings()
        try:
            from fastembed import TextEmbedding

            _embedder = TextEmbedding(
                model_name=settings.embedding_model_name,
                cache_dir=str(settings.embedder_cache_dir),
            )
            logger.info("嵌入模型就绪 model=%s", settings.embedding_model_name)
        except Exception:  # noqa: BLE001 - 模型缺失/下载失败等一律降级
            _embedder_failed = True
            logger.warning(
                "嵌入模型不可用（语义召回降级为纯关键词）model=%s",
                settings.embedding_model_name,
                exc_info=True,
            )
    return _embedder


def embed_query(question: str) -> np.ndarray | None:
    """问题 → 归一化向量；不可用时返回 None。"""
    embedder = _get_embedder()
    if embedder is None:
        return None
    try:
        vector = next(iter(embedder.embed([_QUERY_PREFIX + question])))
    except Exception:  # noqa: BLE001
        logger.warning("问题向量化失败", exc_info=True)
        return None
    return _normalize(np.asarray(vector, dtype=np.float32))


def embed_documents(texts: list[str]) -> list[np.ndarray] | None:
    """文档片段 → 归一化向量列表；不可用返回 None（调用方跳过嵌入写入）。"""
    if not texts:
        return []
    embedder = _get_embedder()
    if embedder is None:
        return None
    try:
        vectors = [np.asarray(v, dtype=np.float32) for v in embedder.embed(texts)]
    except Exception:  # noqa: BLE001
        logger.warning("片段向量化失败", exc_info=True)
        return None
    return [_normalize(v) for v in vectors]


def _normalize(vector: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vector))
    if norm > 0.0:
        return vector / norm
    return vector


def vector_to_bytes(vector: np.ndarray) -> bytes:
    return vector.astype(np.float32).tobytes()


def bytes_to_vector(raw: bytes) -> np.ndarray:
    return np.frombuffer(raw, dtype=np.float32)


def semantic_search(
    db: Session,
    course_id: int,
    question_vector: np.ndarray,
    model_name: str,
    min_score: float,
    top_k: int,
) -> list[SearchHit]:
    """课程内 available 片段的余弦召回（SQL 层限定 course + status，口径与 FTS 一致）。"""
    rows = db.execute(
        select(
            MaterialEmbedding.segment_id,
            MaterialEmbedding.material_id,
            MaterialEmbedding.embedding,
            MaterialSegment.kind,
            MaterialSegment.page_no,
            MaterialSegment.content,
        )
        .join(Material, Material.id == MaterialEmbedding.material_id)
        .join(MaterialSegment, MaterialSegment.id == MaterialEmbedding.segment_id)
        .where(
            MaterialEmbedding.course_id == course_id,
            Material.status == "available",
            MaterialEmbedding.model_name == model_name,
        )
    ).all()
    if not rows:
        return []

    matrix = np.vstack([bytes_to_vector(r[2]) for r in rows])
    scores = matrix @ question_vector  # 均已归一化，点积即余弦

    order = np.argsort(-scores)[: top_k * 2]  # 多取一倍，过滤后再截断
    hits: list[SearchHit] = []
    for idx in order:
        score = float(scores[idx])
        if score < min_score:
            break
        row = rows[int(idx)]
        hits.append(
            SearchHit(
                segment_id=row[0],
                material_id=row[1],
                kind=row[3],
                page_no=row[4],
                content=row[5],
                score=score,
            )
        )
        if len(hits) >= top_k:
            break
    return hits


def rrf_fuse(
    bm25_hits: list[SearchHit], semantic_hits: list[SearchHit], k: int = 60
) -> list[SearchHit]:
    """Reciprocal Rank Fusion：按 segment_id 去重，融合后按 RRF 分数降序。"""
    fused: dict[int, SearchHit] = {}
    scores: dict[int, float] = {}
    for hits in (bm25_hits, semantic_hits):
        for rank, hit in enumerate(hits):
            scores[hit.segment_id] = scores.get(hit.segment_id, 0.0) + 1.0 / (k + rank + 1)
            fused.setdefault(hit.segment_id, hit)
    ordered = sorted(fused.values(), key=lambda h: scores[h.segment_id], reverse=True)
    return [replace(hit, score=scores[hit.segment_id]) for hit in ordered]
