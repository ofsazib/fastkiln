from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chunk import Chunk
from app.models.document import Document
from shared.repository import BaseRepository


@dataclass(frozen=True, slots=True)
class Passage:
    """A chunk found by a search, with its document's title and how far it is from the query."""

    chunk: Chunk
    document_title: str
    distance: float  # cosine distance: 0 is the same direction, 1 is unrelated


class ChunkRepository(BaseRepository[Chunk]):
    model = Chunk

    async def add_many(self, session: AsyncSession, chunks: list[Chunk]) -> None:
        session.add_all(chunks)
        await session.flush()

    async def nearest(self, session: AsyncSession, embedding: list[float], limit: int) -> list[Passage]:
        """The chunks closest in meaning to the embedded query, nearest first."""
        distance = Chunk.embedding.cosine_distance(embedding).label("distance")
        statement = (
            select(Chunk, Document.title, distance)
            .join(Document, Document.id == Chunk.document_id)
            .order_by(distance)
            .limit(limit)
        )
        rows = await session.execute(statement)
        return [Passage(chunk, title, float(found)) for chunk, title, found in rows]
