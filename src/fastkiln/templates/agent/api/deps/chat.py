from typing import Annotated

from fastapi import Depends

from app.repositories.chunks import ChunkRepository
from app.services.chat.answer import AnswerQuestionService
from app.services.chat.stream import StreamAnswerService


def get_answer_question_service() -> AnswerQuestionService:
    return AnswerQuestionService(chunks=ChunkRepository())


def get_stream_answer_service() -> StreamAnswerService:
    return StreamAnswerService(chunks=ChunkRepository())


AnswerQuestionServiceDep = Annotated[AnswerQuestionService, Depends(get_answer_question_service)]
StreamAnswerServiceDep = Annotated[StreamAnswerService, Depends(get_stream_answer_service)]
