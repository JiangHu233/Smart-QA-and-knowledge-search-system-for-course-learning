from __future__ import annotations

from pathlib import Path

from app.parsers.base import ParsedDocument, ParsedSegment, ParseError


class TextParser:
    """TXT/MD 解析（FR-11、EQ-09）：

    - 先按 UTF-8（含 BOM）解码，失败回退 GB18030，再失败判解析失败；
    - 含 NUL 二进制字符判失败；统一 \\r\\n / \\r 为 \\n；
    - Markdown 按原文提取，不执行渲染（不做“内容执行/预览渲染”）。
    """

    def parse(self, path: Path) -> ParsedDocument:
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise ParseError("TEXT_READ_FAILED", "文本文件读取失败") from exc

        if b"\x00" in data:
            raise ParseError("TEXT_BINARY_CONTENT", "文本包含无法处理的二进制字符")

        text = self._decode(data)
        if not text.strip():
            raise ParseError("TEXT_NO_CONTENT", "文档无有效文本内容")

        text = text.replace("\r\n", "\n").replace("\r", "\n")
        return ParsedDocument(
            page_count=None,
            segments=[ParsedSegment(content=text, page_no=None)],
        )

    @staticmethod
    def _decode(data: bytes) -> str:
        for encoding in ("utf-8-sig", "gb18030"):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise ParseError("TEXT_ENCODING_UNSUPPORTED", "仅支持 UTF-8/GB18030 编码文本")
