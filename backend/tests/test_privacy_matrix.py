"""TC-10（看板/明细部分）/ NFR-07：统计接口权限矩阵。合成数据。

运行：pytest tests/test_privacy_matrix.py -q

矩阵（课程 A）：
  | 调用者                          | 4 个统计接口 |
  | 课程教师 / 助教                 | 200          |
  | 管理员（非课程成员，EQ-04）      | 200          |
  | 课程学生                        | 403          |
  | 已退出成员                      | 403          |
  | 其他课程的教师/学生             | 403          |
  | 未登录 / 令牌无效 / 已禁用用户   | 401          |
管理员不得因此访问资料列表与课程检索（这两个路由没有 allow_admin）。
"""
from pathlib import Path

import pytest

import app.api
from m3_stats_support import (
    STATS_ENDPOINTS,
    auth,
    build_world,
    client,  # noqa: F401  pytest 夹具（定义在 m3_stats_support.py；共享 conftest.py 冻结，不在其中追加）
)

ALLOWED = ("teacher", "assistant")
DENIED = ("s1", "s2", "s3", "left_student", "teacher_b", "sb", "outsider")


def _paths(world, course_key="A"):
    return [template.format(cid=world.courses[course_key]) for template in STATS_ENDPOINTS]


def _seed(client):
    from app.common import database

    session = database.SessionLocal()
    try:
        return build_world(session)
    finally:
        session.close()


@pytest.mark.parametrize("endpoint", STATS_ENDPOINTS)
def test_course_instructor_and_assistant_can_view_own_course(client, endpoint):
    world = _seed(client)
    for name in ALLOWED:  # teacher / assistant 只是课程 A 的成员
        response = client.get(endpoint.format(cid=world.courses["A"]), headers=auth(world.users[name]))
        assert response.status_code == 200, (name, response.text)
        if endpoint == STATS_ENDPOINTS[0]:
            assert set(response.json()) == {"items", "total", "page", "page_size"}
        else:
            assert response.json()["course_id"] == world.courses["A"]


@pytest.mark.parametrize("endpoint", STATS_ENDPOINTS)
def test_admin_can_view_every_course_without_membership(client, endpoint):
    """EQ-04：管理员不是任何课程成员，仍可查看全部课程的统计与明细。"""
    world = _seed(client)
    for course_key in ("A", "B"):
        response = client.get(endpoint.format(cid=world.courses[course_key]), headers=auth(world.users["admin"]))
        assert response.status_code == 200, (course_key, response.text)
        body = response.json()
        if endpoint == STATS_ENDPOINTS[0]:  # 明细接口返回分页结构
            assert set(body) == {"items", "total", "page", "page_size"}
        else:
            assert body["course_id"] == world.courses[course_key]


@pytest.mark.parametrize("endpoint", STATS_ENDPOINTS)
def test_students_left_and_other_course_members_are_forbidden(client, endpoint):
    """对课程 A：学生、已退出成员、其他课程成员一律 403；课程 A 的教师/助教访问课程 B 同样 403（仅本课程）。"""
    world = _seed(client)
    for name in ALLOWED:
        response = client.get(endpoint.format(cid=world.courses["B"]), headers=auth(world.users[name]))
        assert response.status_code == 403, (name, response.text)
    for name in DENIED:
        response = client.get(endpoint.format(cid=world.courses["A"]), headers=auth(world.users[name]))
        assert response.status_code == 403, (name, response.text)
        body = response.json()
        assert body["code"] in ("COURSE_ROLE_FORBIDDEN", "COURSE_NOT_MEMBER")
        assert body["message"]


@pytest.mark.parametrize("endpoint", STATS_ENDPOINTS)
def test_missing_or_invalid_token_is_unauthorized(client, endpoint):
    world = _seed(client)
    path = endpoint.format(cid=world.courses["A"])
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_disabled_user_token_is_rejected_immediately(client):
    """已禁用用户此前签发的令牌立即失效。"""
    from app.common import database
    from app.models.entities import User

    world = _seed(client)
    session = database.SessionLocal()
    try:
        session.get(User, world.users["teacher"]).status = "disabled"
        session.commit()
    finally:
        session.close()
    for path in _paths(world):
        response = client.get(path, headers=auth(world.users["teacher"]))
        assert response.status_code == 401, path


def test_admin_cannot_access_material_list_or_course_search(client):
    """EQ-04：allow_admin=True 只用于课程管理（M1）与统计（M3）。资料与检索按课程成员校验。"""
    world = _seed(client)
    admin = auth(world.users["admin"])
    materials = client.get("/api/v1/courses/{cid}/materials".format(cid=world.courses["A"]), headers=admin)
    search = client.get("/api/v1/courses/{cid}/search".format(cid=world.courses["A"]), params={"q": "合成检索词"}, headers=admin)
    assert materials.status_code == 403, materials.text
    assert search.status_code == 403, search.text
    # 课程教师作为成员可以访问同一接口，说明被拒的原因是“非成员”而不是接口未实现。
    assert client.get("/api/v1/courses/{cid}/materials".format(cid=world.courses["A"]), headers=auth(world.users["teacher"])).status_code == 200


def test_allow_admin_flag_only_appears_in_whitelisted_routers():
    """静态守卫：allow_admin=True 只允许出现在 api/courses.py 与 api/stats.py。"""
    api_dir = Path(app.api.__file__).parent
    offenders = sorted(
        path.name
        for path in api_dir.glob("*.py")
        if path.name not in {"courses.py", "stats.py"} and "allow_admin=True" in path.read_text(encoding="utf-8")
    )
    assert offenders == [], f"以下路由文件不得使用 allow_admin=True：{offenders}"


def test_admin_access_is_audited_without_business_data(client, caplog):
    """管理员访问统计时写审计日志：只含用户 ID、课程 ID、动作，不含检索词。"""
    import logging
    from datetime import timedelta

    from m3_stats_support import add_search, local_time, today_local

    from app.common import database

    world = _seed(client)
    session = database.SessionLocal()
    try:
        add_search(session, world, "A", "s1", "敏感检索词不应出现在审计日志", 1, local_time(today_local() - timedelta(days=1)))
        session.commit()
    finally:
        session.close()

    with caplog.at_level(logging.INFO, logger="app.api.stats"):
        client.get("/api/v1/courses/{cid}/stats/search-logs".format(cid=world.courses["A"]), headers=auth(world.users["admin"]))
        client.get("/api/v1/courses/{cid}/stats/search-logs".format(cid=world.courses["A"]), headers=auth(world.users["teacher"]))
    records = [record.getMessage() for record in caplog.records if "ADMIN_STATS_ACCESS" in record.getMessage()]
    assert len(records) == 1
    assert f"user_id={world.users['admin']}" in records[0] and f"course_id={world.courses['A']}" in records[0]
    assert "敏感检索词" not in "".join(records)
