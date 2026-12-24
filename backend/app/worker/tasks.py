from __future__ import annotations

from app.common.database import SessionLocal
from app.services.parsing import ParsingService


def process_next_pending() -> bool:
    """Worker 循环入口：独立 Session 调用 ParsingService（NFR-04）。

    返回 True 表示领取到任务（处理完成或放弃），循环可立即继续轮询；
    返回 False 表示当前没有待处理任务。
    """
    db = SessionLocal()
    try:
        return ParsingService(db).process_next_pending()
    finally:
        db.close()
