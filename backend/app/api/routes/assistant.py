"""RAG assistant endpoints: documents, queries, and conversations."""

from __future__ import annotations

import json
from pathlib import PurePath

from fastapi import APIRouter, Depends, Request, Response, UploadFile

from app.api.assistant_schemas import (
    AssistantQueryRequest,
    AssistantQueryResponse,
    AssistantStatusResponse,
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationView,
    DocumentView,
    MessageView,
)
from app.core.errors import ServiceUnavailableError
from app.core.security import require_api_key
from app.rag.exceptions import (
    DocumentExtractionError,
    DocumentTooLargeError,
    DuplicateDocumentError,
    IndexingError,
    RagConflict,
    RagNotFound,
    UnsupportedDocumentError,
)
from app.rag.services import RagServices

router = APIRouter(prefix="/assistant", tags=["assistant"], dependencies=[Depends(require_api_key)])


def _services(request: Request) -> RagServices:
    services = getattr(request.app.state, "rag", None)
    if services is None:
        raise ServiceUnavailableError("The assistant is not initialised.")
    return services


def _max_upload_bytes(request: Request) -> int:
    return int(request.app.state.settings.max_upload_size_mb) * 1024 * 1024


def _document_view(document) -> DocumentView:
    return DocumentView(
        document_id=document.document_id,
        original_filename=document.original_filename,
        file_type=document.file_type,
        status=document.status,
        chunk_count=document.chunk_count,
        page_count=document.page_count,
        file_size_bytes=document.file_size_bytes,
        embedding_model=document.embedding_model,
        error_message=document.error_message,
        uploaded_at=document.uploaded_at,
        indexed_at=document.indexed_at,
    )


def _conversation_view(conversation) -> ConversationView:
    return ConversationView(
        conversation_id=conversation.conversation_id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def _message_view(message) -> MessageView:
    citations = message.citations
    return MessageView(
        id=message.id,
        role=message.role,
        content=message.content,
        citations=citations,
        created_at=message.created_at,
    )


@router.get("/status", response_model=AssistantStatusResponse)
async def assistant_status(request: Request) -> AssistantStatusResponse:
    services = _services(request)
    documents = services.documents.status()
    provider = services.provider.status()
    return AssistantStatusResponse(
        configured=provider["configured"],
        gemini_configured=provider["configured"],
        gemini_model=provider["model"],
        embedding_model=documents["embedding_service"]["model_name"],
        embedding_loaded=documents["embedding_service"]["loaded"],
        documents=documents["documents"],
        ready_documents=documents["ready_documents"],
        failed_documents=documents["failed_documents"],
        indexed_chunks=documents["indexed_chunks"],
        vector_chunks=documents["vector_chunks"],
    )


@router.post("/documents", response_model=DocumentView, status_code=201)
async def upload_document(request: Request, file: UploadFile) -> DocumentView:
    services = _services(request)
    filename = file.filename or ""
    # Only the final name component is ever used; paths from the client are discarded.
    safe_name = PurePath(filename.replace("\\", "/")).name
    limit = _max_upload_bytes(request)
    content = await file.read(limit + 1)
    if len(content) > limit:
        from app.core.errors import UploadTooLargeError

        raise UploadTooLargeError(f"Upload is {len(content)} bytes; limit is {limit}.")
    try:
        document = services.documents.upload(safe_name, content)
        document = services.documents.index_document(document.document_id)
    except DuplicateDocumentError as error:
        raise RagConflict(str(error)) from error
    except (UnsupportedDocumentError, DocumentExtractionError, DocumentTooLargeError) as error:
        from app.core.errors import BadRequestError

        raise BadRequestError(str(error)) from error
    except IndexingError as error:
        raise ServiceUnavailableError(f"Document indexing failed: {error}") from error
    return _document_view(document)


@router.get("/documents", response_model=list[DocumentView])
async def list_documents(request: Request) -> list[DocumentView]:
    return [_document_view(document) for document in _services(request).documents.list_documents()]


@router.get("/documents/{document_id}", response_model=DocumentView)
async def get_document(request: Request, document_id: str) -> DocumentView:
    try:
        return _document_view(_services(request).documents.get_document(document_id))
    except IndexingError as error:
        raise RagNotFound(str(error)) from error


@router.delete("/documents/{document_id}", status_code=204, response_class=Response)
async def delete_document(request: Request, document_id: str) -> Response:
    try:
        _services(request).documents.delete_document(document_id)
    except IndexingError as error:
        raise RagNotFound(str(error)) from error
    return Response(status_code=204)


@router.post("/documents/{document_id}/reindex", response_model=DocumentView)
async def reindex_document(request: Request, document_id: str) -> DocumentView:
    services = _services(request)
    try:
        services.documents.get_document(document_id)
    except IndexingError as error:
        raise RagNotFound(str(error)) from error
    try:
        document = services.documents.reindex_document(document_id)
    except IndexingError as error:
        raise ServiceUnavailableError(f"Re-indexing failed: {error}") from error
    return _document_view(document)


@router.post("/query", response_model=AssistantQueryResponse)
async def query_assistant(request: Request, body: AssistantQueryRequest) -> AssistantQueryResponse:
    services = _services(request)
    try:
        result = services.assistant.ask(
            body.question,
            body.conversation_id,
            document_id=body.document_id,
        )
    except RagNotFound as error:
        raise
    except Exception as error:
        from app.rag.exceptions import LlmConfigurationError, LlmGenerationError, VectorStoreError, EmbeddingModelError

        if isinstance(error, (LlmConfigurationError, LlmGenerationError, VectorStoreError, EmbeddingModelError)):
            raise ServiceUnavailableError(str(error)) from error
        raise
    return AssistantQueryResponse(
        conversation_id=result["conversation_id"],
        answer=result["answer"],
        grounded=result["grounded"],
        citations=result["citations"],
        llm_model=result["llm_model"],
    )


@router.post("/conversations", response_model=ConversationView, status_code=201)
async def create_conversation(request: Request, body: ConversationCreateRequest) -> ConversationView:
    return _conversation_view(_services(request).assistant.create_conversation(body.title))


@router.get("/conversations", response_model=list[ConversationView])
async def list_conversations(request: Request) -> list[ConversationView]:
    return [_conversation_view(conversation) for conversation in _services(request).assistant.list_conversations()]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(request: Request, conversation_id: str) -> ConversationDetailResponse:
    assistant = _services(request).assistant
    conversation = assistant.get_conversation(conversation_id)
    messages = assistant.conversation_messages(conversation_id)
    return ConversationDetailResponse(
        conversation=_conversation_view(conversation),
        messages=[_message_view(message) for message in messages],
    )


@router.delete("/conversations/{conversation_id}", status_code=204, response_class=Response)
async def delete_conversation(request: Request, conversation_id: str) -> Response:
    _services(request).assistant.delete_conversation(conversation_id)
    return Response(status_code=204)
