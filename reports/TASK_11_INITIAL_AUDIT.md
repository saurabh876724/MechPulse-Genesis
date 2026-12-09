# Task 11 Initial Audit

Date: 2026-12-08

## Repository state

- Path: `C:\Users\Saurabh\OneDrive\Desktop\MechPulse`, branch `main`, remote `origin` → GitHub MechPulse-Genesis.
- HEAD == `origin/main` at `7ada3c5` before this task.
- Working tree: only the two pre-existing calibration edits (`backend/scripts/train_anomaly_detector.py`, `reports/Anomaly_Detection_Report.md`) - preserved, untouched.

## Baseline results

| Check | Result |
|---|---|
| Backend `pytest` | 251 passed, 15 warnings |
| Frontend Vitest | 2 files, 16 tests passed |
| Frontend production build | success |

## Existing RAG-related code

- `backend/app/rag/` - empty package (`__init__.py` only).
- `documents/` - empty (`.gitkeep` only).
- `frontend/src/pages/Assistant.tsx` - honest "not configured" placeholder with a disabled input.
- No ChromaDB, Sentence Transformers, Gemini SDK, PDF/DOCX parsers, or multipart support installed.

## Current dependencies (relevant)

FastAPI 0.115.6, pydantic 2.10.4, pydantic-settings 2.7.0, SQLAlchemy 2.0.59, Alembic 1.20.1, scikit-learn 1.7.2, XGBoost 2.1.4, NumPy 1.26.4, pandas 2.2.3. RAG dependencies are all missing and must be added.

## Existing API contracts

17 `/api/v1` routes (health, machines, simulator, predictions, anomalies, alerts, maintenance). Response schemas live in `backend/app/api/schemas.py`; errors are `{error, message, request_id}` via centralized handlers. The assistant endpoints will follow the same conventions.

## Existing database architecture

`backend/app/database/` - declarative `Base` with naming conventions, `UTCDateTime` type, `DatabaseManager`, 7 ORM models, and one Alembic migration `4aef954b4430`. Task 11 must add document-registry, conversation, and message tables via a new migration.

## Existing frontend Assistant capabilities

Static placeholder only. Task 11 replaces it with the real interface (document panel, conversation list, chat with citations, system status).

## Required database changes

- Document registry (status lifecycle UPLOADED → PROCESSING → READY / FAILED / DELETED, content hash, chunk count, embedding model).
- Conversations and messages (roles, content, citation metadata JSON, timestamps).

## Open question from the Task 10 report: 140 readings vs 141 anomalies

Explained, legitimate, and not a bug:

- The simulator workflow persisted 140 readings; the runner writes exactly one anomaly detection per reading (`record_cycle` inserts them in the same transaction).
- The extra anomaly came from the manual `POST /api/v1/anomalies/detect` call made to exercise the Sentinel endpoint. That route (`backend/app/api/routes/anomalies.py`) builds a `SensorReading` in memory, persists the detection via `add_anomaly`, but does not persist the reading itself.
- Anomaly detections are therefore legitimately creatable independently of stored readings; the count 141 = 140 (simulator) + 1 (manual detection).

No data was modified to force the counts to match. The `sensor_reading_id` FK on `anomaly_detections` stays nullable by design for this case.
