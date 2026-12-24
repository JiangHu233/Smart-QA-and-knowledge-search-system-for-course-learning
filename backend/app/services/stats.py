"""模块三（M3）统计业务规则。FR-19～FR-22；BR-11/BR-12；API-17～API-20；TC-09/TC-10。

职责：
1. 日期范围：按 APP_TIMEZONE 自然日解释，换算成无时区 UTC 的半开区间。
2. 指标聚合：资料统计、检索统计、学习活跃度、学生检索明细。
3. 课程存在性：课程不存在返回 404，不用空统计误导。

权限（学生 403、非本课程教师 403、管理员放行）由路由依赖 require_course_roles(..., allow_admin=True) 完成，
本模块的 4 个接口是全项目中仅有的允许非成员管理员访问的统计入口（EQ-04）。
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from app.common.config import get_settings
from app.common.errors import AppError
from app.models.entities import SearchLog
from app.repos.stats import StatsRepository
from app.schemas.stats import (
    DEFAULT_STATS_DAYS,
    MAX_STATS_DAYS,
    ActivityStats,
    DailyCount,
    MaterialStats,
    QueryCount,
    RecentUpload,
    SearchStats,
    StatsRange,
)

_DATE_PATTERN = "%Y-%m-%d"
_DATE_LENGTH = 10


@dataclass(frozen=True)
class DateRange:
    """已校验的日期范围及其对应的 UTC 半开区间 [start_utc, end_utc)。"""

    start_date: date
    end_date: date
    timezone: str
    start_utc: datetime
    end_utc: datetime


def _invalid(message: str, field: str) -> AppError:
    return AppError(code="VALIDATION_ERROR", message=message, status_code=422, details={"field": field})


def _parse_date(raw: Any, label: str, field: str) -> date:
    if not isinstance(raw, str):
        raise _invalid(f"{label}格式应为 YYYY-MM-DD", field)
    raw = raw.strip()
    if len(raw) != _DATE_LENGTH or raw[4] != "-" or raw[7] != "-" or not raw[:4].isdigit() or not raw[5:7].isdigit() or not raw[8:].isdigit():
        raise _invalid(f"{label}格式应为 YYYY-MM-DD", field)
    try:
        return datetime.strptime(raw, _DATE_PATTERN).date()
    except ValueError:
        raise _invalid(f"{label}不是有效日期", field) from None


def local_midnight_utc(day: date, tz: ZoneInfo) -> datetime:
    """本地某天 00:00 对应的无时区 UTC 时间。"""
    return datetime(day.year, day.month, day.day, tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None)


def resolve_date_range(
    start_raw: Any,
    end_raw: Any,
    *,
    today: date | None = None,
    timezone_name: str | None = None,
) -> DateRange:
    """解析并校验日期范围（TC-09）。

    - start_date / end_date 为 YYYY-MM-DD，按 APP_TIMEZONE 解释；
    - 默认最近 30 天（含今天）；
    - 最长 90 天；起止颠倒、超限、结束日期晚于今天、格式错误 → 422 VALIDATION_ERROR。
    - today / timezone_name 仅供测试注入，生产调用不传。
    """
    tz_name = timezone_name or get_settings().app_timezone
    try:
        tz = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise RuntimeError(f"配置的 APP_TIMEZONE 无效：{tz_name}") from None

    today = today or datetime.now(tz).date()
    end_date = _parse_date(end_raw, "结束日期", "end_date") if end_raw is not None else today
    start_date = _parse_date(start_raw, "开始日期", "start_date") if start_raw is not None else end_date - timedelta(days=DEFAULT_STATS_DAYS - 1)

    if end_date > today:
        raise _invalid("结束日期不能晚于今天", "end_date")
    if start_date > end_date:
        raise _invalid("开始日期不能晚于结束日期", "start_date")
    if (end_date - start_date).days + 1 > MAX_STATS_DAYS:
        raise _invalid(f"日期范围最长 {MAX_STATS_DAYS} 天", "date_range")

    return DateRange(
        start_date=start_date,
        end_date=end_date,
        timezone=tz_name,
        start_utc=local_midnight_utc(start_date, tz),
        end_utc=local_midnight_utc(end_date + timedelta(days=1), tz),
    )


def _as_utc_naive(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _local_date(value: datetime, tz: ZoneInfo) -> date:
    return _as_utc_naive(value).replace(tzinfo=timezone.utc).astimezone(tz).date()


def _fill_daily(r: DateRange, counts: dict[date, int]) -> list[DailyCount]:
    """按本地自然日补齐整个区间（没有数据的日期补 0），便于前端直接画趋势图。"""
    series = []
    day = r.start_date
    while day <= r.end_date:
        series.append(DailyCount(date=day, count=counts.get(day, 0)))
        day += timedelta(days=1)
    return series


def _top_queries(rows: list[tuple[str, int, int]], limit: int) -> list[QueryCount]:
    return [QueryCount(query_text=q, count=c) for q, c, _ in rows[:limit]]


def _zero_queries(rows: list[tuple[str, int, int]], limit: int) -> list[QueryCount]:
    zero_rows = [(q, z) for q, _, z in rows if z > 0]
    zero_rows.sort(key=lambda item: (-item[1], item[0]))
    return [QueryCount(query_text=q, count=z) for q, z in zero_rows[:limit]]


class StatsService:
    def __init__(self, session: Session):
        self.session = session
        self.repo = StatsRepository(session)

    def _range(self, course_id: int, start_raw: Any, end_raw: Any, today: date | None = None) -> DateRange:
        if not self.repo.course_exists(course_id):
            raise AppError(code="NOT_FOUND", message="课程不存在", status_code=404)
        return resolve_date_range(start_raw, end_raw, today=today)

    @staticmethod
    def _stats_range(r: DateRange) -> StatsRange:
        return StatsRange(start_date=r.start_date, end_date=r.end_date, timezone=r.timezone)

    def material_stats(self, course_id: int, start_date: Any = None, end_date: Any = None, recent_limit: int = 5, *, today: date | None = None) -> MaterialStats:
        """资料统计（API-18 / FR-19 / BR-11）。"""
        r = self._range(course_id, start_date, end_date, today)
        status_counts = self.repo.material_status_counts(course_id)
        actions = self.repo.access_action_counts(course_id, r.start_utc, r.end_utc)
        recent = [
            RecentUpload(id=m.id, title=m.title, file_ext=m.file_ext, size_bytes=m.size_bytes, status=m.status, created_at=m.created_at)
            for m in self.repo.recent_materials(course_id, recent_limit)
        ]
        return MaterialStats(
            course_id=course_id,
            range=self._stats_range(r),
            total_count=sum(status_counts.values()),
            status_counts=status_counts,
            file_type_counts=self.repo.material_file_type_counts(course_id),
            total_size_bytes=self.repo.material_total_size(course_id),
            view_count=actions.get("view", 0),
            download_count=actions.get("download", 0),
            recent_uploads=recent,
        )

    def search_stats(self, course_id: int, start_date: Any = None, end_date: Any = None, top_n: int = 10, *, today: date | None = None) -> SearchStats:
        """检索统计（API-19 / FR-20 / BR-11）。"""
        r = self._range(course_id, start_date, end_date, today)
        rows = self.repo.query_stats(course_id, r.start_utc, r.end_utc)
        tz = ZoneInfo(r.timezone)
        daily: dict[date, int] = {}
        total = 0
        for created_at in self.repo.search_created_times(course_id, r.start_utc, r.end_utc):
            total += 1
            day = _local_date(created_at, tz)
            daily[day] = daily.get(day, 0) + 1
        return SearchStats(
            course_id=course_id,
            range=self._stats_range(r),
            total_search_count=total,
            top_queries=_top_queries(rows, top_n),
            zero_result_queries=_zero_queries(rows, top_n),
            daily_search_counts=_fill_daily(r, daily),
        )

    def activity_stats(self, course_id: int, start_date: Any = None, end_date: Any = None, *, today: date | None = None) -> ActivityStats:
        """学习活跃度（API-20 / FR-21 / BR-11 / EQ-08）。

        只统计课程内在读学生；教师/助教自己的检索、已退出成员不计入。
        active_student_count = 区间内有检索或资料访问记录的去重学生数（两类日志取并集）。
        avg_searches_per_student 分母为 0 时返回 0。
        """
        r = self._range(course_id, start_date, end_date, today)
        tz = ZoneInfo(r.timezone)
        searches = self.repo.student_search_times(course_id, r.start_utc, r.end_utc)
        accesses = self.repo.student_access_times(course_id, r.start_utc, r.end_utc)

        active: set[int] = set()
        daily: dict[date, set[int]] = {}
        for user_id, created_at in searches:
            active.add(user_id)
            daily.setdefault(_local_date(created_at, tz), set()).add(user_id)
        for user_id, created_at in accesses:
            active.add(user_id)
            daily.setdefault(_local_date(created_at, tz), set()).add(user_id)

        student_search_count = len(searches)
        avg = round(student_search_count / len(active), 4) if active else 0.0
        return ActivityStats(
            course_id=course_id,
            range=self._stats_range(r),
            active_student_count=len(active),
            student_search_count=student_search_count,
            avg_searches_per_student=avg,
            daily_active_students=_fill_daily(r, {day: len(users) for day, users in daily.items()}),
        )

    def list_search_logs(self, course_id: int, start_date: Any = None, end_date: Any = None, page: int = 1, page_size: int = 20, *, today: date | None = None) -> tuple[list[dict[str, Any]], int]:
        """学生检索明细（API-17 / FR-22 / BR-12）。返回 (items, total)，只含课程在读学生的记录。"""
        r = self._range(course_id, start_date, end_date, today)
        total = self.repo.search_log_count(course_id, r.start_utc, r.end_utc)
        page = max(int(page), 1)
        page_size = max(int(page_size), 1)
        rows = self.repo.search_log_page(course_id, r.start_utc, r.end_utc, (page - 1) * page_size, page_size)
        items = [
            {
                "id": log.id,
                "course_id": log.course_id,
                "user_id": log.user_id,
                "username": username,
                "query_text": log.query_text,
                "filters_json": log.filters_json,
                "result_count": log.result_count,
                "latency_ms": log.latency_ms,
                "is_zero_result": bool(log.is_zero_result),
                "created_at": log.created_at,
            }
            for log, username in rows
        ]
        return items, total


__all__ = ["DateRange", "StatsService", "local_midnight_utc", "resolve_date_range"]
