"""模块三（M3）统计与明细路由。API-17～API-20；TC-09/TC-10。

- 路由只做参数与响应适配，业务规则在 services/stats.py，SQL 在 repos/stats.py。
- 权限：4 个接口均使用 require_course_roles("instructor", "assistant", allow_admin=True)：
    学生 403；非本课程教师/助教 403；管理员即使不是课程成员也可查看（EQ-04）。
  allow_admin=True 只允许出现在 api/courses.py 与本文件，不得加到资料列表/详情/下载/检索接口。
- 日期参数以字符串接收，由 Service 统一校验并返回 422 VALIDATION_ERROR（错误体与全局一致）。
"""
import logging
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.common.deps import get_current_user, get_db, require_course_roles
from app.models.entities import User
from app.schemas.search import SearchLogItem
from app.schemas.stats import (
    DEFAULT_RECENT_LIMIT,
    DEFAULT_TOP_N,
    MAX_RECENT_LIMIT,
    MAX_TOP_N,
    ActivityStats,
    MaterialStats,
    SearchStats,
)
from app.services.stats import StatsService

# 与共享分页约定一致：page >= 1，page_size 默认 20、最大 100，超限 422。
_DEFAULT_PAGE_SIZE = 20
_MAX_PAGE_SIZE = 100

logger = logging.getLogger(__name__)

router = APIRouter(tags=["stats"])


def _instructor_or_admin():
    return Depends(require_course_roles("instructor", "assistant", allow_admin=True))


def _audit_admin_access(user: User, course_id: int, action: str) -> None:
    """管理员查看非本人课程的统计/明细时写审计日志（只记账号与课程 ID，不含检索词等业务数据）。"""
    if user.platform_role == "admin":
        logger.info("ADMIN_STATS_ACCESS user_id=%s course_id=%s action=%s", user.id, course_id, action)


@router.get("/courses/{course_id}/stats/search-logs")
def list_search_logs(
    course_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(_DEFAULT_PAGE_SIZE, ge=1, le=_MAX_PAGE_SIZE),
    start_date: str | None = Query(None, description="开始日期 YYYY-MM-DD，默认 30 天前"),
    end_date: str | None = Query(None, description="结束日期 YYYY-MM-DD，默认今天"),
    _role: Any = _instructor_or_admin(),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    """学生检索明细（API-17）。"""
    _audit_admin_access(current_user, course_id, "search_logs")
    items, total = StatsService(session).list_search_logs(course_id, start_date, end_date, page, page_size)
    return {"items": [SearchLogItem(**item) for item in items], "total": total, "page": page, "page_size": page_size}


@router.get("/courses/{course_id}/stats/materials", response_model=MaterialStats)
def material_stats(
    course_id: int,
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    recent_limit: int = Query(DEFAULT_RECENT_LIMIT, ge=1, le=MAX_RECENT_LIMIT),
    _role: Any = _instructor_or_admin(),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> MaterialStats:
    """资料统计（API-18）。"""
    _audit_admin_access(current_user, course_id, "material_stats")
    return StatsService(session).material_stats(course_id, start_date, end_date, recent_limit)


@router.get("/courses/{course_id}/stats/searches", response_model=SearchStats)
def search_stats(
    course_id: int,
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    top_n: int = Query(DEFAULT_TOP_N, ge=1, le=MAX_TOP_N),
    _role: Any = _instructor_or_admin(),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> SearchStats:
    """检索统计（API-19）。"""
    _audit_admin_access(current_user, course_id, "search_stats")
    return StatsService(session).search_stats(course_id, start_date, end_date, top_n)


@router.get("/courses/{course_id}/stats/activity", response_model=ActivityStats)
def activity_stats(
    course_id: int,
    start_date: str | None = Query(None),
    end_date: str | None = Query(None),
    _role: Any = _instructor_or_admin(),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> ActivityStats:
    """学习活跃度（API-20）。"""
    _audit_admin_access(current_user, course_id, "activity_stats")
    return StatsService(session).activity_stats(course_id, start_date, end_date)
