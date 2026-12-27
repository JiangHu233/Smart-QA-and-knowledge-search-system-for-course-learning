"""问答语义召回（ADR-11）与问答历史（ADR-12）：RRF 融合、降级、历史落库与本人可见性。"""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.m2_utils import (
    course_fixture,
    create_test_app,
    run_worker,
    seed_user,
)

API = "/api/v1"
DATA_DIR = Path(os.environ["DATA_DIR"])


def _stub_settings(**overrides):
    base = dict(
        max_query_length=200,
        llm_is_configured=True,
        llm_enabled=True,
        llm_api_key="test-key-SECRET-XYZ",
        llm_api_base="http://llm.local/v1",
        llm_model="test-model",
        llm_timeout_seconds=10,
        llm_max_context_chunks=6,
        llm_max_context_chars=4000,
        llm_temperature=0.2,
        llm_max_history_messages=6,
        # 解析/Worker 链路也会读取的字段（ParsingService）
        parse_timeout_seconds=60,
        data_dir=DATA_DIR,
        # 语义召回（默认关闭，单个用例显式开启，避免测试依赖本机 .env/下载模型）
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
def ctx(app_env, monkeypatch):
    # 历史落库走独立会话工厂：指向测试库（避免写进开发库）
    import app.services.parsing as parsing_mod
    import app.services.qa as qa_mod
    from app.search_engine import vector as vector_mod

    monkeypatch.setattr(qa_mod, "_log_session_factory", app_env.Session)
    # Worker 链路统一用桩配置：语义默认关（不依赖本机 .env，不触发模型下载）
    monkeypatch.setattr(
        parsing_mod, "get_settings", lambda: _stub_settings(qa_semantic_enabled=False)
    )
    monkeypatch.setattr(qa_mod, "get_settings", lambda: _stub_settings())
    # 双保险：任何路径都不允许真实初始化嵌入模型
    monkeypatch.setattr(vector_mod, "_get_embedder", lambda: None)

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
        "knn": upload("近邻算法", "k 近邻通过距离度量进行分类，无需训练参数。"),
        "tree": upload("决策树", "决策树按信息增益划分节点，可解释性强。"),
    }
    assert run_worker(env.Session) == 2
    return ns


def _use_settings(monkeypatch, **overrides):
    import app.services.qa as qa_mod

    monkeypatch.setattr(qa_mod, "get_settings", lambda: _stub_settings(**overrides))
    return qa_mod


def _ask(env, ctx, question, user=None):
    return env.client.post(
        f"{API}/courses/{ctx.course.id}/qa",
        json={"question": question},
        headers=env.auth(user or ctx.student),
    )


def _history(env, page=1, page_size=20, user=None):
    headers = env.auth(user) if user else None
    return env.client.get(
        f"{API}/me/qa-history",
        params={"page": page, "page_size": page_size},
        headers=headers,
    )


# ----------------------------------------------------------------------
# 语义召回（ADR-11）


def test_semantic_recalled_when_bm25_misses(ctx, monkeypatch):
    """换说法提问：BM25 无命中时由语义召回补齐（RRF 融合）。"""
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch, qa_semantic_enabled=True)
    monkeypatch.setattr(qa_mod, "_call_llm", lambda m, s: "最近邻按距离分类。[1]")

    import app.search_engine.vector as vector_mod

    def fake_embed_query(question):
        return SimpleNamespace(shape=(2,))

    captured: dict = {}

    def fake_semantic_search(db, course_id, vector, model_name, min_score, top_k):
        captured["course_id"] = course_id
        captured["model"] = model_name
        from app.search_engine.base import SearchHit

        return [
            SearchHit(
                segment_id=1,
                material_id=ctx_.ids["knn"],
                kind="body",
                page_no=None,
                content="k 近邻通过距离度量进行分类，无需训练参数。",
                score=0.82,
            )
        ]

    monkeypatch.setattr(vector_mod, "embed_query", fake_embed_query)
    monkeypatch.setattr(vector_mod, "semantic_search", fake_semantic_search)

    # “怎么判断两个样本像不像”与资料无共同关键词 → BM25 空，靠语义命中
    response = _ask(env, ctx_, "怎么判断两个样本像不像")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answered"] is True
    assert ctx_.ids["knn"] in [c["material_id"] for c in body["citations"]]
    assert captured["course_id"] == ctx_.course.id
    assert captured["model"] == "test-embed"


def test_semantic_disabled_falls_back_to_bm25(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch, qa_semantic_enabled=False)
    monkeypatch.setattr(qa_mod, "_call_llm", lambda m, s: "答案")
    import app.search_engine.vector as vector_mod

    def boom(question):
        raise AssertionError("语义未启用不应调用嵌入")

    monkeypatch.setattr(vector_mod, "embed_query", boom)

    response = _ask(env, ctx_, "决策树")
    assert response.status_code == 200
    assert response.json()["answered"] is True


def test_semantic_exception_degrades_gracefully(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch, qa_semantic_enabled=True)
    monkeypatch.setattr(qa_mod, "_call_llm", lambda m, s: "答案")
    import app.search_engine.vector as vector_mod

    def broken(question):
        raise RuntimeError("model missing")

    monkeypatch.setattr(vector_mod, "embed_query", broken)

    response = _ask(env, ctx_, "决策树 怎么划分节点")
    assert response.status_code == 200
    assert response.json()["answered"] is True


def test_rrf_fuse_dedupes_and_ranks():
    from app.search_engine.base import SearchHit
    from app.search_engine.vector import rrf_fuse

    def hit(segment_id, score):
        return SearchHit(
            segment_id=segment_id,
            material_id=1,
            kind="body",
            page_no=None,
            content="x",
            score=score,
        )

    bm25 = [hit(1, -1.0), hit(2, -2.0)]
    sem = [hit(2, 0.9), hit(3, 0.8)]
    fused = rrf_fuse(bm25, sem)
    assert [h.segment_id for h in fused] == [2, 1, 3]
    # 段 2 同时出现在两侧，RRF 分数最高
    assert fused[0].score > fused[1].score
    assert fused[0].score > fused[2].score


# ----------------------------------------------------------------------
# 问答历史（ADR-12）


def test_qa_history_records_non_stream(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch)
    monkeypatch.setattr(qa_mod, "_call_llm", lambda m, s: "决策树按信息增益划分。[1]")

    assert _ask(env, ctx_, "决策树怎么划分").status_code == 200
    response = _history(env, user=ctx_.student)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["question"] == "决策树怎么划分"
    assert item["answer"] == "决策树按信息增益划分。[1]"
    assert item["answered"] is True
    assert item["stream"] is False
    assert item["course_id"] == ctx_.course.id
    assert len(item["citations"]) >= 1
    assert item["citations"][0]["material_title"]


def test_qa_history_records_no_hit_and_stream(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch)

    def fake_stream(messages, settings):
        yield "回答"
        yield "内容"

    monkeypatch.setattr(qa_mod, "_call_llm_stream", fake_stream)

    # 无命中也落库（answered=false）
    assert _ask(env, ctx_, "量子纠缠奇特现象").status_code == 200
    # 流式接口落库（stream=true）
    stream = env.client.post(
        f"{API}/courses/{ctx_.course.id}/qa/stream",
        json={"question": "决策树", "history": []},
        headers=env.auth(ctx_.student),
    )
    assert stream.status_code == 200

    response = _history(env, user=ctx_.student)
    body = response.json()
    assert body["total"] == 2
    kinds = {(i["question"], i["stream"], i["answered"]) for i in body["items"]}
    assert ("量子纠缠奇特现象", False, False) in kinds
    assert ("决策树", True, True) in kinds
    answered_item = next(i for i in body["items"] if i["answered"])
    assert answered_item["answer"] == "回答内容"


def test_qa_history_only_self_visible(ctx, monkeypatch):
    env, ctx_ = ctx.env, ctx
    qa_mod = _use_settings(monkeypatch)
    monkeypatch.setattr(qa_mod, "_call_llm", lambda m, s: "答案")

    assert _ask(env, ctx_, "决策树").status_code == 200

    other = seed_user(env.Session, username="other_stu", role="student")
    assert _history(env, user=other).json()["total"] == 0
    assert _history(env, user=ctx_.student).json()["total"] == 1
    # 未登录不可见
    assert _history(env).status_code == 401


def test_worker_publishes_embeddings_when_enabled(ctx, app_env, monkeypatch):
    """发布后自动写向量（启用语义时）：新上传资料在 Worker 处理后产生 embedding 行。"""
    import numpy as np

    env, ctx_ = ctx.env, ctx
    import app.services.parsing as parsing_mod
    from app.search_engine import vector as vector_mod

    # Worker 链路显式启用语义（桩配置，嵌入函数也打桩，不触发真实模型）
    monkeypatch.setattr(
        parsing_mod, "get_settings", lambda: _stub_settings(qa_semantic_enabled=True)
    )

    def fake_embed_documents(texts):
        return [np.ones(4, dtype=np.float32) / 2.0 for _ in texts]

    monkeypatch.setattr(vector_mod, "embed_documents", fake_embed_documents)

    upload = env.client.post(
        f"{API}/courses/{ctx_.course.id}/materials",
        data={"title": "支持向量机"},
        files={"upload": ("svm.txt", "支持向量机寻找最大间隔超平面。".encode("utf-8"), "text/plain")},
        headers=env.auth(ctx_.teacher),
    )
    assert upload.status_code == 201
    assert run_worker(env.Session) == 1

    from sqlalchemy import text

    with env.Session() as session:
        rows = session.execute(
            text("select count(*) from material_embeddings")
        ).scalar()
    assert rows >= 2  # 标题片段 + 正文片段
