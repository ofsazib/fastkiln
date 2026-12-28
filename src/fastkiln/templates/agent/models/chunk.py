from uuid import UUID

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from db.base import TimestampMixin, UUIDPrimaryKeyMixin

# The size of the vectors EMBEDDING_MODEL returns. Changing the model to one with another size
# needs a migration of this column and every document embedded again.
EMBEDDING_DIMENSIONS = 1536


class Chunk(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A passage of a document, with the vector that makes it searchable by meaning."""

    __tablename__ = "chunks"
    __table_args__ = (
        # Approximate nearest-neighbour search by cosine distance.
        Index(
            "ix_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    document_id: Mapped[UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column()  # its place in the document, from 0
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(VECTOR(EMBEDDING_DIMENSIONS))
