from __future__ import annotations

from sqlalchemy.orm import Session

from app.common.pagination import PageParams
from app.common.errors import not_implemented
from app.models.entities import User
from app.schemas.common import PageResponse
from app.schemas.search import SearchHistoryItem, SearchResponse


class SearchService:
    """模块二：课程内关键词检索、高亮、本人检索历史与检索日志写入。

    关联：FR-15～FR-17、BR-09/BR-10、ADR-04、API-15/16、TC-07/10/12/13。
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def search(
        self,
        user: User,
        course_id: int,
        q: str,
        file_type: str | None,
        page: PageParams,
    ) -> SearchResponse:
        """TODO(M2)：校验 1..MAX_QUERY_LENGTH 且分词非空（422 不写日志）；jieba 分词；先 AND 无结果降级 OR；仅 available+课程过滤；标题加权；按资料去重；HTML 转义后高亮；最终结果写一条 search_logs（含零结果）。"""
        not_implemented("M2 SearchService.search")

    def list_my_history(self, user: User, page: PageParams) -> PageResponse[SearchHistoryItem]:
        """TODO(M2)：仅本人 search_logs，按 created_at DESC 分页（FR-17）。"""
        not_implemented("M2 SearchService.list_my_history")
