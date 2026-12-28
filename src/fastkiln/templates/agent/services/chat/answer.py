from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.assistant import AssistantDeps, assistant
from app.repositories.chunks import ChunkRepository
from app.schemas.chat import ChatAnswer
from core.config import get_settings


class AnswerQuestionService:
    """Have the assistant answer one question, and report the passages it was shown."""

    def __init__(self, chunks: ChunkRepository) -> None:
        self.chunks = chunks

    async def execute(self, db: AsyncSession, message: str) -> ChatAnswer:
        deps = AssistantDeps(db=db, chunks=self.chunks)
        result = await assistant.run(message, deps=deps, model=get_settings().LLM_MODEL)
        return ChatAnswer(answer=result.output, sources=deps.sources)
