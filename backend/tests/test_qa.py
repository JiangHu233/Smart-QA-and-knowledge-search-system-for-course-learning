"""课程内智能问答（重开 ADR-09）：权限、未配置、正常问答与引用、无命中不调 LLM、
问题校验、上游失败、课程隔离与不写检索日志。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.common.errors import AppError
from tests.m2_utils import (
    course_fixture,
    create_test_app,
    run_worker,
    search_log_count,
    seed_course,
    seed_member,
    seed_user,
)

API = "/api/v1"
SECRET_KEY = "test-key-SECRET-XYZ"


def _stub_settings(**overrides):
    base = dict(
        max_query_length=200,
        llm_is_configured=True,
        llm_enabled=True,
        llm_api_key=SECRET_KEY,
        llm_api_base="http://llm.local/v1",
        llm_model="test-model",
        llm_timeout_seconds=10,
        llm_max_context_chunks=6,
        llm_max_context_chars=4000,
        llm_temperature=0.2,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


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
            f"{API}/courses/{course.id}/materials",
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
    }
    assert run_worker(env.Session) == 3
    return ns


def _use_settings(monkeypatch, **overrides):
    import app.services.qa as qa_mod

    monkeypatch.setattr(qa_mod, "get_settings", lambda: _stub_settings(**overrides))
    return qa_mod


def _ask(env, ctx, question: str, user=None):
    headers = env.auth(user or ctx.student)
    return env.client.post(
        f"{API}/courses/{ctx.course.id}/qa",
        json={"question": question},
        headers=headers,
    )


def test_llm_configured_flag_requires_key() -> None:
    from app.common.config import Settings

    assert (
        Settings(
            llm_enabled=True, llm_api_key="", llm_api_base="http://x", llm_model="m"
        ).llm_is_configured
        is False
    )
    assert (
        Settings(
            llm_enabled=False, llm_api_key="k", llm_api_base="http://x", llm_model="m"
        ).llm_is_configured
        is False
    )
    assert (
        Settings(
            llm_enabled=True, llm_api_key="k", llm_api_base="http://x", llm_model="m"
        ).llm_is_configured
        is True
    )


def test_qa_answers_with_citations_and_course_scoped_context(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch)
    captured: dict = {}

    def fake_llm(messages, settings):
        captured["messages"] = messages
        return "监督学习使用标注数据训练模型。[1]"

    monkeypatch.setattr(qa_mod, "_call_llm", fake_llm)

    response = _ask(env, ctx_, "机器学习")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answered"] is True
    assert body["answer"] == "监督学习使用标注数据训练模型。[1]"
    assert len(body["citations"]) >= 1
    for citation in body["citations"]:
        assert citation["material_id"] in ctx_.ids.values()
        assert citation["material_title"]
        assert citation["segment_id"]
        assert citation["excerpt"]
    user_msg = captured["messages"][-1]["content"]
    assert "[1]" in user_msg
    assert "机器学习" in user_msg
    assert SECRET_KEY not in response.text


def test_qa_course_isolation_other_course_not_in_context(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch)
    captured: dict = {}

    def fake_llm(messages, settings):
        captured["messages"] = messages
        return "答案"

    monkeypatch.setattr(qa_mod, "_call_llm", fake_llm)

    other = seed_course(env.Session, owner_id=ctx_.teacher.id, name="另一门课", code="OTHER9")
    seed_member(env.Session, course_id=other.id, user_id=ctx_.teacher.id, course_role="instructor")
    upload = env.client.post(
        f"{API}/courses/{other.id}/materials",
        data={"title": "外部课程资料"},
        files={"upload": ("ext.txt", "机器学习在另一门课程中的内容".encode("utf-8"), "text/plain")},
        headers=env.auth(ctx_.teacher),
    )
    assert upload.status_code == 201
    assert run_worker(env.Session) == 1

    response = _ask(env, ctx_, "机器学习")
    assert response.status_code == 200
    user_msg = captured["messages"][-1]["content"]
    assert "另一门课" not in user_msg
    assert "外部课程资料" not in user_msg
    for citation in response.json()["citations"]:
        assert citation["material_id"] in ctx_.ids.values()


def test_qa_no_hit_does_not_call_llm(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch)
    called = {"n": 0}

    def fake_llm(messages, settings):
        called["n"] += 1
        return "不应被调用"

    monkeypatch.setattr(qa_mod, "_call_llm", fake_llm)
    before_logs = search_log_count(env.Session)

    response = _ask(env, ctx_, "量子纠缠奇特现象")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answered"] is False
    assert body["citations"] == []
    assert body["message"]
    assert called["n"] == 0
    assert search_log_count(env.Session) == before_logs


def test_qa_not_configured_returns_503(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    _use_settings(monkeypatch, llm_is_configured=False, llm_enabled=False, llm_api_key="")
    response = _ask(env, ctx_, "机器学习")
    assert response.status_code == 503
    assert response.json()["code"] == "QA_NOT_CONFIGURED"


def test_qa_permissions(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch)
    monkeypatch.setattr(qa_mod, "_call_llm", lambda messages, settings: "答案")

    # 本课程学生可用
    assert _ask(env, ctx_, "机器学习", user=ctx_.student).status_code == 200

    # 非成员 403
    assert _ask(env, ctx_, "机器学习", user=ctx_.outsider).status_code == 403

    # 管理员非课程成员 403（不放开资料内容，EQ-04）
    admin = seed_user(env.Session, username="admin9", role="admin")
    assert _ask(env, ctx_, "机器学习", user=admin).status_code == 403

    # 未登录 401
    no_auth = env.client.post(
        f"{API}/courses/{ctx_.course.id}/qa", json={"question": "机器学习"}
    )
    assert no_auth.status_code == 401


def test_qa_validation_empty_and_too_long(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    _use_settings(monkeypatch)
    assert _ask(env, ctx_, "").status_code == 422
    assert _ask(env, ctx_, "学" * 201).status_code == 422


def test_qa_upstream_error_returns_502(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch)

    def boom(messages, settings):
        raise AppError("QA_UPSTREAM_ERROR", "智能问答服务暂时不可用，请稍后重试", 502)

    monkeypatch.setattr(qa_mod, "_call_llm", boom)
    response = _ask(env, ctx_, "机器学习")
    assert response.status_code == 502
    assert response.json()["code"] == "QA_UPSTREAM_ERROR"
