#!/usr/bin/env python3
"""停止由 run_m1_demo.py 启动的 M1 演示环境（按端口结束进程）。

用法：python scripts/stop_m1_demo.py
"""
from __future__ import annotations

import os
import subprocess
import sys

API_PORT = int(os.environ.get("M1_API_PORT", "8000"))
WEB_PORT = int(os.environ.get("M1_WEB_PORT", "5173"))


def _run_text(cmd: list[str]) -> str:
    """运行命令并解码输出（兼容中文 Windows 的非 UTF-8 字节）。"""
    out = subprocess.run(cmd, capture_output=True).stdout
    return out.decode("utf-8", errors="ignore")


def stop_port_windows(port: int) -> int:
    # 不加 -p tcp，以同时覆盖 IPv4 与 IPv6（Vite 默认监听 [::1]）。
    out = _run_text(["netstat", "-ano"])
    pids: set[str] = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3] == "LISTENING":
            pids.add(parts[4])
    for pid in pids:
        subprocess.run(["taskkill", "/PID", pid, "/F"], check=False)
    return len(pids)


def stop_port_posix(port: int) -> int:
    out = _run_text(["lsof", "-ti", f"tcp:{port}"])
    pids = [p for p in out.split() if p]
    for pid in pids:
        subprocess.run(["kill", "-9", pid], check=False)
    return len(pids)


def main() -> int:
    for port in (API_PORT, WEB_PORT):
        if sys.platform.startswith("win"):
            n = stop_port_windows(port)
        else:
            n = stop_port_posix(port)
        print(f"[stop_m1_demo] port {port}: stopped {n} process(es)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
