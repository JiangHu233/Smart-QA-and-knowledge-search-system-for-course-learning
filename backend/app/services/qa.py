from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Iterator

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.config import get_settings
from app.common.errors import AppError
from app.common.logging import get_logger
from app.common.pagination import PageParams
from app.schemas.common import PageResponse
from app.models.entities import Material, User
from app.schemas.qa import QaCitation, QaHistoryItem, QaHistoryMessage, QaResponse
from app.search_engine.sqlite_fts import SCAN_LIMIT, SqliteFtsSearchEngine
from app.search_engine.tokenize import dedupe, normalize_query, tokenize
from app.search_engine.vector import rrf_fuse

logger = get_logger(__name__)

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
    course_id: int = 0
    user_id: int = 0
    citations: list[QaCitation] = field(default_factory=list)
    message: str | None = None
    llm_messages: list[dict[str, str]] = field(default_factory=list)


def _sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def iter_qa_sse(plan: QaStreamPlan) -> Iterator[str]:
    """把预处理结果 + LLM 流式输出组装为 SSE 帧：meta → delta* → done（错误时插入 error）。

    流结束时写问答历史（ADR-12）：独立短会话，失败仅告警不影响流输出。
    """
    yield _sse_event(
        "meta",
        {
            "question": plan.question,
            "answered": plan.answered,
            "citations": [c.model_dump() for c in plan.citations],
            "message": plan.message,
        },
    )
    answer_parts: list[str] = []
    error: AppError | None = None
    if plan.answered:
        try:
            for chunk in _call_llm_stream(plan.llm_messages, get_settings()):
                if chunk:
                    answer_parts.append(chunk)
                    yield _sse_event("delta", {"content": chunk})
        except AppError as exc:
            error = exc
            yield _sse_event("error", {"code": exc.code, "message": exc.message})
    yield _sse_event("done", {})
    _write_qa_log(
        plan.course_id,
        plan.user_id,
        plan.question,
        "".join(answer_parts),
        answered=plan.answered and error is None and bool(answer_parts),
        citations=plan.citations,
        stream=True,
    )


def _log_session_factory():
    """问答历史写入用的独立会话工厂；测试中替换为绑定临时库的工厂。"""
    from app.common.database import SessionLocal

    return SessionLocal()


def _write_qa_log(
    course_id: int,
    user_id: int,
    question: str,
    answer: str,
    answered: bool,
    citations: list[QaCitation],
    stream: bool,
) -> None:
    """问答历史落库（ADR-12）：独立会话与事务，任何失败不影响问答主链路。"""
    try:
        from app.repos.qa_logs import QaLogRepository

        db = _log_session_factory()
        try:
            QaLogRepository(db).add(
                course_id=course_id,
                user_id=user_id,
                question=question,
                answer=answer,
                answered=answered,
                citations_json=json.dumps(
                    [c.model_dump(mode="json") for c in citations], ensure_ascii=False
                ),
                stream=stream,
            )
            db.commit()
        finally:
            db.close()
    except Exception:  # noqa: BLE001 - 历史写入失败不阻断问答
        logger.warning("问答历史写入失败 course_id=%s user_id=%s", course_id, user_id, exc_info=True)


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
            _write_qa_log(
                course_id, user.id, plan.question, "", False, [], stream=False
            )
            return QaResponse(
                question=plan.question,
                answer="",
                answered=False,
                citations=[],
                message=plan.message,
            )
        answer = _call_llm(plan.llm_messages, get_settings())
        _write_qa_log(
            course_id, user.id, plan.question, answer, True, plan.citations, stream=False
        )
        return QaResponse(
            question=plan.question,
            answer=answer,
            answered=True,
            citations=plan.citations,
            message=None,
        )

    def list_my_history(self, user: User, page: PageParams) -> PageResponse[QaHistoryItem]:
        """本人问答历史（ADR-12）：created_at DESC 分页，仅本人可见。"""
        from app.repos.qa_logs import QaLogRepository

        rows, total = QaLogRepository(self.db).list_by_user(
            user.id, (page.page - 1) * page.page_size, page.page_size
        )
        items = [
            QaHistoryItem(
                id=row.id,
                course_id=row.course_id,
                question=row.question,
                answer=row.answer,
                answered=row.answered,
                citations=json.loads(row.citations_json or "[]"),
                stream=row.stream,
                created_at=row.created_at,
            )
            for row in rows
        ]
        return PageResponse(items=items, total=total, page=page.page, page_size=page.page_size)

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

        # 语义召回 + RRF 融合（ADR-11）：不可用/未启用时自动退化为纯 BM25
        semantic_hits = self._semantic_hits(course_id, q_norm, settings)
        hits = rrf_fuse(hits, semantic_hits) if semantic_hits else hits
        if not hits:
            return self._no_hit_plan(q_norm, course_id, user.id)

        meta = self._material_meta(course_id, {hit.material_id for hit in hits})
        citations, context_text = self._select_context(hits, meta, settings)
        if not citations:
            return self._no_hit_plan(q_norm, course_id, user.id)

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
            course_id=course_id,
            user_id=user.id,
            citations=citations,
            message=None,
            llm_messages=messages,
        )

    # ------------------------------------------------------------------
    def _semantic_hits(self, course_id: int, question: str, settings: Any) -> list:
        """语义召回（ADR-11）：未启用/模型不可用/无向量时返回空列表（降级纯 BM25）。"""
        if not settings.qa_semantic_enabled:
            return []
        try:
            from app.search_engine.vector import embed_query, semantic_search

            vector = embed_query(question)
            if vector is None:
                return []
            return semantic_search(
                self.db,
                course_id,
                vector,
                model_name=settings.embedding_model_name,
                min_score=settings.qa_semantic_min_score,
                top_k=settings.qa_semantic_top_k,
            )
        except Exception:  # noqa: BLE001 - 语义增强尽力而为
            logger.warning("语义召回异常（已降级纯关键词）", exc_info=True)
            return []

    # ------------------------------------------------------------------
    @staticmethod
    def _no_hit_plan(q_norm: str, course_id: int = 0, user_id: int = 0) -> QaStreamPlan:
        return QaStreamPlan(
            question=q_norm,
            answered=False,
            course_id=course_id,
            user_id=user_id,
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
