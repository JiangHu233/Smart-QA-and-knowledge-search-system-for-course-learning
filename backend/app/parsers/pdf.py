from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF

from app.parsers.base import ParsedDocument, ParsedSegment, ParseError


class PdfParser:
    """PyMuPDF 逐页 get_text()，page_no 从 1 开始（FR-11、TC-06）。

    - 文本层全空 → ParseError("NO_TEXT_LAYER")：扫描件不支持，不做 OCR（EQ-09）；
    - 损坏/加密等 → ParseError("PDF_PARSE_FAILED")，细节只写日志不进 error_message。
    """

    def parse(self, path: Path) -> ParsedDocument:
        try:
            doc = fitz.open(str(path))
        except Exception as exc:  # noqa: BLE001 - 统一转为脱敏解析错误
            raise ParseError("PDF_PARSE_FAILED", "PDF 文件损坏或无法解析") from exc

        try:
            if doc.needs_pass:
                raise ParseError("PDF_PARSE_FAILED", "PDF 文件已加密，无法解析")

            page_count = doc.page_count
            segments: list[ParsedSegment] = []
            try:
                for index in range(page_count):
                    text = doc[index].get_text()
                    segments.append(ParsedSegment(content=text, page_no=index + 1))
            except ParseError:
                raise
            except Exception as exc:  # noqa: BLE001 - 单页读取失败同样按损坏处理
                raise ParseError("PDF_PARSE_FAILED", "PDF 文件损坏或无法解析") from exc

            if all(not segment.content.strip() for segment in segments):
                raise ParseError("NO_TEXT_LAYER", "无法提取文本（扫描件不支持）")
            return ParsedDocument(page_count=page_count, segments=segments)
        finally:
            doc.close()
