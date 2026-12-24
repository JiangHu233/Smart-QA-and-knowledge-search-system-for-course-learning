from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

# ---------------------------------------------------------------------------
# M1 测试支撑：临时 SQLite 文件库 + alembic upgrade head（含表达式索引/FTS5），
# 每个测试前清空业务表，保证用例相互独立（不依赖开发者本地 data/）。
# ---------------------------------------------------------------------------

BACKEND_DIR = Path(__file__).resolve().parents[1]

# 子表在前、父表在后，满足外键（PRAGMA foreign_keys=ON）。
_TRUNCATE_ORDER = [
    "admin_audit_logs",
    "material_access_logs",
    "search_logs",
    "material_segments",
    "materials",
    "invite_codes",
    "course_members",
    "courses",
    "teacher_applications",
    "users",
]


def _alembic_config() -> Config:
    from app.common.config import get_settings

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", get_settings().sqlalchemy_url)
    return cfg


def ensure_schema() -> None:
    from app.common.database import engine

    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
        ).first()
    if exists is None:
        command.upgrade(_alembic_config(), "head")


def truncate_all() -> None:
    from app.common.database import engine

    with engine.begin() as conn:
        for table in _TRUNCATE_ORDER:
            conn.execute(text(f"DELETE FROM {table}"))


@pytest.fixture(autouse=True)
def fresh_db():
    """每个用例前保证 schema 存在且业务表为空。"""
    ensure_schema()
    truncate_all()
    yield


# -- 数据/认证辅助 -----------------------------------------------------------


def create_user(
    username: str,
    *,
    role: str = "student",
    status: str = "active",
    password: str = "Passw0rd123",
    email: str | None = None,
) -> int:
    """直接写库创建用户，返回 user_id。"""
    from app.common.database import SessionLocal
    from app.common.security import hash_password, normalize_email, normalize_username
    from app.repos.auth import UserRepository

    with SessionLocal() as db:
        repo = UserRepository(db)
        user = repo.create(
            username=normalize_username(username),
            email=normalize_email(email or f"{normalize_username(username)}@example.com"),
            password_hash=hash_password(password),
            role=role,
            status=status,
        )
        db.commit()
        return user.id


def login(client, account: str, password: str = "Passw0rd123") -> str:
    """通过 API 登录，返回 access_token。"""
    resp = client.post("/api/v1/auth/login", json={"account": account, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def auth_headers(client, account: str, password: str = "Passw0rd123") -> dict[str, str]:
    return {"Authorization": f"Bearer {login(client, account, password)}"}
