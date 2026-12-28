from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import DocumentNotFoundError
from app.repositories.documents import DocumentRepository


class DeleteDocumentService:
    """Remove a document. The database removes its chunks with it."""

    def __init__(self, documents: DocumentRepository) -> None:
        self.documents = documents

    async def execute(self, db: AsyncSession, document_id: UUID) -> None:
        document = await self.documents.get(db, document_id)
        if document is None:
            raise DocumentNotFoundError
        await self.documents.delete(db, document)
