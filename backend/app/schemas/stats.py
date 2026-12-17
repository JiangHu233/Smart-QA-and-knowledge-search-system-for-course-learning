from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from app.schemas.material import MaterialRead


class StatsRange(BaseModel):
    start_date: date
    end_date: date
    timezone: str


class MaterialStatsResponse(BaseModel):
    range: StatsRange
    total_count: int
    by_status: dict[str, int] = Field(default_factory=dict)
    by_type: dict[str, int] = Field(default_factory=dict)
    total_size_bytes: int
    view_count: int
    download_count: int
    recent_uploads: list[MaterialRead] = Field(default_factory=list)


class KeywordCount(BaseModel):
    query: str
    count: int


class DailyCount(BaseModel):
    date: date
    count: int


class SearchStatsResponse(BaseModel):
    range: StatsRange
    top_n: int
    top_queries: list[KeywordCount] = Field(default_factory=list)
    zero_result_queries: list[KeywordCount] = Field(default_factory=list)
    daily_search_counts: list[DailyCount] = Field(default_factory=list)


class ActivityStatsResponse(BaseModel):
    range: StatsRange
    active_student_count: int
    student_search_count: int
    avg_searches_per_student: float
    daily_active_students: list[DailyCount] = Field(default_factory=list)
