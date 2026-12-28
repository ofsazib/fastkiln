"""The base repository: queries only, flush never commit."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.base import ModelBase


class BaseRepository[ModelT: ModelBase]:
    """Subclass per aggregate and set `model`:

        class InvoiceRepository(BaseRepository[Invoice]):
            model = Invoice

    Methods take the caller's session, so several repositories share one transaction.
    """

    model: type[ModelT]

    async def get(self, session: AsyncSession, id_: Any) -> ModelT | None:
        return await session.get(self.model, id_)

    async def get_many(self, session: AsyncSession, ids: list[Any]) -> list[ModelT]:
        if not ids:
            return []
        primary_key = self.model.__mapper__.primary_key[0]
        return list(await session.scalars(select(self.model).where(primary_key.in_(ids))))

    async def add(self, session: AsyncSession, instance: ModelT) -> ModelT:
        session.add(instance)
        await session.flush()
        return instance

    async def delete(self, session: AsyncSession, instance: ModelT) -> None:
        await session.delete(instance)
        await session.flush()

    async def flush(self, session: AsyncSession) -> None:
        await session.flush()
