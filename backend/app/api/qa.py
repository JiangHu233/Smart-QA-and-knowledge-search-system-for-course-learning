from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.common.deps import CourseAccess, get_db, require_course_roles
from app.schemas.qa import QaRequest, QaResponse
from app.services.qa import QaService

router = APIRouter(tags=["qa"])


@router.post("/courses/{course_id}/qa", response_model=QaResponse)
def ask_course(
    payload: QaRequest,
    access: CourseAccess = Depends(
        require_course_roles("instructor", "assistant", "student")
    ),
    db: Session = Depends(get_db),
) -> QaResponse:
    # API-22 / 重开 ADR-09：与检索权限一致（管理员非成员 403，不放开资料内容）
    return QaService(db).ask(access.user, access.course_id, payload.question)
