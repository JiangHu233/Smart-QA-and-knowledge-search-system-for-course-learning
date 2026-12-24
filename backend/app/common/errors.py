from __future__ import annotations

from typing import Any, NoReturn

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.common.logging import get_logger

logger = get_logger(__name__)


class AppError(Exception):
    """业务异常：由 API 层统一转换为 {code, message, details}。"""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


def not_implemented(feature: str) -> NoReturn:
    """骨架占位：模块实现后必须删除对应调用。"""
    raise AppError(
        code="NOT_IMPLEMENTED",
        message=f"{feature} 尚未实现（代码骨架占位）",
        status_code=501,
    )


def _error_response(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "message": message, "details": details or {}},
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return _error_response(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = {
            "errors": [
                {
                    "loc": ".".join(str(part) for part in item.get("loc", [])),
                    "type": item.get("type", "validation_error"),
                    "msg": item.get("msg", "参数不合法"),
                }
                for item in exc.errors()
            ]
        }
        return _error_response(422, "VALIDATION_ERROR", "请求参数校验失败", details)

    @app.exception_handler(HTTPException)
    async def handle_http_error(_: Request, exc: HTTPException) -> JSONResponse:
        code = "HTTP_ERROR" if exc.status_code >= 500 else "REQUEST_ERROR"
        message = exc.detail if isinstance(exc.detail, str) else "请求失败"
        return _error_response(exc.status_code, code, message)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "-")
        logger.exception("unhandled error request_id=%s path=%s", request_id, request.url.path)
        return _error_response(500, "INTERNAL_ERROR", "服务器内部错误，请稍后重试")
