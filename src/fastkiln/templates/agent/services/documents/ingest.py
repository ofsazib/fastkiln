from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import EmbeddingSizeError
from app.models.chunk import EMBEDDING_DIMENSIONS, Chunk
from app.models.document import Document
from app.repositories.chunks import ChunkRepository
from app.repositories.documents import DocumentRepository
from app.schemas.documents import DocumentCreate, DocumentSummary
from app.services.documents._chunking import split_text
from shared.llm import embeddings


class IngestDocumentService:
    """Add a text to the knowledge base: split it, embed each chunk, store both."""

    def __init__(self, documents: DocumentRepository, chunks: ChunkRepository) -> None:
        self.documents = documents
        self.chunks = chunks

    async def execute(self, db: AsyncSession, data: DocumentCreate) -> DocumentSummary:
        texts = split_text(data.content)
        vectors = await embeddings.embed_documents(texts)
        if any(len(vector) != EMBEDDING_DIMENSIONS for vector in vectors):
            raise EmbeddingSizeError

        document = Document(title=data.title, source=data.source, chunk_count=len(texts))
        await self.documents.add(db, document)
        await self.chunks.add_many(
            db,
            [
                Chunk(document_id=document.id, position=position, content=text, embedding=vector)
                for position, (text, vector) in enumerate(zip(texts, vectors, strict=True))
            ],
        )
        return DocumentSummary.model_validate(document)
