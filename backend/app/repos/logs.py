from __future__ import annotations

from sqlalchemy.orm import Session

from app.common.errors import not_implemented


class SearchLogRepository:
    """检索日志写入（M2）与看板/明细读取（M3）。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(
        self,
        course_id: int,
        user_id: int,
        query_text: str,
        filters_json: str,
        result_count: int,
        latency_ms: int,
        is_zero_result: bool,
    ) -> None:
        """TODO(M2)：写入单条检索日志（一次请求一条，按最终结果计数）。"""
        not_implemented("M2 SearchLogRepository.add")

    def list_by_user(self, user_id: int, offset: int, limit: int):
        """TODO(M2)：本人历史倒序分页。"""
        not_implemented("M2 SearchLogRepository.list_by_user")
