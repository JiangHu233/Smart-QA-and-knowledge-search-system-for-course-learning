from __future__ import annotations

import argparse

from app.common.errors import not_implemented


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="手动处理待解析资料（测试/运维）")
    parser.add_argument("--once", action="store_true", help="只处理一条")
    parser.add_argument("--max", type=int, default=100, help="最多处理条数")
    return parser


def main() -> None:
    """TODO(M2)：按 --once/--max 调用 ParsingService.process_next_pending()，输出处理条数（不输出文件内容）。"""
    _ = build_parser().parse_args()
    not_implemented("M2 process_pending")


if __name__ == "__main__":
    main()
