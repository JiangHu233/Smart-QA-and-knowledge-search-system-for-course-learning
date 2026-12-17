from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common.deps import get_db, require_roles
from app.common.pagination import PageParams, pagination_params
from app.models.entities import User
from app.schemas.auth import (
    AdminUserCreate,
    AdminUserUpdate,
    TeacherApplicationRead,
    UserRead,
)
from app.schemas.common import PageResponse
from app.services.auth import AuthService

router = APIRouter(prefix="/admin", tags=["admin"])

_admin_only = require_roles("admin")


@router.get("/teacher-applications", response_model=PageResponse[TeacherApplicationRead])
def list_teacher_applications(
    status_filter: Literal["pending", "approved", "rejected"] | None = Query(
        default=None, alias="status"
    ),
    page: PageParams = Depends(pagination_params),
    _admin: User = Depends(_admin_only),
    db: Session = Depends(get_db),
) -> PageResponse[TeacherApplicationRead]:
    # API-04 / FR-03
    return AuthService(db).list_teacher_applications(status_filter, page)


@router.post(
    "/teacher-applications/{application_id}/approve",
    response_model=TeacherApplicationRead,
)
def approve_teacher_application(
    application_id: int,
    admin: User = Depends(_admin_only),
    db: Session = Depends(get_db),
) -> TeacherApplicationRead:
    # API-04 / FR-03、BR-02
    return AuthService(db).review_teacher_application(admin, application_id, "approve")


@router.post(
    "/teacher-applications/{application_id}/reject",
    response_model=TeacherApplicationRead,
)
def reject_teacher_application(
    application_id: int,
    admin: User = Depends(_admin_only),
    db: Session = Depends(get_db),
) -> TeacherApplicationRead:
    # API-04 / FR-03、BR-02
    return AuthService(db).review_teacher_application(admin, application_id, "reject")


@router.get("/users", response_model=PageResponse[UserRead])
def list_users(
    q: str | None = Query(default=None, max_length=100),
    page: PageParams = Depends(pagination_params),
    _admin: User = Depends(_admin_only),
    db: Session = Depends(get_db),
) -> PageResponse[UserRead]:
    # API-05 / FR-04
    return AuthService(db).list_users(q, page)


@router.post("/users", response_model=UserRead, status_code=201)
def create_user(
    payload: AdminUserCreate,
    admin: User = Depends(_admin_only),
    db: Session = Depends(get_db),
) -> UserRead:
    # API-05 / FR-04
    return AuthService(db).create_user(admin, payload)


@router.patch("/users/{user_id}", response_model=UserRead)
def update_user(
    user_id: int,
    payload: AdminUserUpdate,
    admin: User = Depends(_admin_only),
    db: Session = Depends(get_db),
) -> UserRead:
    # API-05 / FR-04
    return AuthService(db).update_user(admin, user_id, payload)
