"""Typed errors for the RAG assistant, mapped to HTTP statuses by the API layer."""

from __future__ import annotations

from app.core.errors import BadRequestError, ConflictError, ResourceNotFoundError, ServiceUnavailableError


class RagError(Exception):
    """Base class for assistant-domain errors."""


class UnsupportedDocumentError(RagError, ValueError):
    pass


class DocumentExtractionError(RagError, ValueError):
    pass


class DocumentTooLargeError(RagError, ValueError):
    pass


class DuplicateDocumentError(RagError):
    pass


class DocumentNotFoundError(RagError):
    pass


class IndexingError(RagError):
    pass


class EmbeddingModelError(RagError):
    pass


class VectorStoreError(RagError):
    pass


class LlmConfigurationError(RagError):
    pass


class LlmGenerationError(RagError):
    pass


class InsufficientEvidenceError(RagError):
    """Raised when retrieval finds nothing relevant enough to answer from."""


class RagBadRequest(RagError, BadRequestError):
    pass


class RagNotFound(RagError, ResourceNotFoundError):
    pass


class RagConflict(RagError, ConflictError):
    pass


class RagUnavailable(RagError, ServiceUnavailableError):
    pass
