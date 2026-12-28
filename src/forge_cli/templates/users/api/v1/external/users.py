from uuid import UUID

from fastapi import APIRouter

from modules.users.api.deps.users import GetUserServiceDep
from modules.users.api.v1.schemas.users import UserRead
from shared.auth import CurrentUser
from shared.responses import ResponseModel
from shared.types import SessionDep

router = APIRouter()


@router.get("/me")
async def get_me(user: CurrentUser, db: SessionDep, service: GetUserServiceDep) -> ResponseModel[UserRead]:
    me = await service.execute(db, UUID(user.id))
    return ResponseModel.ok(UserRead.model_validate(me))
