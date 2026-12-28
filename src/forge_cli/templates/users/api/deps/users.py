from typing import Annotated

from fastapi import Depends

from modules.users.repositories.users import UserRepository
from modules.users.services.users.get import GetUserService
from modules.users.services.users.register import RegisterUserService


def get_register_user_service() -> RegisterUserService:
    return RegisterUserService(users=UserRepository())


def get_get_user_service() -> GetUserService:
    return GetUserService(users=UserRepository())


RegisterUserServiceDep = Annotated[RegisterUserService, Depends(get_register_user_service)]
GetUserServiceDep = Annotated[GetUserService, Depends(get_get_user_service)]
