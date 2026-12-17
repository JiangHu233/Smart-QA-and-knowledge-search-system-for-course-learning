from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol, Sequence


@dataclass(frozen=True)
class SearchHit:
    """SearchEngine 的结构化命中；后续问答扩展可直接复用（ADR-09 预留点）。"""

    segment_id: int
    material_id: int
    kind: str
    page_no: int | None
    content: str
    score: float


class SearchEngine(Protocol):
    """检索实现抽象（ADR-04）；业务鉴权不在此层。"""

    def replace_index(
        self,
        material_id: int,
        course_id: int,
        segments: Sequence[tuple[int, str]],
    ) -> None:
        """segments 为 (segment_id, tokens_text)；在调用方事务内先删后插。"""
        ...

    def delete_index(self, material_id: int) -> None:
        ...

    def search(
        self,
        course_id: int,
        tokens: Sequence[str],
        mode: Literal["and", "or"],
        file_type: str | None,
        limit: int,
    ) -> list[SearchHit]:
        ...

    def find_body_segments(self, material_id: int) -> list[tuple[int, str, int | None]]:
        """返回 (segment_id, content, page_no)，用于恢复/重建索引。"""
        ...
