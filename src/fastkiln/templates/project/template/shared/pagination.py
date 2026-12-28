"""Paging for list routes: bounded page size, one count query, one page query.

A repository returns a `Page` of ORM objects, a service maps it to a `Page` of its schemas,
and the route answers with `PageResult[<Noun>ListItem]`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

DEFAULT_SIZE = 20
MAX_SIZE = 100


class PageParams(BaseModel):
    page: int = 1
    size: int = DEFAULT_SIZE

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size


def page_params(page: int = Query(1, ge=1), size: int = Query(DEFAULT_SIZE, ge=1, le=MAX_SIZE)) -> PageParams:
    return PageParams(page=page, size=size)


@dataclass(frozen=True, slots=True)
class Page[T]:
    """One page of anything, as repositories and services pass it around."""

    items: list[T]
    total: int
    page: int
    size: int

    def map[U](self, convert: Callable[[T], U]) -> Page[U]:
        return Page([convert(item) for item in self.items], self.total, self.page, self.size)


class PageResult[T](BaseModel):
    """A page in a response: `PageResult[NoteListItem].model_validate(page)`."""

    model_config = ConfigDict(from_attributes=True)

    items: list[T]
    total: int
    page: int
    size: int


async def fetch_page[RowT](session: AsyncSession, statement: Select[RowT], params: PageParams) -> Page[RowT]:
    """Run `statement` for one page of ORM objects, and count all its rows."""
    total = await session.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
    rows = await session.scalars(statement.limit(params.size).offset(params.offset))
    return Page(items=list(rows), total=total or 0, page=params.page, size=params.size)
