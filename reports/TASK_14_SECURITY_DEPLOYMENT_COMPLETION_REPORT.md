# Task 14 Completion Report - Security Hardening, Docker, Deployment Readiness

Date: 2026-12-10
Commit: `71e506a` (build: harden MechPulse and add Docker deployment)
Push status: pushed to `origin/main` (remote HEAD verified)

## Security audit summary

Audited configuration, CORS, API-key handling, error responses, logging, uploads, ChromaDB/RAG handling, model-artifact loading, SQLite/storage, and dependencies. Full findings in `reports/TASK_14_INITIAL_SECURITY_AUDIT.md`.

## Fixed findings

1. **Upload size cap ignored configuration** - the assistant upload route now reads `MAX_UPLOAD_SIZE_MB` from settings via a typed `UploadTooLargeError`.
2. **Missing security headers** - every response now carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`.
3. **Secrets in reprs** - `API_KEY` and `GEMINI_API_KEY` are `SecretStr` (verified redacted in `Settings.__repr__`).
4. **CORS env parsing crash** - comma-separated `CORS_ALLOW_ORIGINS` failed at startup (found by the Docker container); fixed with `NoDecode` + split validator.
5. **Stale dependency pins** - `pydantic==2.10.4` pin conflicted on Linux (fixed to the tested 2.14.4); `sentence-transformers[onnx]` plus explicit `optimum==2.1.0` / `optimum-onnx==0.1.0` pins (found by the Docker container).

## Unresolved findings

| Finding | Severity | Mitigation |
|---|---|---|
| No authenticated identity (optional shared API key only; self-declared reviewers) | High for public hosting | Localhost-bound Docker deployment; documented as local/trusted-network only |
| No body-size cap on JSON endpoints (field length limits only) | Low | Nginx `client_max_body_size 25m` in the frontend proxy |
| OCR unavailable for scanned PDFs | Low | Explicit rejection message |

## Secret-management status

`.env` is git-ignored; a tracked-file scan for key/token/private-key patterns found none; logs are scrubbed; error bodies never echo credentials (tested).

## Authentication limitations

No authentication system exists. Do not pretend the API key or reviewer identifiers are authenticated identities. A minimal future design (session or OIDC with role-based approval) is recommended but was not rushed in.

## CORS configuration

Explicit allowlist from `CORS_ALLOW_ORIGINS`, `allow_credentials=False`, methods `GET/POST/PATCH`, headers `X-API-Key`, `X-Request-ID`, `Content-Type`. A test confirms a non-allowlisted origin gets no CORS header.

## Upload security

Extension allowlist, real parse validation, configured size cap, UUID storage names, SHA-256 duplicate detection, no archive extraction, never executed. Path-traversal filename test confirms files land only in the configured directory.

## Model artifact security

Artifacts load only from the trusted directory through validated metadata and SHA-256; a test confirms an out-of-directory artifact path is rejected. Documented trust assumption: checksums do not protect against an attacker who can replace both artifact and metadata.

## Docker architecture

```text
Browser -> 127.0.0.1:5173 -> frontend (Nginx: SPA fallback + /api/ proxy)
                          -> 127.0.0.1:8000 -> backend (uvicorn, 1 worker)
                                               `-> volume mechpulse-data (SQLite, uploads, ChromaDB, PDFs)
```

- Backend image: multi-stage `python:3.10-slim`, CPU-only torch index, non-root `mechpulse` user (uid 10001), curl health check, migrations applied by `docker/backend-entrypoint.sh`.
- Frontend image: `node:22-alpine` build → `nginx:1.27-alpine` (74.7 MB) with SPA fallback, immutable asset caching, `/api/` proxy, and security headers.

## Docker build results

- `docker compose config --quiet`: valid.
- `mechpulse-frontend:local`: built (74.7 MB).
- `mechpulse-backend:local`: built (2.79 GB, 577 MB compressed) after fixing the pydantic pin.

## Container health results

`docker compose ps` verified both services `Up ... (healthy)` with `127.0.0.1`-only port bindings.

## Volume configuration

Named volume `mechpulse-data` mounted at `/app/backend/data`; preserved across `docker compose down` (verified with `docker volume ls`).

## Persistent-data verification

Data generated inside the stack (11 readings, 1 prediction, 1 CRITICAL anomaly, 1 recommendation, 1 PDF report, 1 document) survived a full container stop/start cycle with identical counts. After installing the ONNX stack the previously FAILED document re-indexed to READY with 1 chunk, and retrieval/citation paths were verified: an unrelated question returned the honest insufficient-evidence answer with zero citations, while a just-above-floor question proceeded to the Gemini step and returned the honest 503 (no key configured).

## End-to-end results

Backend readiness reported `database_connected: true` inside the container; simulator start/stop, prediction, Sentinel detection, recommendation generation, report generation (7 pages), and downloads all succeeded through the Dockerised stack. Deep links (`/machines`, `/monitoring`, `/alerts`, `/maintenance`, `/assistant`, `/reports`) all returned 200 from Nginx.

## Backend test results

`323 passed, 15 warnings` (313 prior + 10 new security tests in `tests/test_security.py`).

## Frontend test results

`5 files, 41 tests passed`; TypeScript check and production build succeeded.

## Dependency audit results

`pip check`: no broken requirements. `npm audit`: 0 vulnerabilities.

## Screenshots

`reports/figures/task14_overview.png`, `task14_monitoring.png`, `task14_alerts.png`, `task14_maintenance.png`, `task14_assistant.png`, `task14_reports.png` - all captured from the running Docker deployment. Docker status (text): both containers `Up (healthy)`, ports `127.0.0.1:8000` and `127.0.0.1:5173`.

## Known limitations

- Local/trusted-network demonstration only; not hardened for public internet exposure.
- Live Gemini generation unverified (no API key on this machine).
- All data synthetic; outputs are decision support.
- Windows-only development environment; the Docker images are the first Linux verification.
- `psycopg` is not installed (SQLite is the verified backend).

## Changed files

- Backend: `app/core/config.py`, `app/core/errors.py`, `app/core/security.py`, `app/api/errors.py`, `app/api/middleware.py`, `app/api/routes/assistant.py`, `app/rag/services.py`, `requirements.txt`, `Dockerfile`
- Frontend: `Dockerfile`
- Docker: `docker-compose.yml`, `docker/nginx.conf`, `docker/backend-entrypoint.sh`, `.dockerignore`
- Tests: `tests/test_security.py`
- Docs: `README.md`, `.env.example`, `reports/TASK_14_INITIAL_SECURITY_AUDIT.md`, `reports/TASK_14_SECURITY_DEPLOYMENT_COMPLETION_REPORT.md`, `reports/MECHPULSE_FINAL_COMPLETION_REPORT.md`, `reports/figures/task14_*.png`

## Git

Commit hash: `71e506a`
Push: pushed to `origin/main` (verified `91e57bb..71e506a`, local HEAD == remote HEAD)
