"""模块三测试公共工具：应用/数据库接入与合成数据构造。

【ADAPT】接入真实骨架时只需核对下方“接入点”三个导入：
  - 应用工厂、数据库初始化、令牌签发的函数名以共享骨架 tests/conftest.py 与 app/common 为准；
  - 其余代码只依赖 app/models/entities.py 的表与字段。
所有数据均为测试内生成的合成数据，不代表任何真实用户或行为。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

# ===== 接入点（ADAPT）：对应真实骨架 =====
from app.common import database
from app.common.database import build_engine
from app.common.security import create_access_token
from app.main import app as _app
from app.models.base import Base
from app.models.entities import Course, CourseMember, Material, MaterialAccessLog, SearchLog, User

TZ = ZoneInfo("Asia/Shanghai")
TZ_OFFSET = timedelta(hours=8)

EP_LOGS = "/api/v1/courses/{cid}/stats/search-logs"
EP_MATERIALS = "/api/v1/courses/{cid}/stats/materials"
EP_SEARCHES = "/api/v1/courses/{cid}/stats/searches"
EP_ACTIVITY = "/api/v1/courses/{cid}/stats/activity"
STATS_ENDPOINTS = (EP_LOGS, EP_MATERIALS, EP_SEARCHES, EP_ACTIVITY)


def today_local() -> date:
    return datetime.now(TZ).date()


def local_time(day: date, hour: int = 12, minute: int = 0, second: int = 0) -> datetime:
    """本地时刻（Asia/Shanghai）对应的无时区 UTC 时间。测试不依赖机器时区。"""
    return datetime(day.year, day.month, day.day, hour, minute, second) - TZ_OFFSET


def iso(day: date) -> str:
    return day.isoformat()


_session_factory = None


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """应用测试客户端。各测试文件通过 `from m3_stats_support import client` 引入。"""
    """每个测试一个独立的临时 SQLite 文件库（不使用内存 Mock）。"""
    url = f"sqlite:///{(tmp_path / 'stats_test.db').as_posix()}"
    engine = build_engine(url)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    # 测试代码经 database.SessionLocal 直连临时库；应用请求路径覆盖 get_db 指向同一工厂
    from app.common.deps import get_db

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    _app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(database, "SessionLocal", factory)
    monkeypatch.setattr(database, "engine", engine)
    global _session_factory
    _session_factory = factory
    test_client = TestClient(_app)
    yield test_client
    _app.dependency_overrides.pop(get_db, None)


def auth(user_id: int) -> dict[str, str]:
    role = "student"
    if _session_factory is not None:
        db = _session_factory()
        try:
            role = db.get(User, user_id).role
        finally:
            db.close()
    token, _ = create_access_token(user_id, role)
    return {"Authorization": f"Bearer {token}"}


@dataclass
class World:
    """合成数据：两门课程与一组角色账号。"""

    users: dict[str, int] = field(default_factory=dict)
    courses: dict[str, int] = field(default_factory=dict)
    materials: dict[str, int] = field(default_factory=dict)


def build_world(session: Session) -> World:
    """课程 A：teacher(instructor)、assistant、s1/s2/s3(student)、left_student(已退出)。
    课程 B：teacher_b(instructor)、sb(student)。admin 不是任何课程成员。"""
    world = World()
    roles = {
        "admin": "admin",
        "teacher": "teacher",
        "assistant": "teacher",
        "s1": "student",
        "s2": "student",
        "s3": "student",
        "left_student": "student",
        "teacher_b": "teacher",
        "sb": "student",
        "outsider": "student",
    }
    now = datetime(2026, 1, 1)
    for name, role in roles.items():
        user = User(username=name, email=f"{name}@synthetic.local", password_hash="argon2id$synthetic$not-a-real-hash", role=role, status="active", created_at=now)
        session.add(user)
        session.flush()
        world.users[name] = user.id
    for key, code in (("A", "SYN-A"), ("B", "SYN-B")):
        owner = world.users["teacher"] if key == "A" else world.users["teacher_b"]
        course = Course(code=code, name=f"合成课程 {key}", owner_id=owner, created_at=now)
        session.add(course)
        session.flush()
        world.courses[key] = course.id
    members = [
        ("A", "teacher", "instructor", "active"),
        ("A", "assistant", "assistant", "active"),
        ("A", "s1", "student", "active"),
        ("A", "s2", "student", "active"),
        ("A", "s3", "student", "active"),
        ("A", "left_student", "student", "left"),
        ("B", "teacher_b", "instructor", "active"),
        ("B", "sb", "student", "active"),
    ]
    for course_key, user_name, role, status in members:
        session.add(CourseMember(course_id=world.courses[course_key], user_id=world.users[user_name], course_role=role, status=status, joined_at=now))
    session.commit()
    return world


def add_material(session: Session, world: World, course_key: str, title: str, file_ext: str, size_bytes: int, status: str, created_at: datetime) -> int:
    material = Material(
        course_id=world.courses[course_key],
        uploaded_by=world.users["teacher"],
        title=title,
        original_filename=f"{title}.{file_ext}",
        stored_filename=f"sync-{world.courses[course_key]}-{len(world.materials) + 1}.{file_ext}",
        file_ext=file_ext,
        size_bytes=size_bytes,
        status=status,
        created_at=created_at,
    )
    session.add(material)
    session.flush()
    world.materials[title] = material.id
    return material.id


def add_search(session: Session, world: World, course_key: str, user_name: str, query: str, result_count: int, created_at: datetime, latency_ms: int = 40) -> None:
    session.add(
        SearchLog(
            course_id=world.courses[course_key],
            user_id=world.users[user_name],
            query_text=query,
            filters_json="{}",
            result_count=result_count,
            latency_ms=latency_ms,
            is_zero_result=1 if result_count == 0 else 0,
            created_at=created_at,
        )
    )


def add_access(session: Session, world: World, course_key: str, user_name: str, material_title: str, action: str, created_at: datetime) -> None:
    session.add(
        MaterialAccessLog(
            course_id=world.courses[course_key],
            material_id=world.materials[material_title],
            user_id=world.users[user_name],
            action=action,
            created_at=created_at,
        )
    )


def p95(samples: list[float]) -> float:
    """最近秩法 P95：第 ceil(0.95*n) 个最小值。"""
    ordered = sorted(samples)
    rank = max(1, -(-95 * len(ordered) // 100))
    return ordered[rank - 1]
