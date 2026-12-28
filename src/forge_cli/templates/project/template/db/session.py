"""Sessions and transactions.

Services and repositories never commit. One of two owners does:

- a request: `get_async_db` commits after the route returns and before the response is sent,
  so a failed commit becomes an error response; any exception rolls everything back;
- anything else (a task, a script): `async with unit_of_work() as db:`.
"""

import inspect
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session

from db.engine import get_engine

_AFTER_COMMIT = "after_commit_hooks"


class AppSession(Session):
    """The sync session inside every AsyncSession. Register ORM event listeners on this class."""


@lru_cache(maxsize=1)
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        get_engine(), expire_on_commit=False, autoflush=False, sync_session_class=AppSession
    )


def after_commit(session: AsyncSession, hook: Callable[..., Awaitable[None] | None], *args: Any) -> None:
    """Run `hook(*args)` once the session's transaction has committed; never after a rollback.

    Use it for side effects that must not happen for data that was rolled back (enqueue a job,
    send an email). Pass IDs, not ORM objects.
    """
    session.info.setdefault(_AFTER_COMMIT, []).append((hook, args))


@asynccontextmanager
async def transaction(session: AsyncSession) -> AsyncGenerator[AsyncSession]:
    """Commit `session` when the block ends, roll back when it raises, then run the after-commit hooks."""
    try:
        yield session
        await session.commit()
    except BaseException:
        session.info.pop(_AFTER_COMMIT, None)
        await session.rollback()
        raise
    for hook, args in session.info.pop(_AFTER_COMMIT, []):
        result = hook(*args)
        if inspect.isawaitable(result):
            await result


async def get_async_db() -> AsyncGenerator[AsyncSession]:
    """The request's session. Use it through `shared.types.SessionDep`."""
    async with get_sessionmaker()() as session, transaction(session):
        yield session


@asynccontextmanager
async def unit_of_work() -> AsyncGenerator[AsyncSession]:
    """A session and one transaction for code that runs outside a request."""
    async with get_sessionmaker()() as session, transaction(session):
        yield session
