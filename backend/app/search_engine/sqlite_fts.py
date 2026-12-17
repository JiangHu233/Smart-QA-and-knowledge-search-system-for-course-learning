from __future__ import annotations

from typing import Literal, Sequence

from sqlalchemy.orm import Session

from app.common.errors import not_implemented
from app.search_engine.base import SearchHit


class SqliteFtsSearchEngine:
    """TODO(M2)：FTS5 + jieba 实现。

    关键点：
    - 写入 material_fts(tokens, segment_id, material_id, course_id)；
    - 查询先按 AND 组合，无结果时上层降级 OR；BM25 排序 + 标题片段加权；
    - token 使用双引号包裹并转义内部双引号，防 FTS5 语法注入；
    - 所有 SQL 必须 JOIN materials 并限定 status='available'、course_id；
    - 高亮在原文 content 上做，不用分词后的 tokens 展示。
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def replace_index(
        self,
        material_id: int,
        course_id: int,
        segments: Sequence[tuple[int, str]],
    ) -> None:
        not_implemented("M2 SqliteFtsSearchEngine.replace_index")

    def delete_index(self, material_id: int) -> None:
        not_implemented("M2 SqliteFtsSearchEngine.delete_index")

    def search(
        self,
        course_id: int,
        tokens: Sequence[str],
        mode: Literal["and", "or"],
        file_type: str | None,
        limit: int,
    ) -> list[SearchHit]:
        not_implemented("M2 SqliteFtsSearchEngine.search")

    def find_body_segments(self, material_id: int) -> list[tuple[int, str, int | None]]:
        not_implemented("M2 SqliteFtsSearchEngine.find_body_segments")
