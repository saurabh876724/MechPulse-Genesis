"""Persistent ChromaDB vector store for maintenance-document chunks."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .exceptions import VectorStoreError


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_name: str
    chunk_index: int
    page_number: int | None
    section: str | None
    content: str
    # Cosine similarity in [-1, 1] (Chroma returns cosine distance; 1 - distance).
    similarity: float


class VectorStore:
    def __init__(self, persist_dir: str | Path, collection_name: str) -> None:
        self.persist_dir = Path(persist_dir)
        self.collection_name = collection_name
        self._client = None
        self._collection = None

    def _get_collection(self):
        if self._collection is None:
            try:
                import chromadb

                self.persist_dir.mkdir(parents=True, exist_ok=True)
                self._client = chromadb.PersistentClient(path=str(self.persist_dir))
                self._collection = self._client.get_or_create_collection(
                    name=self.collection_name, metadata={"hnsw:space": "cosine"}
                )
            except Exception as error:
                raise VectorStoreError(f"ChromaDB could not be initialised: {error}") from error
        return self._collection

    def upsert(
        self,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict],
    ) -> None:
        if not ids:
            return
        if not (len(ids) == len(embeddings) == len(documents) == len(metadatas)):
            raise VectorStoreError("ChromaDB upsert arguments must have equal lengths.")
        try:
            self._get_collection().upsert(ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas)
        except Exception as error:
            raise VectorStoreError(f"ChromaDB upsert failed: {error}") from error

    def query(self, embedding: list[float], *, top_k: int = 4, document_id: str | None = None) -> list[RetrievedChunk]:
        where = {"document_id": document_id} if document_id else None
        try:
            result = self._get_collection().query(
                query_embeddings=[embedding],
                n_results=top_k,
                where=where,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as error:
            raise VectorStoreError(f"ChromaDB query failed: {error}") from error
        chunks: list[RetrievedChunk] = []
        ids = result.get("ids", [[]])[0]
        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]
        for chunk_id, document, metadata, distance in zip(ids, documents, metadatas, distances):
            metadata = metadata or {}
            chunks.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    document_id=str(metadata.get("document_id", "")),
                    document_name=str(metadata.get("document_name", "")),
                    chunk_index=int(metadata.get("chunk_index", 0)),
                    page_number=metadata.get("page_number"),
                    section=metadata.get("section"),
                    content=document or "",
                    similarity=1.0 - float(distance),
                )
            )
        return chunks

    def delete_document(self, document_id: str) -> None:
        try:
            self._get_collection().delete(where={"document_id": document_id})
        except Exception as error:
            raise VectorStoreError(f"ChromaDB delete failed: {error}") from error

    def count(self, document_id: str | None = None) -> int:
        try:
            collection = self._get_collection()
            if document_id is None:
                return int(collection.count())
            result = collection.get(where={"document_id": document_id}, include=[])
            return len(result.get("ids", []))
        except Exception as error:
            raise VectorStoreError(f"ChromaDB count failed: {error}") from error
