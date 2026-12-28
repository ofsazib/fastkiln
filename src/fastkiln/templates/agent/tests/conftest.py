"""No test calls a real model: the assistant runs on a scripted one, and embeddings are computed locally."""

import math
import zlib
from collections.abc import Iterator, Sequence

import pytest
from pydantic_ai.models.test import TestModel

from app.agents.assistant import assistant
from app.models.chunk import EMBEDDING_DIMENSIONS
from shared.llm import embeddings

# The real functions, for the tests of what happens when a model is not configured.
real_embed_documents = embeddings.embed_documents
real_embed_query = embeddings.embed_query


def fake_embedding(text: str) -> list[float]:
    """A bag-of-words vector: texts that share words point the same way, which is enough to test search."""
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for word in text.lower().split():
        vector[zlib.crc32(word.strip(".,;:!?").encode()) % EMBEDDING_DIMENSIONS] += 1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


async def fake_embed_documents(texts: Sequence[str]) -> list[list[float]]:
    return [fake_embedding(text) for text in texts]


async def fake_embed_query(text: str) -> list[float]:
    return fake_embedding(text)


@pytest.fixture(autouse=True)
def no_real_models(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestModel]:
    """The scripted model calls every tool once, then answers with what the tools returned."""
    monkeypatch.setattr(embeddings, "embed_documents", fake_embed_documents)
    monkeypatch.setattr(embeddings, "embed_query", fake_embed_query)
    model = TestModel()
    with assistant.override(model=model):
        yield model
