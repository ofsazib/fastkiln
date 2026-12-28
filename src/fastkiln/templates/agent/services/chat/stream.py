from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.assistant import AssistantDeps, assistant
from app.repositories.chunks import ChunkRepository
from app.schemas.chat import ChatEvent
from core.config import get_settings


class StreamAnswerService:
    """Have the assistant answer one question, yielding the text as it is written."""

    def __init__(self, chunks: ChunkRepository) -> None:
        self.chunks = chunks

    async def execute(self, db: AsyncSession, message: str) -> AsyncGenerator[ChatEvent]:
        deps = AssistantDeps(db=db, chunks=self.chunks)
        async with assistant.run_stream(message, deps=deps, model=get_settings().LLM_MODEL) as stream:
            async for delta in stream.stream_text(delta=True):
                yield ChatEvent(type="text", delta=delta)
        yield ChatEvent(type="sources", sources=deps.sources)
        yield ChatEvent(type="done")
