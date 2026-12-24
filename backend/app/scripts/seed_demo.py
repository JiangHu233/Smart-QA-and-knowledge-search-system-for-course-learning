"""演示数据脚本（M3）。创建合成的演示账号与示例课程，不含任何真实业务数据。

用法（先执行数据库迁移 alembic upgrade head）：
    DEMO_PASSWORD='******' python -m app.scripts.seed_demo
    DEMO_PASSWORD='******' python -m app.scripts.seed_demo --with-sample-logs   # 追加合成的检索日志，用于看板演示

规则：
- 幂等：账号、课程、成员关系已存在且正确时跳过；成员已退出或角色不符时纠正为演示设定；不重复建账号。
- 密码只从环境变量 DEMO_PASSWORD 或 --password 参数读取（参数会留在 shell 历史里，优先用环境变量）；
  未提供时报错退出。没有默认密码，不打印密码或密码哈希。
- 若同名账号已存在但平台角色与演示设定不符，脚本中止且不修改任何数据（避免改动真实账号的权限）。
- 不创建资料记录；资料需登录后按正常上传流程产生（由 M2 的 Worker 解析）。
"""
import argparse
import os
import random
import sys
from datetime import datetime, time, timedelta, timezone
from typing import Any, Callable
from zoneinfo import ZoneInfo

from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from app.common.config import get_settings
from app.common.security import hash_password
from app.common.time import utcnow
from app.models.entities import Course, CourseMember, SearchLog, User

# (用户名, 平台角色)。用户名统一小写。
DEMO_ACCOUNTS: list[tuple[str, str]] = [
    ("demo_admin", "admin"),
    ("demo_teacher", "teacher"),
    ("demo_assistant", "teacher"),
    ("demo_student1", "student"),
    ("demo_student2", "student"),
    ("demo_student3", "student"),
]

# (课程代码, 课程名称, 教师用户名, {成员用户名: 课程角色})
DEMO_COURSES: list[tuple[str, str, str, dict[str, str]]] = [
    (
        "DEMO-101",
        "演示课程：计算机导论（合成数据）",
        "demo_teacher",
        {"demo_assistant": "assistant", "demo_student1": "student", "demo_student2": "student", "demo_student3": "student"},
    ),
    ("DEMO-102", "演示课程：高等数学（合成数据）", "demo_teacher", {"demo_student1": "student"}),
]

# 合成检索词及其在 30 天内的出现次数与“零结果”比例（分母为 10）。检索词统一带前缀，便于识别为合成数据。
SAMPLE_QUERIES: list[tuple[str, int, int]] = [
    ("【合成演示】线性代数", 24, 0),
    ("【合成演示】神经网络", 18, 0),
    ("【合成演示】课程大纲", 15, 1),
    ("【合成演示】梯度下降", 12, 2),
    ("【合成演示】作业截止时间", 9, 5),
    ("【合成演示】往年试题", 7, 7),
    ("【合成演示】实验室开放时间", 5, 9),
]
SAMPLE_LOG_PREFIX = "【合成演示】"
SAMPLE_LOG_DAYS = 30
SAMPLE_LOG_SEED = 20261224


class SeedError(Exception):
    """演示数据无法安全写入。"""


def _say(out: Callable[[str], None], message: str) -> None:
    out(message)


def _ensure_users(session: Session, password: str, out: Callable[[str], None]) -> dict[str, int]:
    ids: dict[str, int] = {}
    password_hash: str | None = None
    for username, role in DEMO_ACCOUNTS:
        user = session.scalar(select(User).where(User.username == username))
        if user is None:
            if password_hash is None:  # 只在确实需要建账号时计算一次 Argon2id 哈希
                password_hash = hash_password(password)
            user = User(username=username, email=f"{username}@demo.local", password_hash=password_hash, role=role, status="active", created_at=utcnow())
            session.add(user)
            session.flush()
            _say(out, f"[新建] 账号 {username}（平台角色：{role}）")
        elif user.role != role:
            raise SeedError(
                f"账号 {username} 已存在，平台角色为 {user.role}，与演示设定的 {role} 不一致。"
                "为避免改动已有账号的权限，脚本已中止，未写入任何数据。"
            )
        else:
            _say(out, f"[跳过] 账号 {username} 已存在（不重置密码）")
        ids[username] = user.id
    return ids


def _ensure_courses(session: Session, user_ids: dict[str, int], out: Callable[[str], None]) -> dict[str, int]:
    ids: dict[str, int] = {}
    for code, name, owner_name, _members in DEMO_COURSES:
        course = session.scalar(select(Course).where(Course.code == code))
        if course is None:
            course = Course(code=code, name=name, owner_id=user_ids[owner_name], created_at=utcnow())
            session.add(course)
            session.flush()
            _say(out, f"[新建] 课程 {code} {name}")
        else:
            _say(out, f"[跳过] 课程 {code} 已存在")
        ids[code] = course.id
    return ids


def _ensure_members(session: Session, user_ids: dict[str, int], course_ids: dict[str, int], out: Callable[[str], None]) -> None:
    for code, _name, owner_name, members in DEMO_COURSES:
        expected = {owner_name: "instructor", **members}
        course_id = course_ids[code]
        for username, role in expected.items():
            user_id = user_ids[username]
            member = session.scalar(
                select(CourseMember).where(CourseMember.course_id == course_id, CourseMember.user_id == user_id)
            )
            if member is None:
                session.add(CourseMember(course_id=course_id, user_id=user_id, course_role=role, status="active", joined_at=utcnow()))
                _say(out, f"[新建] 成员 {username} → {code}（{role}）")
            elif member.course_role != role or member.status != "active":
                member.course_role = role
                member.status = "active"
                _say(out, f"[修正] 成员 {username} → {code}（{role}，active）")
            else:
                _say(out, f"[跳过] 成员 {username} → {code} 已是 {role}")
        session.flush()


def _ensure_sample_logs(session: Session, user_ids: dict[str, int], course_ids: dict[str, int], out: Callable[[str], None], today=None) -> None:
    """为演示课程追加合成的检索日志（BR-11 的看板演示用）。已写过则跳过，可重复执行。"""
    tz = ZoneInfo(get_settings().app_timezone)
    rng = random.Random(SAMPLE_LOG_SEED)
    rows: list[dict[str, Any]] = []
    for code, _name, owner_name, members in DEMO_COURSES:
        course_id = course_ids[code]
        existing = session.scalar(
            select(SearchLog.id).where(SearchLog.course_id == course_id, SearchLog.query_text.like(f"{SAMPLE_LOG_PREFIX}%")).limit(1)
        )
        if existing is not None:
            _say(out, f"[跳过] 课程 {code} 的合成检索日志已存在")
            continue
        student_ids = [user_ids[name] for name, role in members.items() if role == "student"]  # 助教不计入学生日志
        base = today or datetime.now(tz).date()
        before = len(rows)
        for query, times, zero_ratio in SAMPLE_QUERIES:
            for _ in range(times):
                day = base - timedelta(days=rng.randint(0, SAMPLE_LOG_DAYS - 1))
                moment = datetime.combine(day, time(rng.randint(8, 21), rng.randint(0, 59), rng.randint(0, 59)), tzinfo=tz)
                result_count = 0 if rng.randrange(10) < zero_ratio else rng.randint(1, 40)
                rows.append(
                    {
                        "course_id": course_id,
                        "user_id": rng.choice(student_ids),
                        "query_text": query,
                        "filters_json": "{}",
                        "result_count": result_count,
                        "latency_ms": rng.randint(8, 320),
                        "is_zero_result": 1 if result_count == 0 else 0,
                        "created_at": moment.astimezone(timezone.utc).replace(tzinfo=None),
                    }
                )
        _say(out, f"[新建] 课程 {code} 的合成检索日志 {len(rows) - before} 条")
    if rows:
        session.execute(insert(SearchLog), rows)


def seed(session: Session, password: str, *, with_sample_logs: bool = False, today=None, out: Callable[[str], None] = print) -> dict[str, int]:
    """执行 seeding；由调用方负责 commit / rollback。返回 {用户名: id, 课程代码: id}。"""
    if not password:
        raise SeedError("未提供演示账号密码：请设置环境变量 DEMO_PASSWORD 后重试")
    user_ids = _ensure_users(session, password, out)
    course_ids = _ensure_courses(session, user_ids, out)
    _ensure_members(session, user_ids, course_ids, out)
    if with_sample_logs:
        _ensure_sample_logs(session, user_ids, course_ids, out, today)
    return {**user_ids, **course_ids}


def main(argv: list[str] | None = None) -> int:
    from app.common.database import SessionLocal  # 延迟导入：便于测试注入会话

    parser = argparse.ArgumentParser(description="创建合成演示账号与示例课程（幂等）")
    parser.add_argument("--password", metavar="PWD", help="演示账号密码（建议改用环境变量 DEMO_PASSWORD）")
    parser.add_argument("--with-sample-logs", action="store_true", help="追加合成检索日志用于看板演示")
    args = parser.parse_args(argv)
    password = os.environ.get("DEMO_PASSWORD") or args.password

    try:
        session = SessionLocal()
        try:
            seed(session, password, with_sample_logs=args.with_sample_logs)
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
    except SeedError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    print("演示数据准备完成（全部为合成数据）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
