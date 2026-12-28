from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.chunks import ChunkRepository
from app.repositories.documents import DocumentRepository
from app.schemas.documents import DocumentCreate
from app.services.documents.ingest import IngestDocumentService
from shared.llm import embeddings


async def ingest(db: AsyncSession, title: str, content: str) -> None:
    service = IngestDocumentService(documents=DocumentRepository(), chunks=ChunkRepository())
    await service.execute(db, DocumentCreate(title=title, content=content))


async def test_search_returns_the_passage_closest_in_meaning_first(db_session: AsyncSession) -> None:
    await ingest(db_session, "Cats", "Cats purr when they are content and knead soft blankets.")
    await ingest(db_session, "Compilers", "The borrow checker rejects code that aliases mutable data.")

    query = await embeddings.embed_query("why do cats purr")
    passages = await ChunkRepository().nearest(db_session, query, limit=2)

    assert [passage.document_title for passage in passages] == ["Cats", "Compilers"]
    assert passages[0].distance < passages[1].distance


async def test_search_returns_no_more_than_the_limit(db_session: AsyncSession) -> None:
    for number in range(4):
        await ingest(db_session, f"Doc {number}", f"Passage number {number} about cats.")

    query = await embeddings.embed_query("cats")

    assert len(await ChunkRepository().nearest(db_session, query, limit=3)) == 3
