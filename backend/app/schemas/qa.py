from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class QaRequest(BaseModel):
    """智能问答提问（API-22，重开 ADR-09）。"""

    question: str = Field(min_length=1, max_length=200)


class QaCitation(BaseModel):
    """回答引用的课程资料片段出处（仅来自本课程 available 资料）。"""

    material_id: int
    material_title: str
    file_ext: Literal["pdf", "docx", "txt", "md"]
    segment_id: int
    page_no: int | None = None
    excerpt: str
    score: float
    created_at: datetime


class QaResponse(BaseModel):
    question: str
    answer: str
    # True 表示由 LLM 生成；False 表示未检索到相关资料（不调用 LLM，不编造）
    answered: bool
    citations: list[QaCitation] = Field(default_factory=list)
    message: str | None = None
