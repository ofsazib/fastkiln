from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from modules.users.errors import UserNotFoundError
from modules.users.repositories.users import UserRepository
from modules.users.schemas.users import UserDetails


class GetUserService:
    def __init__(self, users: UserRepository) -> None:
        self.users = users

    async def execute(self, db: AsyncSession, user_id: UUID) -> UserDetails:
        user = await self.users.get(db, user_id)
        if user is None:
            raise UserNotFoundError
        return UserDetails.model_validate(user)
