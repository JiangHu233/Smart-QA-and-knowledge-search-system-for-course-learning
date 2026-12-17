from __future__ import annotations

from typing import Literal

from sqlalchemy.orm import Session

from app.common.errors import not_implemented
from app.common.pagination import PageParams
from app.models.entities import User
from app.schemas.auth import (
    AdminUserCreate,
    AdminUserUpdate,
    LoginRequest,
    RegisterRequest,
    TeacherApplicationCreate,
    TeacherApplicationRead,
    TokenResponse,
    UserRead,
)
from app.schemas.common import PageResponse


class AuthService:
    """模块一：注册/登录、教师申请审核、管理员用户管理。

    关联：FR-01～FR-04、BR-01/BR-02、API-01～API-05、TC-01～TC-03。
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def register(self, payload: RegisterRequest) -> UserRead:
        """TODO(M1)：用户名/邮箱 trim+lower 唯一校验；密码 >=8 位含字母数字；Argon2id；默认 student/active。"""
        not_implemented("M1 AuthService.register")

    def login(self, payload: LoginRequest) -> TokenResponse:
        """TODO(M1)：按 username 或 email 查活跃用户；统一 401 AUTH_INVALID_CREDENTIALS；签发 JWT。"""
        not_implemented("M1 AuthService.login")

    def submit_teacher_application(
        self, user: User, payload: TeacherApplicationCreate
    ) -> TeacherApplicationRead:
        """TODO(M1)：仅 student 可提交；同一用户最多一条 pending（捕获部分唯一索引 -> 409）。"""
        not_implemented("M1 AuthService.submit_teacher_application")

    def list_teacher_applications(
        self, status_filter: str | None, page: PageParams
    ) -> PageResponse[TeacherApplicationRead]:
        """TODO(M1)：管理员分页查看申请，按 created_at DESC；可按 status 过滤。"""
        not_implemented("M1 AuthService.list_teacher_applications")

    def review_teacher_application(
        self, admin: User, application_id: int, decision: Literal["approve", "reject"]
    ) -> TeacherApplicationRead:
        """TODO(M1)：条件更新 pending -> approved/rejected；通过时同事务改 users.role=teacher 并写审计日志；重复审核 409。"""
        not_implemented("M1 AuthService.review_teacher_application")

    def list_users(
        self, q: str | None, page: PageParams
    ) -> PageResponse[UserRead]:
        """TODO(M1)：管理员查看用户列表，支持用户名/邮箱模糊过滤，不返回 password_hash。"""
        not_implemented("M1 AuthService.list_users")

    def create_user(self, admin: User, payload: AdminUserCreate) -> UserRead:
        """TODO(M1)：管理员创建账号；规范化与唯一校验；写审计日志。"""
        not_implemented("M1 AuthService.create_user")

    def update_user(self, admin: User, user_id: int, payload: AdminUserUpdate) -> UserRead:
        """TODO(M1)：管理员调整角色/启用禁用；禁止禁用自己/移除最后一个管理员（按团队确认口径）；写审计日志。"""
        not_implemented("M1 AuthService.update_user")
