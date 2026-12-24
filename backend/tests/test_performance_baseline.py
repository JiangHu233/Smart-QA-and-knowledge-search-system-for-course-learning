"""TC-15 / NFR-01：演示规模合成数据集下的看板性能基准。

运行：pytest tests/test_performance_baseline.py -q -s
报告：设置环境变量 M3_PERF_REPORT=/路径/report.json 可把结果写入文件，归档到 evidence/S4/。

数据集为脚本生成的合成数据（UQ-10 口径）：
  200 用户 / 20 课程 / 300 资料 / 50,000 条日志（检索 30,000 + 资料访问 20,000）。
判定：4 个统计接口 P95 均 ≤ 2 秒（看板指标）。不达标时测试失败，按指南 4.2 第 8 步处理，
不得放宽指标冒充通过。
"""
import json
import os
import random
import time
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import insert

from app.models.entities import Course, CourseMember, Material, MaterialAccessLog, SearchLog, User
from m3_stats_support import (
    STATS_ENDPOINTS,
    auth,
    p95,
    client,  # noqa: F401
    today_local,
)

SCALE = {"users": 200, "courses": 20, "materials": 300, "search_logs": 30_000, "access_logs": 20_000}
P95_LIMIT_SECONDS = 2.0
WARMUP_ROUNDS = 2
SAMPLE_ROUNDS = 20


@pytest.fixture
def perf_client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker

    import m3_stats_support
    from app.common import database
    from app.common.database import build_engine
    from app.models.base import Base

    engine = build_engine(f"sqlite:///{(tmp_path / 'perf.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    monkeypatch.setattr(database, "SessionLocal", factory)
    monkeypatch.setattr(database, "engine", engine)
    m3_stats_support._session_factory = factory

    from app.common.deps import get_db
    from app.main import app

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    _build_dataset(factory())
    client = TestClient(app)
    yield client
    app.dependency_overrides.pop(get_db, None)


def _build_dataset(session) -> None:
    """全部为合成数据：用户名、课程名、检索词均由序号生成。"""
    rng = random.Random(20261224)
    now = today_local()
    teachers = [User(username=f"perf_teacher_{i:02d}", email=f"perf_teacher_{i:02d}@synthetic.local", password_hash="synthetic", role="teacher", status="active", created_at=now) for i in range(SCALE["courses"])]
    students = [User(username=f"perf_student_{i:03d}", email=f"perf_student_{i:03d}@synthetic.local", password_hash="synthetic", role="student", status="active", created_at=now) for i in range(SCALE["users"] - SCALE["courses"])]
    session.add_all(teachers + students)
    session.flush()

    students_per_course = len(students) // len(teachers)
    materials_per_course = SCALE["materials"] // len(teachers)
    courses: list[Course] = []
    members = []
    materials = []
    for index, teacher in enumerate(teachers):
        course = Course(code=f"PERF-{index:02d}", name=f"合成课程 {index:02d}", owner_id=teacher.id, created_at=now)
        session.add(course)
        session.flush()
        courses.append(course)
        members.append({"course_id": course.id, "user_id": teacher.id, "course_role": "instructor", "status": "active", "joined_at": now})
        for student in students[index * students_per_course:(index + 1) * students_per_course]:
            members.append({"course_id": course.id, "user_id": student.id, "course_role": "student", "status": "active", "joined_at": now})
        for number in range(materials_per_course):
            materials.append(
                {
                    "course_id": course.id,
                    "uploaded_by": teacher.id,
                    "title": f"合成资料 {index:02d}-{number:02d}",
                    "original_filename": f"合成资料 {index:02d}-{number:02d}.pdf",
                    "stored_filename": f"perf-{index:02d}-{number:02d}.pdf",
                    "file_ext": rng.choice(["pdf", "docx", "txt", "md"]),
                    "size_bytes": rng.randint(1024, 5_000_000),
                    "status": "available",
                    "created_at": now - timedelta(days=rng.randint(0, 89)),
                }
            )
    session.execute(insert(CourseMember), members)
    session.execute(insert(Material), materials)

    # 检索词取自 300 个合成词，按平方分布制造少量高频词与大量长尾词。
    vocabulary = [f"合成检索词{number:03d}" for number in range(300)]
    student_ids_by_course = {course.id: [row["user_id"] for row in members if row["course_id"] == course.id and row["course_role"] == "student"] for course in courses}
    material_ids_by_course = {course.id: [] for course in courses}
    for material in session.execute(Material.__table__.select()).mappings():
        material_ids_by_course[material["course_id"]].append(material["id"])

    def random_time():
        return datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=rng.randint(0, 60 * 24 * 3600))

    search_rows = []
    for number in range(SCALE["search_logs"]):
        course = courses[number % len(courses)]
        word = vocabulary[int(len(vocabulary) * rng.random() ** 2)]
        result_count = 0 if rng.random() < 0.1 else rng.randint(1, 50)
        search_rows.append(
            {
                "course_id": course.id,
                "user_id": rng.choice(student_ids_by_course[course.id]),
                "query_text": word,
                "filters_json": "{}",
                "result_count": result_count,
                "latency_ms": rng.randint(5, 400),
                "is_zero_result": 1 if result_count == 0 else 0,  # 不变量：is_zero_result == (result_count == 0)
                "created_at": random_time(),
            }
        )
    access_rows = []
    for number in range(SCALE["access_logs"]):
        course = courses[number % len(courses)]
        access_rows.append(
            {
                "course_id": course.id,
                "material_id": rng.choice(material_ids_by_course[course.id]),
                "user_id": rng.choice(student_ids_by_course[course.id]),
                "action": "view" if number % 3 else "download",
                "created_at": random_time(),
            }
        )
    for table, rows in ((SearchLog, search_rows), (MaterialAccessLog, access_rows)):
        for start in range(0, len(rows), 5_000):
            session.execute(insert(table), rows[start:start + 5_000])
    session.commit()


@pytest.mark.skipif(os.environ.get("M3_SKIP_PERF") == "1", reason="设置 M3_SKIP_PERF=1 可跳过性能基准")
def test_dashboard_p95_under_demo_scale(perf_client):
    from app.common import database

    session = database.SessionLocal()
    try:
        teacher = session.query(User).filter(User.username == "perf_teacher_00").one()
        course = session.query(Course).filter(Course.code == "PERF-00").one()
        counts = {
            "search_logs": session.query(SearchLog).count(),
            "material_access_logs": session.query(MaterialAccessLog).count(),
            "materials": session.query(Material).count(),
            "courses": session.query(Course).count(),
            "users": session.query(User).count(),
        }
    finally:
        session.close()
    assert counts == {"search_logs": 30_000, "material_access_logs": 20_000, "materials": 300, "courses": 20, "users": 200}

    results = {}
    headers = auth(teacher.id)
    for template in STATS_ENDPOINTS:
        path = template.format(cid=course.id)
        for _ in range(WARMUP_ROUNDS):
            assert perf_client.get(path, headers=headers).status_code == 200
        samples = []
        for _ in range(SAMPLE_ROUNDS):
            started = time.perf_counter()
            response = perf_client.get(path, headers=headers)
            samples.append(time.perf_counter() - started)
            assert response.status_code == 200, response.text
        results[template] = {"p50_ms": round(sorted(samples)[len(samples) // 2] * 1000, 1), "p95_ms": round(p95(samples) * 1000, 1)}

    print("\nTC-15 看板基准（合成数据）：")
    print(json.dumps({"scale": counts | {"logs": counts["search_logs"] + counts["material_access_logs"]}, "concurrency": 1, "samples": SAMPLE_ROUNDS, "results": results}, ensure_ascii=False, indent=2))
    report_path = os.environ.get("M3_PERF_REPORT")
    if report_path:
        with open(report_path, "w", encoding="utf-8") as handle:
            json.dump({"dataset": "synthetic", "scale": SCALE, "concurrency": 1, "samples": SAMPLE_ROUNDS, "results": results}, handle, ensure_ascii=False, indent=2)

    slow = {path: value["p95_ms"] for path, value in results.items() if value["p95_ms"] > P95_LIMIT_SECONDS * 1000}
    assert not slow, f"看板 P95 超过 {P95_LIMIT_SECONDS:.0f} 秒：{slow}"
