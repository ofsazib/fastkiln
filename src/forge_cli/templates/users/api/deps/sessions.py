from typing import Annotated

from fastapi import Depends

from modules.users.repositories.users import UserRepository
from modules.users.services.sessions.log_in import LogInService
from modules.users.services.sessions.refresh import RefreshSessionService


def get_log_in_service() -> LogInService:
    return LogInService(users=UserRepository())


def get_refresh_session_service() -> RefreshSessionService:
    return RefreshSessionService(users=UserRepository())


LogInServiceDep = Annotated[LogInService, Depends(get_log_in_service)]
RefreshSessionServiceDep = Annotated[RefreshSessionService, Depends(get_refresh_session_service)]
