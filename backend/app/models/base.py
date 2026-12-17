from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """SQLAlchemy 2.x 声明式基类。所有 ORM 表通过 Alembic 迁移管理。"""
