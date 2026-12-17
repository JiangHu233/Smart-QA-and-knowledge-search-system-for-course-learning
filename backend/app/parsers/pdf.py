from __future__ import annotations

from pathlib import Path

from app.common.errors import not_implemented
from app.parsers.base import ParsedDocument


class PdfParser:
    """TODO(M2)：PyMuPDF 逐页 get_text()，page_no 从 1 开始；文本全空抛 NO_TEXT_LAYER（扫描件不支持/不做 OCR）。"""

    def parse(self, path: Path) -> ParsedDocument:
        not_implemented("M2 PdfParser.parse")
