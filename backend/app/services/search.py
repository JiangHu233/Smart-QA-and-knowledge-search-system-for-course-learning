from __future__ import annotations

import html
import re
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.config import get_settings
from app.common.errors import AppError
from app.common.pagination import PageParams
from app.models.entities import Material, User
from app.repos.logs import SearchLogRepository
from app.schemas.common import PageResponse
from app.schemas.search import (
    SearchHistoryItem,
    SearchResponse,
    SearchResultItem,
)
from app.search_engine.sqlite_fts import SCAN_LIMIT, SqliteFtsSearchEngine
from app.search_engine.tokenize import dedupe, normalize_query, tokenize

# 结果片段展示窗口上限：超长正文片段以首个命中为中心截窗，避免返回整段 800 字符
_SNIPPET_WINDOW = 300


def build_snippet_html(content: str, tokens: list[str]) -> str:
    """在原文片段上做大小写不敏感命中高亮。

    安全约定（TC-12）：先按片段逐段 html.escape(quote=True)，再拼接 <mark> 标签；
    输出只包含安全转义文本与 <mark>，资料内容中的 <script> 等不会执行 XSS。
    展示原文（含标点与空白），不使用分词后的 tokens。
    """
    if not content:
        return ""

    escaped_tokens = sorted(set(tokens), key=len, reverse=True)
    pattern = (
        re.compile(
            "(" + "|".join(re.escape(token) for token in escaped_tokens) + ")",
            re.IGNORECASE,
        )
        if escaped_tokens
        else None
    )

    matches = list(pattern.finditer(content)) if pattern else []

    start, end = 0, len(content)
    truncated = len(content) > _SNIPPET_WINDOW
    if truncated and matches:
        center = matches[0].start()
        start = max(0, center - _SNIPPET_WINDOW // 4)
        end = min(len(content), start + _SNIPPET_WINDOW)
        start = max(0, end - _SNIPPET_WINDOW)
    elif truncated:
        end = _SNIPPET_WINDOW

    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(content) else ""
    pieces = [html.escape(prefix, quote=True)]
    last = start
    for match in matches:
        if match.end() <= start or match.start() >= end:
            continue
        a, b = max(match.start(), start), min(match.end(), end)
        if a > last:
            pieces.append(html.escape(content[last:a], quote=True))
        pieces.append("<mark>" + html.escape(content[a:b], quote=True) + "</mark>")
        last = b
    if last < end:
        pieces.append(html.escape(content[last:end], quote=True))
    pieces.append(html.escape(suffix, quote=True))
    return "".join(pieces)


class SearchService:
    """模块二：课程内关键词检索、高亮、本人检索历史与检索日志写入。

    关联：FR-15～FR-17、BR-09/BR-10、ADR-04、API-15/16、TC-07/10/12/13。

    检索口径（UQ-07、BR-09）：
    - 查询先 AND 组合；去重后命中资料数为 0 再降级 OR 一次；
    - 整个请求只写一条 search_logs，result_count 为最终结果数；
    - 校验失败（422）不写日志；异常 500 不写成功日志。
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.log_repo = SearchLogRepository(db)
        self.engine = SqliteFtsSearchEngine(db)

    def search(
        self,
        user: User,
        course_id: int,
        q: str,
        file_type: str | None,
        page: PageParams,
    ) -> SearchResponse:
        started = time.perf_counter()
        settings = get_settings()

        query_norm = normalize_query(q)
        if not query_norm:
            raise AppError("VALIDATION_ERROR", "查询词不能为空", 422)
        if len(query_norm) > settings.max_query_length:
            raise AppError(
                "VALIDATION_ERROR",
                f"查询词不能超过 {settings.max_query_length} 个字符",
                422,
                {"max_query_length": settings.max_query_length},
            )
        tokens = dedupe(tokenize(query_norm))
        if not tokens:
            # 分词后无有效 token（纯标点/空白）：422 且不写检索日志
            raise AppError("VALIDATION_ERROR", "查询词不含有效检索内容", 422)

        # AND 检索；按资料去重后为 0 再 OR 降级一次（BR-09）
        hits = self.engine.search(course_id, tokens, "and", file_type, SCAN_LIMIT)
        best_by_material = self._dedupe_by_material(hits)
        degraded = False
        if not best_by_material:
            hits = self.engine.search(course_id, tokens, "or", file_type, SCAN_LIMIT)
            best_by_material = self._dedupe_by_material(hits)
            degraded = True

        total = len(best_by_material)
        page_hits = best_by_material[page.offset : page.offset + page.page_size]

        items = self._build_items(course_id, page_hits, tokens)
        latency_ms = max(0, int((time.perf_counter() - started) * 1000))

        # 成功执行（含正常零结果）写一条检索日志；422/异常路径不会走到这里
        filters_json = '{"type": "%s"}' % file_type if file_type else "{}"
        self.log_repo.add(
            course_id=course_id,
            user_id=user.id,
            query_text=query_norm,
            filters_json=filters_json,
            result_count=total,
            latency_ms=latency_ms,
            is_zero_result=(total == 0),
        )
        self.db.commit()

        message = None
        if total == 0:
            message = "没有找到相关资料，请尝试其他关键词"
        elif degraded:
            message = "未找到同时包含全部关键词的资料，已按任一关键词匹配显示"

        return SearchResponse(
            items=items,
            total=total,
            page=page.page,
            page_size=page.page_size,
            query=query_norm,
            degraded_to_or=degraded,
            message=message,
        )

    def list_my_history(
        self, user: User, page: PageParams
    ) -> PageResponse[SearchHistoryItem]:
        """本人检索历史：仅 user_id 过滤 + created_at DESC 分页（FR-17、BR-12）。"""
        logs, total = self.log_repo.list_by_user(user.id, page.offset, page.page_size)
        items = [
            SearchHistoryItem(
                id=log.id,
                course_id=log.course_id,
                query_text=log.query_text,
                filters_json=log.filters_json,
                result_count=log.result_count,
                is_zero_result=log.is_zero_result,
                created_at=log.created_at,
            )
            for log in logs
        ]
        return PageResponse(
            items=items, total=total, page=page.page, page_size=page.page_size
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _dedupe_by_material(hits):
        """按 material_id 去重，保留该资料最优（首个）片段；保持相关度顺序。"""
        best: dict[int, object] = {}
        order: list[int] = []
        for hit in hits:
            if hit.material_id not in best:
                best[hit.material_id] = hit
                order.append(hit.material_id)
        return [best[material_id] for material_id in order]

    def _build_items(
        self, course_id: int, page_hits, tokens: list[str]
    ) -> list[SearchResultItem]:
        if not page_hits:
            return []
        material_ids = [hit.material_id for hit in page_hits]
        rows = self.db.execute(
            select(
                Material.id, Material.title, Material.file_ext, Material.created_at
            ).where(Material.id.in_(material_ids), Material.course_id == course_id)
        ).all()
        meta = {int(row[0]): row for row in rows}

        items: list[SearchResultItem] = []
        for hit in page_hits:
            row = meta.get(hit.material_id)
            if row is None:  # 防御：课程过滤兜底
                continue
            items.append(
                SearchResultItem(
                    material_id=hit.material_id,
                    material_title=str(row[1]),
                    file_ext=str(row[2]),
                    segment_id=hit.segment_id,
                    kind=hit.kind,
                    page_no=hit.page_no,
                    snippet_html=build_snippet_html(hit.content, tokens),
                    score=round(float(hit.score), 6),
                    created_at=row[3],
                )
            )
        return items
