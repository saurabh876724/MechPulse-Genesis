# MechPulse AI - Final Completion Report

## 1. Project overview

MechPulse AI - Intelligent Predictive Maintenance & Industrial Intelligence Platform
("Predict Failures. Prevent Downtime. Improve Performance."): a FastAPI + React
application that ingests simulated industrial sensor data, runs ML failure prediction
and Sentinel anomaly detection, persists everything in SQLite, answers maintenance
questions from uploaded documents (RAG), proposes evidence-based maintenance
recommendations for human review, and exports professional PDF reports.

Repository: https://github.com/saurabh876724/MechPulse-Genesis (branch `main`).

## 2. Final architecture

```text
React dashboard (Vite) --> Nginx (Docker) --/api/--> FastAPI /api/v1
                                           |-> ML failure model (XGBoost pipeline, 6 AI4I features)
                                           |-> Sentinel (per-machine Isolation Forest, 7 channels)
                                           |-> RAG assistant (ChromaDB + ONNX embeddings + optional Gemini)
                                           |-> Recommendation engine (deterministic rules + human approval)
                                           |-> PDF reporting (ReportLab)
                                           `-> SQLite (SQLAlchemy 2.0 + Alembic) + file storage
```

## 3. Technology stack (verified versions)

Python 3.10.0 · FastAPI 0.115.6 · pydantic 2.14.4 · SQLAlchemy 2.0.59 · Alembic 1.20.1 ·
scikit-learn 1.7.2 · XGBoost 2.1.4 · NumPy 1.26.4 · ChromaDB 1.5.9 ·
sentence-transformers 5.7.0 (`all-MiniLM-L6-v2`, ONNX, CPU) · google-genai 2.33.0 ·
ReportLab 5.1.0 · React 19.3.1 · TypeScript 7.0.2 · Vite 8.4.1 · Tailwind CSS 4.3.5 ·
Recharts 3.11.3 · React Router 7.18.7 · Vitest 5.1.2 + React Testing Library.

## 4. ML pipeline

AI4I 2020 exploration -> leakage-safe preprocessing (six-feature contract) -> Random Forest /
XGBoost with inner-validation tuning -> recall-preferring threshold selection -> one-shot
outer-test evaluation -> hardened inference (metadata bundle, trusted directory, SHA-256,
threshold propagation).

## 5. Simulator

Five deterministic virtual machines (Motor, Pump, Compressor, Fan, Conveyor) with seven
sensor channels, NORMAL/WARNING/CRITICAL conditions, UTC timestamps and
`data_source=SIMULATED` / `is_synthetic=true` provenance on every reading.

## 6. Sentinel anomaly detection

Per-machine Isolation Forests trained on NORMAL-only data; median/MAD z-score explanations,
severity rules, thread-safe history, cooldown-aware alerts, empirical calibration metadata.
Anomaly score is a `decision_function` value - never a failure probability.

## 7. SQLite database

SQLAlchemy 2.0 ORM (12 tables across 4 Alembic migrations), UTC timestamps, FKs and CHECK
constraints, composite descending time-series indexes, atomic per-tick persistence and
snapshot immutability for reviews/reports.

## 8. FastAPI APIs

43 endpoint operations under `/api/v1` (health, machines, simulator, predictions, anomalies,
alerts, maintenance, recommendations, reports, assistant), strict Pydantic contracts,
centralized `{error, message, request_id}` errors and optional API-key gating.

## 9. React dashboard

Eleven pages (Overview, Machines, Machine Detail, Live Monitoring, Failure Prediction,
Anomaly Detection, Alerts, Maintenance center, AI Assistant, Reports, Settings) behind a
collapsible sidebar with live backend/simulator indicators.

## 10. RAG assistant

Validated uploads (PDF/DOCX/TXT) -> page/section-aware extraction -> chunking -> local
embeddings -> ChromaDB -> cosine retrieval with a relevance gate -> Gemini grounded answer
(or an honest insufficient-evidence reply) -> citations (document, page, section, chunk,
excerpt) -> persisted conversations. Live Gemini generation is **unverified** here (no API key).

## 11. Maintenance recommendation engine

Evidence collection (machine, readings, prediction, anomaly, documents) -> immutable
fingerprinted snapshot -> eight documented rules (R001-R008) -> optional validated Gemini
explanation -> dedupe/supersede -> explicit human approve/reject with reviewer id. No
component can self-approve.

## 12. PDF report generation

Five report types rendered with ReportLab + Matplotlib (cover with disclaimer, machine
overview, sensor statistics and charts, separate prediction/anomaly sections,
recommendations with approval states, limitations) and validated (signature, size, parse,
page count, footer "Page X of Y") before being marked COMPLETED.

## 13. Docker deployment

Multi-stage backend image (CPU-only torch index, non-root user, health check) and a Nginx
frontend image with SPA fallback and `/api/` proxy; Compose binds both ports to
`127.0.0.1` and persists all runtime data in the `mechpulse-data` volume. See
`reports/TASK_14_SECURITY_DEPLOYMENT_COMPLETION_REPORT.md` for build/health results.

## 14. Final folder structure

```text
MechPulse/
├── backend/ (app/{api,core,database,ml,simulator,anomaly,rag,maintenance,reporting,services},
│             alembic/, scripts/, trained_models/ (git-ignored), data/ (git-ignored),
│             Dockerfile, requirements.txt)
├── frontend/ (src/{api,components,hooks,lib,pages,test}, Dockerfile)
├── docker/ (nginx.conf, backend-entrypoint.sh)
├── tests/ (pytest suite)
├── reports/, notebooks/, documents/
├── docker-compose.yml, .dockerignore, .env.example, README.md
```

## 15. Installation instructions

Local: create/activate `.venv` (Python 3.10), `pip install -r backend/requirements.txt`,
copy `.env.example` to `.env`, run `alembic upgrade head` from `backend/`, start
`uvicorn app.main:app --workers 1`, and `npm install && npm run dev` in `frontend/`.
Docker: `docker compose build && docker compose up -d` (see README).

## 16. Configuration instructions

All configuration is environment-driven via `.env` (never committed): database URL,
CORS origins, optional API key, simulator settings, RAG paths/limits, and the optional
`GEMINI_API_KEY`/`GEMINI_MODEL`. See `.env.example` for the full list.

## 17. Run instructions

Backend: `cd backend && ..\.venv\Scripts\python.exe -m uvicorn app.main:app --workers 1`.
Frontend: `cd frontend && npm run dev` (set `VITE_API_BASE_URL` if the backend is not on
`http://127.0.0.1:8000`). Docker: `docker compose up -d`, dashboard at
`http://localhost:5173`.

## 18. API endpoint inventory

43 operations under `/api/v1`: health (2), machines (5), simulator (3), predictions (2),
anomalies (2), alerts (3), maintenance status (2), recommendations (9), reports (6),
assistant (11).

## 19. Test results

| Suite | Result |
|---|---|
| Backend pytest | 323 passed, 15 warnings |
| Frontend Vitest | 41 passed (5 files) |
| pip check | No broken requirements |
| npm audit | 0 vulnerabilities |
| Frontend production build | success |

## 20. Security review

Fixed in Task 14: upload cap now honours configuration; security headers added;
credential fields are `SecretStr`; CORS env parsing fixed for comma-separated origins.
Verified controls: request-id on every response, opaque 500s, credential-scrubbed logs,
trusted-directory model loading with SHA-256, UUID storage filenames, explicit CORS
allowlist. Open limitation: no authenticated user identity (optional shared API key only).

## 21. Screenshots

`reports/figures/` - task9_overview.png, task9_monitoring.png, task9_alerts.png,
task10_monitoring.png, task10_alerts.png, task11_assistant.png, task12_maintenance.png,
task13_reports.png (each captured from the genuinely running application).

## 22. Known limitations

- No authentication/authorization beyond an optional shared API key; approval reviewers are self-declared.
- Live Gemini generation and explanations unverified without credentials.
- All data is synthetic (AI4I dataset and simulator); predictions and anomalies are decision support, not confirmed failures.
- No OCR for scanned PDFs; English-only chunking heuristics.
- `psycopg` (PostgreSQL driver) is not installed - SQLite is the only verified backend.
- Single-worker deployment required (in-process runner state).

## 23. GitHub repository and final commit

Repository: `saurabh876724/MechPulse-Genesis`, branch `main`. Final commit `71e506a` (`build: harden MechPulse and add Docker deployment`), pushed and verified against `origin/main`.

## 24. Suggested future improvements

- Real authentication (OIDC/session) plus role-based approval identities.
- Live Gemini integration tests with credentials.
- PostgreSQL deployment (the URL seam is in place).
- Scheduled retention jobs and report expiry.
- Public hosting with TLS once authentication exists.
