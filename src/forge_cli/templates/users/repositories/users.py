from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.users.models.user import User
from shared.repository import BaseRepository


class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_email(self, session: AsyncSession, email: str) -> User | None:
        return await session.scalar(select(User).where(User.email == email))
