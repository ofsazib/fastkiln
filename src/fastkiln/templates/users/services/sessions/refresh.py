from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from modules.users.errors import InvalidCredentialsError
from modules.users.repositories.users import UserRepository
from modules.users.schemas.sessions import RefreshRequest, TokenPair
from modules.users.services.sessions._tokens import issue_token_pair
from shared.auth.tokens import read_token


class RefreshSessionService:
    """Trade a refresh token for a new pair. The user is read again, so a disabled account or a
    changed role takes effect at the next refresh, at the latest."""

    def __init__(self, users: UserRepository) -> None:
        self.users = users

    async def execute(self, db: AsyncSession, data: RefreshRequest) -> TokenPair:
        claims = read_token(data.refresh_token, "refresh")
        user = await self.users.get(db, UUID(claims["sub"]))
        if user is None or not user.is_active:
            raise InvalidCredentialsError
        return issue_token_pair(user)
