from __future__ import annotations

from pathlib import Path

from app.common.errors import not_implemented
from app.parsers.base import ParsedDocument


class DocxParser:
    """TODO(M2)：python-docx 提取段落与表格单元格文本，按段落组织；损坏/无有效内容抛解析错误。"""

    def parse(self, path: Path) -> ParsedDocument:
        not_implemented("M2 DocxParser.parse")
