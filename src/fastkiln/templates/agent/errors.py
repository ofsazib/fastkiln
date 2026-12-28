"""This agent's errors: subclasses of the `shared.errors` classes, each with a stable, unique code."""

from shared.errors import AppError, NotFoundError


class DocumentNotFoundError(NotFoundError):
    code = "document_not_found"
    message = "Document not found"


class EmbeddingSizeError(AppError):
    """EMBEDDING_MODEL returns vectors of another size than the `chunks.embedding` column holds."""

    code = "embedding_size_mismatch"
    message = "The embedding model does not match the knowledge base"
