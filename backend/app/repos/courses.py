from __future__ import annotations

from sqlalchemy.orm import Session

from app.common.errors import not_implemented


class CourseRepository:
    """TODO(M1)：课程列表/唯一 code/创建与 owner 成员同事务。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_for_user(self, user_id: int, offset: int, limit: int):
        not_implemented("M1 CourseRepository.list_for_user")

    def code_exists_for_owner(self, owner_id: int, code: str) -> bool:
        not_implemented("M1 CourseRepository.code_exists_for_owner")


class CourseMemberRepository:
    """TODO(M1)：成员查询、唯一约束与条件状态更新。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_active(self, course_id: int, user_id: int):
        not_implemented("M1 CourseMemberRepository.get_active")

    def list_active_members(self, course_id: int, offset: int, limit: int):
        not_implemented("M1 CourseMemberRepository.list_active_members")


class InviteCodeRepository:
    """TODO(M1)：邀请码生成/停用/重置/条件计数更新。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_code(self, code: str):
        not_implemented("M1 InviteCodeRepository.get_by_code")

    def conditional_increment_used(self, code_id: int, now):
        not_implemented("M1 InviteCodeRepository.conditional_increment_used")
