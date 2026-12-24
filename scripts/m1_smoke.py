#!/usr/bin/env python3
"""模块一 端到端冒烟自测（针对**正在运行**的后端服务）。

覆盖 S1 主链：注册 → 登录 → 教师申请 → 管理员审核 → 建课 →
邀请码 → 学生加入 → 成员列表 → 退出/重新批准，以及若干权限负例。

用法（先启动服务）：
    python scripts/run_m1_demo.py          # 或手工启动后端
    python scripts/m1_smoke.py             # 默认 http://localhost:8000

退出码 0 表示全部通过。
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("M1_API_BASE", "http://localhost:8000")
PREFIX = "/api/v1"
TS = str(int(time.time()))
PASS = "PASS"
FAIL = "FAIL"

results: list[tuple[bool, str]] = []


def check(ok: bool, label: str, detail: str = "") -> None:
    results.append((ok, label))
    print(f"[{PASS if ok else FAIL}] {label}{(' — ' + detail) if detail else ''}", flush=True)
    if not ok:
        raise AssertionError(label)


def bootstrap_admin() -> None:
    """直接写库确保存在一个管理员账号（注册接口只创建学生）。"""
    sys.path.insert(0, str(ROOT / "backend"))
    os.chdir(ROOT / "backend")
    os.environ.setdefault("JWT_SECRET", os.environ.get("JWT_SECRET", "dev-smoke-secret"))
    from app.common.database import SessionLocal
    from app.common.security import hash_password, normalize_email, normalize_username
    from app.models.entities import User

    with SessionLocal() as db:
        existing = db.query(User).filter(User.username == "smoke_admin").one_or_none()
        if existing is None:
            db.add(
                User(
                    username="smoke_admin",
                    email="smoke_admin@example.com",
                    password_hash=hash_password("Admin12345"),
                    role="admin",
                    status="active",
                )
            )
            db.commit()
    os.chdir(ROOT)


def main() -> int:
    with httpx.Client(base_url=BASE, timeout=15) as c:
        # /health
        r = c.get("/health")
        check(r.status_code == 200 and r.json()["status"] == "ok", "健康检查 /health")

        bootstrap_admin()
        admin_tok = _login(c, "smoke_admin", "Admin12345")
        admin_h = {"Authorization": f"Bearer {admin_tok}"}
        check(bool(admin_tok), "管理员登录")

        # 注册学生
        stu = f"smoke_stu_{TS}"
        r = c.post(f"{PREFIX}/auth/register", json={"username": stu, "email": f"{stu}@example.com", "password": "Passw0rd123"})
        check(r.status_code == 201 and r.json()["role"] == "student", "注册学生默认 student", r.text)
        # 重复用户名
        r = c.post(f"{PREFIX}/auth/register", json={"username": stu, "email": f"{stu}b@example.com", "password": "Passw0rd123"})
        check(r.status_code == 409, "重复用户名 409")
        # 弱密码
        r = c.post(f"{PREFIX}/auth/register", json={"username": f"weak{TS}", "email": f"weak{TS}@example.com", "password": "abcdefgh"})
        check(r.status_code == 422, "弱密码 422")

        stu_tok = _login(c, stu)
        stu_h = {"Authorization": f"Bearer {stu_tok}"}
        check(bool(stu_tok), "学生登录")

        # 教师申请
        r = c.post(f"{PREFIX}/teacher-applications", json={"reason": "冒烟自测"}, headers=stu_h)
        check(r.status_code == 201, "提交教师申请 201", r.text)
        app_id = r.json()["id"]
        r = c.post(f"{PREFIX}/teacher-applications", json={}, headers=stu_h)
        check(r.status_code == 409, "重复提交教师申请 409")

        # 管理员审核
        r = c.get(f"{PREFIX}/admin/teacher-applications", params={"status": "pending"}, headers=admin_h)
        check(r.status_code == 200, "管理员查看待审申请 200")
        r = c.post(f"{PREFIX}/admin/teacher-applications/{app_id}/approve", headers=admin_h)
        check(r.status_code == 200 and r.json()["status"] == "approved", "审核通过 200")
        r = c.post(f"{PREFIX}/admin/teacher-applications/{app_id}/approve", headers=admin_h)
        check(r.status_code == 409, "重复审核 409")
        r = c.get(f"{PREFIX}/auth/me", headers=stu_h)
        check(r.json()["role"] == "teacher", "通过后角色变为 teacher")

        # 建课
        r = c.post(f"{PREFIX}/courses", json={"name": "冒烟课程", "code": f"SMOKE{TS}", "description": "e2e"}, headers=stu_h)
        check(r.status_code == 201 and r.json()["my_course_role"] == "instructor", "教师建课 201（owner instructor）", r.text)
        course_id = r.json()["id"]
        # 同 owner code 唯一
        r = c.post(f"{PREFIX}/courses", json={"name": "重复", "code": f"SMOKE{TS}"}, headers=stu_h)
        check(r.status_code == 409, "同 owner 重复课程编码 409")

        # 邀请码
        r = c.post(f"{PREFIX}/courses/{course_id}/invite-codes", json={"target_role": "student"}, headers=stu_h)
        check(r.status_code == 201 and r.json()["status"] == "active", "生成学生邀请码 201")
        code = r.json()["code"]
        r = c.post(f"{PREFIX}/courses/{course_id}/invite-codes", json={"target_role": "assistant"}, headers=stu_h)
        check(r.status_code == 201, "生成助教邀请码 201")

        # 第二个学生加入
        stu2 = f"smoke_stu2_{TS}"
        c.post(f"{PREFIX}/auth/register", json={"username": stu2, "email": f"{stu2}@example.com", "password": "Passw0rd123"})
        stu2_tok = _login(c, stu2)
        stu2_h = {"Authorization": f"Bearer {stu2_tok}"}
        r = c.post(f"{PREFIX}/courses/join", json={"code": code}, headers=stu2_h)
        check(r.status_code == 200 and r.json()["already_member"] is False, "学生凭邀请码加入", r.text)
        # 再次加入幂等
        r = c.post(f"{PREFIX}/courses/join", json={"code": code}, headers=stu2_h)
        check(r.status_code == 200 and r.json()["already_member"] is True, "重复加入幂等 already_member=True")

        # 成员列表
        r = c.get(f"{PREFIX}/courses/{course_id}/members", headers=stu_h)
        unames = {m["username"] for m in r.json()["items"]}
        check(r.status_code == 200 and stu2 in unames, "成员列表包含新学生", str(unames))

        # 邀请码 used_count
        r = c.get(f"{PREFIX}/courses/{course_id}/invite-codes", headers=stu_h)
        student_codes = [x for x in r.json() if x["target_role"] == "student"]
        check(student_codes and student_codes[0]["used_count"] == 1, "used_count 计为 1")

        # 权限负例：非成员看不到课程
        outsider = f"smoke_out_{TS}"
        c.post(f"{PREFIX}/auth/register", json={"username": outsider, "email": f"{outsider}@example.com", "password": "Passw0rd123"})
        out_h = {"Authorization": f"Bearer {_login(c, outsider)}"}
        r = c.get(f"{PREFIX}/courses/{course_id}", headers=out_h)
        check(r.status_code == 403, "非成员查看课程 403")
        # 学生不能看成员管理
        r = c.get(f"{PREFIX}/courses/{course_id}/members", headers=stu2_h)
        check(r.status_code == 403, "学生查看成员列表 403")

        # 退出与重新批准
        r = c.post(f"{PREFIX}/courses/{course_id}/leave", headers=stu2_h)
        check(r.status_code == 204, "学生退出课程 204")
        r = c.post(f"{PREFIX}/courses/join", json={"code": code}, headers=stu2_h)
        check(r.status_code == 403 and r.json()["code"] == "REJOIN_NEEDS_APPROVAL", "退出后凭码重加 403 需重批")
        r = c.get(f"{PREFIX}/auth/me", headers=stu2_h)
        stu2_id = r.json()["id"]
        r = c.post(f"{PREFIX}/courses/{course_id}/members", json={"user_id": stu2_id, "course_role": "student"}, headers=stu_h)
        check(r.status_code == 201 and r.json()["status"] == "active", "教师重新批准恢复在课", r.text)
        # instructor 不可退出
        r = c.post(f"{PREFIX}/courses/{course_id}/leave", headers=stu_h)
        check(r.status_code == 409, "instructor 不可退出 409")

    passed = sum(1 for ok, _ in results if ok)
    print(f"\n==== 冒烟自测：{passed}/{len(results)} 项通过 ====")
    return 0 if passed == len(results) else 1


def _login(c: httpx.Client, account: str, password: str = "Passw0rd123") -> str:
    r = c.post(f"{PREFIX}/auth/login", json={"account": account, "password": password})
    if r.status_code != 200:
        return ""
    return r.json()["access_token"]


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"[FAIL] 冒烟自测中断：{exc}", file=sys.stderr)
        raise SystemExit(1)
