from __future__ import annotations

from typing import Literal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.common.errors import AppError
from app.common.pagination import PageParams
from app.common.security import (
    create_access_token,
    hash_password,
    normalize_email,
    normalize_username,
    verify_password,
)
from app.common.time import utcnow
from app.models.entities import User
from app.repos.auth import AuditLogRepository, TeacherApplicationRepository, UserRepository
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


def _password_has_letter_and_digit(password: str) -> bool:
    return any(ch.isalpha() for ch in password) and any(ch.isdigit() for ch in password)


class AuthService:
    """模块一：注册/登录、教师申请审核、管理员用户管理。

    关联：FR-01～FR-04、BR-01/BR-02、API-01～API-05、TC-01～TC-03。
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.applications = TeacherApplicationRepository(db)
        self.audit = AuditLogRepository(db)

    # -- 注册 / 登录 ---------------------------------------------------------

    def register(self, payload: RegisterRequest) -> UserRead:
        """API-01 / FR-01：用户名/邮箱 trim+lower 唯一；密码 >=8 位含字母数字；Argon2id；默认 student/active。"""
        username = normalize_username(payload.username)
        email = normalize_email(payload.email)
        if not _password_has_letter_and_digit(payload.password):
            raise AppError(
                "WEAK_PASSWORD", "密码需至少 8 位且同时包含字母与数字", 422
            )
        if self.users.username_exists(username):
            raise AppError("USERNAME_EXISTS", "用户名已被占用", 409)
        if self.users.email_exists(email):
            raise AppError("EMAIL_EXISTS", "邮箱已被注册", 409)

        now = utcnow()
        try:
            user = self.users.create(
                username=username,
                email=email,
                password_hash=hash_password(payload.password),
                role="student",
                status="active",
                now=now,
            )
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise AppError("USERNAME_EXISTS", "用户名或邮箱已被占用", 409) from None
        self.db.refresh(user)
        return UserRead.model_validate(user)

    def login(self, payload: LoginRequest) -> TokenResponse:
        """API-02 / FR-02：按 username 或 email 查活跃用户；失败统一 401；签发 JWT。"""
        account = payload.account.strip().lower()
        user = self.users.get_by_username_or_email(account)
        # 统一失败口径（BR-01）：不区分“用户不存在 / 密码错误 / 已禁用”
        if user is None or user.status != "active" or not verify_password(
            user.password_hash, payload.password
        ):
            raise AppError("AUTH_INVALID_CREDENTIALS", "用户名或密码错误", 401)
        token, expires_in = create_access_token(user.id, user.role)
        return TokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in_minutes=expires_in,
            user=UserRead.model_validate(user),
        )

    # -- 教师申请 -----------------------------------------------------------

    def submit_teacher_application(
        self, user: User, payload: TeacherApplicationCreate
    ) -> TeacherApplicationRead:
        """API-03 / FR-03：仅 student 可提交；同一用户最多一条 pending。"""
        if user.role != "student":
            raise AppError("TEACHER_APPLICATION_FORBIDDEN", "仅学生可提交教师申请", 403)
        if self.applications.get_pending_for_user(user.id) is not None:
            raise AppError("TEACHER_APPLICATION_PENDING", "您已有待审核的教师申请", 409)

        now = utcnow()
        application = self.applications.create(user.id, payload.reason, now)
        try:
            self.db.commit()
        except IntegrityError:
            # 并发重复提交触发部分唯一索引 ux_teacher_app_pending
            self.db.rollback()
            raise AppError("TEACHER_APPLICATION_PENDING", "您已有待审核的教师申请", 409) from None
        self.db.refresh(application)
        return TeacherApplicationRead.model_validate(application)

    def list_teacher_applications(
        self, status_filter: str | None, page: PageParams
    ) -> PageResponse[TeacherApplicationRead]:
        """API-04 / FR-03：管理员分页查看申请，按 created_at DESC，可按 status 过滤。"""
        items, total = self.applications.list_by_status(
            status_filter, page.offset, page.page_size
        )
        return PageResponse(
            items=[TeacherApplicationRead.model_validate(item) for item in items],
            total=total,
            page=page.page,
            page_size=page.page_size,
        )

    def review_teacher_application(
        self, admin: User, application_id: int, decision: Literal["approve", "reject"]
    ) -> TeacherApplicationRead:
        """API-04 / FR-03、BR-02：条件更新 pending -> approved/rejected；
        通过时同事务改角色并写审计日志；重复审核 409。
        """
        application = self.applications.get_by_id(application_id)
        if application is None:
            raise AppError("APPLICATION_NOT_FOUND", "教师申请不存在", 404)

        now = utcnow()
        new_status = "approved" if decision == "approve" else "rejected"
        affected = self.applications.conditional_review(
            application_id, new_status, admin.id, now
        )
        if affected == 0:
            self.db.rollback()
            raise AppError("APPLICATION_ALREADY_REVIEWED", "该申请已被处理", 409)

        # 仅 approve 时更新用户平台角色（同一事务）
        applicant = self.users.get_by_id(application.user_id)
        if decision == "approve" and applicant is not None and applicant.role != "teacher":
            applicant.role = "teacher"
        self.audit.write(
            actor_id=admin.id,
            action=f"teacher_application.{decision}",
            target_type="teacher_application",
            target_id=application_id,
            detail={
                "user_id": application.user_id,
                "status": new_status,
            },
            now=now,
        )
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise AppError("APPLICATION_ALREADY_REVIEWED", "该申请已被处理", 409) from None
        self.db.refresh(application)
        return TeacherApplicationRead.model_validate(application)

    # -- 管理员用户管理 -----------------------------------------------------

    def list_users(
        self, q: str | None, page: PageParams
    ) -> PageResponse[UserRead]:
        """API-05 / FR-04：用户列表分页/搜索，不返回 password_hash。"""
        items, total = self.users.list_paginated(q, page.offset, page.page_size)
        return PageResponse(
            items=[UserRead.model_validate(item) for item in items],
            total=total,
            page=page.page,
            page_size=page.page_size,
        )

    def create_user(self, admin: User, payload: AdminUserCreate) -> UserRead:
        """API-05 / FR-04：管理员创建账号；规范化与唯一校验；写审计日志。"""
        username = normalize_username(payload.username)
        email = normalize_email(payload.email)
        if not _password_has_letter_and_digit(payload.password):
            raise AppError("WEAK_PASSWORD", "密码需至少 8 位且同时包含字母与数字", 422)
        if self.users.username_exists(username):
            raise AppError("USERNAME_EXISTS", "用户名已被占用", 409)
        if self.users.email_exists(email):
            raise AppError("EMAIL_EXISTS", "邮箱已被注册", 409)

        now = utcnow()
        try:
            user = self.users.create(
                username=username,
                email=email,
                password_hash=hash_password(payload.password),
                role=payload.role,
                status="active",
                now=now,
            )
            self.audit.write(
                actor_id=admin.id,
                action="user.create",
                target_type="user",
                target_id=user.id,
                detail={"username": user.username, "role": user.role},
                now=now,
            )
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise AppError("USERNAME_EXISTS", "用户名或邮箱已被占用", 409) from None
        self.db.refresh(user)
        return UserRead.model_validate(user)

    def update_user(self, admin: User, user_id: int, payload: AdminUserUpdate) -> UserRead:
        """API-05 / FR-04：调整角色/启用禁用；禁止禁用自己/移除最后一名 active 管理员；写审计日志。"""
        target = self.users.get_by_id(user_id)
        if target is None:
            raise AppError("USER_NOT_FOUND", "用户不存在", 404)

        changes: dict = {}
        if payload.role is not None and payload.role != target.role:
            changes["role"] = payload.role
        if payload.status is not None and payload.status != target.status:
            changes["status"] = payload.status
        if not changes:
            return UserRead.model_validate(target)

        # 保护规则：禁止禁用自己；禁止移除最后一个 active 管理员（降级或禁用）。
        if changes.get("status") == "disabled" and target.id == admin.id:
            raise AppError("CANNOT_DISABLE_SELF", "不能禁用当前登录的管理员账号", 409)
        is_active_admin = target.role == "admin" and target.status == "active"
        demoting = "role" in changes and changes["role"] != "admin"
        disabling = changes.get("status") == "disabled"
        if is_active_admin and (demoting or disabling):
            if self.users.count_active_admins() <= 1:
                raise AppError(
                    "LAST_ADMIN_PROTECTED", "不能禁用或降级系统中唯一的管理员", 409
                )

        now = utcnow()
        old_role, old_status = target.role, target.status
        if "role" in changes:
            target.role = changes["role"]
        if "status" in changes:
            target.status = changes["status"]
        self.audit.write(
            actor_id=admin.id,
            action="user.update",
            target_type="user",
            target_id=target.id,
            detail={
                "old_role": old_role,
                "new_role": target.role,
                "old_status": old_status,
                "new_status": target.status,
            },
            now=now,
        )
        self.db.commit()
        self.db.refresh(target)
        return UserRead.model_validate(target)
