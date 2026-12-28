"""Version 1 of the API. A breaking change makes a new `v2/` folder; this one stays as it is."""

from fastapi import APIRouter

from app.api.v1.external import router as external_router
from app.api.v1.internal import router as internal_router

router = APIRouter()
router.include_router(external_router)
router.include_router(internal_router, prefix="/internal", tags=["internal"])
