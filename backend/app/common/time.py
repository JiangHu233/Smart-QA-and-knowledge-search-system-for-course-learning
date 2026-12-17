from __future__ import annotations

from datetime import datetime, timezone


def utcnow() -> datetime:
    """统一使用“无时区信息的 UTC 时间”写入 SQLite，避免 SQLite 丢失 tzinfo。

    展示层/看板按 APP_TIMEZONE（默认 Asia/Shanghai）换算自然日边界。
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)
