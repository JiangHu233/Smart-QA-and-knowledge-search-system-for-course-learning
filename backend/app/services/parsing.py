from __future__ import annotations

from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.common.config import get_settings
from app.common.errors import AppError
from app.common.logging import get_logger
from app.common.time import utcnow
from app.models.entities import Material, MaterialEmbedding, MaterialSegment
from app.parsers import ParseError, build_body_chunks
from app.parsers.docx import DocxParser
from app.parsers.pdf import PdfParser
from app.parsers.text import TextParser
from app.repos.materials import MaterialRepository, MaterialSegmentRepository
from app.search_engine.sqlite_fts import SqliteFtsSearchEngine
from app.search_engine.tokenize import tokens_text
from app.storage.local import LocalStorage

logger = get_logger(__name__)

# Worker 单次领取的候选上限：多人并发领取时条件更新失败的候选可顺延尝试
_CLAIM_CANDIDATES = 10


class ParsingService:
    """模块二：PDF/DOCX/TXT/MD 解析、切片、jieba 分词与 FTS5 索引提交。

    关联：FR-11、BR-07、ADR-04/06、SM-01、TC-06/07/11/13。

    事务口径（架构基线 5.2/6.5）：
    - 解析/切片/分词在事务外执行（耗时 IO/CPU），期间不持有长写事务；
    - 发布为短事务：重新校验仍为 processing 且领取未过期 → 清旧片段/索引 →
      写片段（flush 取 segment_id）→ replace_index → 条件更新置 available；
    - 异常在新事务中置 failed 并清理残留片段/索引；error_message 只写脱敏错误码。
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = MaterialRepository(db)
        self.segment_repo = MaterialSegmentRepository(db)
        self.engine = SqliteFtsSearchEngine(db)
        self.storage = LocalStorage(get_settings().data_dir)

    # ------------------------------------------------------------------
    def process_next_pending(self) -> bool:
        """领取并处理一条到期 processing 资料；无任务返回 False。"""
        settings = get_settings()
        now = utcnow()
        stale_before = now - timedelta(seconds=settings.parse_timeout_seconds)

        candidates = self.repo.claim_candidates(stale_before, limit=_CLAIM_CANDIDATES)
        for material_id in candidates:
            if not self.repo.mark_claimed(material_id, now, stale_before):
                continue  # 已被其他 Worker 领取，尝试下一候选
            self.db.commit()
            self.process_material(material_id)
            return True
        self.db.rollback()
        return False

    # ------------------------------------------------------------------
    def process_material(self, material_id: int) -> bool:
        """处理单条资料；解析在事务外，发布为短事务（TC-11）。"""
        claimed = self.repo.get_fresh(material_id)
        if claimed is None or claimed.status != "processing":
            self.db.rollback()
            return False
        started_at = claimed.parse_started_at

        parsed = self._parse_document(claimed)
        if isinstance(parsed, ParseError):
            self._mark_failed(material_id, parsed)
            return True
        if parsed is None:
            # 文件缺失等不可解析场景
            self._mark_failed(
                material_id, ParseError("MATERIAL_FILE_MISSING", "原文件缺失，无法解析")
            )
            return True

        # 切片：标题片段 seq=0 + 正文片段 seq=1..（BR-07）
        title_text = claimed.title.strip()
        title_segment = MaterialSegment(
            material_id=material_id,
            seq=0,
            kind="title",
            page_no=None,
            content=title_text,
            char_count=len(title_text),
        )
        body_rows = [
            MaterialSegment(
                material_id=material_id,
                seq=seq,
                kind="body",
                page_no=chunk.page_no,
                content=chunk.content,
                char_count=len(chunk.content),
            )
            for seq, chunk in enumerate(build_body_chunks(parsed), start=1)
        ]

        return self._publish(
            material_id, claimed.course_id, started_at, parsed, title_segment, body_rows
        )

    # ------------------------------------------------------------------
    def _parse_document(self, material: Material):
        """事务外解析；返回 ParsedDocument / None（文件缺失）/ ParseError。"""
        try:
            path = self.storage.path_for(material.course_id, material.stored_filename)
        except AppError:
            return None
        if not path.is_file():
            return None

        parser = {
            "pdf": PdfParser,
            "docx": DocxParser,
        }.get(material.file_ext, TextParser)()
        try:
            return parser.parse(path)
        except ParseError as exc:
            logger.warning("解析失败 material_id=%s code=%s", material.id, exc.code)
            return exc

    # ------------------------------------------------------------------
    def _publish(
        self,
        material_id: int,
        course_id: int,
        started_at,
        parsed,
        title_segment: MaterialSegment,
        body_rows: list[MaterialSegment],
    ) -> bool:
        """发布短事务：状态复检 → 清旧 → 写片段+索引 → 条件更新置 available。"""
        try:
            # 强制回读：解析期间其他连接可能已下架/重新领取（TC-11）
            material = self.repo.get_fresh(material_id)
            if (
                material is None
                or material.status != "processing"
                or material.parse_started_at != started_at
            ):
                # 解析期间被下架/重新领取：放弃发布，不覆盖状态（TC-11）
                self.db.rollback()
                logger.info("发布放弃（状态已变化）material_id=%s", material_id)
                return False

            # 先清理旧片段与索引，保证重试/重建无残留
            self.segment_repo.delete_by_material(material_id)
            self.engine.delete_index(material_id)

            self.db.add(title_segment)
            self.db.add_all(body_rows)
            self.db.flush()  # 获取 segment_id 后才能写 FTS

            indexed = [(title_segment.id, tokens_text(title_segment.content))]
            indexed.extend((row.id, tokens_text(row.content)) for row in body_rows)
            self.engine.replace_index(material_id, course_id, indexed)

            now = utcnow()
            result = self.db.execute(
                update(Material)
                .where(
                    Material.id == material_id,
                    Material.status == "processing",
                    Material.parse_started_at == started_at,
                )
                .values(
                    status="available",
                    error_message=None,
                    indexed_at=now,
                    page_count=parsed.page_count,
                    parse_started_at=None,
                    updated_at=now,
                )
            )
            if result.rowcount != 1:
                self.db.rollback()
                logger.info("发布放弃（条件更新未命中）material_id=%s", material_id)
                return False
            self.db.commit()
            logger.info(
                "资料发布完成 material_id=%s segments=%s", material_id, len(body_rows) + 1
            )
            self._embed_segments(material_id, course_id, title_segment, body_rows)
            return True
        except Exception:  # noqa: BLE001 - 发布事务失败统一回滚并置 failed
            self.db.rollback()
            logger.exception("发布事务异常 material_id=%s", material_id)
            self._mark_failed(
                material_id, ParseError("INDEX_PUBLISH_FAILED", "索引写入失败")
            )
            return False

    # ------------------------------------------------------------------
    def _embed_segments(
        self,
        material_id: int,
        course_id: int,
        title_segment: MaterialSegment,
        body_rows: list[MaterialSegment],
    ) -> None:
        """发布提交后补写片段向量（ADR-11）：嵌入失败仅告警，不影响已发布的检索。"""
        settings = get_settings()
        if not settings.qa_semantic_enabled:
            return
        try:
            from app.search_engine.vector import (
                embed_documents,
                vector_to_bytes,
            )

            segments = [title_segment, *body_rows]
            vectors = embed_documents([seg.content for seg in segments])
            if vectors is None:
                return
            self.db.rollback()  # 丢弃发布事务后的残留状态，向量写入用独立短事务
            rows = [
                MaterialEmbedding(
                    segment_id=seg.id,
                    material_id=material_id,
                    course_id=course_id,
                    dim=len(vector),
                    model_name=settings.embedding_model_name,
                    embedding=vector_to_bytes(vector),
                )
                for seg, vector in zip(segments, vectors)
            ]
            self._replace_embeddings(material_id, rows)
        except Exception:  # noqa: BLE001 - 语义增强是尽力而为，不阻断 Worker
            self.db.rollback()
            logger.warning("片段向量化失败 material_id=%s", material_id, exc_info=True)

    def _replace_embeddings(self, material_id: int, rows: list) -> None:
        try:
            self.db.execute(
                MaterialEmbedding.__table__.delete().where(
                    MaterialEmbedding.material_id == material_id
                )
            )
            if rows:
                self.db.add_all(rows)
            self.db.commit()
            logger.info("片段向量写入完成 material_id=%s rows=%s", material_id, len(rows))
        except Exception:  # noqa: BLE001
            self.db.rollback()
            logger.warning("片段向量写入失败 material_id=%s", material_id, exc_info=True)

    # ------------------------------------------------------------------
    def _mark_failed(self, material_id: int, error: ParseError) -> None:
        """新事务置 failed：仅当仍为 processing；同时清理残留片段/索引（TC-06）。"""
        try:
            material = self.repo.get_fresh(material_id)
            if material is None or material.status != "processing":
                self.db.rollback()
                return
            self.segment_repo.delete_by_material(material_id)
            self.engine.delete_index(material_id)
            self.db.execute(
                update(Material)
                .where(Material.id == material_id, Material.status == "processing")
                .values(
                    status="failed",
                    # 脱敏：只写错误码与简短中文，不含堆栈/路径/文件内容
                    error_message=f"{error.code}: {error.message}",
                    parse_started_at=None,
                    updated_at=utcnow(),
                )
            )
            self.db.commit()
            logger.info("资料已标记失败 material_id=%s code=%s", material_id, error.code)
        except Exception:  # noqa: BLE001 - 标记失败本身不得抛出影响 Worker 循环
            self.db.rollback()
            logger.exception("标记失败状态异常 material_id=%s", material_id)
