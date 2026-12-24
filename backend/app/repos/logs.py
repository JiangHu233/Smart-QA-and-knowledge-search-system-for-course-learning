from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import SearchLog


class SearchLogRepository:
    """检索日志写入（M2）与本人历史读取；看板/明细读取归 M3。"""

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
        """写入单条检索日志：一次请求一条，按最终（OR 降级后）结果计数（UQ-07）。"""
        from app.common.time import utcnow

        self.db.add(
            SearchLog(
                course_id=course_id,
                user_id=user_id,
                query_text=query_text,
                filters_json=filters_json,
                result_count=result_count,
                latency_ms=latency_ms,
                is_zero_result=is_zero_result,
                created_at=utcnow(),
            )
        )

    def list_by_user(
        self, user_id: int, offset: int, limit: int
    ) -> tuple[list[SearchLog], int]:
        """仅本人历史，created_at DESC 分页（FR-17、BR-12）。"""
        conditions = [SearchLog.user_id == user_id]
        total = int(
            self.db.execute(
                select(func.count()).select_from(SearchLog).where(*conditions)
            ).scalar()
            or 0
        )
        rows = self.db.execute(
            select(SearchLog)
            .where(*conditions)
            .order_by(SearchLog.created_at.desc(), SearchLog.id.desc())
            .offset(offset)
            .limit(limit)
        ).scalars().all()
        return list(rows), total
