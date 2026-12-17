from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.common.deps import (
    CourseAccess,
    get_current_user,
    get_db,
    require_course_roles,
    require_roles,
)
from app.common.pagination import PageParams, pagination_params
from app.models.entities import User
from app.schemas.auth import TeacherApplicationCreate, TeacherApplicationRead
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
from app.services.auth import AuthService
from app.services.course import CourseService

router = APIRouter(tags=["courses"])


@router.post("/teacher-applications", response_model=TeacherApplicationRead, status_code=201)
def submit_teacher_application(
    payload: TeacherApplicationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TeacherApplicationRead:
    # API-03 / FR-03（仅 student 由 service 校验）
    return AuthService(db).submit_teacher_application(current_user, payload)


@router.get("/courses", response_model=PageResponse[CourseRead])
def list_my_courses(
    current_user: User = Depends(get_current_user),
    page: PageParams = Depends(pagination_params),
    db: Session = Depends(get_db),
) -> PageResponse[CourseRead]:
    # API-06 / FR-06
    return CourseService(db).list_my_courses(current_user, page)


@router.post("/courses", response_model=CourseRead, status_code=201)
def create_course(
    payload: CourseCreate,
    current_user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> CourseRead:
    # API-06 / FR-05
    return CourseService(db).create_course(current_user, payload)


@router.post("/courses/join", response_model=JoinCourseResponse)
def join_course(
    payload: JoinCourseRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JoinCourseResponse:
    # API-08 / FR-08（静态路径须在 /courses/{course_id} 之前注册）
    return CourseService(db).join_course(current_user, payload)


@router.get("/courses/{course_id}", response_model=CourseRead)
def get_course(
    access: CourseAccess = Depends(
        require_course_roles("instructor", "assistant", "student", allow_admin=True)
    ),
    db: Session = Depends(get_db),
) -> CourseRead:
    # API-06 / FR-06
    return CourseService(db).get_course(access.user, access.course_id)


@router.patch("/courses/{course_id}", response_model=CourseRead)
def update_course(
    payload: CourseUpdate,
    access: CourseAccess = Depends(require_course_roles("instructor")),
    db: Session = Depends(get_db),
) -> CourseRead:
    # API-06 / FR-05（仅本课程 instructor）
    return CourseService(db).update_course(access.user, access.course_id, payload)


@router.get("/courses/{course_id}/invite-codes", response_model=list[InviteCodeRead])
def list_invite_codes(
    access: CourseAccess = Depends(require_course_roles("instructor")),
    db: Session = Depends(get_db),
) -> list[InviteCodeRead]:
    # API-07 / FR-07
    return CourseService(db).list_invite_codes(access.user, access.course_id)


@router.post(
    "/courses/{course_id}/invite-codes",
    response_model=InviteCodeRead,
    status_code=201,
)
def create_invite_code(
    payload: InviteCodeCreate,
    access: CourseAccess = Depends(require_course_roles("instructor")),
    db: Session = Depends(get_db),
) -> InviteCodeRead:
    # API-07 / FR-07
    return CourseService(db).create_invite_code(access.user, access.course_id, payload)


@router.post(
    "/courses/{course_id}/invite-codes/{code_id}/disable",
    response_model=InviteCodeRead,
)
def disable_invite_code(
    code_id: int,
    access: CourseAccess = Depends(require_course_roles("instructor")),
    db: Session = Depends(get_db),
) -> InviteCodeRead:
    # API-07 / FR-07
    return CourseService(db).disable_invite_code(access.user, access.course_id, code_id)


@router.post(
    "/courses/{course_id}/invite-codes/{code_id}/reset",
    response_model=InviteCodeRead,
)
def reset_invite_code(
    code_id: int,
    access: CourseAccess = Depends(require_course_roles("instructor")),
    db: Session = Depends(get_db),
) -> InviteCodeRead:
    # API-07 / FR-07
    return CourseService(db).reset_invite_code(access.user, access.course_id, code_id)


@router.get("/courses/{course_id}/members", response_model=PageResponse[MemberRead])
def list_members(
    access: CourseAccess = Depends(
        require_course_roles("instructor", "assistant", allow_admin=True)
    ),
    page: PageParams = Depends(pagination_params),
    db: Session = Depends(get_db),
) -> PageResponse[MemberRead]:
    # API-09 / FR-09
    return CourseService(db).list_members(access.course_id, page)


@router.post("/courses/{course_id}/members", response_model=MemberRead, status_code=201)
def add_member(
    payload: MemberAddRequest,
    access: CourseAccess = Depends(require_course_roles("instructor", allow_admin=True)),
    db: Session = Depends(get_db),
) -> MemberRead:
    # API-09 / FR-09：添加助教 / 重新批准曾退出学生
    return CourseService(db).add_member(access.user, access.course_id, payload)


@router.delete("/courses/{course_id}/members/{user_id}", status_code=204)
def remove_member(
    user_id: int,
    access: CourseAccess = Depends(require_course_roles("instructor", allow_admin=True)),
    db: Session = Depends(get_db),
) -> Response:
    # API-09 / FR-09
    CourseService(db).remove_member(access.user, access.course_id, user_id)
    return Response(status_code=204)


@router.post("/courses/{course_id}/leave", status_code=204)
def leave_course(
    access: CourseAccess = Depends(
        require_course_roles("instructor", "assistant", "student")
    ),
    db: Session = Depends(get_db),
) -> Response:
    # API-09 / FR-09（instructor 不可退出由 service 校验）
    CourseService(db).leave_course(access.user, access.course_id)
    return Response(status_code=204)
