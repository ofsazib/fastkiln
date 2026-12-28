from sqlalchemy.ext.asyncio import AsyncSession

from modules.users.errors import EmailTakenError
from modules.users.models.user import User
from modules.users.repositories.users import UserRepository
from modules.users.schemas.users import UserDetails, UserRegister
from shared.auth.passwords import hash_password


class RegisterUserService:
    def __init__(self, users: UserRepository) -> None:
        self.users = users

    async def execute(self, db: AsyncSession, data: UserRegister) -> UserDetails:
        if await self.users.get_by_email(db, data.email) is not None:
            raise EmailTakenError
        user = User(email=data.email, password_hash=await hash_password(data.password), roles=["user"])
        await self.users.add(db, user)
        return UserDetails.model_validate(user)
