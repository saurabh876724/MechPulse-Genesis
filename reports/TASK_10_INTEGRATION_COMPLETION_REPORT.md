# Task 10 Completion Report — Frontend/Backend Integration

Date: 2026-12-08
Commit: `7e2736b` (feat(integration): complete end-to-end dashboard and backend integration)
Push status: pushed to `origin/main` (remote HEAD verified)

## Backend routes verified

All 17 `/api/v1` endpoints exercised during the end-to-end workflow (health, health/ready, machines, machine detail, readings, simulator start/stop/status, predictions/failure, machine predictions, anomalies/detect, machine anomalies, alerts list/get/patch, maintenance-status, maintenance overview).

## Frontend pages verified

Overview, Machines, Machine Detail, Live Monitoring, Failure Prediction, Anomaly Detection, Alerts, Maintenance, AI Assistant (honest not-configured state), Reports (disabled controls), Settings - all ten routes render and use real API data with loading, error, and empty states.

## Verification questions resolved

- **Overview "9 active alerts" vs Alerts page "17 alerts"**: legitimate difference of concepts, now made explicit. Overview counts only `OPEN` alerts and its KPI is labelled "Active alerts" with the hint "Open alerts only"; the Alerts page lists full history across statuses. Both derive from the same `GET /alerts` payload.
- **Counters cross-checked** against a live run: runner reported 3 cycles / 15 readings; the database held exactly 15 readings and 15 anomaly rows (5 machines per cycle), 5 machine rows, 2 model metadata rows. Counts agree.

## Bugs discovered and fixed

1. **Missing data counted as healthy** (`Overview.tsx`): machines with no severity were counted under "Normal". Fixed: a separate "No data" KPI; missing data is never labelled healthy.
2. **"Last update" assumed list order**: took `alertList[0]` without sorting. Fixed: max timestamp over the list.
3. **Alert-count labelling ambiguity**: per-machine badge now reads "N open" and the KPI carries an explicit hint.
4. (Task 9 follow-up) sensor trend charts collapsed when several readings shared a timestamp label - fixed by plotting on a unique index with a time formatter and auto-scaled domains.

## API contract validation

- Pydantic response schemas match the TypeScript interfaces in `frontend/src/api/types.ts` (field-by-field inspection of `backend/app/api/schemas.py`).
- Timestamps are timezone-aware UTC on the backend and rendered with `toLocaleString` in the browser.
- Machine IDs are stable (`MCH-001`…`MCH-005`).
- `failure_probability` (0-1 with the metadata threshold) and `anomaly_score` (`score_type: decision_function`) are displayed in separate surfaces and never merged; both pages carry explicit "not interchangeable" notes.
- Prediction output is labelled "Model output - not a confirmed machine failure".
- Simulated readings carry `data_source: SIMULATED` / `is_synthetic: true` badges; the prediction form sends only the six AI4I features (asserted in tests) - pressure and vibration go only to Sentinel.

## Database integration results

Verified against an isolated scratch database (`e2e_verify.db`, created by `alembic upgrade head`, deleted afterwards - the development database was never touched):

| Check | Result |
|---|---|
| Readings persisted | 140 rows after the run |
| Alerts persisted | 14 rows |
| Alert acknowledgement persisted | `ALERT-000012` stayed ACKNOWLEDGED |
| Predictions persisted | 1 row (threshold 0.28988516330718994 recorded) |
| Anomalies persisted | 141 rows for MCH-001 |
| Survived backend restart | Yes - all counts identical in a fresh process |

## End-to-end workflow results

1. Backend started on :8766 against the migrated scratch DB.
2. `/health/ready` returned `database_connected: true`, `models_loaded: true`.
3. Five machines returned.
4. Simulator started via the API.
5-7. Readings generated, persisted, and retrieved (54 at first check, 140 total).
8. Readings displayed on the Monitoring page (screenshot `task10_monitoring.png`).
9. Six AI4I features submitted.
10. Stored decision threshold (0.2899) returned and used.
11. Prediction persisted.
12. Seven Sentinel channels submitted.
13. Anomaly result persisted (score -0.1754, CRITICAL, affected vibration/pressure/process temperature).
14. Alerts generated and persisted.
15. Results shown in the dashboard.
16. Alert filter (`machine_id=MCH-001` → 4) and PATCH to ACKNOWLEDGED verified.
17-18. Backend restarted; persisted records still served; Alerts page shows the ACKNOWLEDGED state after refresh (`task10_alerts.png`).
19-20. Simulator stopped; status reports `running: false`.

Conditions that did not occur: no alert reached a non-WARNING severity in the simulator run (the manual extreme reading produced a CRITICAL detection); the resolved-alert path was covered by the frontend unit tests rather than the live run.

## Frontend automated tests

Framework added: Vitest 5 + React Testing Library 16 + user-event + jest-dom.

```powershell
cd frontend
npm test    # 2 files, 16 tests passed
```

Coverage: routing (incl. 404), Overview rendering and active-alert counting, no-data handling, honest empty state, loading state, API error state with retry, machine inventory filter, simulator start/stop controls, prediction payload uses exactly the six features, prediction error display, anomaly payload uses all seven channels with a not-a-probability note, alerts severity filter and acknowledge action, maintenance approval state (NOT ISSUED / PENDING).

Playwright end-to-end tests were not added; the workflow above was executed live against the real servers instead.

## Backend test results

```powershell
$env:DATABASE_URL_TEST="sqlite:///./test_run.db"
.\.venv\Scripts\python.exe -m pytest -q   # 251 passed, 15 warnings
.\.venv\Scripts\python.exe -m pip check    # No broken requirements found.
```

## Production build results

`npm run build` (tsc + Vite) succeeds. Route-level code splitting added: main entry chunk reduced from ~736 kB to 288 kB (91 kB gzip), each page is its own chunk, and shared Recharts code is a separate 412 kB chunk (117 kB gzip). No chunk-size warning on the entry.

## Known failures

None.

## Remaining limitations

- ESLint is not run: typescript-eslint does not support the project's TypeScript 7, and downgrading TypeScript to satisfy the linter was rejected. `tsc -b` remains the static-analysis gate.
- No Playwright/browser-level automated suite; live verification is manual + screenshot based.
- The Recharts shared chunk is still large; further splitting is possible but not currently warranted.

## Changed files

- `frontend/src/pages/Overview.tsx` - no-data KPI, sorted last update, alert label fixes
- `frontend/src/pages/Monitoring.tsx`, `frontend/src/pages/MachineDetail.tsx` - chart fixes
- `frontend/src/App.tsx` - lazy-loaded routes
- `frontend/src/test/` - `setup.ts`, `fixtures.ts`, `app.test.tsx`, `pages.test.tsx`
- `frontend/vite.config.ts` - Vitest configuration
- `frontend/package.json` / `package-lock.json` - test tooling
- `reports/figures/task10_monitoring.png`, `task10_alerts.png`
- `reports/TASK_10_INTEGRATION_COMPLETION_REPORT.md`

## Git

Commit hash: `7e2736b`
Push: pushed to `origin/main` (verified `ce71716..7e2736b`, local HEAD == remote HEAD)
