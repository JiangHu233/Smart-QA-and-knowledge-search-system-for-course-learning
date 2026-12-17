from __future__ import annotations

from pathlib import Path

from app.common.errors import not_implemented
from app.parsers.base import ParsedDocument


class TextParser:
    """TODO(M2)：TXT/MD 先 UTF-8（含 BOM）再回退 GB18030；统一换行；含 NUL 或不可解码判失败。"""

    def parse(self, path: Path) -> ParsedDocument:
        not_implemented("M2 TextParser.parse")
