from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.router import api_router
from app.common.config import get_settings, validate_runtime_settings
from app.common.database import check_fts5
from app.common.errors import register_exception_handlers
from app.common.logging import RequestIdLogMiddleware, configure_logging, get_logger
from app.worker.runner import start_worker, stop_worker

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging()
    validate_runtime_settings(settings)
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.materials_dir.mkdir(parents=True, exist_ok=True)

    if not check_fts5():
        raise RuntimeError("当前 SQLite 不支持 FTS5，服务拒绝启动（ADR-03/04）。")

    app.state.worker = start_worker() if settings.worker_enabled else None
    logger.info("服务启动完成 env=%s worker=%s", settings.app_env, settings.worker_enabled)
    try:
        yield
    finally:
        stop_worker(getattr(app.state, "worker", None))
        logger.info("服务已停止")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="面向课程学习的智能问答与知识检索系统",
        version="0.1.0",
        description="第一版：课程资料管理与关键词检索 + 学习统计看板（智能问答仅预留边界）",
        lifespan=lifespan,
    )

    app.add_middleware(RequestIdLogMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    # API-21：/health（根路径）与 /api/v1/health 均可用
    app.include_router(health_router)
    app.include_router(api_router, prefix=settings.api_prefix)

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {"name": settings.app_name, "docs": "/docs", "health": "/health"}

    return app


app = create_app()
