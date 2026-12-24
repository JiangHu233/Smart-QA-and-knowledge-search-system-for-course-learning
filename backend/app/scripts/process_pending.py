from __future__ import annotations

import argparse

from app.common.database import SessionLocal
from app.services.parsing import ParsingService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="手动处理待解析资料（测试/运维）")
    parser.add_argument("--once", action="store_true", help="只处理一条")
    parser.add_argument("--max", type=int, default=100, help="最多处理条数")
    return parser


def main() -> None:
    """WORKER_ENABLED=false 的测试/手动处理入口；只输出处理条数，不输出文件内容。"""
    args = build_parser().parse_args()
    limit = 1 if args.once else max(args.max, 0)

    processed = 0
    db = SessionLocal()
    try:
        service = ParsingService(db)
        while processed < limit and service.process_next_pending():
            processed += 1
    finally:
        db.close()
    print(f"已处理 {processed} 条资料")


if __name__ == "__main__":
    main()
