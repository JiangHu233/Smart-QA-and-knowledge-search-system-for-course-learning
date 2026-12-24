"""模块三（M3）统计看板响应契约。FR-19～FR-22；API-18～API-20；BR-11/BR-12。

说明：
- 日期按 APP_TIMEZONE（默认 Asia/Shanghai）的自然日解释，响应里的 range 与查询条件是同一对日期。
- 空数据返回 0 / 空列表，不报错。
- 学生检索明细复用 M2 的 SearchLogItem（app/schemas/search.py），不在此重复定义。
"""
from datetime import date, datetime

from pydantic import BaseModel, Field

DEFAULT_STATS_DAYS = 30
MAX_STATS_DAYS = 90

DEFAULT_RECENT_LIMIT = 5
MAX_RECENT_LIMIT = 20

DEFAULT_TOP_N = 10
MAX_TOP_N = 50


class StatsRange(BaseModel):
    """本次统计使用的日期范围（含首尾两天）与时区。"""

    start_date: date
    end_date: date
    timezone: str


class RecentUpload(BaseModel):
    id: int
    title: str
    file_ext: str
    size_bytes: int
    status: str
    created_at: datetime


class MaterialStats(BaseModel):
    """资料统计（API-18）。"""

    course_id: int
    range: StatsRange
    total_count: int
    status_counts: dict[str, int] = Field(default_factory=dict)
    file_type_counts: dict[str, int] = Field(default_factory=dict)
    total_size_bytes: int
    view_count: int
    download_count: int
    recent_uploads: list[RecentUpload] = Field(default_factory=list)


class QueryCount(BaseModel):
    query_text: str
    count: int


class DailyCount(BaseModel):
    date: date
    count: int


class SearchStats(BaseModel):
    """检索统计（API-19）。"""

    course_id: int
    range: StatsRange
    total_search_count: int
    top_queries: list[QueryCount] = Field(default_factory=list)
    zero_result_queries: list[QueryCount] = Field(default_factory=list)
    daily_search_counts: list[DailyCount] = Field(default_factory=list)


class ActivityStats(BaseModel):
    """学习活跃度（API-20）。只统计课程内在读（active）学生。"""

    course_id: int
    range: StatsRange
    active_student_count: int
    student_search_count: int
    avg_searches_per_student: float
    daily_active_students: list[DailyCount] = Field(default_factory=list)
