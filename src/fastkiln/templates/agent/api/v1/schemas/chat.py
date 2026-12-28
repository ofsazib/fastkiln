from uuid import UUID

from pydantic import BaseModel, ConfigDict


class SourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: UUID
    document_title: str
    chunk_id: UUID
    excerpt: str
    distance: float


class ChatAnswerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    answer: str
    sources: list[SourceRead]
