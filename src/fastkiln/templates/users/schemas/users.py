from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

# One account per address, whatever its capitals.
Email = Annotated[EmailStr, AfterValidator(str.lower)]


class UserRegister(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    email: Email
    password: str = Field(min_length=8, max_length=128)


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    is_active: bool


class UserDetails(UserSummary):
    roles: list[str]
    created_at: datetime
