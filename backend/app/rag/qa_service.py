"""Grounded question answering: retrieval, relevance gate, citations, conversations."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import AssistantConversation, AssistantMessage

from .embeddings import EmbeddingService
from .exceptions import RagNotFound
from .llm import INSUFFICIENT_EVIDENCE_ANSWER, GeminiProvider
from .vector_store import RetrievedChunk, VectorStore

MAX_CONTEXT_CHUNKS = 6
MAX_EXCERPT_CHARS = 600


@dataclass(frozen=True)
class Citation:
    document_id: str
    document_name: str
    page_number: int | None
    section: str | None
    chunk_id: str
    excerpt: str


@dataclass(frozen=True)
class AssistantAnswer:
    answer: str
    grounded: bool
    citations: list[Citation] = field(default_factory=list)
    llm_model: str | None = None
    retrieval_scores: list[float] = field(default_factory=list)


def build_citations(chunks: list[RetrievedChunk]) -> list[Citation]:
    """One citation per retrieved chunk, in retrieval order, metadata preserved."""
    citations: list[Citation] = []
    for chunk in chunks:
        if not chunk.document_name or not chunk.chunk_id:
            continue
        page = chunk.page_number if chunk.page_number not in (None, -1) else None
        citations.append(
            Citation(
                document_id=chunk.document_id,
                document_name=chunk.document_name,
                page_number=page,
                section=chunk.section or None,
                chunk_id=chunk.chunk_id,
                excerpt=chunk.content[:MAX_EXCERPT_CHARS],
            )
        )
    return citations


class AssistantService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        embeddings: EmbeddingService,
        vector_store: VectorStore,
        provider: GeminiProvider,
        *,
        top_k: int = 4,
        min_similarity: float = 0.25,
    ) -> None:
        self.SessionLocal = session_factory
        self.embeddings = embeddings
        self.vector_store = vector_store
        self.provider = provider
        self.top_k = top_k
        self.min_similarity = min_similarity

    # -- retrieval -----------------------------------------------------------
    def retrieve(self, question: str) -> list[RetrievedChunk]:
        embedding = self.embeddings.embed_query(question)
        chunks = self.vector_store.query(embedding, top_k=max(self.top_k, MAX_CONTEXT_CHUNKS))
        # Relevance gate on cosine similarity (collection metric is cosine).
        return [chunk for chunk in chunks if chunk.similarity >= self.min_similarity]

    # -- answering -----------------------------------------------------------
    def answer(self, question: str, *, document_id: str | None = None) -> AssistantAnswer:
        cleaned = question.strip()
        if not cleaned:
            raise ValueError("question must not be blank.")
        chunks = self.retrieve(cleaned)
        if document_id:
            chunks = [chunk for chunk in chunks if chunk.document_id == document_id]
        scores = [round(chunk.similarity, 4) for chunk in chunks]
        citations = build_citations(chunks)
        if not chunks:
            # No relevant evidence: do not force the LLM to answer.
            return AssistantAnswer(answer=INSUFFICIENT_EVIDENCE_ANSWER, grounded=False, retrieval_scores=scores)
        excerpts = [(chunk.document_name, chunk.content) for chunk in chunks[:MAX_CONTEXT_CHUNKS]]
        llm_answer = self.provider.answer(cleaned, excerpts)
        return AssistantAnswer(
            answer=llm_answer.text,
            grounded=True,
            citations=citations,
            llm_model=llm_answer.model,
            retrieval_scores=scores,
        )

    # -- conversations ---------------------------------------------------------
    def create_conversation(self, title: str | None = None) -> AssistantConversation:
        with self.SessionLocal() as session:
            conversation = AssistantConversation(
                conversation_id=str(uuid.uuid4()),
                title=(title or "New conversation")[:200],
                updated_at=datetime.now(timezone.utc),
            )
            session.add(conversation)
            session.commit()
            session.refresh(conversation)
            return conversation

    def list_conversations(self) -> list[AssistantConversation]:
        with self.SessionLocal() as session:
            return list(
                session.scalars(
                    select(AssistantConversation).order_by(AssistantConversation.updated_at.desc())
                )
            )

    def get_conversation(self, conversation_id: str) -> AssistantConversation:
        with self.SessionLocal() as session:
            conversation = session.get(AssistantConversation, conversation_id)
            if conversation is None:
                raise RagNotFound(f"Unknown conversation: {conversation_id}")
            return conversation

    def conversation_messages(self, conversation_id: str) -> list[AssistantMessage]:
        with self.SessionLocal() as session:
            return list(
                session.scalars(
                    select(AssistantMessage)
                    .where(AssistantMessage.conversation_id == conversation_id)
                    .order_by(AssistantMessage.id)
                )
            )

    def delete_conversation(self, conversation_id: str) -> None:
        with self.SessionLocal() as session:
            conversation = session.get(AssistantConversation, conversation_id)
            if conversation is None:
                raise RagNotFound(f"Unknown conversation: {conversation_id}")
            session.delete(conversation)
            session.commit()

    def ask(self, question: str, conversation_id: str | None = None, *, document_id: str | None = None) -> dict:
        """Answer a question and persist both messages with citation metadata.

        The conversation row is created together with the messages only after a
        successful answer, so a failed query leaves nothing behind.
        """
        is_new = conversation_id is None
        if conversation_id is None:
            conversation_id = str(uuid.uuid4())
        else:
            self.get_conversation(conversation_id)
        result = self.answer(question, document_id=document_id)
        now = datetime.now(timezone.utc)
        with self.SessionLocal() as session:
            if is_new:
                session.add(
                    AssistantConversation(
                        conversation_id=conversation_id,
                        title=question.strip()[:80] or "New conversation",
                        updated_at=now,
                    )
                )
            session.add(
                AssistantMessage(
                    conversation_id=conversation_id,
                    role="user",
                    content=question.strip(),
                    created_at=now,
                )
            )
            session.add(
                AssistantMessage(
                    conversation_id=conversation_id,
                    role="assistant",
                    content=result.answer,
                    citations=[citation.__dict__ for citation in result.citations] or None,
                    created_at=now,
                )
            )
            conversation = session.get(AssistantConversation, conversation_id)
            if conversation is not None:
                conversation.updated_at = now
            session.commit()
        return {
            "conversation_id": conversation_id,
            "answer": result.answer,
            "grounded": result.grounded,
            "citations": [citation.__dict__ for citation in result.citations],
            "llm_model": result.llm_model,
        }
