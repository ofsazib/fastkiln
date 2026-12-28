"""Annotated dependency aliases, so a route's signature says what it needs in one word."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import Settings, get_settings
from db.session import get_async_db
from shared.pagination import PageParams, page_params

# scope="function": the commit runs before the response is sent, so a failed commit is an error response.
SessionDep = Annotated[AsyncSession, Depends(get_async_db, scope="function")]
# For a route that streams its response: the session stays open, and commits, after the last byte is sent.
StreamingSessionDep = Annotated[AsyncSession, Depends(get_async_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
PageParamsDep = Annotated[PageParams, Depends(page_params)]
