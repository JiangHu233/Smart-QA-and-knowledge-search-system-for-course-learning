from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.common.deps import (
    CourseAccess,
    get_db,
    require_course_roles,
)
from app.common.pagination import PageParams, pagination_params
from app.schemas.common import PageResponse
from app.schemas.search import SearchLogItem
from app.schemas.stats import (
    ActivityStatsResponse,
    MaterialStatsResponse,
    SearchStatsResponse,
)
from app.services.stats import StatsService

router = APIRouter(tags=["stats"])

# 本课程教师/助教，或管理员查看所有课程（EQ-04）；学生被拒
_stats_access = require_course_roles("instructor", "assistant", allow_admin=True)


@router.get("/courses/{course_id}/search-logs", response_model=PageResponse[SearchLogItem])
def list_search_logs(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    page: PageParams = Depends(pagination_params),
    access: CourseAccess = Depends(_stats_access),
    db: Session = Depends(get_db),
) -> PageResponse[SearchLogItem]:
    # API-17 / FR-22、BR-12
    return StatsService(db).list_search_logs(
        access.user, access.course_id, start_date, end_date, page
    )


@router.get("/courses/{course_id}/stats/materials", response_model=MaterialStatsResponse)
def material_stats(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    recent_limit: int = Query(default=5, ge=1, le=20),
    access: CourseAccess = Depends(_stats_access),
    db: Session = Depends(get_db),
) -> MaterialStatsResponse:
    # API-18 / FR-19、BR-11
    return StatsService(db).material_stats(
        access.user, access.course_id, start_date, end_date, recent_limit
    )


@router.get("/courses/{course_id}/stats/search", response_model=SearchStatsResponse)
def search_stats(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    top_n: int = Query(default=10, ge=1, le=50),
    access: CourseAccess = Depends(_stats_access),
    db: Session = Depends(get_db),
) -> SearchStatsResponse:
    # API-19 / FR-20、BR-11
    return StatsService(db).search_stats(
        access.user, access.course_id, start_date, end_date, top_n
    )


@router.get("/courses/{course_id}/stats/activity", response_model=ActivityStatsResponse)
def activity_stats(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    access: CourseAccess = Depends(_stats_access),
    db: Session = Depends(get_db),
) -> ActivityStatsResponse:
    # API-20 / FR-21、BR-11
    return StatsService(db).activity_stats(
        access.user, access.course_id, start_date, end_date
    )
