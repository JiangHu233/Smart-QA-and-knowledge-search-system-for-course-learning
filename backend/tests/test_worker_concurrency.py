"""TC-11 / NFR-04（Worker 并发与恢复）：并发领取、并发重试、解析中下架、
超时/崩溃恢复重领、发布失败清理。全部使用真实 SQLite 文件库 + 多线程。"""

from __future__ import annotations

import threading
from datetime import timedelta

import pytest
from sqlalchemy import update

from app.common.time import utcnow
from app.models.entities import Material
from app.services.parsing import ParsingService
from app.repos.materials import MaterialRepository
from tests.m2_utils import (
    course_fixture,
    create_test_app,
    fts_row_count,
    make_corrupt_pdf_bytes,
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


# ---------------------------------------------------------------------------
# 领取与并发（TC-11）
# ---------------------------------------------------------------------------
def test_claim_sets_parse_started_and_marks_visible(ctx):
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    material = seed_material(
        env.Session,
        course_id=course.id,
        title="领取样例",
        content=make_txt_bytes("并发领取样例内容"),
        uploaded_by=teacher.id,
    )

    db = env.Session()
    try:
        service = ParsingService(db)
        assert service.process_next_pending() is True
        assert service.process_next_pending() is False  # 无更多任务
    finally:
        db.close()

    db = env.Session()
    try:
        row = db.get(Material, material.id)
        assert row.status == "available"
        assert row.parse_started_at is None  # 发布后清空
        assert row.indexed_at is not None
    finally:
        db.close()


def test_concurrent_claim_only_one_worker_processes(ctx):
    """两个线程同时领取同一条资料：仅一个处理成功，无重复索引（TC-11）。"""
    env, course = ctx.env, ctx.course
    material = seed_material(
        env.Session,
        course_id=course.id,
        title="并发领取竞争",
        content=make_txt_bytes("并发竞争的唯一内容标记"),
    )

    results: list[bool] = []
    lock = threading.Lock()

    def worker() -> None:
        db = env.Session()
        try:
            outcome = ParsingService(db).process_next_pending()
        finally:
            db.close()
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == [False, True]  # 恰好一个领取成功
    assert segment_count(env.Session, material.id) >= 2
    assert fts_row_count(env.engine, material.id) == segment_count(env.Session, material.id)

    db = env.Session()
    try:
        row = db.get(Material, material.id)
        assert row.status == "available"
    finally:
        db.close()


def test_concurrent_retry_only_one_succeeds(ctx):
    """两个请求并发重试同一 failed 资料：仅一个 202，另一个 409（TC-11）。"""
    env, course, teacher = ctx.env, ctx.course, ctx.teacher
    material = seed_material(
        env.Session,
        course_id=course.id,
        title="并发重试",
        file_ext="pdf",
        content=make_corrupt_pdf_bytes(),
        uploaded_by=teacher.id,
    )
    assert run_worker(env.Session) == 1
    db = env.Session()
    try:
        assert db.get(Material, material.id).status == "failed"
    finally:
        db.close()

    status_codes: list[int] = []
    lock = threading.Lock()

    def call_retry() -> None:
        response = env.client.post(
            f"/api/v1/materials/{material.id}/retry", headers=env.auth(teacher)
        )
        with lock:
            status_codes.append(response.status_code)

    threads = [threading.Thread(target=call_retry) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(status_codes) == [202, 409]
    db = env.Session()
    try:
        row = db.get(Material, material.id)
        assert row.status == "processing"
        assert row.error_message is None
        assert row.parse_started_at is None
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 解析中下架 / 超时恢复（TC-11、NFR-04）
# ---------------------------------------------------------------------------
def test_offline_during_parse_is_not_overwritten(ctx, monkeypatch):
    """解析过程中资料被下架：Worker 放弃发布，最终保持 offlined 且无索引（TC-11）。"""
    import app.parsers.pdf as pdf_module

    env, course = ctx.env, ctx.course
    material = seed_material(
        env.Session,
        course_id=course.id,
        title="解析中下架",
        file_ext="pdf",
        # 头校验通过即可；解析行为由 monkeypatch 替换观察
        content=b"%PDF-1.7\n1 0 obj << /Type /Catalog >> endobj\n",
        uploaded_by=None,
    )

    original_parse = pdf_module.PdfParser.parse
    material_id = material.id

    def parse_and_offline(self, path):
        # 在解析中通过独立连接下架该资料
        db = env.Session()
        try:
            db.execute(
                update(Material)
                .where(Material.id == material_id, Material.status == "processing")
                .values(status="offlined", updated_at=utcnow())
            )
            db.commit()
        finally:
            db.close()
        return original_parse(self, path)

    monkeypatch.setattr(pdf_module.PdfParser, "parse", parse_and_offline)

    db = env.Session()
    try:
        assert ParsingService(db).process_next_pending() is True
    finally:
        db.close()

    db = env.Session()
    try:
        row = db.get(Material, material.id)
        assert row.status == "offlined"  # 未被 Worker 覆盖
    finally:
        db.close()
    assert segment_count(env.Session, material_id) == 0
    assert fts_row_count(env.engine, material_id) == 0


def test_stale_claim_is_recovered_and_no_duplicate_index(ctx, monkeypatch):
    """Worker 崩溃残留过期 parse_started_at：超过超时窗口后可重领，索引不重复（NFR-04）。"""
    env, course = ctx.env, ctx.course
    material = seed_material(
        env.Session,
        course_id=course.id,
        title="超时恢复样例",
        content=make_txt_bytes("超时恢复的唯一内容"),
    )

    # 模拟上一个 Worker 领取后崩溃：parse_started_at 停留在超时窗口之前
    stale_time = utcnow() - timedelta(seconds=3600)
    db = env.Session()
    try:
        db.execute(
            update(Material)
            .where(Material.id == material.id, Material.status == "processing")
            .values(parse_started_at=stale_time)
        )
        db.commit()
    finally:
        db.close()

    assert run_worker(env.Session) == 1

    db = env.Session()
    try:
        row = db.get(Material, material.id)
        assert row.status == "available"
        assert row.parse_started_at is None
    finally:
        db.close()
    assert fts_row_count(env.engine, material.id) == segment_count(env.Session, material.id)


def test_fresh_claim_within_timeout_window_not_stolen(ctx):
    """未超时的处理中资料不会被重复领取（防并发重复解析）。"""
    env, course = ctx.env, ctx.course
    material = seed_material(
        env.Session,
        course_id=course.id,
        title="领取窗口样例",
        content=make_txt_bytes("窗口内容"),
    )

    db = env.Session()
    try:
        repo = MaterialRepository(db)
        now = utcnow()
        assert repo.mark_claimed(material.id, now, now - timedelta(seconds=60)) is True
        db.commit()
        # 另一个 Worker 立即尝试领取同一资料：条件更新不命中
        assert repo.mark_claimed(material.id, utcnow(), now - timedelta(seconds=60)) is False
        db.rollback()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 发布失败清理（TC-06/TC-11）
# ---------------------------------------------------------------------------
def test_publish_failure_marks_failed_and_cleans_residue(ctx, monkeypatch):
    """发布事务中索引写入异常 → failed 且无片段/索引残留。"""
    from app.search_engine.sqlite_fts import SqliteFtsSearchEngine

    env, course = ctx.env, ctx.course
    material = seed_material(
        env.Session,
        course_id=course.id,
        title="发布失败样例",
        content=make_txt_bytes("发布失败的唯一内容"),
    )

    def broken_replace_index(self, material_id, course_id, segments):
        raise RuntimeError("simulated index failure")

    monkeypatch.setattr(SqliteFtsSearchEngine, "replace_index", broken_replace_index)

    db = env.Session()
    try:
        assert ParsingService(db).process_next_pending() is True
    finally:
        db.close()

    db = env.Session()
    try:
        row = db.get(Material, material.id)
        assert row.status == "failed"
        assert "INDEX_PUBLISH_FAILED" in (row.error_message or "")
        assert row.parse_started_at is None
    finally:
        db.close()
    assert segment_count(env.Session, material.id) == 0
    assert fts_row_count(env.engine, material.id) == 0


def test_missing_file_marks_failed_with_sanitized_message(ctx):
    env, course = ctx.env, ctx.course
    material = seed_material(
        env.Session,
        course_id=course.id,
        title="文件缺失样例",
        content=None,  # 不写真实文件
    )
    assert run_worker(env.Session) == 1

    db = env.Session()
    try:
        row = db.get(Material, material.id)
        assert row.status == "failed"
        assert "MATERIAL_FILE_MISSING" in (row.error_message or "")
        assert str(env.data_dir) not in (row.error_message or "")
    finally:
        db.close()
