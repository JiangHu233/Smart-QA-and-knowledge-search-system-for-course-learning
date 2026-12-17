from __future__ import annotations

from sqlalchemy.orm import Session

from app.common.errors import not_implemented


class UserRepository:
    """TODO(M1)：封装 users 表查询；方法签名可按实现细化。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: int):
        not_implemented("M1 UserRepository.get_by_id")

    def get_by_username_or_email(self, account: str):
        not_implemented("M1 UserRepository.get_by_username_or_email")

    def username_exists(self, username: str) -> bool:
        not_implemented("M1 UserRepository.username_exists")

    def email_exists(self, email: str) -> bool:
        not_implemented("M1 UserRepository.email_exists")


class TeacherApplicationRepository:
    """TODO(M1)：封装 teacher_applications 查询与条件审核更新。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_by_status(self, status_filter: str | None, offset: int, limit: int):
        not_implemented("M1 TeacherApplicationRepository.list_by_status")

    def conditional_review(self, application_id: int, new_status: str, reviewer_id: int, reviewed_at):
        not_implemented("M1 TeacherApplicationRepository.conditional_review")
