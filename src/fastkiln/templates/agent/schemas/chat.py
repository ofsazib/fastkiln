from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    message: str = Field(min_length=1, max_length=8000)


class Source(BaseModel):
    """A passage the answer could draw on."""

    document_id: UUID
    document_title: str
    chunk_id: UUID
    excerpt: str
    distance: float


class ChatAnswer(BaseModel):
    answer: str
    sources: list[Source]


class ChatEvent(BaseModel):
    """One event of a streamed answer: text as it is written, then the sources, then `done`.

    When the answer can't be finished, an `error` event takes the place of `sources`.
    """

    type: Literal["text", "sources", "error", "done"]
    delta: str | None = None
    sources: list[Source] | None = None
    code: str | None = None
    message: str | None = None
