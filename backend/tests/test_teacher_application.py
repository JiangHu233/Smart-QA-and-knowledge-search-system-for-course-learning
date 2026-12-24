from __future__ import annotations

from m1_support import auth_headers, create_user, fresh_db, login  # noqa: F401

# TC-02 / API-03 / API-04 / FR-03、BR-02


def test_teacher_application_approve_flow(client) -> None:
    """TC-02：提交→重复提交 409→通过后角色=teacher→重复审核 409→审计。"""
    create_user("applier", role="student", password="Passw0rd123")
    stu_headers = auth_headers(client, "applier")
    admin = create_user("root", role="admin", password="Admin123", email="root@example.com")
    admin_headers = auth_headers(client, "root", "Admin123")

    # 提交
    r = client.post(
        "/api/v1/teacher-applications", json={"reason": "想开设课程"}, headers=stu_headers
    )
    assert r.status_code == 201, r.text
    app_id = r.json()["id"]
    assert r.json()["status"] == "pending"

    # 重复提交 -> 409
    r = client.post("/api/v1/teacher-applications", json={}, headers=stu_headers)
    assert r.status_code == 409
    assert r.json()["code"] == "TEACHER_APPLICATION_PENDING"

    # 管理员列表（按状态筛选）
    r = client.get(
        "/api/v1/admin/teacher-applications", params={"status": "pending"}, headers=admin_headers
    )
    assert r.status_code == 200
    assert any(item["id"] == app_id for item in r.json()["items"])

    # 通过 -> 同事务改角色
    r = client.post(
        f"/api/v1/admin/teacher-applications/{app_id}/approve", headers=admin_headers
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved"

    # 角色已变为 teacher
    r = client.get("/api/v1/auth/me", headers=stu_headers)
    assert r.json()["role"] == "teacher"

    # 重复审核 -> 409
    r = client.post(
        f"/api/v1/admin/teacher-applications/{app_id}/approve", headers=admin_headers
    )
    assert r.status_code == 409
    assert r.json()["code"] == "APPLICATION_ALREADY_REVIEWED"

    # 审计日志
    from app.common.database import SessionLocal
    from app.models.entities import AdminAuditLog

    with SessionLocal() as db:
        assert (
            db.query(AdminAuditLog)
            .filter(
                AdminAuditLog.actor_id == admin,
                AdminAuditLog.action == "teacher_application.approve",
                AdminAuditLog.target_id == app_id,
            )
            .count()
            == 1
        )


def test_teacher_application_reject_and_reapply(client) -> None:
    """TC-02：拒绝不改角色；被拒后可重新申请。"""
    create_user("rejecter", role="student", password="Passw0rd123")
    stu_headers = auth_headers(client, "rejecter")
    create_user("root", role="admin", password="Admin123", email="root@example.com")
    admin_headers = auth_headers(client, "root", "Admin123")

    r = client.post("/api/v1/teacher-applications", json={}, headers=stu_headers)
    app_id = r.json()["id"]

    r = client.post(
        f"/api/v1/admin/teacher-applications/{app_id}/reject", headers=admin_headers
    )
    assert r.status_code == 200
    assert r.json()["status"] == "rejected"
    # 角色不变
    assert client.get("/api/v1/auth/me", headers=stu_headers).json()["role"] == "student"

    # 被拒后可重新申请（旧申请不再 pending，部分唯一索引不阻塞）
    r = client.post("/api/v1/teacher-applications", json={}, headers=stu_headers)
    assert r.status_code == 201, r.text


def test_teacher_application_role_guard(client) -> None:
    """TC-02：仅 student 可提交；教师/助教/管理员 -> 403。"""
    create_user("t1", role="teacher", password="Passw0rd123")
    create_user("a1", role="assistant", password="Passw0rd123")
    create_user("m1root", role="admin", password="Admin123", email="m1root@example.com")
    for acct, pwd in [("t1", "Passw0rd123"), ("a1", "Passw0rd123"), ("m1root", "Admin123")]:
        r = client.post(
            "/api/v1/teacher-applications", json={}, headers=auth_headers(client, acct, pwd)
        )
        assert r.status_code == 403, acct
        assert r.json()["code"] == "TEACHER_APPLICATION_FORBIDDEN"


def test_teacher_application_admin_only_and_review_missing(client) -> None:
    """TC-02：非管理员不可审核；不存在的申请 404。"""
    create_user("stu", role="student", password="Passw0rd123")
    stu_headers = auth_headers(client, "stu")
    assert client.get("/api/v1/admin/teacher-applications", headers=stu_headers).status_code == 403

    create_user("m2root", role="admin", password="Admin123", email="m2root@example.com")
    admin_headers = auth_headers(client, "m2root", "Admin123")
    r = client.post("/api/v1/admin/teacher-applications/9999/approve", headers=admin_headers)
    assert r.status_code == 404
