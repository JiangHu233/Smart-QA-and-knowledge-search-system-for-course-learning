from __future__ import annotations

import threading

from m1_support import auth_headers, create_user, fresh_db  # noqa: F401

# TC-10 / TC-11 / TC-12（M1 部分）/ API-09 / FR-09、BR-05


def _make_teacher_course(client, teacher="teacher1"):
    create_user(teacher, role="teacher", password="Passw0rd123")
    headers = auth_headers(client, teacher)
    r = client.post(
        "/api/v1/courses",
        json={"name": "操作系统", "code": "OS202", "description": "x"},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"], headers


def test_non_member_cannot_access_course_or_members(client) -> None:
    """TC-10：非成员无法查看课程/成员/邀请码（403，不泄露课程内容）。"""
    course_id, _ = _make_teacher_course(client)
    create_user("outsider", role="student", password="Passw0rd123")
    h = auth_headers(client, "outsider")
    assert client.get(f"/api/v1/courses/{course_id}", headers=h).status_code == 403
    assert client.get(f"/api/v1/courses/{course_id}/members", headers=h).status_code == 403
    assert (
        client.get(f"/api/v1/courses/{course_id}/invite-codes", headers=h).status_code == 403
    )


def test_student_cannot_view_members_or_invites(client) -> None:
    """TC-10：学生成员可看课程详情，但不能看成员列表/邀请码管理。"""
    course_id, teacher_headers = _make_teacher_course(client)
    r = client.post(
        f"/api/v1/courses/{course_id}/invite-codes",
        json={"target_role": "student"},
        headers=teacher_headers,
    )
    code = r.json()["code"]
    create_user("stumem", role="student", password="Passw0rd123")
    h = auth_headers(client, "stumem")
    assert client.post("/api/v1/courses/join", json={"code": code}, headers=h).status_code == 200
    assert client.get(f"/api/v1/courses/{course_id}", headers=h).status_code == 200
    assert client.get(f"/api/v1/courses/{course_id}/members", headers=h).status_code == 403
    assert (
        client.get(f"/api/v1/courses/{course_id}/invite-codes", headers=h).status_code == 403
    )


def test_member_add_remove_and_leave_flow(client) -> None:
    """TC-09/10/12：添加助教（需助教平台角色）、添加学生、移除、退出、instructor 保护。"""
    course_id, teacher_headers = _make_teacher_course(client)

    ta_id = create_user("ta99", role="assistant", password="Passw0rd123")
    stu_id = create_user("stu99", role="student", password="Passw0rd123")

    # 把普通学生加为助教 -> 409 角色不符
    r = client.post(
        f"/api/v1/courses/{course_id}/members",
        json={"user_id": stu_id, "course_role": "assistant"},
        headers=teacher_headers,
    )
    assert r.status_code == 409
    assert r.json()["code"] == "MEMBER_ROLE_MISMATCH"

    # 添加助教
    r = client.post(
        f"/api/v1/courses/{course_id}/members",
        json={"user_id": ta_id, "course_role": "assistant"},
        headers=teacher_headers,
    )
    assert r.status_code == 201, r.text
    assert r.json()["course_role"] == "assistant"

    # 重复添加 active -> 409
    r = client.post(
        f"/api/v1/courses/{course_id}/members",
        json={"user_id": ta_id, "course_role": "assistant"},
        headers=teacher_headers,
    )
    assert r.status_code == 409
    assert r.json()["code"] == "MEMBER_ALREADY_ACTIVE"

    # 添加学生
    r = client.post(
        f"/api/v1/courses/{course_id}/members",
        json={"user_id": stu_id, "course_role": "student"},
        headers=teacher_headers,
    )
    assert r.status_code == 201

    # 移除助教
    r = client.delete(f"/api/v1/courses/{course_id}/members/{ta_id}", headers=teacher_headers)
    assert r.status_code == 204
    r = client.get(f"/api/v1/courses/{course_id}/members", headers=teacher_headers)
    removed = next(m for m in r.json()["items"] if m["user_id"] == ta_id)
    assert removed["status"] == "left"

    # 学生退出
    stu_headers = auth_headers(client, "stu99")
    r = client.post(f"/api/v1/courses/{course_id}/leave", headers=stu_headers)
    assert r.status_code == 204

    # 不可移除 instructor
    r = client.delete(f"/api/v1/courses/{course_id}/members/{course_owner_id(course_id)}", headers=teacher_headers)
    assert r.status_code == 409

    # instructor 不可退出
    r = client.post(f"/api/v1/courses/{course_id}/leave", headers=teacher_headers)
    assert r.status_code == 409
    assert r.json()["code"] == "INSTRUCTOR_CANNOT_LEAVE"


def course_owner_id(course_id: int) -> int:
    from app.common.database import SessionLocal
    from app.models.entities import Course

    with SessionLocal() as db:
        return db.get(Course, course_id).owner_id


def test_reapprove_left_student_via_member_management(client) -> None:
    """TC-10（UQ-11）：left 学生不能凭邀请码自动重加；教师可在成员管理重新批准。"""
    course_id, teacher_headers = _make_teacher_course(client)
    r = client.post(
        f"/api/v1/courses/{course_id}/invite-codes",
        json={"target_role": "student"},
        headers=teacher_headers,
    )
    code = r.json()["code"]
    stu_id = create_user("leftstu", role="student", password="Passw0rd123")
    stu_headers = auth_headers(client, "leftstu")

    # 加入 -> 退出
    client.post("/api/v1/courses/join", json={"code": code}, headers=stu_headers)
    client.post(f"/api/v1/courses/{course_id}/leave", headers=stu_headers)

    # 退出后凭邀请码重加 -> 403 REJOIN_NEEDS_APPROVAL
    r = client.post("/api/v1/courses/join", json={"code": code}, headers=stu_headers)
    assert r.status_code == 403
    assert r.json()["code"] == "REJOIN_NEEDS_APPROVAL"

    # 教师重新批准 -> 恢复 active（同一记录）
    r = client.post(
        f"/api/v1/courses/{course_id}/members",
        json={"user_id": stu_id, "course_role": "student"},
        headers=teacher_headers,
    )
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "active"
    assert r.json()["left_at"] is None

    # 计数未因被拒重加而变化（只增一次）
    r = client.get(f"/api/v1/courses/{course_id}/invite-codes", headers=teacher_headers)
    assert r.json()[0]["used_count"] == 1


def _join_via_service(user, code: str):
    from app.common.database import SessionLocal
    from app.schemas.course import JoinCourseRequest
    from app.services.course import CourseService

    with SessionLocal() as db:
        return CourseService(db).join_course(user, JoinCourseRequest(code=code))


def test_concurrent_join_same_user_no_duplicate(client) -> None:
    """TC-11：10 线程并发同一用户加入同一邀请码 -> 无重复成员、used_count 与实际新增一致。"""
    course_id, teacher_headers = _make_teacher_course(client)
    r = client.post(
        f"/api/v1/courses/{course_id}/invite-codes",
        json={"target_role": "student"},
        headers=teacher_headers,
    )
    code = r.json()["code"]

    from app.common.database import SessionLocal
    from app.models.entities import User

    joiner_id = create_user("racer", role="student", password="Passw0rd123")
    with SessionLocal() as db:
        user = db.get(User, joiner_id)

    results: list = []
    barrier = threading.Barrier(10)

    def worker():
        barrier.wait()
        results.append(_join_via_service(user, code))

    threads = [threading.Thread(target=worker) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    from app.common.database import SessionLocal as SL2
    from app.models.entities import CourseMember, InviteCode

    with SL2() as db:
        member_count = (
            db.query(CourseMember)
            .filter(CourseMember.course_id == course_id, CourseMember.status == "active", CourseMember.course_role == "student")
            .count()
        )
        used = db.get(InviteCode, r.json()["id"]).used_count
    assert member_count == 1
    assert used == 1


def test_concurrent_join_distinct_users_consistent_count(client) -> None:
    """TC-11：10 线程不同用户并发加入同一邀请码 -> 10 成员、used_count=10。"""
    course_id, teacher_headers = _make_teacher_course(client)
    r = client.post(
        f"/api/v1/courses/{course_id}/invite-codes",
        json={"target_role": "student"},
        headers=teacher_headers,
    )
    code = r.json()["code"]
    invite_id = r.json()["id"]

    users = []
    for i in range(10):
        uid = create_user(f"con{i}", role="student", password="Passw0rd123")
        users.append(uid)

    from app.common.database import SessionLocal
    from app.models.entities import User

    with SessionLocal() as db:
        user_objs = [db.get(User, uid) for uid in users]

    barrier = threading.Barrier(10)
    results: list = []

    def worker(u):
        barrier.wait()
        results.append(_join_via_service(u, code))

    threads = [threading.Thread(target=worker, args=(u,)) for u in user_objs]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    from app.common.database import SessionLocal as SL2
    from app.models.entities import CourseMember, InviteCode

    with SL2() as db:
        member_count = (
            db.query(CourseMember)
            .filter(CourseMember.course_id == course_id, CourseMember.status == "active", CourseMember.course_role == "student")
            .count()
        )
        used = db.get(InviteCode, invite_id).used_count
    assert member_count == 10
    assert used == 10


def test_concurrent_teacher_review_only_one_success(client) -> None:
    """TC-11：两个管理员并发审核同一申请 -> 仅一人成功、角色只改一次。"""
    from app.common.database import SessionLocal
    from app.common.time import utcnow
    from app.repos.auth import TeacherApplicationRepository

    stu_id = create_user("candidate", role="student", password="Passw0rd123")
    with SessionLocal() as db:
        app = TeacherApplicationRepository(db).create(stu_id, None, utcnow())
        db.commit()
        app_id = app.id

    admin_ids = [
        create_user("adm1", role="admin", password="Admin123", email="adm1@example.com"),
        create_user("adm2", role="admin", password="Admin123", email="adm2@example.com"),
    ]
    from app.common.database import SessionLocal as SL2
    from app.models.entities import User
    from app.services.auth import AuthService

    with SL2() as db:
        admins = [db.get(User, aid) for aid in admin_ids]

    barrier = threading.Barrier(2)
    outcomes: list = []

    def reviewer(a):
        barrier.wait()
        try:
            with SL2() as db:
                AuthService(db).review_teacher_application(a, app_id, "approve")
            outcomes.append("ok")
        except Exception as exc:  # noqa: BLE001
            outcomes.append(getattr(exc, "code", "error"))

    threads = [threading.Thread(target=reviewer, args=(a,)) for a in admins]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert outcomes.count("ok") == 1
    assert outcomes.count("APPLICATION_ALREADY_REVIEWED") == 1

    with SL2() as db:
        from app.models.entities import AdminAuditLog, User as U

        assert db.get(U, stu_id).role == "teacher"
        approve_logs = (
            db.query(AdminAuditLog)
            .filter(AdminAuditLog.action == "teacher_application.approve")
            .count()
        )
    assert approve_logs == 1


def test_password_not_leaked_in_responses(client) -> None:
    """TC-12：注册/登录响应不含密码；错误响应可读且不泄露哈希。"""
    r = client.post(
        "/api/v1/auth/register",
        json={"username": "priv", "email": "priv@example.com", "password": "SuperS3cret"},
    )
    assert r.status_code == 201
    text = r.text.lower()
    assert "supers3cret" not in text
    assert "argon2" not in text
    assert "password_hash" not in text

    r = client.post("/api/v1/auth/login", json={"account": "priv", "password": "Wrong123"})
    assert r.status_code == 401
    assert r.json()["message"]  # 可读中文错误
    assert "super3cret" not in r.text.lower()
