from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.common.database import check_fts5, ping_database

router = APIRouter(tags=["health"])


def _health_payload(request: Request) -> tuple[int, dict]:
    db_ok = ping_database()
    fts_ok = check_fts5() if db_ok else False
    worker = getattr(request.app.state, "worker", None)
    if worker is None:
        worker_status = "disabled"
    else:
        worker_status = "running" if worker.is_running else "stopped"

    ok = db_ok and fts_ok and worker_status in ("running", "disabled")
    return (200 if ok else 503), {
        "status": "ok" if ok else "degraded",
        "checks": {
            "database": "ok" if db_ok else "error",
            "fts5": "ok" if fts_ok else "error",
            "worker": worker_status,
        },
    }


@router.get("/health")
def health(request: Request) -> JSONResponse:
    # API-21 / NFR-09
    status_code, payload = _health_payload(request)
    return JSONResponse(status_code=status_code, content=payload)
