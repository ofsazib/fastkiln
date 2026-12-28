from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from modules.users.repositories.users import UserRepository
from modules.users.schemas.users import UserSummary


class GetUsersService:
    def __init__(self, users: UserRepository) -> None:
        self.users = users

    async def execute(self, db: AsyncSession, user_ids: list[UUID]) -> list[UserSummary]:
        users = await self.users.get_many(db, user_ids)
        return [UserSummary.model_validate(user) for user in users]
