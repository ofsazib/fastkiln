from sqlalchemy.ext.asyncio import AsyncSession

from modules.users.errors import InvalidCredentialsError
from modules.users.repositories.users import UserRepository
from modules.users.schemas.sessions import Credentials, TokenPair
from modules.users.services.sessions._tokens import issue_token_pair
from shared.auth.passwords import verify_password


class LogInService:
    def __init__(self, users: UserRepository) -> None:
        self.users = users

    async def execute(self, db: AsyncSession, data: Credentials) -> TokenPair:
        user = await self.users.get_by_email(db, data.email)
        # The password is checked even when there is no account, so every refusal takes as long.
        matches = await verify_password(data.password, user.password_hash if user else None)
        if user is None or not matches or not user.is_active:
            raise InvalidCredentialsError
        return issue_token_pair(user)
