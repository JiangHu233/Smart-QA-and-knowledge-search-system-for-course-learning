"""TC-06 / TC-07 / TC-13（解析与检索引擎部分）：解析器、切片、分词、FTS5 索引、
标题片段加权、高亮 XSS 防护与端到端解析→检索链路。"""

from __future__ import annotations

import pytest

from app.parsers import ParseError, build_body_chunks
from app.parsers.base import ParsedDocument, ParsedSegment
from app.parsers.docx import DocxParser
from app.parsers.pdf import PdfParser
from app.parsers.text import TextParser
from app.search_engine.sqlite_fts import build_match_query
from app.search_engine.tokenize import dedupe, normalize_query, tokenize, tokens_text
from app.services.search import build_snippet_html
from tests.m2_utils import (
    course_fixture,
    create_test_app,
    fts_row_count,
    make_docx_bytes,
    make_pdf_bytes,
    make_scan_pdf_bytes,
    make_txt_bytes,
    run_worker,
    seed_material,
    segment_count,
)


@pytest.fixture()
def app_env(tmp_path, monkeypatch):
    env = create_test_app(tmp_path, monkeypatch)
    with env.client:
        yield env
    from app.common.deps import get_db
    from app.main import app

    app.dependency_overrides.pop(get_db, None)


@pytest.fixture()
def ctx(app_env):
    return course_fixture(app_env)


API = "/api/v1"


# ---------------------------------------------------------------------------
# 分词（索引与查询同一配置，ADR-04）
# ---------------------------------------------------------------------------
def test_tokenize_lower_and_drops_punctuation():
    tokens = tokenize("Hello, 机器学习！ ")
    assert "hello" in tokens
    assert "机器" in tokens or "机器学习" in tokens
    assert all(any(ch.isalnum() for ch in token) for token in tokens)
    assert "," not in tokens and "！" not in tokens


def test_dedupe_and_normalize_query():
    assert dedupe(["a", "b", "a"]) == ["a", "b"]
    assert normalize_query("  机器   学习\t指南  ") == "机器 学习 指南"
    assert tokens_text("深度学习") .strip() != ""


def test_match_query_quotes_and_escapes():
    assert build_match_query(["机器", "学习"], "and") == '"机器" AND "学习"'
    assert build_match_query(["a", "b"], "or") == '"a" OR "b"'
    # 内部双引号双写，防 FTS5 语法注入
    assert build_match_query(['injection" NEAR ('], "and") == '"injection"" NEAR ("'


# ---------------------------------------------------------------------------
# 切片（BR-07：<=800 字符、不重叠、超长切开、空片段丢弃）
# ---------------------------------------------------------------------------
def test_chunking_merges_short_paragraphs_within_limit():
    parsed = ParsedDocument(
        segments=[
            ParsedSegment(content="第一段内容", page_no=1),
            ParsedSegment(content="第二段内容", page_no=1),
            ParsedSegment(content="   "),  # 空白片段丢弃
        ]
    )
    chunks = build_body_chunks(parsed)
    assert len(chunks) == 1
    assert "第一段内容" in chunks[0].content
    assert chunks[0].page_no == 1
    assert all(len(chunk.content) <= 800 for chunk in chunks)


def test_chunking_splits_overlong_paragraph_without_overlap():
    long_text = "字" * 2000
    chunks = build_body_chunks(ParsedDocument(segments=[ParsedSegment(content=long_text, page_no=2)]))
    assert [len(c.content) for c in chunks] == [800, 800, 400]
    combined = "".join(c.content for c in chunks)
    assert combined == long_text  # 不重叠、不丢失
    assert all(c.page_no == 2 for c in chunks)


# ---------------------------------------------------------------------------
# 解析器
# ---------------------------------------------------------------------------
def test_text_parser_utf8_gb18030_and_errors(tmp_path):
    utf8 = tmp_path / "a.txt"
    utf8.write_bytes(make_txt_bytes("统一编码内容"))
    parsed = TextParser().parse(utf8)
    assert "统一编码内容" in parsed.segments[0].content
    assert parsed.page_count is None

    bom = tmp_path / "b.txt"
    bom.write_bytes(b"\xef\xbb\xbf" + "BOM 文本内容".encode("utf-8"))
    assert "BOM 文本内容" in TextParser().parse(bom).segments[0].content

    gb = tmp_path / "c.txt"
    gb.write_bytes("国标编码内容".encode("gb18030"))
    assert "国标编码内容" in TextParser().parse(gb).segments[0].content

    crlf = tmp_path / "d.txt"
    crlf.write_bytes(b"line1\r\nline2\rline3")
    assert "line1\nline2\nline3" == TextParser().parse(crlf).segments[0].content

    nul = tmp_path / "e.txt"
    nul.write_bytes(b"bad\x00text")
    with pytest.raises(ParseError) as exc:
        TextParser().parse(nul)
    assert exc.value.code == "TEXT_BINARY_CONTENT"

    invalid = tmp_path / "f.txt"
    invalid.write_bytes(b"\xff\xfe\xfb")
    with pytest.raises(ParseError) as exc:
        TextParser().parse(invalid)
    assert exc.value.code == "TEXT_ENCODING_UNSUPPORTED"


def test_docx_parser_paragraphs_and_table_order(tmp_path):
    path = tmp_path / "doc.docx"
    path.write_bytes(
        make_docx_bytes(
            paragraphs=["段落一", "段落二"],
            table_rows=[["列A1 列A2", ""] , ["行二单元格", ""]],
        )
    )
    parsed = DocxParser().parse(path)
    contents = [seg.content for seg in parsed.segments]
    assert contents[0] == "段落一"
    assert "列A1" in contents[2]  # 表格行按顺序跟随段落
    assert parsed.page_count is None


def test_pdf_parser_pages_and_page_no(tmp_path):
    path = tmp_path / "doc.pdf"
    path.write_bytes(make_pdf_bytes(["First page text", "Second column"]))
    parsed = PdfParser().parse(path)
    assert parsed.page_count == 1
    assert parsed.segments[0].page_no == 1
    assert "First page text" in parsed.segments[0].content

    scan = tmp_path / "scan.pdf"
    scan.write_bytes(make_scan_pdf_bytes())
    with pytest.raises(ParseError) as exc:
        PdfParser().parse(scan)
    assert exc.value.code == "NO_TEXT_LAYER"

    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.4 nonsense \x01\x02")
    with pytest.raises(ParseError) as exc:
        PdfParser().parse(broken)
    assert exc.value.code == "PDF_PARSE_FAILED"


# ---------------------------------------------------------------------------
# 高亮安全（TC-12：XSS）
# ---------------------------------------------------------------------------
def test_snippet_html_escapes_script_and_marks_hits():
    content = "系统告警 <script>alert('xss')</script> 检测完成"
    snippet = build_snippet_html(content, ["告警"])
    assert "<mark>告警</mark>" in snippet
    assert "&lt;script&gt;" in snippet
    assert "<script" not in snippet.lower()
    assert "onerror" not in snippet.lower()


def test_snippet_html_case_insensitive_and_windowed():
    content = "Machine Learning transforms data. " + "填充 " * 200 + "末尾"
    snippet = build_snippet_html(content, ["machine"])
    assert "<mark>Machine</mark>" in snippet
    assert len(snippet) < 600  # 截窗而非整段返回
    assert snippet.startswith("…") is False

    no_match = build_snippet_html("普通文本", ["不存在词"])
    assert "&quot;不存在词&quot;" not in no_match
    assert "普通文本" in no_match


# ---------------------------------------------------------------------------
# 端到端：解析 → 索引 → 引擎检索（TC-06/TC-13）
# ---------------------------------------------------------------------------
def _upload_and_process(env, course, teacher, title: str, content: bytes, ext: str = "txt") -> int:
    response = env.client.post(
        f"{API}/courses/{course.id}/materials",
        data={"title": title},
        files={"upload": (f"{title}.{ext}", content, "text/plain")},
        headers=env.auth(teacher),
    )
    assert response.status_code == 201
    material_id = response.json()["id"]
    run_worker(env.Session)
    return material_id


def test_end_to_end_parse_index_search_pdf(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    material_id = _upload_and_process(
        env, course, teacher, "Machine Learning Handbook", make_pdf_bytes(
            ["Machine learning is a core topic.", "Deep learning builds on it."]
        ), ext="pdf"
    )

    from app.search_engine.sqlite_fts import SqliteFtsSearchEngine

    db = env.Session()
    try:
        engine = SqliteFtsSearchEngine(db)
        hits = engine.search(course.id, ["machine"], "and", None, 100)
        assert hits, "PDF 正文应可检索（英文关键词）"
        top = hits[0]
        assert top.material_id == material_id
        assert top.kind in ("title", "body")
        # 中文查询在英文文档无命中（AND 语义）
        assert engine.search(course.id, ["机器"], "and", None, 100) == []
    finally:
        db.close()


def test_engine_filters_offlined_and_processing(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    online_id = _upload_and_process(env, course, teacher, "在线样例", make_txt_bytes("唯一检索目标词汇"))
    processing_id = seed_material(
        env.Session, course_id=course.id, title="处理中样例", file_ext="txt",
        status="processing", stored_filename=None,
    )  # 从不解析：保持 processing
    _ = processing_id

    from app.search_engine.sqlite_fts import SqliteFtsSearchEngine

    db = env.Session()
    try:
        engine = SqliteFtsSearchEngine(db)
        query_tokens = tokenize("检索目标")
        assert len(engine.search(course.id, query_tokens, "and", None, 100)) >= 1

        # 下架后引擎层即不可见（BR-08）
        offline = env.client.post(
            f"{API}/materials/{online_id}/offline", headers=env.auth(teacher)
        )
        assert offline.status_code == 200
        assert engine.search(course.id, query_tokens, "and", None, 100) == []
    finally:
        db.close()


def test_title_segment_boosted_over_body_hit(ctx):
    """标题加权：命中标题的资料应排在仅正文命中的资料之前（TC-07/TV-02）。"""
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    title_hit_id = _upload_and_process(
        env, course, teacher, "神经网络综述", make_txt_bytes("神经网络是重要的计算模型。" + "补充" * 50)
    )
    body_hit_id = _upload_and_process(
        env, course, teacher, "深度学习基础", make_txt_bytes("本章介绍神经网络的应用与推导。" + "补充" * 50)
    )

    response = env.client.get(
        f"{API}/courses/{course.id}/search",
        params={"q": "神经网络"},
        headers=env.auth(ctx.student),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["degraded_to_or"] is False
    ids = [item["material_id"] for item in body["items"]]
    assert ids == [title_hit_id, body_hit_id]  # 标题命中排序在前
    title_item = body["items"][0]
    assert title_item["kind"] == "title"
    assert title_item["segment_id"] > 0
    assert "<mark>" in title_item["snippet_html"]
    # score 为调整后 bm25（越小越相关）；标题加权常量固定并在此记录（TV-02）
    assert title_item["score"] <= body["items"][1]["score"]


def test_fts_special_characters_do_not_break_engine(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    _upload_and_process(env, course, teacher, "特殊字符样例", make_txt_bytes("机器学习内容"))

    from app.search_engine.sqlite_fts import SqliteFtsSearchEngine

    db = env.Session()
    try:
        engine = SqliteFtsSearchEngine(db)
        for tokens in (
            ['" NEAR ( 学习', "机器"],
            ["AND", "OR", "*"],
            ["a" + '"' * 3, "NOT"],
        ):
            # 不抛异常即通过：token 引号化后为普通短语
            engine.search(course.id, tokens, "and", None, 100)
            engine.search(course.id, tokens, "or", None, 100)
    finally:
        db.close()
