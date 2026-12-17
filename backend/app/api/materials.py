from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.common.deps import (
    CourseAccess,
    get_current_user,
    get_db,
    require_course_roles,
)
from app.common.pagination import PageParams, pagination_params
from app.models.entities import User
from app.schemas.common import PageResponse
from app.schemas.material import MaterialRead, MaterialStatusLiteral
from app.services.material import MaterialService

router = APIRouter(tags=["materials"])


@router.post("/courses/{course_id}/materials", response_model=MaterialRead, status_code=201)
def upload_material(
    title: str = Form(min_length=1, max_length=255),
    description: str | None = Form(default=None, max_length=2000),
    upload: UploadFile = File(...),
    access: CourseAccess = Depends(require_course_roles("instructor", "assistant")),
    db: Session = Depends(get_db),
) -> MaterialRead:
    # API-10 / FR-10、BR-06；不设应用层大小上限，由 service 流式落盘
    return MaterialService(db).upload(
        access.user,
        access.course_id,
        title,
        description,
        upload.filename or "",
        upload.file,
    )


@router.get("/courses/{course_id}/materials", response_model=PageResponse[MaterialRead])
def list_materials(
    q: str | None = Query(default=None, max_length=100),
    file_type: Literal["pdf", "docx", "txt", "md"] | None = Query(
        default=None, alias="type"
    ),
    status_filter: MaterialStatusLiteral | None = Query(default=None, alias="status"),
    page: PageParams = Depends(pagination_params),
    access: CourseAccess = Depends(
        require_course_roles("instructor", "assistant", "student")
    ),
    db: Session = Depends(get_db),
) -> PageResponse[MaterialRead]:
    # API-11 / FR-12（学生仅 available 由 service 强制）
    return MaterialService(db).list_materials(
        access.user, access.course_id, q, file_type, status_filter, page
    )


@router.get("/materials/{material_id}", response_model=MaterialRead)
def get_material(
    material_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MaterialRead:
    # API-11 / FR-12（material -> course 对象级权限由 service 校验）
    return MaterialService(db).get_material(current_user, material_id)


@router.get("/materials/{material_id}/download")
def download_material(
    material_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    # API-12 / FR-12、FR-18
    payload = MaterialService(db).download(current_user, material_id)
    return FileResponse(
        path=payload.path,
        filename=payload.filename,
        media_type=payload.media_type,
    )


@router.post("/materials/{material_id}/offline", response_model=MaterialRead)
def offline_material(
    material_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MaterialRead:
    # API-13 / FR-13、BR-08
    return MaterialService(db).offline(current_user, material_id)


@router.post("/materials/{material_id}/restore", response_model=MaterialRead)
def restore_material(
    material_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MaterialRead:
    # API-13 / FR-13、BR-08
    return MaterialService(db).restore(current_user, material_id)


@router.post("/materials/{material_id}/retry", response_model=MaterialRead, status_code=202)
def retry_material(
    material_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MaterialRead:
    # API-14 / FR-14、BR-07
    return MaterialService(db).retry(current_user, material_id)
