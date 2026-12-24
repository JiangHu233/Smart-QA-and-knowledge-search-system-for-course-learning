from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.entities import AdminAuditLog, TeacherApplication, User

# ---------------------------------------------------------------------------
# M1 仓储层：只做数据库访问，不含业务规则与事务提交（由 Service 负责）。
# 关联：FR-01～FR-04、BR-01/BR-02、API-01～API-05。
# ---------------------------------------------------------------------------


class UserRepository:
    """users 表查询与写入。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def get_by_username_or_email(self, account: str) -> User | None:
        return self.db.execute(
            select(User).where((User.username == account) | (User.email == account))
        ).scalar_one_or_none()

    def username_exists(self, username: str) -> bool:
        return (
            self.db.execute(select(User.id).where(User.username == username)).first()
            is not None
        )

    def email_exists(self, email: str) -> bool:
        return (
            self.db.execute(select(User.id).where(User.email == email)).first() is not None
        )

    def create(
        self,
        *,
        username: str,
        email: str,
        password_hash: str,
        role: str = "student",
        status: str = "active",
        now: datetime | None = None,
    ) -> User:
        user = User(
            username=username,
            email=email,
            password_hash=password_hash,
            role=role,
            status=status,
        )
        if now is not None:
            user.created_at = now
            user.updated_at = now
        self.db.add(user)
        self.db.flush()
        return user

    def list_paginated(
        self, q: str | None, offset: int, limit: int
    ) -> tuple[list[User], int]:
        stmt = select(User)
        if q and q.strip():
            pattern = f"%{q.strip().lower()}%"
            stmt = stmt.where(
                func.lower(User.username).like(pattern) | func.lower(User.email).like(pattern)
            )
        total = self.db.execute(
            select(func.count()).select_from(stmt.subquery())
        ).scalar_one()
        items = (
            self.db.execute(
                stmt.order_by(User.created_at.desc(), User.id.desc()).offset(offset).limit(limit)
            )
            .scalars()
            .all()
        )
        return list(items), int(total)

    def count_active_admins(self) -> int:
        return int(
            self.db.execute(
                select(func.count())
                .select_from(User)
                .where(User.role == "admin", User.status == "active")
            ).scalar_one()
        )


class TeacherApplicationRepository:
    """teacher_applications 查询与条件审核更新。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, application_id: int) -> TeacherApplication | None:
        return self.db.get(TeacherApplication, application_id)

    def get_pending_for_user(self, user_id: int) -> TeacherApplication | None:
        return self.db.execute(
            select(TeacherApplication).where(
                TeacherApplication.user_id == user_id,
                TeacherApplication.status == "pending",
            )
        ).scalar_one_or_none()

    def create(self, user_id: int, reason: str | None, now: datetime) -> TeacherApplication:
        application = TeacherApplication(user_id=user_id, reason=reason, status="pending")
        application.created_at = now
        self.db.add(application)
        self.db.flush()
        return application

    def list_by_status(
        self, status_filter: str | None, offset: int, limit: int
    ) -> tuple[list[TeacherApplication], int]:
        stmt = select(TeacherApplication)
        if status_filter:
            stmt = stmt.where(TeacherApplication.status == status_filter)
        total = self.db.execute(
            select(func.count()).select_from(stmt.subquery())
        ).scalar_one()
        items = (
            self.db.execute(
                stmt.order_by(
                    TeacherApplication.created_at.desc(), TeacherApplication.id.desc()
                )
                .offset(offset)
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return list(items), int(total)

    def conditional_review(
        self,
        application_id: int,
        new_status: str,
        reviewer_id: int,
        reviewed_at: datetime,
    ) -> int:
        """条件更新 pending -> new_status，返回受影响行数（BR-02 并发安全）。"""
        result = self.db.execute(
            update(TeacherApplication)
            .where(
                TeacherApplication.id == application_id,
                TeacherApplication.status == "pending",
            )
            .values(status=new_status, reviewer_id=reviewer_id, reviewed_at=reviewed_at)
        )
        return int(result.rowcount or 0)


class AuditLogRepository:
    """admin_audit_logs 写入（与业务操作同事务）。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def write(
        self,
        *,
        actor_id: int,
        action: str,
        target_type: str,
        target_id: int | None = None,
        detail: dict[str, Any] | None = None,
        now: datetime | None = None,
    ) -> AdminAuditLog:
        log = AdminAuditLog(
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            detail_json=json.dumps(detail, ensure_ascii=False) if detail else None,
        )
        if now is not None:
            log.created_at = now
        self.db.add(log)
        self.db.flush()
        return log
