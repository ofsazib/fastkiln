from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from db.base import TimestampMixin, UUIDPrimaryKeyMixin


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A text in the knowledge base. Its content is stored as chunks."""

    __tablename__ = "documents"

    title: Mapped[str] = mapped_column(String(255))
    source: Mapped[str | None] = mapped_column(String(2048))  # where it came from: a URL, a file name
    chunk_count: Mapped[int] = mapped_column()
