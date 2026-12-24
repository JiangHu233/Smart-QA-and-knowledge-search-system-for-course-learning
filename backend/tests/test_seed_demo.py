"""seed_demo 的幂等与密码处理（指南 4.3 DoD）。合成数据。

运行：pytest tests/test_seed_demo.py -q
"""
from datetime import date

import pytest
from sqlalchemy import select

import app.scripts.seed_demo as seed_demo
from app.common.security import verify_password
from app.models.entities import Course, CourseMember, SearchLog, User

PASSWORD = "Synthetic-Demo-Pass-2026"


@pytest.fixture
def demo_db(tmp_path, monkeypatch):
    from sqlalchemy.orm import sessionmaker

    from app.common import database
    from app.common.database import build_engine
    from app.models.base import Base

    engine = build_engine(f"sqlite:///{(tmp_path / 'seed.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    monkeypatch.setattr(database, "SessionLocal", factory)
    monkeypatch.setattr(database, "engine", engine)
    return factory


def _run(session, **kwargs):
    lines: list[str] = []
    ids = seed_demo.seed(session, PASSWORD, out=lines.append, today=date(2026, 12, 24), **kwargs)
    session.commit()
    return ids, "\n".join(lines)


def test_creates_accounts_courses_and_members(demo_db):
    session = demo_db()
    ids, output = _run(session)
    assert set(ids) >= {"demo_admin", "demo_teacher", "demo_assistant", "demo_student1", "demo_student2", "demo_student3", "DEMO-101", "DEMO-102"}
    roles = {name: session.get(User, user_id).role for name, user_id in ids.items() if name.startswith("demo_")}
    assert roles == {"demo_admin": "admin", "demo_teacher": "teacher", "demo_assistant": "teacher", "demo_student1": "student", "demo_student2": "student", "demo_student3": "student"}
    members = session.execute(select(Course.code, User.username, CourseMember.course_role, CourseMember.status).join(CourseMember, CourseMember.course_id == Course.id).join(User, User.id == CourseMember.user_id)).all()
    assert ("DEMO-101", "demo_teacher", "instructor", "active") in members
    assert ("DEMO-101", "demo_assistant", "assistant", "active") in members
    assert ("DEMO-102", "demo_student1", "student", "active") in members
    assert ("DEMO-102", "demo_assistant", "assistant", "active") not in members
    assert session.query(SearchLog).count() == 0  # 默认不写日志


def test_is_idempotent(demo_db):
    session = demo_db()
    first, _ = _run(session, with_sample_logs=True)
    counts = {model: session.query(model).count() for model in (User, Course, CourseMember, SearchLog)}
    second, output = _run(session, with_sample_logs=True)
    assert first == second
    assert {model: session.query(model).count() for model in (User, Course, CourseMember, SearchLog)} == counts
    assert "[新建]" not in output


def test_reactivates_left_member_without_resetting_password(demo_db):
    session = demo_db()
    ids, _ = _run(session)
    user = session.get(User, ids["demo_student1"])
    password_hash_before = user.password_hash
    member = session.scalar(select(CourseMember).where(CourseMember.course_id == ids["DEMO-101"], CourseMember.user_id == user.id))
    member.status = "left"
    session.commit()

    lines: list[str] = []
    seed_demo.seed(session, "Another-Synthetic-Pass", out=lines.append)
    session.commit()
    assert "[修正] 成员 demo_student1 → DEMO-101（student，active）" in "\n".join(lines)
    assert session.get(User, user.id).password_hash == password_hash_before  # 已有账号不重置密码
    assert session.scalar(select(CourseMember.status).where(CourseMember.course_id == ids["DEMO-101"], CourseMember.user_id == user.id)) == "active"


def test_password_is_hashed_and_never_printed(demo_db):
    session = demo_db()
    _, output = _run(session)
    assert PASSWORD not in output
    assert "argon2" not in output.lower()
    hashes = [row[0] for row in session.execute(select(User.password_hash))]
    assert PASSWORD not in hashes
    assert all(verify_password(value, PASSWORD) for value in hashes)  # Argon2id 可校验，不是明文或可逆存储


def test_missing_password_fails_without_writing(demo_db):
    session = demo_db()
    with pytest.raises(seed_demo.SeedError):
        seed_demo.seed(session, "", out=lambda _message: None)
    session.rollback()
    assert session.query(User).count() == 0


def test_existing_account_with_other_role_aborts_without_changes(demo_db):
    session = demo_db()
    session.add(User(username="demo_admin", email="demo_admin@synthetic.local", password_hash="synthetic", role="student", status="active", created_at=seed_demo.utcnow()))
    session.commit()
    lines: list[str] = []
    with pytest.raises(seed_demo.SeedError):
        seed_demo.seed(session, PASSWORD, out=lines.append)
    session.rollback()
    assert session.scalar(select(User.role).where(User.username == "demo_admin")) == "student"  # 未被提升为管理员
    assert session.query(Course).count() == 0


def test_sample_logs_are_labeled_synthetic_and_written_once(demo_db):
    session = demo_db()
    ids, _ = _run(session, with_sample_logs=True)
    queries = [row[0] for row in session.execute(select(SearchLog.query_text))]
    assert queries and all(query.startswith(seed_demo.SAMPLE_LOG_PREFIX) for query in queries)
    rows = session.execute(select(SearchLog.result_count, SearchLog.is_zero_result, SearchLog.course_id)).all()
    assert all((result_count == 0) == bool(is_zero) for result_count, is_zero, _ in rows)  # 与 M2 的日志不变量一致
    assert {course_id for _, _, course_id in rows} == {ids["DEMO-101"], ids["DEMO-102"]}
    student_names = ("demo_student1", "demo_student2", "demo_student3")
    log_users = {row[0] for row in session.execute(select(SearchLog.user_id))}
    assert log_users <= {ids[name] for name in student_names}  # 教师与助教不产生合成学生日志


def test_main_reads_password_from_env(demo_db, monkeypatch, capsys):
    monkeypatch.setenv("DEMO_PASSWORD", PASSWORD)
    assert seed_demo.main([]) == 0
    captured = capsys.readouterr()
    assert PASSWORD not in captured.out + captured.err


def test_main_without_password_exits_with_error(demo_db, monkeypatch, capsys):
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    assert seed_demo.main([]) == 2
    assert "DEMO_PASSWORD" in capsys.readouterr().err
