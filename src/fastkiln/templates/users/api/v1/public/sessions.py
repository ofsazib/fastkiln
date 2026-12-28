from fastapi import APIRouter

from modules.users.api.deps.sessions import LogInServiceDep, RefreshSessionServiceDep
from modules.users.api.v1.schemas.sessions import TokenPairRead
from modules.users.schemas.sessions import Credentials, RefreshRequest
from shared.responses import ResponseModel
from shared.types import SessionDep

router = APIRouter()


@router.post("/login")
async def log_in(body: Credentials, db: SessionDep, service: LogInServiceDep) -> ResponseModel[TokenPairRead]:
    tokens = await service.execute(db, body)
    return ResponseModel.ok(TokenPairRead.model_validate(tokens), message="Signed in")


@router.post("/refresh")
async def refresh(
    body: RefreshRequest, db: SessionDep, service: RefreshSessionServiceDep
) -> ResponseModel[TokenPairRead]:
    tokens = await service.execute(db, body)
    return ResponseModel.ok(TokenPairRead.model_validate(tokens))
