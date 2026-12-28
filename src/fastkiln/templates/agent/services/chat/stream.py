from collections.abc import AsyncGenerator

from pydantic_ai.exceptions import UserError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.assistant import AssistantDeps, assistant
from app.repositories.chunks import ChunkRepository
from app.schemas.chat import ChatEvent
from core.config import get_settings
from shared.errors import AppError
from shared.llm.errors import ModelNotConfiguredError


class StreamAnswerService:
    """Have the assistant answer one question, yielding the text as it is written.

    The response has started by the time anything can fail, so a failure is an `error` event,
    not an HTTP status.
    """

    def __init__(self, chunks: ChunkRepository) -> None:
        self.chunks = chunks

    async def execute(self, db: AsyncSession, message: str) -> AsyncGenerator[ChatEvent]:
        deps = AssistantDeps(db=db, chunks=self.chunks)
        try:
            async with assistant.run_stream(message, deps=deps, model=get_settings().LLM_MODEL) as stream:
                async for delta in stream.stream_text(delta=True):
                    yield ChatEvent(type="text", delta=delta)
        except UserError as error:
            failure: AppError = ModelNotConfiguredError.for_setting("LLM_MODEL", error)
            yield ChatEvent(type="error", code=failure.code, message=failure.message)
        except AppError as failure:  # raised by a tool, such as the embedding model not being configured
            yield ChatEvent(type="error", code=failure.code, message=failure.message)
        else:
            yield ChatEvent(type="sources", sources=deps.sources)
        yield ChatEvent(type="done")
