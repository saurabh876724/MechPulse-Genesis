"""Strict request/response schemas for the RAG assistant endpoints."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr


class AssistantStatusResponse(BaseModel):
    configured: StrictBool
    gemini_configured: StrictBool
    gemini_model: StrictStr
    embedding_model: StrictStr
    embedding_loaded: StrictBool
    documents: StrictInt
    ready_documents: StrictInt
    failed_documents: StrictInt
    indexed_chunks: StrictInt
    vector_chunks: StrictInt | None


class DocumentView(BaseModel):
    document_id: StrictStr
    original_filename: StrictStr
    file_type: StrictStr
    status: StrictStr
    chunk_count: StrictInt
    page_count: StrictInt | None
    file_size_bytes: StrictInt
    embedding_model: StrictStr | None
    error_message: StrictStr | None
    uploaded_at: datetime
    indexed_at: datetime | None


class CitationView(BaseModel):
    document_id: StrictStr
    document_name: StrictStr
    page_number: StrictInt | None
    section: StrictStr | None
    chunk_id: StrictStr
    excerpt: StrictStr


class AssistantQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: StrictStr = Field(min_length=1, max_length=4000)
    conversation_id: StrictStr | None = None
    document_id: StrictStr | None = None


class AssistantQueryResponse(BaseModel):
    conversation_id: StrictStr
    answer: StrictStr
    grounded: StrictBool
    citations: list[CitationView]
    llm_model: StrictStr | None


class ConversationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: StrictStr | None = Field(default=None, max_length=200)


class ConversationView(BaseModel):
    conversation_id: StrictStr
    title: StrictStr
    created_at: datetime
    updated_at: datetime


class MessageView(BaseModel):
    id: StrictInt
    role: StrictStr
    content: StrictStr
    citations: list[CitationView] | None
    created_at: datetime


class ConversationDetailResponse(BaseModel):
    conversation: ConversationView
    messages: list[MessageView]
