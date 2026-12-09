# Task 11 Completion Report — RAG Maintenance Knowledge Assistant

Date: 2026-12-10
Commit: `0fa8ffc` (feat(rag): implement grounded maintenance knowledge assistant)
Push status: pushed to `origin/main` (remote HEAD verified)

## Architecture

```text
upload -> validation -> extraction -> chunking -> embeddings -> ChromaDB (+ SQLite registry)
question -> query embedding -> retrieval -> relevance gate -> Gemini -> grounded answer + citations
        -> persisted conversation (SQLite)
```

Stages are separate modules under `backend/app/rag/`: `extraction.py`, `chunking.py`, `embeddings.py`,
`vector_store.py`, `llm.py`, `document_service.py`, `qa_service.py`, `services.py` (wiring),
`exceptions.py`. Route handlers only translate HTTP.

## Implemented components

- **Document ingestion** - PDF (pypdf, page-wise), DOCX (python-docx, headings + tables), TXT (UTF-8).
  Extension allow-list, content parsing before persistence, 20 MB limit, generated storage filenames
  (no path traversal), SHA-256 duplicate detection, scanned-PDF rejection without fake OCR.
- **Chunking** - configurable size/overlap, sentence-aware, per-section isolation, duplicate removal,
  page and heading metadata preserved.
- **Embeddings** - `all-MiniLM-L6-v2` (384-dim, normalized) via Sentence Transformers on CPU
  (ONNX backend), loaded once, dimension-validated.
- **Vector storage** - persistent ChromaDB collection (cosine space), document metadata, upsert,
  filtering, per-document delete and count.
- **Gemini integration** - `google-genai` client, backend-only key, configurable model and timeout,
  grounded system prompt treating excerpts as untrusted data, deterministic mock tests.
- **Grounding and citations** - cosine-similarity relevance floor; no LLM call when nothing relevant
  is retrieved; citations built only from retrieved chunks with name/page/section/chunk id/excerpt.
- **Conversations** - persisted in SQLite; a conversation is only created after a successful answer.
- **SQLite registry** - document status lifecycle (`UPLOADED`, `PROCESSING`, `READY`, `FAILED`,
  `DELETED`) is the source of truth; a document is never `READY` with an incomplete vector index.

## API routes (prefix `/api/v1/assistant`)

| Method | Path |
|---|---|
| GET | `/status` |
| POST / GET | `/documents` |
| GET / DELETE | `/documents/{document_id}` |
| POST | `/documents/{document_id}/reindex` |
| POST | `/query` |
| POST / GET | `/conversations` |
| GET / DELETE | `/conversations/{conversation_id}` |

## Database changes

Migration `dcbab0b52dea` adds `assistant_documents`, `assistant_chunks`, `assistant_conversations`,
`assistant_messages` (FKs with `CASCADE`, status/role CHECK constraints, indexes). Round-trip
(`upgrade` → `downgrade base` → `upgrade`) verified.

## Supported file types

PDF, DOCX, TXT.

## Embedding model

`all-MiniLM-L6-v2`, 384 dimensions, CPU, ONNX backend, loaded once per process.

## Gemini model configuration

`GEMINI_API_KEY` and `GEMINI_MODEL` (default `gemini-2.0-flash`). No key is configured on this machine,
so live generation was not verified - see Manual verification.

## Chunking configuration

`CHUNK_SIZE=800`, `CHUNK_OVERLAP=120` (defaults, configurable).

## Retrieval approach

Cosine similarity over ChromaDB (distance converted to `1 - distance`), top-k (default 4, up to 6
for context), filtered by `RETRIEVAL_MIN_SIMILARITY` (default 0.25).

## Citation behavior

One citation per retrieved chunk, in retrieval order: document name, page (PDF), section (DOCX),
chunk id, excerpt. Citations without source metadata are dropped; none are ever invented.

## Security measures

Path traversal prevented by generated stored filenames; uploads validated by extension and actual
parse; size-capped; duplicates detected by content hash; no archive extraction; uploaded files are
never executed; Gemini key stays backend-only; the prompt isolates document content from
instructions; the assistant cannot issue machine-control commands; SQL uses the SQLAlchemy ORM.

## Actual test results

```powershell
# backend
$env:DATABASE_URL_TEST="sqlite:///./test_run.db"
.\.venv\Scripts\python.exe -m pytest -q     # 272 passed, 15 warnings
.\.venv\Scripts\python.exe -m pip check      # No broken requirements found.

# frontend
cd frontend
npm test                                    # 3 files, 23 tests passed
npm run build                               # tsc + vite build succeeded
```

RAG-specific: `tests/test_rag.py` - 21 tests covering TXT/DOCX/PDF extraction, corrupt and empty
files, chunking boundaries and metadata, embedding dimensions, vector upsert/query/delete,
relevance filtering, insufficient-evidence (LLM never called), citation correctness, Gemini
not-configured and prompt-injection isolation, conversation persistence, duplicate detection,
and visible indexing failure.
Frontend: `src/test/assistant.test.tsx` - 7 tests (document list, upload, upload error, chat with
citations, query error, honest unavailable state, loading state).

## Manual verification

Against a live backend (:8767, isolated scratch DB) and the running dashboard:

1. Uploaded a 2-page maintenance PDF → `READY`, 2 chunks, page count 2.
2. Asked an in-document question → retrieval succeeded; the answer step returned `503` because no
   Gemini key is configured (reported honestly, not faked).
3. Asked an unrelated question ("capital of France") → the relevance gate returned no evidence and
   the assistant replied with the insufficient-evidence message without calling the LLM.
4. Restarted the backend → the document remained `READY`, both vector chunks persisted, and all
   conversations/messages were still available.
5. Deleted the document → 0 documents, 0 vector chunks, and the earlier question no longer
   retrieved anything (`grounded: false`).

**Live Gemini generation could not be verified on this machine** (no API key). All Gemini
behaviour is covered by deterministic mocks only.

## Known limitations

- Live Gemini answers unverified without credentials.
- The relevance floor is a similarity threshold, not calibrated answer confidence.
- No OCR for scanned PDFs (clearly rejected instead).
- The shared Recharts chunk keeps the frontend bundle large; assistant page is code-split.
- English-only sentence chunking heuristics.

## Screenshots

`reports/figures/task11_assistant.png` - live Assistant page with persisted conversations and
honest system status.

## Changed files

- `backend/app/rag/` - extraction, chunking, embeddings, vector_store, llm, document_service,
  qa_service, services, exceptions
- `backend/app/api/assistant_schemas.py`, `backend/app/api/routes/assistant.py`,
  `backend/app/api/router.py`
- `backend/app/core/config.py`, `backend/app/main.py`
- `backend/app/database/models.py`, `backend/alembic/versions/20261209_dcbab0b52dea_rag_assistant_tables.py`
- `backend/requirements.txt`, `.env.example`, `README.md`
- `frontend/src/api/types.ts`, `frontend/src/api/client.ts`, `frontend/src/pages/Assistant.tsx`,
  `frontend/src/test/assistant.test.tsx`
- `tests/test_rag.py`
- `reports/TASK_11_INITIAL_AUDIT.md`, `reports/TASK_11_RAG_COMPLETION_REPORT.md`,
  `reports/MASTER_IMPLEMENTATION_STATUS.md`, `reports/figures/task11_assistant.png`

## Git

Commit hash: `0fa8ffc`
Push: pushed to `origin/main` (verified `7ada3c5..0fa8ffc`, local HEAD == remote HEAD)
