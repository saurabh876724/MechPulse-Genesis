# Task 14 Initial Security Audit

Date: 2026-12-10

## Repository state

- Branch `main`, HEAD == `origin/main` at `91e57bb`; working tree has only the two preserved calibration edits.

## Existing architecture

FastAPI backend (`backend/app`) with ML failure prediction, Sentinel anomaly detection, simulated telemetry persisted in SQLite (SQLAlchemy 2.0 + Alembic), a RAG assistant (ChromaDB + local ONNX embeddings + optional Gemini), a recommendation engine, and PDF reporting; React + TypeScript + Vite dashboard in `frontend/`.

## Existing security controls (verified in code)

- Secrets: `.env` is git-ignored; `.env.example` holds placeholders only; Gemini key is backend-only.
- Logging: JSON logs with credential scrubbing (`app/core/logging.py`); request logs contain method/path/status only.
- Errors: centralized handlers return `{error, message, request_id}`; unhandled exceptions return an opaque 500 without stack traces.
- CORS: explicit origin allowlist (env-driven), no wildcard, `allow_credentials=False`.
- Optional API-key gate (`X-API-Key`, constant-time compare) - disabled by default.
- Uploads: extension allow-list, real content parsing, 20 MB cap, UUID storage filenames, SHA-256 duplicate detection, no archive extraction, never executed.
- Model artifacts: loaded only from the trusted directory, metadata-validated, SHA-256 verified before deserialization.

## Security gaps found

1. **Unbounded request body before validation** (MEDIUM): `/api/v1/assistant/documents` reads `MAX_UPLOAD_BYTES + 1` from the multipart stream regardless of the `MAX_UPLOAD_SIZE_MB` setting, which is hardcoded to 20 MB at the route.
2. **No middleware body-size cap** (MEDIUM): large JSON bodies are limited only by Pydantic field lengths.
3. **Default bind** (LOW): `uvicorn` defaults to all interfaces unless `--host 127.0.0.1` is given; Docker Compose must bind localhost explicitly (no authentication exists).
4. **`SecretStr` not used** for `api_key` / `gemini_api_key` (LOW): they could surface in `Settings` reprs.
5. **No security headers** on responses (LOW): no `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`.
6. **Malformed JSON body returns 500 instead of 400** (LOW): `json.JSONDecodeError` is raised inside the FastAPI dependency resolver and is not a `RequestValidationError`.
7. **No authentication/authorization beyond the optional shared API key** (DOCUMENTED LIMITATION): reviewer identifiers are self-declared.

## Current storage locations

SQLite `mechpulse.db` (repo root), `backend/data/documents` (uploads), `backend/data/chroma` (vectors), `backend/data/reports` (PDFs), `backend/trained_models` (artifacts). All git-ignored.

## Current environment configuration

`.env` exists with `APP_ENV`, `DATABASE_URL`, `GEMINI_API_KEY`, `SECRET_KEY` keys set (values not inspected). No frontend secrets; `VITE_API_BASE_URL` only.

## Dependency risks

`pip check` clean; numpy pinned at 1.26.4 for the trained pipelines; pydantic resolved to 2.14.4. `npm audit` to be run during the task.

## Docker readiness

Docker engine 29.8.1 and Compose v5.5.1 are running on this machine; `docker/` is empty and `docker-compose.yml` is a placeholder - nothing exists yet.

## Baseline results

| Check | Result |
|---|---|
| Backend pytest | 313 passed, 15 warnings |
| pip check | clean |
| Frontend Vitest | 5 files, 41 tests passed |
| Frontend build | success |

## Deployment limitations

No authentication system; local/trusted-network demonstration only. Synthetic data and model outputs are decision support, not certified assessments.
