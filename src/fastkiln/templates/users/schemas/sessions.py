from pydantic import BaseModel, ConfigDict, Field

from modules.users.schemas.users import Email


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    email: Email
    password: str = Field(max_length=128)


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"  # noqa: S105
