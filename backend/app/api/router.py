from __future__ import annotations

from fastapi import APIRouter

from app.api import admin, auth, courses, health, materials, qa, search, stats

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(admin.router)
api_router.include_router(courses.router)
api_router.include_router(materials.router)
api_router.include_router(search.router)
api_router.include_router(qa.router)
api_router.include_router(stats.router)
api_router.include_router(health.router)
