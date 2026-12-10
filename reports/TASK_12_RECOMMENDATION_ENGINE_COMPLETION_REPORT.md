# Task 12 Completion Report — Evidence-Based Maintenance Recommendation Engine

Date: 2026-12-10
Commit: `45d5e59` (feat(maintenance): implement evidence-based recommendation engine)
Push status: pushed to `origin/main` (remote HEAD verified)

## Recommendation architecture

```text
machine + readings + prediction + anomaly + retrieved documents   (evidence collection)
        -> validated immutable snapshot (fingerprint)
        -> deterministic rule engine (R001-R008)
        -> optional Gemini explanation (validated, never decides)
        -> SQLite persistence (dedupe / supersede)
        -> human review (approve / reject with reviewer id)
        -> React recommendation center
```

Modules in `backend/app/maintenance/`: `trends.py`, `evidence.py`, `rules.py`,
`recommendation_service.py`, `explanation.py`.

## Evidence sources

- Machine context from the simulator registry; readings, predictions, and anomalies from the SQLite repository (real persisted data only).
- Maintenance documentation through the Task 11 retrieval service with its citation metadata.
- Missing sources are recorded explicitly (`missing` list); missing data is never treated as healthy; readings older than 1 h are flagged stale.

## Rule definitions (v1.0)

| Rule | Trigger | Category | Priority |
|---|---|---|---|
| R001 | No readings stored | DATA_REVIEW_REQUIRED | LOW |
| R002 | Newest reading older than 1 h | DATA_REVIEW_REQUIRED | LOW |
| R003 | Sentinel anomaly, WARNING | INVESTIGATE_ANOMALY | MEDIUM |
| R004 | Sentinel anomaly, CRITICAL | HUMAN_INSPECTION_RECOMMENDED | HIGH |
| R005 | Failure model predicts failure (p > threshold) | REVIEW_FAILURE_PREDICTION | MEDIUM |
| R006 | Anomaly/positive prediction but no documents retrieved | DOCUMENTATION_REVIEW_REQUIRED | MEDIUM |
| R007 | Tool wear rising trend (>= 5 readings) | MONITOR_MACHINE | LOW |
| R008 | Evidence complete, nothing triggered | MONITOR_MACHINE | LOW |

Related evidence is grouped into one recommendation; every rule's limitations are stored with the output.

## Data model

`maintenance_recommendations` (migration `1ae228c0eb05`): immutable `evidence_snapshot` JSON + `evidence_fingerprint`, rule and model versions, status/approval CHECK constraints (a decided row must have reviewer and timestamp), `(machine_id, generated_at DESC)` and status indexes.

## API endpoints

`POST /maintenance/recommendations/generate`, `GET /maintenance/recommendations` (filters + pagination), `GET /maintenance/recommendations/counts`, `GET /maintenance/recommendations/{id}`, `GET /maintenance/recommendations/{id}/evidence`, `GET /machines/{id}/recommendations`, `POST .../{id}/review`, `POST .../{id}/approve`, `POST .../{id}/reject`.

## Approval lifecycle

PROPOSED/PENDING -> UNDER_REVIEW -> ACCEPTED/APPROVED or REJECTED/REJECTED. Reviewer identifier is mandatory (no authentication exists, so it is an explicit operator-supplied id). Invalid or repeated transitions return `409`. Nothing in the system (including Gemini) can approve.

## Frontend implementation

Maintenance page rebuilt as a recommendation center: real counts, generate panel, searchable/filterable list, detail with inspectable evidence (prediction, anomaly, trends, document citations, missing information, model versions, explanation source), and a review panel requiring a deliberate reviewer action before approve/reject.

## RAG integration

Document evidence uses the existing ChromaDB retrieval and `build_citations()`; citations appear only when actually retrieved. In this environment's verification no documents were indexed, so the engine explicitly reported "no supporting maintenance documentation retrieved" and proposed human inspection instead of a procedure.

## Gemini configuration status

`GEMINI_API_KEY` is not configured on this machine. All recommendations were generated deterministically with `explanation_source = UNAVAILABLE`. Gemini was exercised only through stubbed providers in tests (valid, malformed, and failing outputs); live Gemini explanations remain unverified.

## Actual automated test results

```powershell
$env:DATABASE_URL_TEST="sqlite:///./test_run.db"
.\.venv\Scripts\python.exe -m pytest -q   # 298 passed, 15 warnings
.\.venv\Scripts\python.exe -m pip check    # No broken requirements found.

cd frontend
npm test                                  # 4 files, 33 tests passed
npm run build                             # tsc + vite build succeeded
```

New: 23 engine tests (`tests/test_maintenance_engine.py`) and 3 API integration tests
(`tests/test_recommendation_api.py`); 10 frontend tests (`src/test/maintenance.test.tsx`).

## Manual verification (live backend :8768, scratch DB)

1. Readiness with database connected. 2-3. MCH-001 retrieved.
4-5. Simulator readings collected; prediction p=0.9985 (label 1, threshold 0.2899).
6. Sentinel detection: CRITICAL, score -0.1754.
8-11. Recommendation generated (`HUMAN_INSPECTION_RECOMMENDED`, HIGH, PROPOSED/PENDING), evidence snapshot contained the prediction, anomaly, 11 readings, and explicit missing-document note; retrieved via API.
14. Approved explicitly by `operator-1` with a comment.
16. A second recommendation (MCH-002) rejected by `operator-2`.
18. Re-approving the rejected one returned `409`.
19. MCH-005 (quiet machine) produced a limited `MONITOR_MACHINE` / LOW response.
15/17. After a backend restart, the approval and rejection states, reviewer ids, and comments persisted.
12. The Maintenance page displays the persisted recommendations (screenshot).

## Screenshots

`reports/figures/task12_maintenance.png` - recommendation center after restart (3 recommendations: 1 pending, 1 approved, 1 rejected).

## Known limitations

- Live Gemini explanations unverified (no key); deterministic engine is fully functional without it.
- Reviewer identity is self-declared (no authentication system exists in the app).
- Document evidence depends on uploaded documents; none were indexed during manual verification.
- The relevance floor inherited from Task 11 is a similarity threshold, not calibrated confidence.

## Changed files

- `backend/app/maintenance/` (trends, evidence, rules, recommendation_service, explanation, `__init__`)
- `backend/app/api/recommendation_schemas.py`, `backend/app/api/routes/recommendations.py`, `backend/app/api/router.py`
- `backend/app/database/models.py`, `backend/alembic/versions/20261210_1ae228c0eb05_maintenance_recommendations.py`
- `backend/app/main.py`
- `frontend/src/api/types.ts`, `frontend/src/api/client.ts`, `frontend/src/pages/Maintenance.tsx`
- `frontend/src/test/maintenance.test.tsx`, `frontend/src/test/pages.test.tsx`
- `tests/test_maintenance_engine.py`, `tests/test_recommendation_api.py`
- `reports/TASK_12_INITIAL_AUDIT.md`, `reports/TASK_12_RECOMMENDATION_ENGINE_COMPLETION_REPORT.md`, `reports/figures/task12_maintenance.png`

## Git

Commit hash: `45d5e59`
Push: pushed to `origin/main` (verified `f36054c..45d5e59`, local HEAD == remote HEAD)
