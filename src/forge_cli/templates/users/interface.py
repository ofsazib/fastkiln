"""The public face of users: the only file (with `dto.py`) other modules may import.

Functions here are async, take the caller's `AsyncSession` plus plain values, and return DTOs,
never ORM objects.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from modules.users.dto import UserDTO
from modules.users.repositories.users import UserRepository
from modules.users.services.users.get_many import GetUsersService


async def get_users(db: AsyncSession, user_ids: list[UUID]) -> list[UserDTO]:
    """The users with these IDs, in no particular order; unknown IDs are left out."""
    users = await GetUsersService(users=UserRepository()).execute(db, user_ids)
    return [UserDTO.model_validate(user, from_attributes=True) for user in users]
