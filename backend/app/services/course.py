from __future__ import annotations

import secrets
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.common.errors import AppError
from app.common.pagination import PageParams
from app.common.time import utcnow
from app.models.entities import Course, CourseMember, InviteCode, User
from app.repos.auth import AuditLogRepository
from app.repos.courses import (
    CourseMemberRepository,
    CourseRepository,
    InviteCodeRepository,
)
from app.schemas.common import PageResponse
from app.schemas.course import (
    CourseCreate,
    CourseRead,
    CourseUpdate,
    InviteCodeCreate,
    InviteCodeRead,
    JoinCourseRequest,
    JoinCourseResponse,
    MemberAddRequest,
    MemberRead,
)

INVITE_TTL_DAYS = 7
_CODE_GEN_RETRY = 5


def _effective_invite_status(invite: InviteCode, now: datetime) -> str:
    """对外状态为计算值：disabled 优先，其次按 expires_at 判 expired，否则 active。"""
    if invite.status == "disabled":
        return "disabled"
    if invite.expires_at <= now:
        return "expired"
    return "active"


class CourseService:
    """模块一：课程 CRUD、成员与邀请码。

    关联：FR-05～FR-09、BR-03～BR-05、API-06～API-09、TC-04/05/10/11。
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.courses = CourseRepository(db)
        self.members = CourseMemberRepository(db)
        self.invites = InviteCodeRepository(db)
        self.audit = AuditLogRepository(db)

    # -- 课程 ---------------------------------------------------------------

    def list_my_courses(self, user: User, page: PageParams) -> PageResponse[CourseRead]:
        """API-06 / FR-06：仅返回当前用户 active 成员关系对应课程；返回 my_course_role。"""
        rows, total = self.courses.list_for_user(user.id, page.offset, page.page_size)
        items = [self._course_read(course, role) for course, role in rows]
        return PageResponse(
            items=items, total=total, page=page.page, page_size=page.page_size
        )

    def create_course(self, user: User, payload: CourseCreate) -> CourseRead:
        """API-06 / FR-05：teacher/admin 建课；同 owner 下 code 唯一；同事务写 owner instructor 成员。"""
        name = payload.name.strip()
        code = payload.code.strip()
        if not name or not code:
            raise AppError("VALIDATION_ERROR", "课程名称与课程编码不能为空", 422)
        if self.courses.code_exists_for_owner(user.id, code):
            raise AppError("COURSE_CODE_EXISTS", "课程编码已存在", 409)

        now = utcnow()
        course = self.courses.create(
            name=name,
            code=code,
            description=payload.description,
            owner_id=user.id,
            now=now,
        )
        # 建课与 owner 成员写入必须同一事务（3.3）
        self.members.create(
            course_id=course.id,
            user_id=user.id,
            course_role="instructor",
            joined_at=now,
        )
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise AppError("COURSE_CODE_EXISTS", "课程编码已存在", 409) from None
        self.db.refresh(course)
        return self._course_read(course, "instructor")

    def get_course(self, user: User, course_id: int) -> CourseRead:
        """API-06 / FR-06：路由已校验成员/管理员；此处返回详情与当前用户课程角色。"""
        course = self.courses.get_by_id(course_id)
        if course is None:
            raise AppError("COURSE_NOT_FOUND", "课程不存在", 404)
        membership = self.members.get_active(course_id, user.id)
        role = membership.course_role if membership else None
        return self._course_read(course, role)

    def update_course(self, user: User, course_id: int, payload: CourseUpdate) -> CourseRead:
        """API-06 / FR-05：仅本课程 instructor（路由保证）；code 唯一冲突 409。"""
        course = self.courses.get_by_id(course_id)
        if course is None:
            raise AppError("COURSE_NOT_FOUND", "课程不存在", 404)

        if payload.name is not None:
            name = payload.name.strip()
            if not name:
                raise AppError("VALIDATION_ERROR", "课程名称不能为空", 422)
            course.name = name
        if payload.code is not None:
            code = payload.code.strip()
            if not code:
                raise AppError("VALIDATION_ERROR", "课程编码不能为空", 422)
            if code != course.code and self.courses.code_exists_for_owner(
                course.owner_id, code
            ):
                raise AppError("COURSE_CODE_EXISTS", "课程编码已存在", 409)
            course.code = code
        if payload.description is not None:
            course.description = payload.description

        course.updated_at = utcnow()
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise AppError("COURSE_CODE_EXISTS", "课程编码已存在", 409) from None
        self.db.refresh(course)
        membership = self.members.get_active(course_id, user.id)
        role = membership.course_role if membership else None
        return self._course_read(course, role)

    # -- 邀请码 -------------------------------------------------------------

    def list_invite_codes(self, user: User, course_id: int) -> list[InviteCodeRead]:
        """API-07 / FR-07：instructor 查看本课程邀请码；status 为计算值。"""
        now = utcnow()
        invites = self.invites.list_by_course(course_id)
        return [self._invite_read(invite, now) for invite in invites]

    def create_invite_code(
        self, user: User, course_id: int, payload: InviteCodeCreate
    ) -> InviteCodeRead:
        """API-07 / FR-07：随机 URL-safe 码；7 天有效；不设次数上限（UQ-05）。"""
        now = utcnow()
        expires_at = now + timedelta(days=INVITE_TTL_DAYS)

        invite: InviteCode | None = None
        for _ in range(_CODE_GEN_RETRY):
            candidate = secrets.token_urlsafe(9)
            if self.invites.get_by_code(candidate) is not None:
                continue
            try:
                invite = self.invites.create(
                    course_id=course_id,
                    code=candidate,
                    target_role=payload.target_role,
                    expires_at=expires_at,
                    created_by=user.id,
                    now=now,
                )
                self.db.commit()
                break
            except IntegrityError:
                self.db.rollback()
                invite = None
                continue
        if invite is None:
            raise AppError("INVITE_CODE_GENERATION_FAILED", "邀请码生成失败，请重试", 500)
        self.db.refresh(invite)
        return self._invite_read(invite, utcnow())

    def disable_invite_code(self, user: User, course_id: int, code_id: int) -> InviteCodeRead:
        """API-07 / FR-07：条件停用；不存在/跨课程 404；重复停用幂等返回当前状态。"""
        invite = self.invites.get_by_id_and_course(code_id, course_id)
        if invite is None:
            raise AppError("INVITE_CODE_NOT_FOUND", "邀请码不存在", 404)
        now = utcnow()
        self.invites.conditional_disable(code_id, course_id)
        self.db.commit()
        self.db.refresh(invite)
        return self._invite_read(invite, now)

    def reset_invite_code(self, user: User, course_id: int, code_id: int) -> InviteCodeRead:
        """API-07 / FR-07：同事务停用旧码并生成同 target_role 的新码。"""
        invite = self.invites.get_by_id_and_course(code_id, course_id)
        if invite is None:
            raise AppError("INVITE_CODE_NOT_FOUND", "邀请码不存在", 404)
        now = utcnow()
        target_role = invite.target_role

        self.invites.conditional_disable(code_id, course_id)
        new_invite: InviteCode | None = None
        for _ in range(_CODE_GEN_RETRY):
            candidate = secrets.token_urlsafe(9)
            if self.invites.get_by_code(candidate) is not None:
                continue
            try:
                new_invite = self.invites.create(
                    course_id=course_id,
                    code=candidate,
                    target_role=target_role,
                    expires_at=now + timedelta(days=INVITE_TTL_DAYS),
                    created_by=user.id,
                    now=now,
                )
                self.db.flush()
                break
            except IntegrityError:
                self.db.rollback()
                # 重新加载旧码（rollback 后对象过期）
                invite = self.invites.get_by_id_and_course(code_id, course_id)
                if invite is None:
                    raise AppError("INVITE_CODE_NOT_FOUND", "邀请码不存在", 404) from None
                self.invites.conditional_disable(code_id, course_id)
                new_invite = None
                continue
        if new_invite is None:
            self.db.rollback()
            raise AppError("INVITE_CODE_GENERATION_FAILED", "邀请码生成失败，请重试", 500)
        self.db.commit()
        self.db.refresh(new_invite)
        return self._invite_read(new_invite, utcnow())

    # -- 加入课程（核心事务） -----------------------------------------------

    def join_course(self, user: User, payload: JoinCourseRequest) -> JoinCourseResponse:
        """API-08 / FR-08：同事务校验有效码+角色匹配；active 幂等不重复计数；
        left 拒绝需教师重批；唯一约束兜底；used_count+1。
        """
        now = utcnow()
        code = payload.code.strip()
        invite = self.invites.get_by_code(code)
        if invite is None:
            raise AppError("INVITE_INVALID", "邀请码无效", 403)
        if invite.status != "active":
            raise AppError("INVITE_DISABLED", "邀请码已停用", 409)
        if invite.expires_at <= now:
            raise AppError("INVITE_EXPIRED", "邀请码已过期", 409)
        if invite.target_role == "assistant" and user.role != "assistant":
            raise AppError("INVITE_ROLE_MISMATCH", "该邀请码仅限助教账号使用", 409)

        course = self.courses.get_by_id(invite.course_id)
        if course is None:
            # 邀请码指向的课程不存在（理论不可达，作为防越界兜底）
            raise AppError("INVITE_INVALID", "邀请码无效", 403)

        existing = self.members.get_any(invite.course_id, user.id)
        if existing is not None:
            if existing.status == "left":
                # UQ-11：退出后需教师/管理员重新批准，不自动重加、不增加计数
                raise AppError(
                    "REJOIN_NEEDS_APPROVAL",
                    "您已退出该课程，需课程教师或管理员重新批准后才能加入",
                    403,
                )
            if existing.course_role != invite.target_role:
                raise AppError("INVITE_ROLE_MISMATCH", "您在该课程中的角色与邀请码不一致", 409)
            return JoinCourseResponse(
                course_id=course.id,
                course_name=course.name,
                course_role=existing.course_role,
                status="active",
                already_member=True,
            )

        try:
            self.members.create(
                course_id=course.id,
                user_id=user.id,
                course_role=invite.target_role,
                joined_at=now,
            )
        except IntegrityError:
            # 并发重复插入：回滚后按“已加入”处理，不重复计数
            self.db.rollback()
            course = self.courses.get_by_id(invite.course_id)
            existing = self.members.get_any(invite.course_id, user.id)
            if existing is not None and existing.status == "active" and course is not None:
                return JoinCourseResponse(
                    course_id=course.id,
                    course_name=course.name,
                    course_role=existing.course_role,
                    status="active",
                    already_member=True,
                )
            raise AppError("JOIN_CONFLICT", "加入课程失败，请重试", 409) from None

        incremented = self.invites.conditional_increment_used(invite.id, now)
        if incremented == 0:
            self.db.rollback()
            raise AppError("INVITE_INVALID", "邀请码已失效", 409)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise AppError("JOIN_CONFLICT", "加入课程失败，请重试", 409) from None
        return JoinCourseResponse(
            course_id=course.id,
            course_name=course.name,
            course_role=invite.target_role,
            status="active",
            already_member=False,
        )

    # -- 成员管理 -----------------------------------------------------------

    def list_members(self, course_id: int, page: PageParams) -> PageResponse[MemberRead]:
        """API-09 / FR-09：教师/助教/管理员查看成员（active 优先，含课程角色与用户名）。"""
        rows, total = self.members.list_members(course_id, page.offset, page.page_size)
        items = [self._member_read(member, username) for member, username in rows]
        return PageResponse(
            items=items, total=total, page=page.page, page_size=page.page_size
        )

    def add_member(self, caller: User, course_id: int, payload: MemberAddRequest) -> MemberRead:
        """API-09 / FR-09：instructor/管理员添加助教或重新批准 left 学生；不能添加 instructor；写审计日志。"""
        target = self.db.get(User, payload.user_id)
        if target is None:
            raise AppError("USER_NOT_FOUND", "用户不存在", 404)
        if payload.course_role == "assistant" and target.role != "assistant":
            raise AppError(
                "MEMBER_ROLE_MISMATCH", "只能把助教平台角色账号添加为课程助教", 409
            )

        now = utcnow()
        existing = self.members.get_any(course_id, target.id)
        if existing is None:
            member = self.members.create(
                course_id=course_id,
                user_id=target.id,
                course_role=payload.course_role,
                joined_at=now,
            )
        elif existing.status == "active":
            raise AppError("MEMBER_ALREADY_ACTIVE", "该用户已是课程成员", 409)
        else:
            # 重新批准：恢复同一记录为 active（UQ-11）
            self.members.reactivate(existing, payload.course_role, now)
            member = existing

        self.audit.write(
            actor_id=caller.id,
            action="course_member.add",
            target_type="course_member",
            target_id=member.id,
            detail={
                "course_id": course_id,
                "user_id": target.id,
                "course_role": payload.course_role,
            },
            now=now,
        )
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise AppError("MEMBER_ALREADY_ACTIVE", "该用户已是课程成员", 409) from None
        self.db.refresh(member)
        return self._member_read(member, target.username)

    def remove_member(self, caller: User, course_id: int, user_id: int) -> None:
        """API-09 / FR-09：移除学生/助教（置 left+left_at）；不可移除 instructor；写审计日志。"""
        member = self.members.get_any(course_id, user_id)
        if member is None:
            raise AppError("MEMBER_NOT_FOUND", "该用户不是课程成员", 404)
        if member.course_role == "instructor":
            raise AppError("CANNOT_REMOVE_INSTRUCTOR", "不能移除课程教师", 409)
        if member.status == "left":
            return  # 幂等：已退出则不再处理

        now = utcnow()
        self.members.conditional_leave(course_id, user_id, now)
        self.audit.write(
            actor_id=caller.id,
            action="course_member.remove",
            target_type="course_member",
            target_id=member.id,
            detail={"course_id": course_id, "user_id": user_id},
            now=now,
        )
        self.db.commit()

    def leave_course(self, user: User, course_id: int) -> None:
        """API-09 / FR-09：active 非 instructor 成员退出课程（置 left）；instructor 不可退出。"""
        member = self.members.get_active(course_id, user.id)
        if member is None:
            raise AppError("COURSE_NOT_MEMBER", "你不是该课程成员", 403)
        if member.course_role == "instructor":
            raise AppError("INSTRUCTOR_CANNOT_LEAVE", "课程教师不能退出课程", 409)
        now = utcnow()
        self.members.conditional_leave(course_id, user.id, now)
        self.db.commit()

    # -- 转换助手 -----------------------------------------------------------

    @staticmethod
    def _course_read(course: Course, role: str | None) -> CourseRead:
        data = CourseRead.model_validate(course)
        return data.model_copy(update={"my_course_role": role})

    @staticmethod
    def _invite_read(invite: InviteCode, now: datetime) -> InviteCodeRead:
        return InviteCodeRead(
            id=invite.id,
            course_id=invite.course_id,
            code=invite.code,
            target_role=invite.target_role,
            status=_effective_invite_status(invite, now),
            expires_at=invite.expires_at,
            used_count=invite.used_count,
            created_by=invite.created_by,
            created_at=invite.created_at,
        )

    @staticmethod
    def _member_read(member: CourseMember, username: str) -> MemberRead:
        return MemberRead(
            user_id=member.user_id,
            username=username,
            course_role=member.course_role,
            status=member.status,
            joined_at=member.joined_at,
            left_at=member.left_at,
        )
