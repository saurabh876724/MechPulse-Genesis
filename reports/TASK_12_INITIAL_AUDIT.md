# Task 12 Initial Audit

Date: 2026-12-10

## Repository state

- Path `C:\Users\Saurabh\OneDrive\Desktop\MechPulse`, branch `main`, HEAD == `origin/main` at `f36054c`.
- Working tree: only the two pre-existing calibration edits, preserved untouched.

## Baseline results

| Check | Result |
|---|---|
| Backend pytest | 272 passed, 15 warnings |
| Frontend Vitest | 3 files, 23 tests passed |
| Frontend build | success |
| pip check | clean |

## Existing relevant services

- **Failure prediction**: hardened `ModelBundle` inference (`app/ml/`), persisted via `DatabaseTelemetryRepository.predictions()`.
- **Sentinel**: per-machine Isolation Forests, severity rules, alerts (`app/anomaly/`), persisted via `anomalies()` and `alerts()`.
- **Simulator/telemetry**: `DatabaseTelemetryRepository.readings()` returns full `SensorReading` history per machine; 5 virtual machines in the simulator registry.
- **RAG**: `AssistantService.retrieve()` returns `RetrievedChunk`s with document metadata; `build_citations()` produces validated citations. Vector store and embeddings are reusable as-is.
- **Maintenance API**: `GET /machines/{id}/maintenance-status` and `GET /maintenance/overview` are read-only status views. The Maintenance page shows evidence and "Recommendation: NOT ISSUED / Human approval: PENDING" placeholders.

## Current database schema

8 tables (7 telemetry/reference + 4 assistant tables = 11 total across migrations `4aef954b4430`, `dcbab0b52dea`). No recommendation table exists.

## Available prediction information

`FailurePredictionRecord`: machine_id, recorded_at, failure_probability, prediction, decision_threshold, model_version, provenance.

## Available anomaly information

`AnomalyDetectionRecord`: machine_id, recorded_at, anomaly_score, anomaly_detected, severity, status, affected_parameters, model_version, decision_threshold, max_abs_z_score.

## Available machine sensor history

Full `SensorReading` rows (7 channels, UTC timestamp, sequence, condition, provenance, session) per machine.

## RAG retrieval capabilities

Document registry, ChromaDB retrieval with similarity floor, citation construction with page/section/excerpt. Gemini generation is unverified locally (no key).

## Missing functionality

- Recommendation data model, rule engine, evidence aggregation, approval workflow, APIs, and the Maintenance-page recommendation center.
- No trend-analysis helper over sensor history.

## Existing API contracts

17 core + 11 assistant endpoints under `/api/v1` with `{error, message, request_id}` error bodies.

## Design decisions for Task 12

- Deterministic rules decide the category; Gemini only explains, never decides or approves.
- Reviewer is an explicitly supplied operator identifier (no authentication exists in this app).
- Evidence is snapshotted as immutable JSON on creation; changed evidence yields a superseded recommendation instead of silent mutation.
