from __future__ import annotations

from app.parsers.base import ParsedDocument, ParsedSegment

# 单个正文片段的最大字符数（BR-07 / 架构基线 5.2）
MAX_SEGMENT_CHARS = 800


def build_body_chunks(parsed: ParsedDocument) -> list[ParsedSegment]:
    """把解析出的页/段落聚合为不重叠、char_count <= MAX_SEGMENT_CHARS 的正文片段。

    规则（FR-11、BR-07）：
    - 相邻段落聚合到同一片段，直到再放不下（段落间以换行拼接）；
    - 单个超长段落按 MAX_SEGMENT_CHARS 硬切开，不重叠；
    - 空白片段丢弃；保留所属页码（跨页聚合时取片段内首个非空页码）。
    切片只产生正文片段；标题片段（kind='title', seq=0）由 ParsingService 生成。
    """
    chunks: list[ParsedSegment] = []

    def flush(content: str, page_no: int | None) -> None:
        text = content.strip()
        if text:
            chunks.append(ParsedSegment(content=text, page_no=page_no))

    buffer = ""
    buffer_page: int | None = None

    for segment in parsed.segments:
        text = segment.content.strip()
        if not text:
            continue

        remaining = text
        while remaining:
            separator = "\n" if buffer else ""
            space = MAX_SEGMENT_CHARS - len(buffer) - len(separator)
            if space <= 0:
                flush(buffer, buffer_page)
                buffer = ""
                buffer_page = None
                continue

            piece, remaining = remaining[:space], remaining[space:]
            if not buffer:
                buffer_page = segment.page_no
            buffer = f"{buffer}{separator}{piece}"
            if len(buffer) >= MAX_SEGMENT_CHARS:
                flush(buffer, buffer_page)
                buffer = ""
                buffer_page = None

    flush(buffer, buffer_page)
    return chunks
