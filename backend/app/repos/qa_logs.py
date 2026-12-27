from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import QaLog


class QaLogRepository:
    """问答历史读写（ADR-12）：写入本人问答记录；历史仅本人可见。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(
        self,
        course_id: int,
        user_id: int,
        question: str,
        answer: str,
        answered: bool,
        citations_json: str,
        stream: bool,
    ) -> None:
        from app.common.time import utcnow

        self.db.add(
            QaLog(
                course_id=course_id,
                user_id=user_id,
                question=question,
                answer=answer,
                answered=answered,
                citations_json=citations_json,
                stream=stream,
                created_at=utcnow(),
            )
        )

    def list_by_user(
        self, user_id: int, offset: int, limit: int
    ) -> tuple[list[QaLog], int]:
        """仅本人问答历史，created_at DESC 分页（对齐 FR-17 检索历史口径）。"""
        conditions = [QaLog.user_id == user_id]
        total = int(
            self.db.execute(
                select(func.count()).select_from(QaLog).where(*conditions)
            ).scalar()
            or 0
        )
        rows = (
            self.db.execute(
                select(QaLog)
                .where(*conditions)
                .order_by(QaLog.created_at.desc(), QaLog.id.desc())
                .offset(offset)
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return list(rows), total
