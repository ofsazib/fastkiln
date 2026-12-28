from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.documents import DocumentRepository
from app.schemas.documents import DocumentSummary
from shared.pagination import Page, PageParams


class ListDocumentsService:
    def __init__(self, documents: DocumentRepository) -> None:
        self.documents = documents

    async def execute(self, db: AsyncSession, params: PageParams) -> Page[DocumentSummary]:
        page = await self.documents.page(db, params)
        return page.map(DocumentSummary.model_validate)
