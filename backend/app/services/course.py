from __future__ import annotations

from sqlalchemy.orm import Session

from app.common.errors import not_implemented
from app.common.pagination import PageParams
from app.models.entities import User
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


class CourseService:
    """模块一：课程 CRUD、成员与邀请码。

    关联：FR-05～FR-09、BR-03～BR-05、API-06～API-09、TC-04/05/10/11。
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_my_courses(self, user: User, page: PageParams) -> PageResponse[CourseRead]:
        """TODO(M1)：仅返回该用户 active 成员关系对应课程；返回 my_course_role；管理员返回自己加入的课程。"""
        not_implemented("M1 CourseService.list_my_courses")

    def create_course(self, user: User, payload: CourseCreate) -> CourseRead:
        """TODO(M1)：teacher/admin 可建课；同 owner 下 code 唯一（409）；同事务写入 owner 的 instructor/active 成员。"""
        not_implemented("M1 CourseService.create_course")

    def get_course(self, user: User, course_id: int) -> CourseRead:
        """TODO(M1)：仅 active 成员或管理员可看详情；非成员 403/404。"""
        not_implemented("M1 CourseService.get_course")

    def update_course(self, user: User, course_id: int, payload: CourseUpdate) -> CourseRead:
        """TODO(M1)：仅本课程 instructor（管理员运维口按口径）可改；code 唯一冲突 409。"""
        not_implemented("M1 CourseService.update_course")

    def list_invite_codes(self, user: User, course_id: int) -> list[InviteCodeRead]:
        """TODO(M1)：本课程 instructor 查看；status 对外映射 active/disabled/expired（计算 expires_at）。"""
        not_implemented("M1 CourseService.list_invite_codes")

    def create_invite_code(
        self, user: User, course_id: int, payload: InviteCodeCreate
    ) -> InviteCodeRead:
        """TODO(M1)：仅 instructor；随机 URL-safe 码；7 天有效；不设次数上限；返回计算状态。"""
        not_implemented("M1 CourseService.create_invite_code")

    def disable_invite_code(self, user: User, course_id: int, code_id: int) -> InviteCodeRead:
        """TODO(M1)：条件更新 status=disabled；仅本课程 instructor；不存在/跨课程 404。"""
        not_implemented("M1 CourseService.disable_invite_code")

    def reset_invite_code(self, user: User, course_id: int, code_id: int) -> InviteCodeRead:
        """TODO(M1)：同事务停用旧码并生成同 target_role 的新码；仅 instructor。"""
        not_implemented("M1 CourseService.reset_invite_code")

    def join_course(self, user: User, payload: JoinCourseRequest) -> JoinCourseResponse:
        """TODO(M1)：同事务校验有效码+角色匹配；已 active 幂等不重复计数；left 拒绝需教师重批；唯一约束兜底；used_count+1。"""
        not_implemented("M1 CourseService.join_course")

    def list_members(self, course_id: int, page: PageParams) -> PageResponse[MemberRead]:
        """TODO(M1)：本课程教师/助教/管理员查看成员（active 优先，含课程角色与用户名）。"""
        not_implemented("M1 CourseService.list_members")

    def add_member(self, caller: User, course_id: int, payload: MemberAddRequest) -> MemberRead:
        """TODO(M1)：instructor/管理员添加助教或重新批准/添加 left 学生；不能添加 instructor；写审计日志。"""
        not_implemented("M1 CourseService.add_member")

    def remove_member(self, caller: User, course_id: int, user_id: int) -> None:
        """TODO(M1)：instructor/管理员移除学生/助教（置 left+left_at）；不可移除 instructor；写审计日志。"""
        not_implemented("M1 CourseService.remove_member")

    def leave_course(self, user: User, course_id: int) -> None:
        """TODO(M1)：active 非 instructor 成员退出课程（置 left）；instructor 不可退出。"""
        not_implemented("M1 CourseService.leave_course")
