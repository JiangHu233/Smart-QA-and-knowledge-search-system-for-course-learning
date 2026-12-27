"""课程内智能问答（重开 ADR-09）：权限、未配置、正常问答与引用、无命中不调 LLM、
问题校验、上游失败、课程隔离与不写检索日志；SSE 流式接口（meta/delta/done/error）
与多轮历史截断。"""

from __future__ import annotations

import json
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
        llm_max_history_messages=6,
        qa_semantic_enabled=False,
        qa_semantic_min_score=0.30,
        qa_semantic_top_k=12,
        embedding_model_name="test-embed",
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


# ----------------------------------------------------------------------
# SSE 流式接口（ADR-10 后续项：流式输出 + 多轮对话）


def _stream(env, ctx, question, history=None, user=None):
    headers = env.auth(user or ctx.student)
    return env.client.post(
        f"{API}/courses/{ctx.course.id}/qa/stream",
        json={"question": question, "history": history or []},
        headers=headers,
    )


def _parse_sse(text):
    events = []
    for frame in text.split("\n\n"):
        if not frame.strip():
            continue
        event, data = "message", None
        for line in frame.split("\n"):
            if line.startswith("event:"):
                event = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data = json.loads(line[len("data:") :].strip())
        events.append((event, data))
    return events


def test_qa_stream_answers_with_deltas_and_citations(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch)

    def fake_llm_stream(messages, settings):
        assert settings.llm_api_key == SECRET_KEY
        yield "监督学习"
        yield "使用标注数据"
        yield "训练模型。[1]"

    monkeypatch.setattr(qa_mod, "_call_llm_stream", fake_llm_stream)

    response = _stream(env, ctx_, "机器学习")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")

    events = _parse_sse(response.text)
    assert events[0][0] == "meta"
    meta = events[0][1]
    assert meta["answered"] is True
    assert len(meta["citations"]) >= 1
    assert meta["citations"][0]["material_id"] in ctx_.ids.values()

    deltas = [data for event, data in events if event == "delta"]
    assert "".join(d["content"] for d in deltas) == "监督学习使用标注数据训练模型。[1]"
    assert events[-1][0] == "done"
    assert SECRET_KEY not in response.text


def test_qa_stream_sends_trimmed_history_to_llm(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch, llm_max_history_messages=2)
    captured: dict = {}

    def fake_llm_stream(messages, settings):
        captured["messages"] = messages
        yield "答案"

    monkeypatch.setattr(qa_mod, "_call_llm_stream", fake_llm_stream)

    history = []
    for i in range(1, 4):
        history.append({"role": "user", "content": f"第{i}轮问题"})
        history.append({"role": "assistant", "content": f"第{i}轮回答"})
    response = _stream(env, ctx_, "机器学习", history=history)
    assert response.status_code == 200, response.text

    messages = captured["messages"]
    # system + 最近 2 条历史 + 当前问题
    assert len(messages) == 4
    assert messages[0]["role"] == "system"
    assert messages[1] == {"role": "user", "content": "第3轮问题"}
    assert messages[2] == {"role": "assistant", "content": "第3轮回答"}
    assert messages[-1]["role"] == "user"
    assert "机器学习" in messages[-1]["content"]
    assert "[1]" in messages[-1]["content"]


def test_qa_stream_no_hit_meta_only(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch)
    called = {"n": 0}

    def fake_llm_stream(messages, settings):
        called["n"] += 1
        yield "不应被调用"

    monkeypatch.setattr(qa_mod, "_call_llm_stream", fake_llm_stream)

    response = _stream(env, ctx_, "量子纠缠奇特现象")
    assert response.status_code == 200, response.text
    events = _parse_sse(response.text)
    assert [e for e, _ in events] == ["meta", "done"]
    assert events[0][1]["answered"] is False
    assert events[0][1]["citations"] == []
    assert events[0][1]["message"]
    assert called["n"] == 0


def test_qa_stream_upstream_error_emits_error_frame(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch)

    def boom(messages, settings):
        raise AppError("QA_UPSTREAM_TIMEOUT", "智能问答服务响应超时，请稍后重试", 504)
        yield "不可达"

    monkeypatch.setattr(qa_mod, "_call_llm_stream", boom)

    response = _stream(env, ctx_, "机器学习")
    assert response.status_code == 200, response.text
    events = _parse_sse(response.text)
    kinds = [e for e, _ in events]
    assert kinds[0] == "meta"
    assert "error" in kinds
    error = next(data for e, data in events if e == "error")
    assert error["code"] == "QA_UPSTREAM_TIMEOUT"
    assert kinds[-1] == "done"


def test_qa_stream_pre_stream_errors_stay_json(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    _use_settings(monkeypatch)

    # 未配置 → 503 JSON（响应未开始，仍走统一错误体）
    _use_settings(monkeypatch, llm_is_configured=False, llm_enabled=False, llm_api_key="")
    response = _stream(env, ctx_, "机器学习")
    assert response.status_code == 503
    assert response.json()["code"] == "QA_NOT_CONFIGURED"

    qa_mod = _use_settings(monkeypatch)
    monkeypatch.setattr(qa_mod, "_call_llm_stream", lambda m, s: iter(["答案"]))

    # 历史 role 非法 / 超条数 / 空问题 → 422
    bad_role = _stream(env, ctx_, "机器学习", history=[{"role": "system", "content": "x"}])
    assert bad_role.status_code == 422
    too_many = _stream(
        env, ctx_, "机器学习", history=[{"role": "user", "content": "x"}] * 13
    )
    assert too_many.status_code == 422
    empty = _stream(env, ctx_, "")
    assert empty.status_code == 422

    # 权限：非成员 403、未登录 401
    assert _stream(env, ctx_, "机器学习", user=ctx_.outsider).status_code == 403
    no_auth = env.client.post(
        f"{API}/courses/{ctx_.course.id}/qa/stream", json={"question": "机器学习"}
    )
    assert no_auth.status_code == 401
