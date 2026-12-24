from __future__ import annotations

from datetime import timedelta

from m1_support import auth_headers, create_user, fresh_db  # noqa: F401

# TC-04 / TC-05 / API-06 / API-07 / API-08 / FR-05～FR-08、BR-03/BR-04


def _make_teacher_course(client, teacher="teacher1"):
    """创建教师并建课，返回 (course_id, teacher_headers)。"""
    create_user(teacher, role="teacher", password="Passw0rd123")
    headers = auth_headers(client, teacher)
    r = client.post(
        "/api/v1/courses",
        json={"name": "数据结构", "code": "CS101", "description": "第一学期"},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"], headers


def test_create_course_owner_member_and_permissions(client) -> None:
    """TC-04：建课写入 owner instructor active 成员；学生不能建课；同 owner 下 code 唯一。"""
    course_id, teacher_headers = _make_teacher_course(client)

    # owner 成为 active instructor 成员
    from app.common.database import SessionLocal
    from app.models.entities import Course, CourseMember

    with SessionLocal() as db:
        course = db.get(Course, course_id)
        owner = db.query(CourseMember).filter(
            CourseMember.course_id == course_id,
            CourseMember.user_id == course.owner_id,
        ).one()
        assert owner.course_role == "instructor"
        assert owner.status == "active"

    # 课程详情回显 my_course_role
    r = client.get(f"/api/v1/courses/{course_id}", headers=teacher_headers)
    assert r.status_code == 200
    assert r.json()["my_course_role"] == "instructor"

    # 学生不能建课
    create_user("stu1", role="student", password="Passw0rd123")
    stu_headers = auth_headers(client, "stu1")
    r = client.post(
        "/api/v1/courses",
        json={"name": "x", "code": "X1"},
        headers=stu_headers,
    )
    assert r.status_code == 403

    # 同 owner 重复 code -> 409
    r = client.post(
        "/api/v1/courses",
        json={"name": "另一门", "code": "CS101"},
        headers=teacher_headers,
    )
    assert r.status_code == 409
    assert r.json()["code"] == "COURSE_CODE_EXISTS"


def test_list_my_courses_only_joined(client) -> None:
    """TC-04：课程列表只返回已加入课程；未加入不可见。"""
    course_id, teacher_headers = _make_teacher_course(client)

    create_user("outsider", role="student", password="Passw0rd123")
    out_headers = auth_headers(client, "outsider")
    r = client.get("/api/v1/courses", headers=out_headers)
    assert r.status_code == 200
    assert all(item["id"] != course_id for item in r.json()["items"])

    r = client.get("/api/v1/courses", headers=teacher_headers)
    assert any(item["id"] == course_id for item in r.json()["items"])


def test_invite_code_generation_and_join_student(client) -> None:
    """TC-04：生成邀请码（7 天有效、used_count=0）；学生用码加入；成员列表可见。"""
    course_id, teacher_headers = _make_teacher_course(client)

    r = client.post(
        f"/api/v1/courses/{course_id}/invite-codes",
        json={"target_role": "student"},
        headers=teacher_headers,
    )
    assert r.status_code == 201, r.text
    code = r.json()
    assert code["status"] == "active"
    assert code["used_count"] == 0
    # 有效期约 7 天
    from datetime import datetime

    delta = datetime.fromisoformat(code["expires_at"]) - datetime.fromisoformat(code["created_at"])
    assert timedelta(days=6, hours=23) <= delta <= timedelta(days=7, hours=1)

    create_user("join_stu", role="student", password="Passw0rd123")
    stu_headers = auth_headers(client, "join_stu")
    r = client.post("/api/v1/courses/join", json={"code": code["code"]}, headers=stu_headers)
    assert r.status_code == 200, r.text
    assert r.json()["already_member"] is False
    assert r.json()["course_role"] == "student"

    # 计数 +1
    r = client.get(f"/api/v1/courses/{course_id}/invite-codes", headers=teacher_headers)
    assert r.json()[0]["used_count"] == 1

    # 成员列表（教师可见）
    r = client.get(f"/api/v1/courses/{course_id}/members", headers=teacher_headers)
    assert r.status_code == 200
    usernames = {m["username"] for m in r.json()["items"]}
    assert "join_stu" in usernames


def test_invite_code_assistant_role_and_mismatch(client) -> None:
    """TC-04/TC-05：助教码仅助教账号可用；学生用助教码 -> 409 角色不符。"""
    course_id, teacher_headers = _make_teacher_course(client)
    r = client.post(
        f"/api/v1/courses/{course_id}/invite-codes",
        json={"target_role": "assistant"},
        headers=teacher_headers,
    )
    code = r.json()["code"]

    create_user("taok", role="assistant", password="Passw0rd123")
    ta_headers = auth_headers(client, "taok")
    r = client.post("/api/v1/courses/join", json={"code": code}, headers=ta_headers)
    assert r.status_code == 200
    assert r.json()["course_role"] == "assistant"

    create_user("stumis", role="student", password="Passw0rd123")
    stu_headers = auth_headers(client, "stumis")
    r = client.post("/api/v1/courses/join", json={"code": code}, headers=stu_headers)
    assert r.status_code == 409
    assert r.json()["code"] == "INVITE_ROLE_MISMATCH"


def test_join_idempotent_and_no_used_count_double(client) -> None:
    """TC-05：已 active 成员再次加入幂等、不重复计数。"""
    course_id, teacher_headers = _make_teacher_course(client)
    r = client.post(
        f"/api/v1/courses/{course_id}/invite-codes",
        json={"target_role": "student"},
        headers=teacher_headers,
    )
    code = r.json()["code"]

    create_user("idem", role="student", password="Passw0rd123")
    h = auth_headers(client, "idem")
    client.post("/api/v1/courses/join", json={"code": code}, headers=h)
    r2 = client.post("/api/v1/courses/join", json={"code": code}, headers=h)
    assert r2.status_code == 200
    assert r2.json()["already_member"] is True

    r = client.get(f"/api/v1/courses/{course_id}/invite-codes", headers=teacher_headers)
    assert r.json()[0]["used_count"] == 1


def test_invite_expired_and_disabled(client) -> None:
    """TC-05：过期/停用邀请码不可用；停用幂等。"""
    course_id, teacher_headers = _make_teacher_course(client)
    r = client.post(
        f"/api/v1/courses/{course_id}/invite-codes",
        json={"target_role": "student"},
        headers=teacher_headers,
    )
    code_id = r.json()["id"]
    code = r.json()["code"]

    create_user("late", role="student", password="Passw0rd123")
    h = auth_headers(client, "late")

    # 人为置为过期
    from app.common.database import SessionLocal
    from app.common.time import utcnow
    from app.models.entities import InviteCode

    with SessionLocal() as db:
        db.query(InviteCode).filter(InviteCode.id == code_id).update(
            {InviteCode.expires_at: utcnow() - timedelta(minutes=1)}
        )
        db.commit()
    r = client.post("/api/v1/courses/join", json={"code": code}, headers=h)
    assert r.status_code == 409
    assert r.json()["code"] == "INVITE_EXPIRED"

    # 停用（幂等：重复停用仍 200 且状态 disabled）
    r1 = client.post(
        f"/api/v1/courses/{course_id}/invite-codes/{code_id}/disable", headers=teacher_headers
    )
    r2 = client.post(
        f"/api/v1/courses/{course_id}/invite-codes/{code_id}/disable", headers=teacher_headers
    )
    assert r1.status_code == 200 and r2.status_code == 200
    assert r2.json()["status"] == "disabled"

    r = client.post("/api/v1/courses/join", json={"code": code}, headers=h)
    assert r.status_code == 409
    assert r.json()["code"] == "INVITE_DISABLED"


def test_invite_invalid_and_cross_course(client) -> None:
    """TC-05：不存在邀请码 403；跨课程停用/重置 404。"""
    course_id, teacher_headers = _make_teacher_course(client)
    create_user("rand", role="student", password="Passw0rd123")
    h = auth_headers(client, "rand")
    r = client.post("/api/v1/courses/join", json={"code": "no-such-code"}, headers=h)
    assert r.status_code == 403
    assert r.json()["code"] == "INVITE_INVALID"

    # 另一门课
    r = client.post(
        "/api/v1/courses", json={"name": "另一门", "code": "OTHER"}, headers=teacher_headers
    )
    other_id = r.json()["id"]
    r = client.post(
        f"/api/v1/courses/{course_id}/invite-codes",
        json={"target_role": "student"},
        headers=teacher_headers,
    )
    code_id = r.json()["id"]
    r = client.post(
        f"/api/v1/courses/{other_id}/invite-codes/{code_id}/disable", headers=teacher_headers
    )
    assert r.status_code == 404


def test_invite_reset_creates_new_code(client) -> None:
    """TC-05：重置停用旧码并生成同 target_role 新码。"""
    course_id, teacher_headers = _make_teacher_course(client)
    r = client.post(
        f"/api/v1/courses/{course_id}/invite-codes",
        json={"target_role": "assistant"},
        headers=teacher_headers,
    )
    old = r.json()

    r = client.post(
        f"/api/v1/courses/{course_id}/invite-codes/{old['id']}/reset", headers=teacher_headers
    )
    assert r.status_code == 200, r.text
    new = r.json()
    assert new["target_role"] == "assistant"
    assert new["id"] != old["id"]
    assert new["code"] != old["code"]

    # 旧码已停用
    from app.common.database import SessionLocal
    from app.models.entities import InviteCode

    with SessionLocal() as db:
        assert db.get(InviteCode, old["id"]).status == "disabled"


def test_invite_no_usage_limit(client) -> None:
    """TC-05（UQ-05）：邀请码不设使用次数上限，多个学生均可加入。"""
    course_id, teacher_headers = _make_teacher_course(client)
    r = client.post(
        f"/api/v1/courses/{course_id}/invite-codes",
        json={"target_role": "student"},
        headers=teacher_headers,
    )
    code = r.json()["code"]
    for i in range(3):
        create_user(f"bulk{i}", role="student", password="Passw0rd123")
        h = auth_headers(client, f"bulk{i}")
        rj = client.post("/api/v1/courses/join", json={"code": code}, headers=h)
        assert rj.status_code == 200, rj.text
    r = client.get(f"/api/v1/courses/{course_id}/invite-codes", headers=teacher_headers)
    assert r.json()[0]["used_count"] == 3
