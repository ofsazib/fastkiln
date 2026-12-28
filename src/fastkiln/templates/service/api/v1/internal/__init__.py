"""Routes for other services, one file per resource. Every file's `router` is mounted.

Every call must carry one of INTERNAL_API_KEYS in the `x-internal-key` header.
"""

from fastapi import APIRouter, Depends

from core.discovery import import_submodules
from shared.auth.internal import require_internal_key

router = APIRouter(dependencies=[Depends(require_internal_key)])
for _resource in import_submodules(__name__, __path__):
    router.include_router(_resource.router)
