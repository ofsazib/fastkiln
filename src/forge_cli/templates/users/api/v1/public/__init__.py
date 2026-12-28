"""Routes that need no sign-in: creating an account and getting tokens. Every file's `router` is mounted."""

from fastapi import APIRouter

from core.discovery import import_submodules

router = APIRouter()
for _resource in import_submodules(__name__, __path__):
    router.include_router(_resource.router)
