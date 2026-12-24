from __future__ import annotations

from m1_support import auth_headers, create_user, fresh_db, login  # noqa: F401  (fresh_db autouse)

# TC-01 / TC-03 / API-01 / API-02 / API-05 / FR-01/02/04、BR-01/02


def test_register_defaults_student_active_and_hash(client) -> None:
    """TC-01：注册成功默认 student/active；密码哈希非明文。"""
    resp = client.post(
        "/api/v1/auth/register",
        json={"username": "Alice", "email": "alice@example.com", "password": "Passw0rd123"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["role"] == "student"
    assert body["status"] == "active"
    assert "password" not in body
    assert "password_hash" not in body

    # 密码哈希非明文（Argon2id）
    from app.common.database import SessionLocal
    from app.models.entities import User

    with SessionLocal() as db:
        user = db.query(User).filter(User.username == "alice").one()
        assert user.password_hash != "Passw0rd123"
        assert user.password_hash.startswith("$argon2")


def test_register_duplicate_username_and_email(client) -> None:
    """TC-01：重复用户名/邮箱返回 409，且大小写不敏感。"""
    client.post(
        "/api/v1/auth/register",
        json={"username": "Bob", "email": "bob@example.com", "password": "Passw0rd123"},
    )
    # 相同用户名（不同邮箱）
    r = client.post(
        "/api/v1/auth/register",
        json={"username": "bob", "email": "bob2@example.com", "password": "Passw0rd123"},
    )
    assert r.status_code == 409
    assert r.json()["code"] == "USERNAME_EXISTS"
    # 相同邮箱（不同用户名）
    r = client.post(
        "/api/v1/auth/register",
        json={"username": "bobby", "email": "BOB@example.com", "password": "Passw0rd123"},
    )
    assert r.status_code == 409
    assert r.json()["code"] == "EMAIL_EXISTS"


def test_register_weak_password_rejected(client) -> None:
    """TC-01：弱密码（仅字母或仅数字）被拒绝。"""
    for i, weak in enumerate(["onlyletters", "12345678"]):
        r = client.post(
            "/api/v1/auth/register",
            json={
                "username": f"weakuser{i}",
                "email": f"weak{i}@example.com",
                "password": weak,
            },
        )
        assert r.status_code == 422, weak
        assert r.json()["code"] == "WEAK_PASSWORD"


def test_login_by_username_and_email_uniform_failure(client) -> None:
    """TC-03：用户名或邮箱均可登录；失败统一 401 AUTH_INVALID_CREDENTIALS。"""
    create_user("dave", role="student", password="Passw0rd123", email="dave@example.com")

    ok_u = client.post(
        "/api/v1/auth/login", json={"account": "dave", "password": "Passw0rd123"}
    )
    assert ok_u.status_code == 200
    ok_e = client.post(
        "/api/v1/auth/login", json={"account": "dave@example.com", "password": "Passw0rd123"}
    )
    assert ok_e.status_code == 200

    for bad in [
        {"account": "dave", "password": "WrongPass123"},
        {"account": "nobody", "password": "Passw0rd123"},
        {"account": "dave@example.com", "password": "WrongPass123"},
    ]:
        r = client.post("/api/v1/auth/login", json=bad)
        assert r.status_code == 401, bad
        assert r.json()["code"] == "AUTH_INVALID_CREDENTIALS"

    # 空密码属于参数校验（schema 层 min_length=1），与凭证错误口径区分
    r = client.post("/api/v1/auth/login", json={"account": "dave", "password": ""})
    assert r.status_code == 422


def test_token_required_and_disabled_user_rejected(client) -> None:
    """TC-03：缺 token / 伪造 token / 禁用用户均 401。"""
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": "Bearer fake.token"}).status_code
        == 401
    )

    uid = create_user("erin", role="student", password="Passw0rd123")
    token = login(client, "erin", "Passw0rd123")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200

    # 管理员禁用后，已签发令牌立即失效（BR-01）
    admin_id = create_user("adm", role="admin", password="Admin123", email="adm@example.com")
    admin_headers = {"Authorization": f"Bearer {login(client, 'adm', 'Admin123')}"}
    r = client.patch(
        f"/api/v1/admin/users/{uid}",
        json={"status": "disabled"},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code
        == 401
    )


def test_admin_user_management_flow(client) -> None:
    """TC-03：管理员创建/搜索/改角色/禁用；写审计日志。"""
    adm = create_user("root", role="admin", password="Admin123", email="root@example.com")
    admin_headers = {"Authorization": f"Bearer {login(client, 'root', 'Admin123')}"}

    # 创建助教账号
    r = client.post(
        "/api/v1/admin/users",
        json={
            "username": "ta1",
            "email": "ta1@example.com",
            "password": "TaPass123",
            "role": "assistant",
        },
        headers=admin_headers,
    )
    assert r.status_code == 201, r.text
    ta1 = r.json()
    assert ta1["role"] == "assistant"

    # 搜索
    r = client.get("/api/v1/admin/users", params={"q": "ta1"}, headers=admin_headers)
    assert r.status_code == 200
    assert any(item["username"] == "ta1" for item in r.json()["items"])

    # 调整角色
    r = client.patch(
        f"/api/v1/admin/users/{ta1['id']}",
        json={"role": "teacher"},
        headers=admin_headers,
    )
    assert r.status_code == 200
    assert r.json()["role"] == "teacher"

    # 非管理员不可访问用户管理
    stu = create_user("stud", role="student", password="Passw0rd123")
    stu_headers = {"Authorization": f"Bearer {login(client, 'stud', 'Passw0rd123')}"}
    assert client.get("/api/v1/admin/users", headers=stu_headers).status_code == 403
    assert client.post(
        "/api/v1/admin/users",
        json={"username": "x", "email": "x@example.com", "password": "Passw0rd123"},
        headers=stu_headers,
    ).status_code == 403

    # 审计日志存在
    from app.common.database import SessionLocal
    from app.models.entities import AdminAuditLog

    with SessionLocal() as db:
        actions = {
            row.action
            for row in db.query(AdminAuditLog).filter(AdminAuditLog.actor_id == adm).all()
        }
    assert "user.create" in actions
    assert "user.update" in actions


def test_admin_last_admin_and_self_disable_protection(client) -> None:
    """TC-03：不能禁用自己 / 不能移除最后一个 active 管理员。"""
    root = create_user("root", role="admin", password="Admin123", email="root@example.com")
    admin_headers = {"Authorization": f"Bearer {login(client, 'root', 'Admin123')}"}

    # 禁用自己 -> 409
    r = client.patch(
        f"/api/v1/admin/users/{root}", json={"status": "disabled"}, headers=admin_headers
    )
    assert r.status_code == 409
    assert r.json()["code"] == "CANNOT_DISABLE_SELF"

    # 唯一管理员降级 -> 409
    r = client.patch(
        f"/api/v1/admin/users/{root}", json={"role": "teacher"}, headers=admin_headers
    )
    assert r.status_code == 409
    assert r.json()["code"] == "LAST_ADMIN_PROTECTED"

    # 存在第二个管理员后可以降级第一个
    create_user("root2", role="admin", password="Admin123", email="root2@example.com")
    r = client.patch(
        f"/api/v1/admin/users/{root}", json={"role": "teacher"}, headers=admin_headers
    )
    assert r.status_code == 200
    assert r.json()["role"] == "teacher"
