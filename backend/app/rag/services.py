"""RAG assistant public interface: one container wiring every pipeline stage."""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings

from .document_service import DocumentService
from .embeddings import EmbeddingService
from .llm import GeminiProvider
from .qa_service import AssistantService
from .vector_store import VectorStore


@dataclass
class RagServices:
    documents: DocumentService
    assistant: AssistantService
    embeddings: EmbeddingService
    vector_store: VectorStore
    provider: GeminiProvider


def build_rag_services(settings: Settings, session_factory: sessionmaker[Session]) -> RagServices:
    embeddings = EmbeddingService(
        model_name=settings.embedding_model_name,
        device=settings.embedding_device,
    )
    vector_store = VectorStore(settings.rag_chroma_dir, settings.chroma_collection_name)
    provider = GeminiProvider(
        api_key=settings.gemini_api_key.get_secret_value(),
        model=settings.gemini_model,
        timeout_seconds=settings.gemini_timeout_seconds,
    )
    documents = DocumentService(
        session_factory,
        embeddings,
        vector_store,
        settings.rag_documents_dir,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        max_upload_size_mb=settings.max_upload_size_mb,
    )
    assistant = AssistantService(
        session_factory,
        embeddings,
        vector_store,
        provider,
        top_k=settings.retrieval_top_k,
        min_similarity=settings.retrieval_min_similarity,
    )
    return RagServices(
        documents=documents,
        assistant=assistant,
        embeddings=embeddings,
        vector_store=vector_store,
        provider=provider,
    )
