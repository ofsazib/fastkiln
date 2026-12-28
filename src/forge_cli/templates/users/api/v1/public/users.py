from fastapi import APIRouter, status

from modules.users.api.deps.users import RegisterUserServiceDep
from modules.users.api.v1.schemas.users import UserRead
from modules.users.schemas.users import UserRegister
from shared.responses import ResponseModel
from shared.types import SessionDep

router = APIRouter()


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    body: UserRegister, db: SessionDep, service: RegisterUserServiceDep
) -> ResponseModel[UserRead]:
    user = await service.execute(db, body)
    return ResponseModel.ok(UserRead.model_validate(user), message="Account created")
