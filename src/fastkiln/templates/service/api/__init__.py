"""The HTTP edge. `router` is mounted at /api; each version is a folder."""

from fastapi import APIRouter

from app.api.v1 import router as v1_router

router = APIRouter()
router.include_router(v1_router, prefix="/v1")
