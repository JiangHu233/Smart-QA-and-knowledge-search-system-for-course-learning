"""TC-07 / TC-10 / TC-12（检索部分） / TC-13：AND→OR 降级、标题加权、类型筛选、
分页、下架过滤、日志口径（422 不写日志/零结果写日志）、FTS 注入防护与本人历史。"""

from __future__ import annotations

import pytest

from app.models.entities import SearchLog
from tests.m2_utils import (
    course_fixture,
    create_test_app,
    make_txt_bytes,
    run_worker,
    search_log_count,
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
    ns = course_fixture(app_env)
    env, course, teacher = ns.env, ns.course, ns.teacher

    def upload(title: str, content: str, ext: str = "txt") -> int:
        response = env.client.post(
            f"/api/v1/courses/{course.id}/materials",
            data={"title": title},
            files={"upload": (f"{title}.{ext}", content.encode("utf-8"), "text/plain")},
            headers=env.auth(teacher),
        )
        assert response.status_code == 201
        return response.json()["id"]

    ns.ids = {
        "ml1": upload("机器学习入门", "机器学习是人工智能的核心分支。监督学习使用标注数据训练模型。"),
        "ml2": upload("机器学习实战", "机器学习实战案例：分类与回归任务的完整流程。"),
        "ds": upload("数据结构", "数据结构包含数组、链表、树与图。"),
        "xss": upload("安全测试样例", "系统告警 <script>alert('xss')</script> 检测完成说明。"),
    }
    assert run_worker(env.Session) == 4
    return ns


API = "/api/v1"


def _search(env, ctx, q: str, **params):
    return env.client.get(
        f"{API}/courses/{ctx.course.id}/search",
        params={"q": q, **params},
        headers=env.auth(ctx.student),
    )


# ---------------------------------------------------------------------------
# AND 检索与降级（UQ-07、BR-09）
# ---------------------------------------------------------------------------
def test_and_search_returns_materials_with_all_terms(ctx):
    env, ctx_ = ctx.env, ctx
    response = _search(env, ctx_, "机器学习")
    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "机器学习"
    assert body["degraded_to_or"] is False
    assert body["total"] == 2
    assert {item["material_id"] for item in body["items"]} == {ctx_.ids["ml1"], ctx_.ids["ml2"]}
    item = body["items"][0]
    for key in (
        "material_id", "material_title", "file_ext", "segment_id",
        "kind", "page_no", "snippet_html", "score", "created_at",
    ):
        assert key in item


def test_degrade_to_or_when_and_has_no_result(ctx):
    env, ctx_ = ctx.env, ctx
    before = search_log_count(env.Session)
    response = _search(env, ctx_, "机器学习 数据结构")
    body = response.json()
    assert response.status_code == 200
    assert body["degraded_to_or"] is True
    assert body["total"] == 3
    assert body["message"]
    ids = {item["material_id"] for item in body["items"]}
    assert ids == {ctx_.ids["ml1"], ctx_.ids["ml2"], ctx_.ids["ds"]}
    # 日志只记一条，按最终（OR 降级后）结果数（UQ-07）
    assert search_log_count(env.Session) == before + 1


def test_zero_result_written_to_log(ctx):
    env, ctx_ = ctx.env, ctx
    response = _search(env, ctx_, "量子纠缠奇特现象")
    body = response.json()
    assert response.status_code == 200
    assert body["items"] == []
    assert body["total"] == 0
    assert body["message"]

    db = env.Session()
    try:
        log = db.query(SearchLog).order_by(SearchLog.id.desc()).first()
        assert log is not None
        assert log.is_zero_result is True
        assert log.result_count == 0
        assert log.query_text == "量子纠缠奇特现象"
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 校验失败不写日志（TC-07/TC-10）
# ---------------------------------------------------------------------------
def test_invalid_queries_422_and_no_log(ctx):
    env, ctx_ = ctx.env, ctx
    invalid_queries = ["", "   ", "！！！", "a" * 201, "。；……"]
    for q in invalid_queries:
        response = _search(env, ctx_, q)
        assert response.status_code == 422, f"q={q!r} 应 422"
        assert response.json()["code"] == "VALIDATION_ERROR"
    assert search_log_count(env.Session) == 0


def test_query_log_normalized_and_filters_recorded(ctx):
    env, ctx_ = ctx.env, ctx
    response = _search(env, ctx_, "  机器    学习  ", type="txt")
    assert response.status_code == 200

    db = env.Session()
    try:
        log = db.query(SearchLog).order_by(SearchLog.id.desc()).first()
        assert log.query_text == "机器 学习"  # 去首尾 + 合并连续空白（M3 分组口径）
        assert log.filters_json == '{"type": "txt"}'
        assert log.result_count == 2
        assert log.is_zero_result is False
        assert log.latency_ms >= 0
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 类型筛选 / 下架过滤 / 分页
# ---------------------------------------------------------------------------
def test_type_filter(ctx):
    env, ctx_ = ctx.env, ctx
    assert _search(env, ctx_, "机器学习", type="pdf").json()["total"] == 0
    assert _search(env, ctx_, "机器学习", type="txt").json()["total"] == 2


def test_offlined_material_excluded_for_all_roles(ctx):
    env, ctx_ = ctx.env, ctx
    offline = env.client.post(
        f"{API}/materials/{ctx_.ids['ml2']}/offline", headers=env.auth(ctx_.teacher)
    )
    assert offline.status_code == 200

    for user in (ctx_.student, ctx_.teacher):
        response = env.client.get(
            f"{API}/courses/{ctx_.course.id}/search",
            params={"q": "机器学习"},
            headers=env.auth(user),
        )
        body = response.json()
        assert body["total"] == 1
        assert body["items"][0]["material_id"] == ctx_.ids["ml1"]


def test_search_material_level_pagination(ctx):
    env, ctx_ = ctx.env, ctx
    for index in range(3):
        response = env.client.post(
            f"{API}/courses/{ctx_.course.id}/materials",
            data={"title": f"复现实验报告{index}"},
            files={"upload": (
                f"报告{index}.txt",
                "复现实验记录了完整流程与结果。".encode("utf-8"),
                "text/plain",
            )},
            headers=env.auth(ctx_.teacher),
        )
        assert response.status_code == 201
    assert run_worker(env.Session) == 3

    page1 = _search(env, ctx_, "复现实验", page_size=2).json()
    assert page1["total"] == 3
    assert len(page1["items"]) == 2
    page2 = _search(env, ctx_, "复现实验", page=2, page_size=2).json()
    assert page2["total"] == 3
    assert len(page2["items"]) == 1
    page1_ids = {item["material_id"] for item in page1["items"]}
    page2_ids = {item["material_id"] for item in page2["items"]}
    assert page1_ids.isdisjoint(page2_ids)  # 按资料去重后分页，不重复


# ---------------------------------------------------------------------------
# 高亮与 FTS/SQL 注入防护（TC-12、BR-10）
# ---------------------------------------------------------------------------
def test_snippet_highlight_escapes_html(ctx):
    env, ctx_ = ctx.env, ctx
    response = _search(env, ctx_, "告警")
    body = response.json()
    assert body["total"] == 1
    snippet = body["items"][0]["snippet_html"]
    assert "<mark>告警</mark>" in snippet
    assert "&lt;script&gt;" in snippet
    assert "<script" not in snippet.lower()
    assert "alert" in snippet  # 文本保留但已转义


def test_fts_injection_inputs_do_not_error(ctx):
    env, ctx_ = ctx.env, ctx
    hostile_queries = [
        '"机器" OR 1=1 --',
        "机器' UNION SELECT * FROM users --",
        "NEAR((学习",
        '" OR tokens MATCH \'a\' --',
        "机器\"**\"",
    ]
    for q in hostile_queries:
        response = _search(env, ctx_, q)
        assert response.status_code in (200, 422), f"q={q!r} 不应 500"
    assert search_log_count(env.Session) >= 1  # 正常执行的查询已按口径记录


def test_search_by_non_member_forbidden(ctx):
    env, ctx_ = ctx.env, ctx
    response = env.client.get(
        f"{API}/courses/{ctx_.course.id}/search",
        params={"q": "机器学习"},
        headers=env.auth(ctx_.outsider),
    )
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# 本人检索历史（FR-17、BR-12、TC-10）
# ---------------------------------------------------------------------------
def test_my_history_only_own_desc_and_paginated(ctx):
    env, ctx_ = ctx.env, ctx
    _search(env, ctx_, "机器学习")
    _search(env, ctx_, "数据结构")
    env.client.get(
        f"{API}/courses/{ctx_.course.id}/search",
        params={"q": "机器学习"},
        headers=env.auth(ctx_.teacher),
    )

    history = env.client.get(f"{API}/me/search-history", headers=env.auth(ctx_.student))
    body = history.json()
    assert body["total"] == 2
    assert body["items"][0]["query_text"] == "数据结构"  # 倒序
    assert body["items"][1]["query_text"] == "机器学习"
    item = body["items"][0]
    assert {"id", "course_id", "query_text", "filters_json", "result_count", "is_zero_result", "created_at"} <= set(item)

    paged = env.client.get(
        f"{API}/me/search-history", params={"page": 2, "page_size": 1}, headers=env.auth(ctx_.student)
    ).json()
    assert paged["total"] == 2
    assert [item["query_text"] for item in paged["items"]] == ["机器学习"]

    teacher_history = env.client.get(
        f"{API}/me/search-history", headers=env.auth(ctx_.teacher)
    ).json()
    assert teacher_history["total"] == 1

    outsider_history = env.client.get(
        f"{API}/me/search-history", headers=env.auth(ctx_.outsider)
    ).json()
    assert outsider_history["total"] == 0
    assert outsider_history["items"] == []


def test_history_requires_auth(ctx):
    env, ctx_ = ctx.env, ctx
    response = env.client.get(f"{API}/me/search-history")
    assert response.status_code == 401
