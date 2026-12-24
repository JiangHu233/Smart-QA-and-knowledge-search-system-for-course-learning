from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class SearchResultItem(BaseModel):
    material_id: int
    material_title: str
    file_ext: Literal["pdf", "docx", "txt", "md"]
    segment_id: int
    kind: Literal["title", "body"]
    page_no: int | None = None
    # 已对原文做 HTML 转义，再用 <mark> 包裹命中词的片段
    snippet_html: str
    score: float
    created_at: datetime


class SearchResponse(BaseModel):
    items: list[SearchResultItem]
    total: int
    page: int
    page_size: int
    query: str
    # 先 AND 无结果后降级 OR 时为 True
    degraded_to_or: bool = False
    message: str | None = None


class SearchHistoryItem(BaseModel):
    id: int
    course_id: int
    query_text: str
    filters_json: str
    result_count: int
    is_zero_result: bool
    created_at: datetime


class SearchLogItem(BaseModel):
    id: int
    course_id: int
    user_id: int
    username: str
    query_text: str
    filters_json: str
    result_count: int
    latency_ms: int
    is_zero_result: bool
    created_at: datetime


class SearchParamsSchema(BaseModel):
    """仅作文档/契约参考；实际查询参数由 FastAPI Query 校验。"""

    q: str = Field(min_length=1, max_length=200)
    type: Literal["pdf", "docx", "txt", "md"] | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
