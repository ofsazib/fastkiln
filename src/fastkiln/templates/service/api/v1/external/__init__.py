"""Routes for this service's own callers, one file per resource. Every file's `router` is mounted.

A route parses its input, calls one use case and returns a ResponseModel.
"""

from fastapi import APIRouter

from core.discovery import import_submodules

router = APIRouter()
for _resource in import_submodules(__name__, __path__):
    router.include_router(_resource.router)
