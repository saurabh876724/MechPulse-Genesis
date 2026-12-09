"""Document lifecycle: validated upload, indexing, deletion, and re-indexing.

The SQLite registry is the source of truth for status; ChromaDB holds the
searchable chunks. A document is only marked READY after every chunk is
persisted and upserted - partial failures mark it FAILED with a visible message.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import AssistantChunk, AssistantDocument

from .chunking import chunk_document
from .embeddings import EmbeddingService
from .exceptions import (
    DocumentExtractionError,
    DocumentTooLargeError,
    DuplicateDocumentError,
    IndexingError,
    UnsupportedDocumentError,
)
from .extraction import detect_file_type, extract_text
from .vector_store import VectorStore

ALLOWED_STATUSES = {"UPLOADED", "PROCESSING", "READY", "FAILED", "DELETED"}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _safe_stored_name(extension: str) -> str:
    return f"{uuid.uuid4().hex}.{extension}"


def _sha256_hex(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


class DocumentService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        embeddings: EmbeddingService,
        vector_store: VectorStore,
        documents_dir: Path,
        *,
        chunk_size: int = 800,
        chunk_overlap: int = 120,
        max_upload_size_mb: int = 20,
    ) -> None:
        self.SessionLocal = session_factory
        self.embeddings = embeddings
        self.vector_store = vector_store
        self.documents_dir = Path(documents_dir)
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.max_upload_size_mb = max_upload_size_mb

    # -- upload -----------------------------------------------------------
    def upload(self, filename: str, content: bytes) -> AssistantDocument:
        if not filename or not filename.strip():
            raise DocumentExtractionError("A filename is required.")
        if not content:
            raise DocumentExtractionError("The uploaded document is empty.")
        if len(content) > self.max_upload_size_mb * 1024 * 1024:
            raise DocumentTooLargeError(f"Uploads are limited to {self.max_upload_size_mb} MB.")
        file_type = detect_file_type(filename)
        # Parse before persisting so corrupt files never enter the registry.
        extract_text(content, file_type)
        content_hash = _sha256_hex(content)

        with self.SessionLocal() as session:
            duplicate = session.scalar(
                select(AssistantDocument).where(
                    AssistantDocument.content_hash == content_hash,
                    AssistantDocument.status != "DELETED",
                )
            )
            if duplicate is not None:
                raise DuplicateDocumentError(
                    f"This document was already uploaded as {duplicate.original_filename} ({duplicate.document_id})."
                )
            self.documents_dir.mkdir(parents=True, exist_ok=True)
            stored_filename = _safe_stored_name(file_type)
            document = AssistantDocument(
                document_id=str(uuid.uuid4()),
                original_filename=Path(filename).name[:255],
                file_type=file_type,
                content_hash=content_hash,
                stored_filename=stored_filename,
                file_size_bytes=len(content),
                status="UPLOADED",
                uploaded_at=_utcnow(),
            )
            session.add(document)
            session.flush()
            # Store under a generated name only - user input never touches the path.
            (self.documents_dir / stored_filename).write_bytes(content)
            session.commit()
            session.refresh(document)
            return document

    # -- indexing ---------------------------------------------------------
    def index_document(self, document_id: str) -> AssistantDocument:
        with self.SessionLocal() as session:
            document = session.get(AssistantDocument, document_id)
            if document is None or document.status == "DELETED":
                raise IndexingError(f"Unknown document: {document_id}")
            document.status = "PROCESSING"
            document.error_message = None
            session.commit()
            stored_path = self.documents_dir / document.stored_filename
            file_type = document.file_type
            original_name = document.original_filename

        try:
            content = stored_path.read_bytes()
            extracted = extract_text(content, file_type)
            chunks = chunk_document(extracted, chunk_size=self.chunk_size, overlap=self.chunk_overlap)
            if not chunks:
                raise DocumentExtractionError("No usable text chunks were produced from the document.")
            embeddings = self.embeddings.embed([chunk.text for chunk in chunks])
            chunk_ids = [f"{document_id}:{chunk.chunk_index}" for chunk in chunks]
            self.vector_store.delete_document(document_id)
            self.vector_store.upsert(
                ids=chunk_ids,
                embeddings=embeddings,
                documents=[chunk.text for chunk in chunks],
                metadatas=[
                    {
                        "document_id": document_id,
                        "document_name": original_name,
                        "file_type": file_type,
                        "chunk_index": chunk.chunk_index,
                        "page_number": chunk.page_number if chunk.page_number is not None else -1,
                        "section": chunk.section or "",
                    }
                    for chunk in chunks
                ],
            )
            stored_in_chroma = self.vector_store.count(document_id=document_id)
            if stored_in_chroma != len(chunks):
                raise IndexingError(
                    f"Vector index is incomplete ({stored_in_chroma} of {len(chunks)} chunks stored)."
                )
        except Exception as error:
            with self.SessionLocal() as session:
                document = session.get(AssistantDocument, document_id)
                if document is not None:
                    document.status = "FAILED"
                    document.error_message = str(error)[:2000]
                    session.commit()
            if isinstance(error, (UnsupportedDocumentError, DocumentExtractionError, IndexingError)):
                raise
            raise IndexingError(f"Indexing failed: {error}") from error

        with self.SessionLocal() as session:
            document = session.get(AssistantDocument, document_id)
            session.query(AssistantChunk).filter(AssistantChunk.document_id == document_id).delete()
            for chunk, chunk_id in zip(chunks, chunk_ids):
                session.add(
                    AssistantChunk(
                        chunk_id=chunk_id,
                        document_id=document_id,
                        chunk_index=chunk.chunk_index,
                        page_number=chunk.page_number,
                        section=chunk.section,
                        content=chunk.text,
                        content_hash=_sha256_hex(chunk.text.encode("utf-8")),
                    )
                )
            document.status = "READY"
            document.chunk_count = len(chunks)
            document.page_count = extracted.page_count
            document.embedding_model = self.embeddings.model_name
            document.indexed_at = _utcnow()
            session.commit()
            session.refresh(document)
            return document

    # -- queries ----------------------------------------------------------
    def list_documents(self, include_deleted: bool = False) -> list[AssistantDocument]:
        with self.SessionLocal() as session:
            statement = select(AssistantDocument).order_by(AssistantDocument.uploaded_at.desc())
            if not include_deleted:
                statement = statement.where(AssistantDocument.status != "DELETED")
            return list(session.scalars(statement))

    def get_document(self, document_id: str) -> AssistantDocument:
        with self.SessionLocal() as session:
            document = session.get(AssistantDocument, document_id)
            if document is None or document.status == "DELETED":
                raise IndexingError(f"Unknown document: {document_id}")
            return document

    # -- deletion / re-indexing ----------------------------------------------
    def delete_document(self, document_id: str) -> None:
        with self.SessionLocal() as session:
            document = session.get(AssistantDocument, document_id)
            if document is None or document.status == "DELETED":
                raise IndexingError(f"Unknown document: {document_id}")
            self.vector_store.delete_document(document_id)
            session.query(AssistantChunk).filter(AssistantChunk.document_id == document_id).delete()
            document.status = "DELETED"
            document.chunk_count = 0
            session.commit()
        stored_path = self.documents_dir / document.stored_filename
        if stored_path.is_file():
            stored_path.unlink()

    def reindex_document(self, document_id: str) -> AssistantDocument:
        return self.index_document(document_id)

    # -- status -------------------------------------------------------------
    def status(self) -> dict:
        with self.SessionLocal() as session:
            documents = session.scalars(
                select(AssistantDocument).where(AssistantDocument.status != "DELETED")
            ).all()
            ready = sum(1 for document in documents if document.status == "READY")
            failed = sum(1 for document in documents if document.status == "FAILED")
            chunks = sum(document.chunk_count for document in documents)
        try:
            vector_count = self.vector_store.count()
        except Exception:
            vector_count = None
        return {
            "documents": len(documents),
            "ready_documents": ready,
            "failed_documents": failed,
            "indexed_chunks": chunks,
            "vector_chunks": vector_count,
            "embedding_service": self.embeddings.status(),
        }
