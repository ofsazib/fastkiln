"""Text embeddings: the one place the embedding model is called.

The model is set by EMBEDDING_MODEL, as `<provider>:<model>`. The provider's API key comes from
its usual environment variable (OPENAI_API_KEY for the default).
"""

from collections.abc import Sequence
from functools import lru_cache

from pydantic_ai import Embedder
from pydantic_ai.exceptions import UserError

from core.config import get_settings
from shared.llm.errors import ModelNotConfiguredError

# How many texts go to the provider in one request.
BATCH_SIZE = 64


@lru_cache(maxsize=1)
def _embedder() -> Embedder:
    return Embedder(get_settings().EMBEDDING_MODEL)


async def embed_documents(texts: Sequence[str]) -> list[list[float]]:
    """One vector per text, in order. For text that is stored and searched later."""
    vectors: list[list[float]] = []
    try:
        for start in range(0, len(texts), BATCH_SIZE):
            result = await _embedder().embed_documents(list(texts[start : start + BATCH_SIZE]))
            vectors.extend(list(vector) for vector in result.embeddings)
    except UserError as error:
        raise ModelNotConfiguredError.for_setting("EMBEDDING_MODEL", error) from error
    return vectors


async def embed_query(text: str) -> list[float]:
    """The vector for a search query. Some models embed a query differently from a document."""
    try:
        result = await _embedder().embed_query(text)
    except UserError as error:
        raise ModelNotConfiguredError.for_setting("EMBEDDING_MODEL", error) from error
    return list(result.embeddings[0])
