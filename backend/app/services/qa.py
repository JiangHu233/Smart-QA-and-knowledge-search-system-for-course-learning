from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Iterator

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.config import get_settings
from app.common.errors import AppError
from app.models.entities import Material, User
from app.schemas.qa import QaCitation, QaHistoryMessage, QaResponse
from app.search_engine.sqlite_fts import SCAN_LIMIT, SqliteFtsSearchEngine
from app.search_engine.tokenize import dedupe, normalize_query, tokenize

_EXCERPT_CHARS = 200
_SYSTEM_PROMPT = (
    "你是一个面向课程学习的智能问答助手。请严格依据下面提供的课程资料片段回答问题；"
    "在资料支持的范围内尽量充分、具体地展开说明，可以分点或分段组织，"
    "并引用资料中的关键表述；不要编造资料中没有的内容。"
    "回答中用 [编号] 标注所依据的资料片段。"
    "这是多轮对话，可以联系上文理解追问，但结论仍必须基于当前提供的资料片段。"
    "如果资料不足以回答，请明确说明“当前课程资料中未找到足够信息”，并简要说明还缺少什么。使用中文回答。"
)


def _call_llm(messages: list[dict[str, str]], settings: Any) -> str:
    """调用 OpenAI 兼容 /chat/completions；抽成模块级函数便于离线测试 monkeypatch。"""
    url = settings.llm_api_base.rstrip("/") + "/chat/completions"
    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": settings.llm_temperature,
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
    try:
        with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
            response = client.post(url, json=payload, headers=headers)
    except httpx.TimeoutException:
        raise AppError("QA_UPSTREAM_TIMEOUT", "智能问答服务响应超时，请稍后重试", 504) from None
    except httpx.HTTPError:
        raise AppError("QA_UPSTREAM_ERROR", "智能问答服务暂时不可用，请稍后重试", 502) from None

    if response.status_code >= 400:
        raise AppError("QA_UPSTREAM_ERROR", "智能问答服务返回错误，请稍后重试", 502)
    try:
        data = response.json()
        return str(data["choices"][0]["message"]["content"]).strip()
    except (ValueError, KeyError, IndexError, TypeError):
        raise AppError("QA_UPSTREAM_ERROR", "智能问答服务返回格式异常", 502) from None


def _call_llm_stream(messages: list[dict[str, str]], settings: Any) -> Iterator[str]:
    """调用 OpenAI 兼容 /chat/completions（stream=true），逐段产出回答文本。

    与 _call_llm 一样抽成模块级函数便于离线测试 monkeypatch。
    """
    url = settings.llm_api_base.rstrip("/") + "/chat/completions"
    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": settings.llm_temperature,
        "stream": True,
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
    try:
        with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
            with client.stream("POST", url, json=payload, headers=headers) as response:
                if response.status_code >= 400:
                    raise AppError(
                        "QA_UPSTREAM_ERROR", "智能问答服务返回错误，请稍后重试", 502
                    )
                for line in response.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[len("data:") :].strip()
                    if data == "[DONE]":
                        return
                    try:
                        chunk = json.loads(data)
                        content = chunk["choices"][0]["delta"].get("content")
                    except (ValueError, KeyError, IndexError, TypeError):
                        continue
                    if content:
                        yield str(content)
    except httpx.TimeoutException:
        raise AppError("QA_UPSTREAM_TIMEOUT", "智能问答服务响应超时，请稍后重试", 504) from None
    except httpx.HTTPError:
        raise AppError("QA_UPSTREAM_ERROR", "智能问答服务暂时不可用，请稍后重试", 502) from None


@dataclass(slots=True)
class QaStreamPlan:
    """流式问答的预处理结果：校验/召回在响应开始前完成，错误仍走统一 JSON 错误体。"""

    question: str
    answered: bool
    citations: list[QaCitation] = field(default_factory=list)
    message: str | None = None
    llm_messages: list[dict[str, str]] = field(default_factory=list)


def _sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def iter_qa_sse(plan: QaStreamPlan) -> Iterator[str]:
    """把预处理结果 + LLM 流式输出组装为 SSE 帧：meta → delta* → done（错误时插入 error）。"""
    yield _sse_event(
        "meta",
        {
            "question": plan.question,
            "answered": plan.answered,
            "citations": [c.model_dump() for c in plan.citations],
            "message": plan.message,
        },
    )
    if not plan.answered:
        yield _sse_event("done", {})
        return
    try:
        for chunk in _call_llm_stream(plan.llm_messages, get_settings()):
            if chunk:
                yield _sse_event("delta", {"content": chunk})
    except AppError as exc:
        yield _sse_event("error", {"code": exc.code, "message": exc.message})
    yield _sse_event("done", {})


class QaService:
    """课程内智能问答（RAG：FTS5 召回本课程资料片段 + 外部 LLM 生成，重开 ADR-09）。

    - 权限由路由 `require_course_roles("instructor","assistant","student")` 完成，
      与检索一致（不放开管理员看资料内容，符合 EQ-04）。
    - 召回复用 `SqliteFtsSearchEngine.search()`：SQL 层已限定 `course_id` + `status='available'`。
    - 无命中时不调用 LLM、不编造，返回 answered=False。
    - 不写 search_logs，避免把问答计入检索统计（BR-11 口径不受污染）。
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.engine = SqliteFtsSearchEngine(db)

    def ask(
        self,
        user: User,
        course_id: int,
        question: str,
        history: list[QaHistoryMessage] | None = None,
    ) -> QaResponse:
        plan = self.prepare(user, course_id, question, history or [])
        if not plan.answered:
            return QaResponse(
                question=plan.question,
                answer="",
                answered=False,
                citations=[],
                message=plan.message,
            )
        answer = _call_llm(plan.llm_messages, get_settings())
        return QaResponse(
            question=plan.question,
            answer=answer,
            answered=True,
            citations=plan.citations,
            message=None,
        )

    def prepare(
        self,
        user: User,
        course_id: int,
        question: str,
        history: list[QaHistoryMessage],
    ) -> QaStreamPlan:
        """校验、配置检查与召回：在 SSE 响应开始前执行，失败仍返回统一 JSON 错误体。"""
        settings = get_settings()
        q_norm = normalize_query(question)
        if not q_norm:
            raise AppError("VALIDATION_ERROR", "问题不能为空", 422)
        if len(q_norm) > settings.max_query_length:
            raise AppError(
                "VALIDATION_ERROR",
                f"问题不能超过 {settings.max_query_length} 个字符",
                422,
                {"max_query_length": settings.max_query_length},
            )
        tokens = dedupe(tokenize(q_norm))
        if not tokens:
            raise AppError("VALIDATION_ERROR", "问题不含有效检索内容", 422)

        if not settings.llm_is_configured:
            raise AppError(
                "QA_NOT_CONFIGURED",
                "智能问答未配置：请在后端 .env 设置 LLM_ENABLED=true 及 LLM_API_KEY/LLM_API_BASE/LLM_MODEL",
                503,
            )

        # 复用 FTS5 检索；先 AND，无结果再 OR 降级（BR-09 口径）
        hits = self.engine.search(course_id, tokens, "and", None, SCAN_LIMIT)
        if not hits:
            hits = self.engine.search(course_id, tokens, "or", None, SCAN_LIMIT)
        if not hits:
            return self._no_hit_plan(q_norm)

        meta = self._material_meta(course_id, {hit.material_id for hit in hits})
        citations, context_text = self._select_context(hits, meta, settings)
        if not citations:
            return self._no_hit_plan(q_norm)

        max_history = getattr(settings, "llm_max_history_messages", 0)
        trimmed = history[-max_history:] if max_history > 0 else []
        messages = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            *({"role": m.role, "content": m.content} for m in trimmed),
            {
                "role": "user",
                "content": f"课程资料片段：\n{context_text}\n\n问题：{q_norm}",
            },
        ]
        return QaStreamPlan(
            question=q_norm,
            answered=True,
            citations=citations,
            message=None,
            llm_messages=messages,
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _no_hit_plan(q_norm: str) -> QaStreamPlan:
        return QaStreamPlan(
            question=q_norm,
            answered=False,
            message="当前课程资料中未找到与问题相关的内容，请尝试更换说法或先上传相关资料。",
        )

    def _material_meta(self, course_id: int, material_ids: set[int]) -> dict[int, Any]:
        if not material_ids:
            return {}
        rows = self.db.execute(
            select(
                Material.id, Material.title, Material.file_ext, Material.created_at
            ).where(Material.id.in_(material_ids), Material.course_id == course_id)
        ).all()
        return {int(row[0]): row for row in rows}

    def _select_context(
        self, hits, meta: dict[int, Any], settings: Any
    ) -> tuple[list[QaCitation], str]:
        max_chunks = settings.llm_max_context_chunks
        budget = settings.llm_max_context_chars
        citations: list[QaCitation] = []
        blocks: list[str] = []
        used_chars = 0

        for hit in hits:
            if len(citations) >= max_chunks:
                break
            remaining = budget - used_chars
            if remaining <= 0:
                break
            row = meta.get(hit.material_id)
            if row is None:
                continue
            content = hit.content
            if not content.strip():
                continue
            if len(content) > remaining:
                content = content[:remaining] + "…"
            index = len(citations) + 1
            page_info = f" 第{hit.page_no}页" if hit.page_no else ""
            blocks.append(f"[{index}] 《{row[1]}》{page_info}\n{content}")
            used_chars += len(content)

            excerpt = hit.content
            if len(excerpt) > _EXCERPT_CHARS:
                excerpt = excerpt[:_EXCERPT_CHARS] + "…"
            citations.append(
                QaCitation(
                    material_id=hit.material_id,
                    material_title=str(row[1]),
                    file_ext=str(row[2]),
                    segment_id=hit.segment_id,
                    page_no=hit.page_no,
                    excerpt=excerpt,
                    score=round(float(hit.score), 6),
                    created_at=row[3],
                )
            )
        return citations, "\n\n".join(blocks)
