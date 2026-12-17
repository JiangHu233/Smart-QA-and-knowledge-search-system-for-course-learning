from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

from fastapi import Query

from app.common.config import get_settings
from app.common.errors import AppError

T = TypeVar("T")


@dataclass(frozen=True)
class PageParams:
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


@dataclass
class PageResult(Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


def pagination_params(
    page: int = Query(default=1, ge=1),
    page_size: int | None = Query(default=None, ge=1),
) -> PageParams:
    settings = get_settings()
    size = page_size if page_size is not None else settings.search_page_size_default
    if size > settings.search_page_size_max:
        raise AppError(
            "VALIDATION_ERROR",
            f"page_size 不能超过 {settings.search_page_size_max}",
            422,
            {"max_page_size": settings.search_page_size_max},
        )
    return PageParams(page=page, page_size=size)
