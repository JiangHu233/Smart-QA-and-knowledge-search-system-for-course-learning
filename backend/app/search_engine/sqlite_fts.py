from __future__ import annotations

from typing import Literal, Sequence

from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session

from app.common.logging import get_logger
from app.search_engine.base import SearchHit

logger = get_logger(__name__)

# 单次检索扫描的片段上限（演示规模下保证结果正确；超出记录 warning）
SCAN_LIMIT = 500
# 标题片段加权值：bm25 越小越相关，标题命中统一减去该常数提升排序
TITLE_BOOST = 2.0


def build_match_query(tokens: Sequence[str], mode: Literal["and", "or"]) -> str:
    """把 token 组合为 FTS5 MATCH 表达式：双引号包裹（内部双引号双写）防语法注入。"""
    quoted = [f'"{token.replace(chr(34), chr(34) * 2)}"' for token in tokens]
    joiner = " AND " if mode == "and" else " OR "
    return joiner.join(quoted)


class SqliteFtsSearchEngine:
    """FTS5 + jieba 检索实现（ADR-03/04；SM-01）。

    - 写入 material_fts(tokens, segment_id, material_id, course_id)；
    - 查询先 AND 组合，无结果由上层降级 OR；bm25 排序 + 标题片段加权；
    - token 引号化 + 参数化 SQL，防 FTS5 语法注入与 SQL 注入（TC-12）；
    - 所有查询 JOIN materials 并限定 status='available'、course_id（BR-08）；
    - MATCH 语法异常时降级为参数化 LIKE 兜底，不返回 500、不泄露 SQL。
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # 索引维护（与 material_segments 同事务由调用方提交）
    # ------------------------------------------------------------------
    def replace_index(
        self,
        material_id: int,
        course_id: int,
        segments: Sequence[tuple[int, str]],
    ) -> None:
        """segments 为 (segment_id, tokens_text)；先删后插，调用方事务内执行。"""
        self.delete_index(material_id)
        if not segments:
            return
        self.db.execute(
            sql_text(
                "INSERT INTO material_fts (tokens, segment_id, material_id, course_id) "
                "VALUES (:tokens, :segment_id, :material_id, :course_id)"
            ),
            [
                {
                    "tokens": tokens,
                    "segment_id": segment_id,
                    "material_id": material_id,
                    "course_id": course_id,
                }
                for segment_id, tokens in segments
            ],
        )

    def delete_index(self, material_id: int) -> None:
        self.db.execute(
            sql_text("DELETE FROM material_fts WHERE material_id = :material_id"),
            {"material_id": material_id},
        )

    def count_index_rows(self, material_id: int) -> int:
        """FTS 索引行数（用于恢复/重建判断；不做下架过滤——仅运维恢复路径使用）。"""
        row = self.db.execute(
            sql_text(
                "SELECT COUNT(*) FROM material_fts WHERE material_id = :material_id"
            ),
            {"material_id": material_id},
        ).scalar()
        return int(row or 0)

    def find_body_segments(self, material_id: int) -> list[tuple[int, str, int | None]]:
        """返回 (segment_id, content, page_no)，用于恢复/重建索引。"""
        rows = self.db.execute(
            sql_text(
                "SELECT id, content, page_no FROM material_segments "
                "WHERE material_id = :material_id AND kind = 'body' ORDER BY seq"
            ),
            {"material_id": material_id},
        ).all()
        return [
            (int(row[0]), str(row[1]), int(row[2]) if row[2] is not None else None)
            for row in rows
        ]

    # ------------------------------------------------------------------
    # 检索
    # ------------------------------------------------------------------
    def search(
        self,
        course_id: int,
        tokens: Sequence[str],
        mode: Literal["and", "or"],
        file_type: str | None,
        limit: int = SCAN_LIMIT,
    ) -> list[SearchHit]:
        if not tokens:
            return []

        match_query = build_match_query(tokens, mode)
        sql = sql_text(
            "SELECT s.id AS segment_id, s.material_id, s.kind, s.page_no, s.content, "
            "CASE WHEN s.kind = 'title' THEN bm25(material_fts) - :title_boost "
            "ELSE bm25(material_fts) END AS score "
            "FROM material_fts f "
            "JOIN material_segments s ON s.id = f.segment_id "
            "JOIN materials m ON m.id = f.material_id "
            "WHERE material_fts MATCH :match_query "
            "AND f.course_id = :course_id "
            "AND m.course_id = :course_id "
            "AND m.status = 'available' "
            "AND (:file_type IS NULL OR m.file_ext = :file_type) "
            "ORDER BY score ASC, s.id ASC "
            "LIMIT :limit"
        )
        params = {
            "match_query": match_query,
            "course_id": course_id,
            "file_type": file_type,
            "title_boost": TITLE_BOOST,
            "limit": limit,
        }

        try:
            rows = self.db.execute(sql, params).all()
        except Exception as exc:  # noqa: BLE001 - FTS 语法/函数异常统一降级（TC-12）
            logger.warning(
                "FTS MATCH 执行异常，降级为 LIKE 检索 course_id=%s mode=%s", course_id, mode
            )
            logger.debug("FTS 降级原因：%s", exc)
            return self._search_like_fallback(course_id, tokens, mode, file_type, limit)

        return [
            SearchHit(
                segment_id=int(row.segment_id),
                material_id=int(row.material_id),
                kind=str(row.kind),
                page_no=int(row.page_no) if row.page_no is not None else None,
                content=str(row.content),
                score=float(row.score),
            )
            for row in rows
        ]

    def _search_like_fallback(
        self,
        course_id: int,
        tokens: Sequence[str],
        mode: Literal["and", "or"],
        file_type: str | None,
        limit: int,
    ) -> list[SearchHit]:
        """FTS 异常时的参数化 LIKE 兜底：不做 bm25 排序，score 记 0。"""
        joiner = " AND " if mode == "and" else " OR "
        parts = [
            "(s.content LIKE :token_{i} ESCAPE '\\')".format(i=i) for i in range(len(tokens))
        ]
        conditions = joiner.join(parts)
        like_params = {
            f"token_{i}": "%"
            + token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            + "%"
            for i, token in enumerate(tokens)
        }
        sql = sql_text(
            "SELECT s.id AS segment_id, s.material_id, s.kind, s.page_no, s.content, "
            "0.0 AS score "
            "FROM material_segments s "
            "JOIN materials m ON m.id = s.material_id "
            f"WHERE ({conditions}) "
            "AND m.course_id = :course_id "
            "AND m.status = 'available' "
            "AND (:file_type IS NULL OR m.file_ext = :file_type) "
            "ORDER BY s.material_id ASC, s.seq ASC "
            "LIMIT :limit"
        )
        params = {"course_id": course_id, "file_type": file_type, "limit": limit, **like_params}
        rows = self.db.execute(sql, params).all()
        return [
            SearchHit(
                segment_id=int(row.segment_id),
                material_id=int(row.material_id),
                kind=str(row.kind),
                page_no=int(row.page_no) if row.page_no is not None else None,
                content=str(row.content),
                score=float(row.score),
            )
            for row in rows
        ]
