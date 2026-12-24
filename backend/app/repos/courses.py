from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.entities import Course, CourseMember, InviteCode, User

# ---------------------------------------------------------------------------
# M1 仓储层：课程、成员、邀请码；只做数据库访问，事务由 Service 负责。
# 关联：FR-05～FR-09、BR-03～BR-05、API-06～API-09。
# ---------------------------------------------------------------------------


class CourseRepository:
    """courses 表查询与写入。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, course_id: int) -> Course | None:
        return self.db.get(Course, course_id)

    def list_for_user(
        self, user_id: int, offset: int, limit: int
    ) -> tuple[list[tuple[Course, str]], int]:
        """返回该用户 active 成员关系对应的课程与课程角色，按加入时间倒序。"""
        base = (
            select(Course, CourseMember.course_role)
            .join(CourseMember, CourseMember.course_id == Course.id)
            .where(CourseMember.user_id == user_id, CourseMember.status == "active")
        )
        total = self.db.execute(
            select(func.count()).select_from(base.subquery())
        ).scalar_one()
        rows = (
            self.db.execute(
                base.order_by(CourseMember.joined_at.desc(), Course.id.desc())
                .offset(offset)
                .limit(limit)
            )
            .all()
        )
        return [(row[0], row[1]) for row in rows], int(total)

    def code_exists_for_owner(self, owner_id: int, code: str) -> bool:
        return (
            self.db.execute(
                select(Course.id).where(Course.owner_id == owner_id, Course.code == code)
            ).first()
            is not None
        )

    def create(
        self,
        *,
        name: str,
        code: str,
        description: str | None,
        owner_id: int,
        now: datetime,
    ) -> Course:
        course = Course(name=name, code=code, description=description, owner_id=owner_id)
        course.created_at = now
        course.updated_at = now
        self.db.add(course)
        self.db.flush()
        return course


class CourseMemberRepository:
    """course_members 查询、唯一约束与条件状态更新。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_any(self, course_id: int, user_id: int) -> CourseMember | None:
        return self.db.execute(
            select(CourseMember).where(
                CourseMember.course_id == course_id, CourseMember.user_id == user_id
            )
        ).scalar_one_or_none()

    def get_active(self, course_id: int, user_id: int) -> CourseMember | None:
        return self.db.execute(
            select(CourseMember).where(
                CourseMember.course_id == course_id,
                CourseMember.user_id == user_id,
                CourseMember.status == "active",
            )
        ).scalar_one_or_none()

    def create(
        self,
        *,
        course_id: int,
        user_id: int,
        course_role: str,
        joined_at: datetime,
    ) -> CourseMember:
        member = CourseMember(
            course_id=course_id,
            user_id=user_id,
            course_role=course_role,
            status="active",
            joined_at=joined_at,
        )
        self.db.add(member)
        self.db.flush()
        return member

    def list_members(
        self, course_id: int, offset: int, limit: int
    ) -> tuple[list[tuple[CourseMember, str]], int]:
        """返回 (成员, 用户名)，active 优先，其次按课程角色/加入时间稳定排序。"""
        base = (
            select(CourseMember, User.username)
            .join(User, User.id == CourseMember.user_id)
            .where(CourseMember.course_id == course_id)
        )
        total = self.db.execute(
            select(func.count()).select_from(base.subquery())
        ).scalar_one()
        rows = (
            self.db.execute(
                base.order_by(
                    CourseMember.status.asc(),
                    CourseMember.course_role.asc(),
                    CourseMember.joined_at.asc(),
                    CourseMember.id.asc(),
                )
                .offset(offset)
                .limit(limit)
            )
            .all()
        )
        return [(row[0], row[1]) for row in rows], int(total)

    def conditional_leave(self, course_id: int, user_id: int, left_at: datetime) -> int:
        """条件更新 active -> left，返回受影响行数。"""
        result = self.db.execute(
            update(CourseMember)
            .where(
                CourseMember.course_id == course_id,
                CourseMember.user_id == user_id,
                CourseMember.status == "active",
            )
            .values(status="left", left_at=left_at)
        )
        return int(result.rowcount or 0)

    def reactivate(
        self, member: CourseMember, course_role: str, joined_at: datetime
    ) -> None:
        """重新批准曾退出成员：恢复同一记录为 active。"""
        member.status = "active"
        member.course_role = course_role
        member.joined_at = joined_at
        member.left_at = None
        self.db.flush()


class InviteCodeRepository:
    """invite_codes 生成/停用/条件计数更新。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_code(self, code: str) -> InviteCode | None:
        return self.db.execute(
            select(InviteCode).where(InviteCode.code == code)
        ).scalar_one_or_none()

    def get_by_id(self, code_id: int) -> InviteCode | None:
        return self.db.get(InviteCode, code_id)

    def get_by_id_and_course(self, code_id: int, course_id: int) -> InviteCode | None:
        return self.db.execute(
            select(InviteCode).where(
                InviteCode.id == code_id, InviteCode.course_id == course_id
            )
        ).scalar_one_or_none()

    def list_by_course(self, course_id: int) -> list[InviteCode]:
        return list(
            self.db.execute(
                select(InviteCode)
                .where(InviteCode.course_id == course_id)
                .order_by(InviteCode.created_at.desc(), InviteCode.id.desc())
            )
            .scalars()
            .all()
        )

    def create(
        self,
        *,
        course_id: int,
        code: str,
        target_role: str,
        expires_at: datetime,
        created_by: int,
        now: datetime,
    ) -> InviteCode:
        invite = InviteCode(
            course_id=course_id,
            code=code,
            target_role=target_role,
            status="active",
            expires_at=expires_at,
            used_count=0,
            created_by=created_by,
        )
        invite.created_at = now
        self.db.add(invite)
        self.db.flush()
        return invite

    def conditional_disable(self, code_id: int, course_id: int) -> int:
        result = self.db.execute(
            update(InviteCode)
            .where(
                InviteCode.id == code_id,
                InviteCode.course_id == course_id,
                InviteCode.status == "active",
            )
            .values(status="disabled")
        )
        return int(result.rowcount or 0)

    def conditional_increment_used(self, code_id: int, now: datetime) -> int:
        """仅对仍然有效的邀请码计数（条件更新，防并发下计数错位）。"""
        result = self.db.execute(
            update(InviteCode)
            .where(
                InviteCode.id == code_id,
                InviteCode.status == "active",
                InviteCode.expires_at > now,
            )
            .values(used_count=InviteCode.used_count + 1)
        )
        return int(result.rowcount or 0)
