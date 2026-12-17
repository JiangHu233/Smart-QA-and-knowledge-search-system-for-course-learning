from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import sessionmaker

from app.common.config import get_settings

settings = get_settings()


def _is_sqlite_url(url: str) -> bool:
    return url.startswith("sqlite")


def build_engine(database_url: str | None = None) -> Engine:
    url = database_url or settings.sqlalchemy_url
    connect_args: dict = {}
    if _is_sqlite_url(url):
        connect_args["check_same_thread"] = False
        if ":memory:" not in url:
            db_path = url.removeprefix("sqlite:///")
            if db_path and not db_path.startswith("file:"):
                Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
    )

    if _is_sqlite_url(url):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.close()

    return engine


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def ping_database(bind: Engine = engine) -> bool:
    try:
        with bind.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def check_fts5(bind: Engine = engine) -> bool:
    """检查当前 SQLite 构建是否支持 FTS5；启动失败时由调用方明确报错。"""
    try:
        with bind.begin() as conn:
            conn.exec_driver_sql("CREATE VIRTUAL TABLE temp._fts5_probe USING fts5(x)")
            conn.exec_driver_sql("DROP TABLE temp._fts5_probe")
        return True
    except Exception:
        return False
