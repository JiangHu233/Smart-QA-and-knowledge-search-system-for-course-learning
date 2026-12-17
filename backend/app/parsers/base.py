from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


class ParseError(Exception):
    """解析失败基类；code 为可写入 materials.error_message 的脱敏错误码。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ParsedSegment:
    """正文片段（不含标题片段；标题片段由 ParsingService 生成，seq=0）。"""

    content: str
    page_no: int | None = None


@dataclass(frozen=True)
class ParsedDocument:
    page_count: int | None = None
    segments: list[ParsedSegment] = field(default_factory=list)


class DocumentParser(Protocol):
    def parse(self, path: Path) -> ParsedDocument:
        ...
