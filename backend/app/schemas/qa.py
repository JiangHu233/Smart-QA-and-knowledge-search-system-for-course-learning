from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class QaRequest(BaseModel):
    """智能问答提问（API-22，重开 ADR-09）。"""

    question: str = Field(min_length=1, max_length=200)


class QaHistoryMessage(BaseModel):
    """多轮问答中由前端会话携带的历史消息（不落库）。"""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class QaStreamRequest(QaRequest):
    """流式问答请求：问题 + 可选会话历史（SSE 输出）。"""

    history: list[QaHistoryMessage] = Field(default_factory=list, max_length=12)


class QaHistoryItem(BaseModel):
    """本人问答历史条目（ADR-12；citations 为引用列表原文 JSON）。"""

    id: int
    course_id: int
    question: str
    answer: str
    answered: bool
    citations: list[dict[str, Any]] = Field(default_factory=list)
    stream: bool
    created_at: datetime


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
