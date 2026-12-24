from __future__ import annotations

from pathlib import Path

import docx as docx_lib
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.parsers.base import ParsedDocument, ParsedSegment, ParseError

_W_P = qn("w:p")
_W_TBL = qn("w:tbl")


class DocxParser:
    """python-docx 按文档顺序提取段落与表格单元格文本（FR-11）。

    - 按正文块顺序遍历（段落、表格交替时保持原顺序）；
    - 表格按行组织，一行一个片段，单元格文本以空格拼接；
    - 损坏/加密/无有效文本 → ParseError。
    """

    def parse(self, path: Path) -> ParsedDocument:
        try:
            document = docx_lib.Document(str(path))
        except Exception as exc:  # noqa: BLE001 - 统一转为脱敏解析错误
            raise ParseError("DOCX_PARSE_FAILED", "DOCX 文件损坏或无法解析") from exc

        segments: list[ParsedSegment] = []
        try:
            body = document.element.body
            for child in body.iterchildren():
                if child.tag == _W_P:
                    text = Paragraph(child, document).text.strip()
                    if text:
                        segments.append(ParsedSegment(content=text, page_no=None))
                elif child.tag == _W_TBL:
                    table = Table(child, document)
                    for row in table.rows:
                        cells = [cell.text.strip() for cell in row.cells]
                        row_text = " ".join(cell for cell in cells if cell).strip()
                        if row_text:
                            segments.append(ParsedSegment(content=row_text, page_no=None))
        except ParseError:
            raise
        except Exception as exc:  # noqa: BLE001 - 结构读取失败按损坏处理
            raise ParseError("DOCX_PARSE_FAILED", "DOCX 文件损坏或无法解析") from exc

        if not segments:
            raise ParseError("DOCX_NO_CONTENT", "文档无有效文本内容")
        return ParsedDocument(page_count=None, segments=segments)
