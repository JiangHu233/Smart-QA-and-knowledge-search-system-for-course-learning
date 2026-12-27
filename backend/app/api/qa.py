from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.common.deps import CourseAccess, get_current_user, get_db, require_course_roles
from app.common.pagination import PageParams, pagination_params
from app.models.entities import User
from app.schemas.common import PageResponse
from app.schemas.qa import QaHistoryItem, QaRequest, QaResponse, QaStreamRequest
from app.services.qa import QaService, iter_qa_sse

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


@router.post("/courses/{course_id}/qa/stream")
def ask_course_stream(
    payload: QaStreamRequest,
    access: CourseAccess = Depends(
        require_course_roles("instructor", "assistant", "student")
    ),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """流式问答（ADR-10 后续项）：SSE 输出 meta(引用) → delta*(回答增量) → done。

    校验/配置/召回在响应开始前完成（prepare），失败仍返回统一 JSON 错误体；
    生成阶段的 upstream 错误以 error 帧下发后结束流。
    """
    plan = QaService(db).prepare(
        access.user, access.course_id, payload.question, payload.history
    )
    return StreamingResponse(
        iter_qa_sse(plan),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/me/qa-history", response_model=PageResponse[QaHistoryItem])
def my_qa_history(
    page: PageParams = Depends(pagination_params),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PageResponse[QaHistoryItem]:
    """本人问答历史（ADR-12）：分页倒序，仅本人可见（对齐 API-16 检索历史口径）。"""
    return QaService(db).list_my_history(current_user, page)
