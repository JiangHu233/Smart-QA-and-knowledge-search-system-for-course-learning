from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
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
from app.schemas.search import SearchHistoryItem, SearchResponse
from app.services.search import SearchService

router = APIRouter(tags=["search"])


@router.get("/courses/{course_id}/search", response_model=SearchResponse)
def search_course(
    q: str = Query(min_length=1),
    file_type: Literal["pdf", "docx", "txt", "md"] | None = Query(
        default=None, alias="type"
    ),
    page: PageParams = Depends(pagination_params),
    access: CourseAccess = Depends(
        require_course_roles("instructor", "assistant", "student")
    ),
    db: Session = Depends(get_db),
) -> SearchResponse:
    # API-15 / FR-15/16、BR-09（长度 <= MAX_QUERY_LENGTH 与分词空值由 service 校验并返回 422）
    return SearchService(db).search(
        access.user, access.course_id, q, file_type, page
    )


@router.get("/me/search-history", response_model=PageResponse[SearchHistoryItem])
def my_search_history(
    page: PageParams = Depends(pagination_params),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PageResponse[SearchHistoryItem]:
    # API-16 / FR-17、BR-12
    return SearchService(db).list_my_history(current_user, page)
