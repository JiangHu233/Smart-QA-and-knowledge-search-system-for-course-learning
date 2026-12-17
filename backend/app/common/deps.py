from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.database import SessionLocal
from app.common.errors import AppError
from app.common.security import decode_access_token
from app.models.entities import CourseMember, User

_bearer_scheme = HTTPBearer(auto_error=False)


def get_db() -> Generator[Session, None, None]:
    """请求级 Session；事务提交/回滚由 Service 层负责。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """解析 Bearer JWT，并校验用户仍存在且为 active（BR-01、NFR-03）。"""
    if credentials is None or not credentials.credentials:
        raise AppError("AUTH_REQUIRED", "请先登录", 401)

    payload = decode_access_token(credentials.credentials)
    subject = payload.get("sub")
    try:
        user_id = int(subject)
    except (TypeError, ValueError) as exc:
        raise AppError("AUTH_INVALID_TOKEN", "登录凭证无效", 401) from exc

    user = db.get(User, user_id)
    if user is None or user.status != "active":
        raise AppError("AUTH_INVALID_TOKEN", "登录状态无效", 401)
    return user


def require_roles(*roles: str):
    """平台角色守卫（依赖工厂）。"""

    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise AppError("FORBIDDEN", "无权执行该操作", 403)
        return user

    return dependency


@dataclass(frozen=True)
class CourseAccess:
    """课程对象级权限上下文。管理员在 allow_admin=True 时 course_role 为 None。"""

    user: User
    course_id: int
    course_role: str | None


def require_course_roles(*roles: str, allow_admin: bool = False):
    """课程成员/课程角色守卫（BR-05）。

    - 仅 active 成员通过；
    - 角色不匹配返回 403；
    - allow_admin=True 仅用于统计/检索明细等管理员可见接口，不用于资料读取与检索。
    """

    allowed = set(roles)

    def dependency(
        course_id: int,
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> CourseAccess:
        if allow_admin and user.role == "admin":
            return CourseAccess(user=user, course_id=course_id, course_role=None)

        membership = db.execute(
            select(CourseMember).where(
                CourseMember.course_id == course_id,
                CourseMember.user_id == user.id,
                CourseMember.status == "active",
            )
        ).scalar_one_or_none()
        if membership is None:
            raise AppError("COURSE_NOT_MEMBER", "你不是该课程成员", 403)
        if membership.course_role not in allowed:
            raise AppError("COURSE_ROLE_FORBIDDEN", "课程角色无权执行该操作", 403)
        return CourseAccess(
            user=user,
            course_id=course_id,
            course_role=membership.course_role,
        )

    return dependency
