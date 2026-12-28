"""Version 1 of the users API. A breaking change makes a new `v2/` folder; this one stays as it is."""

from fastapi import APIRouter

from modules.users.api.v1.external import router as external_router
from modules.users.api.v1.public import router as public_router

router = APIRouter()
router.include_router(public_router)
router.include_router(external_router)
