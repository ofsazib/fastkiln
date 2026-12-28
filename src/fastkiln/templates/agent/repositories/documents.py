from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from shared.pagination import Page, PageParams, fetch_page
from shared.repository import BaseRepository


class DocumentRepository(BaseRepository[Document]):
    model = Document

    async def page(self, session: AsyncSession, params: PageParams) -> Page[Document]:
        statement = select(Document).order_by(Document.created_at.desc(), Document.id)
        return await fetch_page(session, statement, params)
