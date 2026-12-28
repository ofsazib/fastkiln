"""What `interface.py` returns. Plain data: no ORM objects cross a module line."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict


class UserDTO(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    email: str
    is_active: bool
