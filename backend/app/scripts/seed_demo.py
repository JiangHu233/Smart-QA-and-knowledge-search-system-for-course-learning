from __future__ import annotations

import argparse

from app.common.errors import not_implemented


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="创建演示账号/课程（幂等）")
    parser.add_argument("--admin-username", default="admin")
    parser.add_argument("--teacher-username", default="teacher")
    parser.add_argument("--assistant-username", default="assistant")
    parser.add_argument("--student-username", default="student")
    parser.add_argument(
        "--password",
        default=None,
        help="演示账号初始密码；未传入时从 DEMO_PASSWORD 环境变量读取，禁止写死在代码/文档",
    )
    return parser


def main() -> None:
    """TODO(M3)：幂等创建 admin/teacher/assistant/student 与示例课程/成员，密码只从参数或环境读取且不打印。"""
    _ = build_parser().parse_args()
    not_implemented("M3 seed_demo")


if __name__ == "__main__":
    main()
