#!/usr/bin/env python3
"""模块一（账号、课程与权限域）独立开发/演示启动器。

用途：在模块二、模块三尚未合并时，单独把 M1 的后端与前端跑起来，
用于演示链与页面交互的自测（登录 → 建课 → 邀请码 → 加入 → 成员；
教师申请 → 管理员审核）。

它会：
  1. 若 backend/.env 不存在，则生成一个随机 JWT_SECRET 的开发配置；
  2. 在 backend 下执行 `alembic upgrade head`（首次建表）；
  3. 启动后端 uvicorn（:8000）；
  4. 启动前端 Vite 开发服务器（:5173，已代理 /api → :8000）；
  5. Ctrl+C 时同时停止两个子进程。

运行：在仓库根目录 `python scripts/run_m1_demo.py`
（Windows 也可用 backend/.venv 里的解释器：`backend/.venv/Scripts/python.exe scripts/run_m1_demo.py`）
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
BACKEND_ENV = BACKEND / ".env"
API_PORT = int(os.environ.get("M1_API_PORT", "8000"))
WEB_PORT = int(os.environ.get("M1_WEB_PORT", "5173"))

DEV_ENV_TEMPLATE = """APP_ENV=development
DATA_DIR=./data
DATABASE_URL=
JWT_SECRET={secret}
ACCESS_TOKEN_EXPIRE_MINUTES=1440
MAX_QUERY_LENGTH=200
WORKER_ENABLED=true
WORKER_POLL_INTERVAL_SECONDS=2
PARSE_TIMEOUT_SECONDS=60
DEFAULT_STATS_DAYS=30
MAX_STATS_DAYS=90
APP_TIMEZONE=Asia/Shanghai
SEARCH_PAGE_SIZE_DEFAULT=20
SEARCH_PAGE_SIZE_MAX=100
CORS_ORIGINS=http://localhost:{web_port}
"""


def log(msg: str) -> None:
    print(f"[run_m1_demo] {msg}", flush=True)


def backend_python() -> str:
    """优先使用 backend/.venv 的解释器。"""
    for candidate in (
        BACKEND / ".venv" / "Scripts" / "python.exe",  # Windows
        BACKEND / ".venv" / "bin" / "python",  # macOS/Linux
    ):
        if candidate.exists():
            return str(candidate)
    return sys.executable


def ensure_env() -> None:
    if BACKEND_ENV.exists():
        log("已存在 backend/.env，跳过生成")
        return
    import secrets

    BACKEND_ENV.write_text(DEV_ENV_TEMPLATE.format(secret=secrets.token_urlsafe(48), web_port=WEB_PORT), encoding="utf-8")
    log("已生成 backend/.env（含随机 JWT_SECRET，仅用于本地开发）")


def run_migrations(py: str) -> None:
    log("执行数据库迁移 alembic upgrade head ...")
    # Alembic 的引擎不会自动创建 data 目录，先确保其存在
    (BACKEND / "data").mkdir(parents=True, exist_ok=True)
    subprocess.run([py, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True)


def start_backend(py: str) -> subprocess.Popen:
    log(f"启动后端 uvicorn :{API_PORT} ...")
    return subprocess.Popen(
        [py, "-m", "uvicorn", "app.main:app", "--port", str(API_PORT)],
        cwd=BACKEND,
    )


def start_frontend() -> subprocess.Popen:
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if npm is None:
        raise RuntimeError("未找到 npm，请先安装 Node.js 并执行 frontend 的 npm install。")
    log(f"启动前端 Vite :{WEB_PORT} ...")
    return subprocess.Popen([npm, "run", "dev", "--", "--port", str(WEB_PORT)], cwd=FRONTEND)


def main() -> int:
    py = backend_python()
    log(f"使用解释器：{py}")
    ensure_env()
    run_migrations(py)

    backend_proc = start_backend(py)
    processes = [backend_proc]
    try:
        time.sleep(2)
        processes.append(start_frontend())
    except Exception:
        backend_proc.terminate()
        raise

    print(
        "\n================ 模块一 演示环境已启动 ================\n"
        f"  前端页面： http://localhost:{WEB_PORT}\n"
        f"  后端接口文档： http://localhost:{API_PORT}/docs\n"
        f"  健康检查： http://localhost:{API_PORT}/health\n"
        "  首次使用请先注册学生账号，或用管理员账号登录。\n"
        "  提示：模块二/模块三接口尚未合并，点击“资料/检索/看板”入口会返回 501，属预期。\n"
        "  按 Ctrl+C 停止。\n"
        "======================================================\n",
        flush=True,
    )

    stop = {"flag": False}

    def handle(_sig, _frm):
        stop["flag"] = True

    signal.signal(signal.SIGINT, handle)
    try:
        while not stop["flag"]:
            if all(p.poll() is not None for p in processes):
                break
            time.sleep(1)
    finally:
        log("正在停止子进程 ...")
        for p in processes:
            if p.poll() is None:
                p.terminate()
        for p in processes:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
        log("已停止。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
