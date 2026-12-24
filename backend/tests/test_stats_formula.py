"""TC-09：看板指标公式、日期范围与边界。合成数据，不依赖 M1/M2 的服务实现。

运行：pytest tests/test_stats_formula.py -q
"""
from datetime import timedelta

import pytest

from m3_stats_support import (
    EP_ACTIVITY,
    EP_LOGS,
    EP_MATERIALS,
    EP_SEARCHES,
    add_access,
    add_material,
    add_search,
    auth,
    build_world,
    client,  # noqa: F401  pytest 夹具（定义在 m3_stats_support.py；共享 conftest.py 冻结，不在其中追加）
    iso,
    local_time,
    today_local,
)

def _setup(client):
    from app.common import database

    session = database.SessionLocal()
    try:
        world = build_world(session)
        return world, session
    finally:
        session.close()


# ---------- 日期范围（FR-19 / BR-11） ----------
def test_default_range_is_last_30_days_inclusive(client):
    world, _ = _setup(client)
    today = today_local()
    body = client.get(EP_MATERIALS.format(cid=world.courses["A"]), headers=auth(world.users["teacher"])).json()
    assert body["range"] == {"start_date": iso(today - timedelta(days=29)), "end_date": iso(today), "timezone": "Asia/Shanghai"}
    assert len(client.get(EP_SEARCHES.format(cid=1), headers=auth(world.users["teacher"])).json()["daily_search_counts"]) == 30


def _day(offset: int):
    """相对今天的日期字符串；offset 为负表示过去。"""
    return lambda today: iso(today + timedelta(days=offset))


def _const(value: str):
    return lambda today: value


@pytest.mark.parametrize(
    ("start", "end", "message_part"),
    [
        (_day(-1), _day(-2), "开始日期不能晚于结束日期"),  # 起止颠倒
        (_day(-90), _day(0), "最长 90 天"),  # 91 天，超限
        (_day(-1), _day(1), "结束日期不能晚于今天"),
        (_const("2026/01/01"), None, "格式"),
        (_const("2026-13-01"), None, "有效日期"),
        (_const("20260101"), None, "格式"),
        (_const(""), None, "格式"),
        (None, _const("2026-02-30"), "有效日期"),
    ],
)
def test_invalid_date_range_returns_422_on_all_stats_endpoints(client, start, end, message_part):
    world, _ = _setup(client)
    today = today_local()
    params = {key: value for key, value in (("start_date", start(today) if start else None), ("end_date", end(today) if end else None)) if value is not None}
    for template in (EP_LOGS, EP_MATERIALS, EP_SEARCHES, EP_ACTIVITY):
        response = client.get(template.format(cid=world.courses["A"]), params=params, headers=auth(world.users["teacher"]))
        assert response.status_code == 422, (template, response.text)
        body = response.json()
        assert body["code"] == "VALIDATION_ERROR"
        assert message_part in body["message"], body
        assert "details" in body


def test_max_allowed_range_is_exactly_90_days(client):
    world, session = _setup(client)
    today = today_local()
    add_search(session, world, "A", "s1", "第 90 天边界", 1, local_time(today - timedelta(days=89), 0, 0, 0))
    add_search(session, world, "A", "s1", "第 91 天之前", 1, local_time(today - timedelta(days=90), 23, 59, 59))
    session.commit()
    params = {"start_date": iso(today - timedelta(days=89)), "end_date": iso(today)}
    body = client.get(EP_SEARCHES.format(cid=world.courses["A"]), params=params, headers=auth(world.users["teacher"])).json()
    assert body["total_search_count"] == 1
    assert len(body["daily_search_counts"]) == 90


def test_default_range_excludes_logs_older_than_30_days(client):
    world, session = _setup(client)
    today = today_local()
    add_search(session, world, "A", "s1", "29 天前", 1, local_time(today - timedelta(days=29), 23, 59, 59))
    add_search(session, world, "A", "s1", "30 天前", 1, local_time(today - timedelta(days=30), 23, 59, 59))
    session.commit()
    body = client.get(EP_SEARCHES.format(cid=world.courses["A"]), headers=auth(world.users["teacher"])).json()
    assert body["total_search_count"] == 1
    assert [q["query_text"] for q in body["top_queries"]] == ["29 天前"]


def test_day_boundaries_follow_local_natural_day(client):
    """本地自然日 → UTC 半开区间：当天 00:00:00 与 23:59:59 都算当天，次日 00:00:00 不算。"""
    world, session = _setup(client)
    yesterday = today_local() - timedelta(days=1)
    add_search(session, world, "A", "s1", "当天第一秒", 1, local_time(yesterday, 0, 0, 0))
    add_search(session, world, "A", "s1", "当天最后一秒", 1, local_time(yesterday, 23, 59, 59))
    add_search(session, world, "A", "s1", "次日零点", 1, local_time(yesterday + timedelta(days=1), 0, 0, 0))
    add_search(session, world, "A", "s1", "前一天最后一秒", 1, local_time(yesterday - timedelta(days=1), 23, 59, 59))
    session.commit()
    params = {"start_date": iso(yesterday), "end_date": iso(yesterday)}
    searches = client.get(EP_SEARCHES.format(cid=world.courses["A"]), params=params, headers=auth(world.users["teacher"])).json()
    assert searches["total_search_count"] == 2
    assert [(d["date"], d["count"]) for d in searches["daily_search_counts"]] == [(iso(yesterday), 2)]
    logs = client.get(EP_LOGS.format(cid=world.courses["A"]), params=params, headers=auth(world.users["teacher"])).json()
    assert logs["total"] == 2
    assert sorted(item["query_text"] for item in logs["items"]) == ["当天最后一秒", "当天第一秒"]


# ---------- 资料统计（API-18） ----------
def test_material_stats_counts(client):
    world, session = _setup(client)
    today = today_local()
    add_material(session, world, "A", "讲义一", "pdf", 1000, "available", local_time(today - timedelta(days=1)))
    add_material(session, world, "A", "讲义二", "pdf", 500, "available", local_time(today - timedelta(days=2)))
    add_material(session, world, "A", "讲义三", "docx", 250, "offlined", local_time(today - timedelta(days=3)))
    add_material(session, world, "A", "讲义四", "md", 10, "processing", local_time(today - timedelta(days=40)))
    add_material(session, world, "B", "外课程资料", "pdf", 9999, "available", local_time(today))
    session.flush()
    for _ in range(3):
        add_access(session, world, "A", "s1", "讲义一", "view", local_time(today - timedelta(days=1), 9))
    for _ in range(2):
        add_access(session, world, "A", "s2", "讲义二", "download", local_time(today - timedelta(days=1), 10))
    add_access(session, world, "A", "s1", "讲义一", "view", local_time(today - timedelta(days=40)))  # 区间外
    add_access(session, world, "B", "sb", "外课程资料", "view", local_time(today))  # 其他课程
    session.commit()

    body = client.get(EP_MATERIALS.format(cid=world.courses["A"]), params={"recent_limit": 2}, headers=auth(world.users["teacher"])).json()
    assert body["total_count"] == 4
    assert body["status_counts"] == {"available": 2, "offlined": 1, "processing": 1}
    assert body["file_type_counts"] == {"pdf": 2, "docx": 1, "md": 1}
    assert body["total_size_bytes"] == 1760
    assert body["view_count"] == 3
    assert body["download_count"] == 2
    assert [m["title"] for m in body["recent_uploads"]] == ["讲义一", "讲义二"]
    assert set(body["recent_uploads"][0]) == {"id", "title", "file_ext", "size_bytes", "status", "created_at"}


def test_material_stats_empty_course_returns_zeros(client):
    world, _ = _setup(client)
    body = client.get(EP_MATERIALS.format(cid=world.courses["A"]), headers=auth(world.users["teacher"])).json()
    assert body["total_count"] == 0
    assert body["status_counts"] == {}
    assert body["file_type_counts"] == {}
    assert body["total_size_bytes"] == 0
    assert body["view_count"] == 0
    assert body["download_count"] == 0
    assert body["recent_uploads"] == []


# ---------- 检索统计（API-19） ----------
def test_search_stats_top_zero_and_daily(client):
    world, session = _setup(client)
    today = today_local()
    yesterday = today - timedelta(days=1)
    for _ in range(3):
        add_search(session, world, "A", "s1", "卷积", 5, local_time(yesterday, 8))
    for _ in range(3):
        add_search(session, world, "A", "s1", "矩阵", 0, local_time(yesterday, 9))
    add_search(session, world, "A", "s1", "python", 0, local_time(today, 7))
    add_search(session, world, "A", "s2", "abc", 0, local_time(today, 7))  # 与 python 同为零结果 1 次，按检索词升序排在前面
    add_search(session, world, "A", "teacher", "教师检索词", 4, local_time(today, 8))  # 课程检索统计不区分角色
    add_search(session, world, "B", "sb", "外课程检索词", 4, local_time(today, 8))
    session.commit()

    body = client.get(EP_SEARCHES.format(cid=world.courses["A"]), headers=auth(world.users["teacher"])).json()
    assert body["total_search_count"] == 9
    assert [(q["query_text"], q["count"]) for q in body["top_queries"]] == [("卷积", 3), ("矩阵", 3), ("abc", 1), ("python", 1), ("教师检索词", 1)]
    assert [(q["query_text"], q["count"]) for q in body["zero_result_queries"]] == [("矩阵", 3), ("abc", 1), ("python", 1)]
    daily = {d["date"]: d["count"] for d in body["daily_search_counts"]}
    assert daily[iso(yesterday)] == 6
    assert daily[iso(today)] == 3
    assert len(body["daily_search_counts"]) == 30
    assert sum(daily.values()) == 9

    limited = client.get(EP_SEARCHES.format(cid=world.courses["A"]), params={"top_n": 1}, headers=auth(world.users["teacher"])).json()
    assert [q["query_text"] for q in limited["top_queries"]] == ["卷积"]
    assert [q["query_text"] for q in limited["zero_result_queries"]] == ["矩阵"]


def test_top_n_and_recent_limit_bounds(client):
    world, _ = _setup(client)
    headers = auth(world.users["teacher"])
    assert client.get(EP_SEARCHES.format(cid=world.courses["A"]), params={"top_n": 0}, headers=headers).status_code == 422
    assert client.get(EP_SEARCHES.format(cid=world.courses["A"]), params={"top_n": 51}, headers=headers).status_code == 422
    assert client.get(EP_MATERIALS.format(cid=world.courses["A"]), params={"recent_limit": 0}, headers=headers).status_code == 422
    assert client.get(EP_MATERIALS.format(cid=world.courses["A"]), params={"recent_limit": 21}, headers=headers).status_code == 422


# ---------- 学习活跃度（API-20 / EQ-08） ----------
def test_activity_counts_only_active_students(client):
    world, session = _setup(client)
    today = today_local()
    yesterday = today - timedelta(days=1)
    add_material(session, world, "A", "讲义一", "pdf", 100, "available", local_time(yesterday))
    session.flush()
    add_search(session, world, "A", "s1", "检索一", 3, local_time(yesterday, 8))
    add_search(session, world, "A", "s1", "检索二", 0, local_time(yesterday, 9))
    add_access(session, world, "A", "s1", "讲义一", "view", local_time(yesterday, 10))  # 同一学生，不重复计数
    add_access(session, world, "A", "s2", "讲义一", "download", local_time(yesterday, 11))  # 仅访问资料，无检索
    for _ in range(3):
        add_search(session, world, "A", "teacher", "教师", 1, local_time(yesterday, 12))  # 教师不计
    add_search(session, world, "A", "assistant", "助教", 1, local_time(yesterday, 12))  # 助教不计
    for _ in range(5):
        add_search(session, world, "A", "left_student", "已退出", 1, local_time(yesterday, 12))  # 已退出不计
    for _ in range(5):
        add_search(session, world, "B", "sb", "外课程", 1, local_time(yesterday, 12))  # 其他课程不计
    session.commit()

    body = client.get(EP_ACTIVITY.format(cid=world.courses["A"]), headers=auth(world.users["teacher"])).json()
    assert body["active_student_count"] == 2
    assert body["student_search_count"] == 2
    assert body["avg_searches_per_student"] == 1.0
    daily = {d["date"]: d["count"] for d in body["daily_active_students"]}
    assert daily[iso(yesterday)] == 2
    assert sum(daily.values()) == 2
    assert len(body["daily_active_students"]) == 30

    other = client.get(EP_ACTIVITY.format(cid=world.courses["B"]), headers=auth(world.users["teacher_b"])).json()
    assert (other["active_student_count"], other["student_search_count"], other["avg_searches_per_student"]) == (1, 5, 5.0)


def test_activity_with_no_logs_returns_zero_not_error(client):
    world, _ = _setup(client)
    body = client.get(EP_ACTIVITY.format(cid=world.courses["A"]), headers=auth(world.users["teacher"])).json()
    assert body["active_student_count"] == 0
    assert body["student_search_count"] == 0
    assert body["avg_searches_per_student"] == 0.0  # 分母为 0 不抛 ZeroDivisionError
    assert [d["count"] for d in body["daily_active_students"]] == [0] * 30


def test_avg_searches_rounded_and_access_only_students_counted(client):
    """只访问资料未检索的学生计入活跃人数（分母），平均值保留 4 位小数。"""
    world, session = _setup(client)
    today = today_local()
    add_material(session, world, "A", "讲义", "pdf", 1, "available", local_time(today))
    session.flush()
    add_search(session, world, "A", "s1", "a", 1, local_time(today, 8))
    add_access(session, world, "A", "s2", "讲义", "view", local_time(today, 9))
    add_access(session, world, "A", "s3", "讲义", "download", local_time(today, 9))
    session.commit()
    body = client.get(EP_ACTIVITY.format(cid=world.courses["A"]), headers=auth(world.users["teacher"])).json()
    assert body["active_student_count"] == 3
    assert body["student_search_count"] == 1
    assert body["avg_searches_per_student"] == 0.3333


# ---------- 学生检索明细（API-17 / BR-12） ----------
def test_search_logs_scope_order_and_pagination(client):
    world, session = _setup(client)
    today = today_local()
    add_search(session, world, "A", "s1", "较早", 10, local_time(today, 8), latency_ms=30)
    add_search(session, world, "A", "s1", "较晚", 0, local_time(today, 10), latency_ms=70)
    add_search(session, world, "A", "s2", "中间", 3, local_time(today, 9), latency_ms=50)
    add_search(session, world, "A", "teacher", "教师记录", 3, local_time(today, 11))
    add_search(session, world, "A", "left_student", "已退出记录", 3, local_time(today, 11))
    add_search(session, world, "B", "sb", "外课程记录", 3, local_time(today, 11))
    session.commit()
    headers = auth(world.users["teacher"])
    base = EP_LOGS.format(cid=world.courses["A"])
    page1 = client.get(base, params={"page": 1, "page_size": 2}, headers=headers).json()
    assert (page1["total"], page1["page"], page1["page_size"]) == (3, 1, 2)
    assert [item["query_text"] for item in page1["items"]] == ["较晚", "中间"]
    page2 = client.get(base, params={"page": 2, "page_size": 2}, headers=headers).json()
    assert [item["query_text"] for item in page2["items"]] == ["较早"]
    first = page1["items"][0]
    assert first["username"] == "s1"
    assert first["is_zero_result"] is True
    assert first["result_count"] == 0
    assert first["latency_ms"] == 70
    assert set(first) == {"id", "course_id", "user_id", "username", "query_text", "filters_json", "result_count", "latency_ms", "is_zero_result", "created_at"}
    assert "password" not in client.get(base, headers=headers).text


def test_search_logs_empty_returns_empty_page(client):
    world, _ = _setup(client)
    body = client.get(EP_LOGS.format(cid=world.courses["A"]), headers=auth(world.users["teacher"])).json()
    assert body == {"items": [], "total": 0, "page": 1, "page_size": 20}


def test_course_not_found_returns_404_for_admin(client):
    """管理员不是课程成员，由依赖放行后必须得到 404，而不是一组全为 0 的“空统计”。"""
    world, _ = _setup(client)
    headers = auth(world.users["admin"])
    for template in (EP_LOGS, EP_MATERIALS, EP_SEARCHES, EP_ACTIVITY):
        response = client.get(template.format(cid=99999), headers=headers)
        assert response.status_code == 404, template
        assert response.json()["code"] == "NOT_FOUND"


def test_course_not_found_returns_403_for_non_member_teacher(client):
    """非成员教师访问不存在的课程：先被课程角色依赖拒绝（403），不泄露课程是否存在。"""
    world, _ = _setup(client)
    for template in (EP_LOGS, EP_MATERIALS, EP_SEARCHES, EP_ACTIVITY):
        assert client.get(template.format(cid=99999), headers=auth(world.users["teacher_b"])).status_code == 403, template


def test_page_size_over_100_returns_422(client):
    world, _ = _setup(client)
    response = client.get(EP_LOGS.format(cid=world.courses["A"]), params={"page_size": 101}, headers=auth(world.users["teacher"]))
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
