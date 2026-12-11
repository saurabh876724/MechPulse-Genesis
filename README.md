# MechPulse Genesis

**Application:** MechPulse AI

**Tagline:** Predict Failures. Prevent Downtime. Improve Performance.

**Intelligent Predictive Maintenance & Industrial Intelligence Platform**

## Objective

Predict equipment failures before they happen, detect abnormal machine behaviour in real time, and give maintenance teams an AI assistant that answers questions grounded in their own technical documentation.

## Description

MechPulse AI ingests industrial sensor data (live or simulated), runs machine-learning models for failure prediction and anomaly detection, and exposes results through a REST API and a web dashboard. A Retrieval-Augmented Generation (RAG) module, powered by Google Gemini, lets users query maintenance manuals and reports in natural language.

## Operational Distinctions

These concepts are deliberately kept separate and must not be conflated:

| Concept | Meaning in MechPulse | Produced by |
|---|---|---|
| **Predicted Failure** | A supervised model probability (`failure_probability` in [0, 1]) that a machine will fail, compared against a validated `decision_threshold` | Task 4 Random Forest / XGBoost pipelines |
| **Anomaly** | Unusual sensor behaviour relative to a per-machine NORMAL baseline. The score is Isolation Forest `decision_function` output, **not** a probability | Task 6 MechPulse Sentinel |
| **Simulated Condition** | The NORMAL / WARNING / CRITICAL operating mode requested from the virtual simulator. It shapes generated sensor values; it is not a diagnosis | Task 5 virtual simulator |
| **Actual Failure** | The AI4I `Machine failure` label (and five failure-mode labels) in the historical dataset. It is the supervised target only and is never used to train Sentinel | AI4I 2020 dataset |

An anomaly is not a confirmed mechanical fault, and a CRITICAL severity is a configurable escalation category, not a certified safety determination.

## Current Development Status

| Task | Scope | Status |
|---|---|---|
| 1 | Project foundation (FastAPI skeleton, config, repository layout) | Implemented |
| 2 | AI4I dataset exploration, EDA report, 10 figures | Implemented |
| 3 | Leakage-safe preprocessing and feature selection | Implemented |
| 4 | Random Forest / XGBoost failure prediction engine | Implemented |
| 5 | Virtual industrial machine simulator | Implemented |
| 6 | MechPulse Sentinel Isolation Forest anomaly detection | Implemented |
| 6.1 | ML inference and artifact hardening | Implemented |
| 6.2 | Sentinel calibration and metadata validation | Implemented |
| 6.3 | Documentation and README synchronization | Implemented |
| 7 | FastAPI REST API (inference, Sentinel, managed simulator) | Implemented |
| 8 | Database persistence (SQLAlchemy 2.0 + Alembic, SQLite now) | Implemented |
| 9 | React dashboard | Implemented |
| 10 | Frontend/backend integration | Implemented |
| 11 | RAG maintenance knowledge assistant | Implemented |
| 12 | Maintenance recommendation engine | Implemented |
| 13 | PDF maintenance reporting | Implemented |
| 14 | Security hardening, Docker, deployment | Implemented |

Public cloud hosting and a real authentication system remain future milestones.

The `/api/v1` REST API is implemented with persistent storage behind `TelemetryRepositoryProtocol`, the React dashboard is integrated with it, the AI Assistant is a real document-grounded RAG pipeline, and maintenance recommendations plus downloadable PDF reports are generated from persisted data. Security hardening and Docker deployment are not implemented yet.

## Architecture

```text
AI4I 2020 CSV (backend/data/raw/ai4i2020.csv, git-ignored)
        |
        v
Task 3 preprocessing: validation, feature selection, stratified split,
training-only ColumnTransformer (app/ml/preprocessing.py)
        |
        v
Task 4 failure prediction: Random Forest / XGBoost pipelines
(app/ml/model_training.py, model_evaluation.py)
        |
        v
Task 6.1/6.2 hardened inference: metadata bundle loader, trusted directory,
SHA-256 verification, 6-feature contract, threshold propagation
(app/ml/model_loader.py, inference_schemas.py, prediction.py)
        |
        v
Predicted Failure (failure_probability + decision_threshold + model_version)

Task 5 virtual simulator (app/simulator/)
5 virtual machines x 7 sensor channels, tagged data_source="SIMULATED"
        |
        v
Task 6 Sentinel (app/anomaly/)
7-channel extraction -> per-machine Isolation Forest -> anomaly score,
severity, history, alerts
        |
        v
Anomaly (decision_function score, not a probability)
```

The two pipelines are intentionally separate: Sentinel consumes seven channels (including pressure and vibration), while failure prediction consumes exactly the six AI4I features. Sentinel never uses AI4I failure labels.

Task 7 exposes both pipelines through a FastAPI service (`/api/v1`): the failure-prediction bundle and the per-machine Sentinel detectors are loaded once at startup into `app.state.model_registry`, a managed in-process simulator runner feeds readings through Sentinel, and results are served from a bounded in-memory telemetry repository behind a storage-agnostic protocol (`TelemetryRepositoryProtocol`) so Task 8 can swap in PostgreSQL.

## Implemented Features

- **Failure prediction** (Task 4): Random Forest and XGBoost pipelines with a shared preprocessor; inner-validation tuning; recall-preferring threshold selection; outer-test evaluation performed once.
- **Hardened inference** (Task 6.1): model-plus-metadata bundle loading, exact six-feature Pydantic contract (`extra="forbid"`), explicit positive-class mapping, metadata threshold propagation, simulator provenance passthrough.
- **Virtual simulator** (Task 5): five seeded machines (Motor, Pump, Compressor, Fan, Conveyor), seven sensor channels, NORMAL / WARNING / CRITICAL conditions, CSV/JSON export.
- **Anomaly detection** (Task 6): per-machine Isolation Forest, robust median/MAD z-score explanations, severity rules, thread-safe history, cooldown-aware alerts.
- **Sentinel hardening** (Task 6.2): per-machine empirical calibration manifest, monotone severity thresholds, metadata invariants, artifact SHA-256 verification, typed errors.
- **REST API** (Task 7): versioned `/api/v1` routers for health, machines, simulator control, failure prediction, anomaly detection, alerts, and maintenance status; startup model loading, non-blocking CPU inference via the threadpool, structured request logging with credential scrubbing, centralized error responses, optional `X-API-Key` authentication, and environment-driven CORS.

## Technology Stack (verified versions)

Versions below were verified inside the existing `.venv` (Python 3.10.0).

| Layer | Technology |
|---|---|
| Language | Python 3.10 |
| Backend API | FastAPI 0.115.6, Uvicorn 0.32.1 |
| Configuration | pydantic 2.10.4, pydantic-settings 2.7.0, python-dotenv 1.0.1 |
| Data exploration | pandas 2.2.3, NumPy 1.26.4, Matplotlib 3.9.4, Seaborn 0.13.2, Jupyter |
| Machine Learning | scikit-learn 1.7.2, XGBoost (CPU) 2.1.4 |
| Anomaly Detection | Isolation Forest (scikit-learn, per-machine, unsupervised) |
| Serialization | joblib 1.6.0 |
| Testing | pytest 8.3.4, Vitest 5 + React Testing Library (frontend) |
| RAG | ChromaDB 1.5.9, Sentence Transformers 5.7.0 (`all-MiniLM-L6-v2`, CPU), google-genai 2.33.0 (Gemini) |
| LLM / RAG | Google Gemini + ChromaDB vector store |
| Database | SQLite (dev) -> PostgreSQL *(planned)* |
| Frontend | React 19 + TypeScript + Vite 8 + Tailwind CSS 4 |
| Containerisation | Docker, Docker Compose *(planned)* |

## Folder Structure

```text
MechPulse/
├── backend/
│   ├── app/
│   │   ├── api/                # Task 7 routers, schemas, middleware, exception handlers
│   │   │   └── routes/          # health, machines, simulator, predictions, anomalies, alerts, maintenance
│   │   ├── core/               # Task 7 settings, error types, structured logging, API-key security
│   │   ├── database/           # Task 8 SQLAlchemy models, engine/session, repository, Alembic
│   │   ├── ml/                 # preprocessing, training, evaluation, hardened inference
│   │   ├── simulator/          # Task 5 virtual machines and sensors
│   │   ├── anomaly/            # Task 6 Sentinel detection, severity, history, alerts
│   │   ├── rag/                # Task 11 extraction, chunking, embeddings, vector store, LLM, services
│   │   ├── services/           # Task 7 model registry, simulator runner, telemetry repository
│   │   └── main.py             # FastAPI application factory and lifespan
│   ├── data/
│   │   ├── raw/                # AI4I CSV (git-ignored)
│   │   ├── processed/          # preprocessing artifacts (git-ignored)
│   │   └── simulated/          # simulator exports (git-ignored)
│   ├── scripts/                # dataset, training, simulator, manifest utilities
│   ├── trained_models/         # joblib models + metadata (git-ignored)
│   └── requirements.txt
├── frontend/                   # empty (later)
├── documents/                  # manuals / docs for RAG (empty)
├── notebooks/                  # EDA and model-training notebooks
├── reports/                    # five reports + figures/
├── tests/                      # pytest suite
├── docker/                     # empty
├── .env.example
├── .gitignore
├── README.md
├── docker-compose.yml          # placeholder, no services
└── .venv/                      # existing virtual environment (git-ignored)
```

## Quick Start (1 Command)

From the repository root, one command starts everything (backend + migrations + frontend):

```powershell
.\run.ps1      # PowerShell
```

or double-click / run:

```bat
run.bat
```

The launcher applies pending Alembic migrations (never resets data), waits for the backend health endpoint, then starts Vite. Dashboard: `http://localhost:5173` - API docs: `http://127.0.0.1:8000/docs`. Press **Ctrl+C** to stop both. It starts only the processes it owns and reports (never kills) anything already using the ports; pass `-BackendPort` / `-FrontendPort` to change them.

## Installation & Environment Setup (Windows 11)

Use the existing project `.venv`; do not create a second environment.

```powershell
cd C:\Users\Saurabh\OneDrive\Desktop\MechPulse

# Only if the environment does not exist yet (Python 3.10)
py -3.10 -m venv .venv

# Activate
.\.venv\Scripts\Activate.ps1
#    If blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

# Install backend dependencies
python -m pip install --upgrade pip
pip install -r backend\requirements.txt

# Create your local environment file (see Configuration below)
Copy-Item .env.example .env

# Sanity check
cd backend
python -c "from app.main import app; print(app.title)"
```

In VS Code: `Ctrl+Shift+P` -> **Python: Select Interpreter** -> `.venv\Scripts\python.exe`.

## Docker Deployment (Task 14)

Reproducible local deployment with Docker Compose (backend + Nginx-served frontend). Both ports bind to `127.0.0.1` only - there is no authentication system, so this is for local or trusted-network use.

```bash
# One-time: create your environment file (placeholders only)
cp .env.example .env        # optionally set GEMINI_API_KEY

docker compose build
docker compose up -d
docker compose ps           # wait for backend "healthy"
```

- Dashboard: `http://localhost:5173` (Nginx serves the SPA and proxies `/api/` to the backend).
- API docs: `http://localhost:8000/docs` (SQLite, uploaded documents, ChromaDB data, and reports persist in the named volume `mechpulse-data`).

```bash
docker compose logs -f backend
docker compose down         # keeps data (never use `down -v` for normal shutdown)
```

Migrations run automatically on container start (`docker/backend-entrypoint.sh` → `alembic upgrade head`). For existing volumes with old data, the same command applies pending migrations safely.

Deployment topology:

```text
Browser -> 127.0.0.1:5173 -> [frontend container: Nginx]
                              |-- static React SPA (deep-link fallback)
                              `-- /api/ proxy --> [backend container: uvicorn :8000]
                                                    |-- SQLite, uploads, ChromaDB, PDFs
                                                    `-- volume: mechpulse-data
```

## AI4I 2020 Dataset

- **Dataset:** AI4I 2020 Predictive Maintenance Dataset
- **Source:** [UCI Machine Learning Repository](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset)
- **DOI:** [10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C)
- **License:** [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- **Raw file:** `backend/data/raw/ai4i2020.csv` (intentionally excluded from Git)
- **SHA-256 (verified):** `dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e`
- **Rows / columns:** 10,000 / 14; 339 failure records (3.39% prevalence)

> **Synthetic-data disclosure:** The AI4I 2020 dataset is itself synthetic. It was generated for predictive-maintenance benchmarking, not collected from commissioned industrial equipment. Every result in this repository is experimental evidence on synthetic data and is not a claim of real-world industrial accuracy.

```powershell
# Download the official CSV unchanged (an existing file is preserved)
.\.venv\Scripts\python.exe backend\scripts\download_ai4i2020.py
```

## Model Training & Evaluation

```powershell
# Task 3: preprocessing artifacts
.\.venv\Scripts\python.exe backend\scripts\prepare_dataset.py

# Task 4: train, validate, evaluate, and serialize RF/XGBoost
.\.venv\Scripts\python.exe backend\scripts\train_models.py
```

**Historical results** (recorded in `reports/ML_Model_Comparison_Report.md` and re-verified against `backend/trained_models/model_metadata.json`):

| Model | Decision threshold | Test ROC-AUC | Test PR-AUC | Test recall | Test F1 |
|---|---:|---:|---:|---:|---:|
| Random Forest | 0.095 | 0.964073 | 0.772695 | 0.882353 | 0.555556 |
| XGBoost (selected) | 0.28988516330718994 | 0.972971 | 0.814430 | 0.882353 | 0.547945 |

XGBoost was selected by inner-validation PR-AUC. Both models detect 60 of 68 test failures. The outer test set was never used for tuning or selection. Trained model binaries and `model_metadata.json` are git-ignored; the figures below are regenerated by `train_models.py`.

Reports: `reports/ML_Preprocessing_Report.md`, `reports/ML_Model_Comparison_Report.md`.

## Failure Prediction Usage

The inference contract accepts exactly the six AI4I features and rejects any extra field (for example pressure or vibration):

```python
from app.ml.model_loader import load_model_bundle
from app.ml.prediction import predict_failure_from_bundle

bundle = load_model_bundle("xgboost")  # trusted directory + SHA-256 verified
result = predict_failure_from_bundle(
    bundle,
    {
        "Type": "M",
        "Air temperature [K]": 298.0,
        "Process temperature [K]": 308.0,
        "Rotational speed [rpm]": 1500.0,
        "Torque [Nm]": 40.0,
        "Tool wear [min]": 10.0,
    },
    provenance={
        "machine_id": "MCH-001",
        "data_source": "SIMULATED",
        "is_synthetic": True,
        "recorded_at_utc": "2026-11-30T00:00:10Z",
    },
)
# Columns: failure_probability, prediction, decision_threshold, model_version,
#          machine_id, data_source, is_synthetic, recorded_at_utc
```

The decision threshold and model version always come from verified metadata, never a hard-coded 0.5. Provenance fields are passed through to the output and never enter the six-feature vector.

## Virtual Machine Simulator

Five virtual machines with seven sensor channels each (`air_temperature_k`, `process_temperature_k`, `rotational_speed_rpm`, `torque_nm`, `tool_wear_min`, `pressure_bar`, `vibration_mm_s`). Every reading is tagged `data_source="SIMULATED"` and `is_synthetic=true`.

| Machine ID | Equipment |
|---|---|
| MCH-001 | Industrial Motor |
| MCH-002 | Industrial Pump |
| MCH-003 | Industrial Compressor |
| MCH-004 | Industrial Fan |
| MCH-005 | Industrial Conveyor |

```powershell
# Finite simulation with CSV/JSON export
.\.venv\Scripts\python.exe backend\scripts\run_simulator.py --cycles 20 --seed 42 --format both

# Mixed NORMAL/WARNING/CRITICAL conditions
.\.venv\Scripts\python.exe backend\scripts\run_simulator.py --cycles 20 --mixed --format csv
```

Report: `reports/Virtual_Simulator_Report.md`.

## Sentinel Anomaly Detection

```powershell
# Train per-machine Isolation Forests, calibrate, and save artifacts
.\.venv\Scripts\python.exe backend\scripts\train_anomaly_detector.py

# Register manifest fields (thresholds, SHA-256) without retraining
.\.venv\Scripts\python.exe backend\scripts\register_anomaly_manifest_fields.py
```

Sentinel is trained only on NORMAL simulator readings. Per-machine calibration records `decision_function` quantiles (min/p01/p50/p99/max) and NORMAL flag rates on independent NORMAL runs, with a maximum allowed flag rate of 0.05.

> **Calibration disclaimer:** Severity thresholds are statistical deviations from simulated NORMAL baselines, not certified industrial safety limits. The anomaly score is not a failure probability.

Observed scenario sensitivity with the production artifacts (20 cycles, seed 900): NORMAL 2% flagged, WARNING 90%, CRITICAL 100%. Per-machine NORMAL calibration flag rates are 1-2% (100 samples each). Report: `reports/Anomaly_Detection_Report.md`.

## REST API (Task 7)

Start the server from `backend/` (single worker is required because the simulator runner, telemetry buffer, and alert state are in-process):

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --workers 1 --port 8000
```

Interactive docs: `http://127.0.0.1:8000/docs`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/health` | Liveness |
| GET | `/api/v1/health/ready` | Readiness (models loaded, database reachable, simulator running) |
| GET | `/api/v1/machines` | List the five virtual machines |
| GET | `/api/v1/machines/{machine_id}` | Machine detail (404 if unknown) |
| GET | `/api/v1/machines/{machine_id}/readings` | Recorded simulator readings |
| POST | `/api/v1/simulator/start` | Start the managed simulator (202; 409 if already running) |
| POST | `/api/v1/simulator/stop` | Stop the managed simulator (409 if not running) |
| GET | `/api/v1/simulator/status` | Runner status (cycles, readings, interval) |
| POST | `/api/v1/predictions/failure` | Failure prediction from exactly six AI4I features |
| GET | `/api/v1/machines/{machine_id}/predictions` | Recorded failure predictions |
| POST | `/api/v1/anomalies/detect` | Sentinel detection from exactly seven channels |
| GET | `/api/v1/machines/{machine_id}/anomalies` | Recorded anomaly detections |
| GET | `/api/v1/alerts` | Sentinel alerts (optional `machine_id` filter) |
| GET | `/api/v1/alerts/{alert_id}` | One alert |
| PATCH | `/api/v1/alerts/{alert_id}` | Set alert status to `ACKNOWLEDGED` or `RESOLVED` |
| GET | `/api/v1/machines/{machine_id}/maintenance-status` | Latest probability, anomaly score, open alerts |
| GET | `/api/v1/maintenance/overview` | Maintenance status for all machines |

Key contracts:

- **Separate feature spaces.** Failure prediction accepts exactly the six AI4I features (`Type`, air/process temperature, rotational speed, torque, tool wear) and rejects pressure, vibration, or any other field with `422`. Anomaly detection accepts exactly seven simulator channels.
- **Separate scores.** `failure_probability` (with its metadata `decision_threshold`) and the Sentinel `anomaly_score` (`score_type: decision_function`) are never presented as interchangeable.
- **Provenance.** Simulated inputs are echoed back with `data_source: "SIMULATED"` and `is_synthetic: true`; provenance is never fed to the models.
- **Errors.** All errors return `{ "error", "message", "request_id" }` with opaque messages for 500s; every response carries an `X-Request-ID` header.
- **Optional auth.** With `API_KEY_ENABLED=true`, requests must send the key in the `X-API-Key` header (disabled by default for local development).

## Database (Task 8)

Persistence uses SQLAlchemy 2.0 with Alembic migrations. Development runs on SQLite (`sqlite:///./mechpulse.db`); the same code supports PostgreSQL by changing `DATABASE_URL` (e.g. `postgresql+psycopg://user:password@localhost:5432/mechpulse`), since all backend differences live in the engine URL.

**Schema (7 tables):** `machines`, `simulator_sessions`, `model_metadata` (metadata, checksums, and thresholds only - never model binaries), `sensor_readings`, `failure_predictions`, `anomaly_detections`, `maintenance_alerts`.

**Guarantees:**
- Foreign keys are enforced (SQLite runs with `PRAGMA foreign_keys=ON`), with `RESTRICT`/`SET NULL` delete rules.
- `CHECK` constraints reject probabilities outside [0, 1], thresholds outside (0, 1), negative tool wear or pressure, inconsistent anomaly status/severity, and contradictory provenance (`data_source`/`is_synthetic` must agree).
- Triggers reject predictions or detections whose provenance contradicts their stored reading.
- All timestamps are UTC (`TIMESTAMPTZ` on PostgreSQL); time-series tables carry `(machine_id, recorded_at DESC)` indexes.
- A simulator tick is written atomically: readings, detections, alerts, and session counters commit together or not at all.
- Startup seeding of the 5 machines and active model metadata is idempotent.

**Migrations (from `backend/`):**

```powershell
..\.venv\Scripts\python.exe -m alembic upgrade head     # apply
..\.venv\Scripts\python.exe -m alembic downgrade base   # revert
..\.venv\Scripts\python.exe -m alembic current          # current revision
```

**Retention:** time-series tables grow indefinitely by default. Set `TELEMETRY_RETENTION_DAYS` to prune older rows; `DatabaseTelemetryRepository.prune_older_than(cutoff)` performs the deletion (0 disables pruning).

**Tests:** database tests use `DATABASE_URL_TEST` only - they are skipped when it is unset and fail if it equals `DATABASE_URL`, so the development database is never touched. Each test runs in a rolled-back `SAVEPOINT`.

## RAG Maintenance Assistant (Task 11)

Upload PDF, DOCX, or TXT maintenance documents and ask questions answered strictly from retrieved evidence:

```text
Upload -> validation -> extraction (page/section metadata) -> chunking -> embeddings
      -> ChromaDB  ...  question -> query embedding -> retrieval -> relevance gate
      -> Gemini (grounded prompt) -> answer with citations -> persisted conversation
```

- **Endpoints** (`/api/v1/assistant`): `GET /status`, `POST|GET /documents`, `GET|DELETE /documents/{id}`, `POST /documents/{id}/reindex`, `POST /query`, `POST|GET /conversations`, `GET|DELETE /conversations/{id}`.
- **Embeddings:** `all-MiniLM-L6-v2` via Sentence Transformers on CPU (ONNX backend), loaded once per process.
- **Gemini:** backend-only key (`GEMINI_API_KEY`); without it, document retrieval still works and the query endpoint returns an honest `503` instead of a fake answer.
- **Grounding:** the prompt treats excerpts as untrusted reference data, forbids inventing specifications, intervals, or part numbers, and the assistant replies "I couldn't find sufficient supporting information…" when retrieval finds no relevant evidence (the LLM is not called).
- **Citations:** document name, page, section, chunk id, and excerpt - only from retrieved chunks.
- **Security:** generated storage filenames (no path traversal), extension + content validation, size limit, SHA-256 duplicate detection, scanned PDFs rejected (no fake OCR), documents never executed.
- **Config:** `GEMINI_API_KEY`, `GEMINI_MODEL`, `RAG_CHROMA_DIR`, `RAG_DOCUMENTS_DIR`, `EMBEDDING_MODEL_NAME`, `CHUNK_SIZE`, `CHUNK_OVERLAP`, `MAX_UPLOAD_SIZE_MB`, `RETRIEVAL_TOP_K`, `RETRIEVAL_MIN_SIMILARITY`.

**Known limitations:** live Gemini generation could not be verified on this machine (no API key); the relevance floor is a similarity threshold, not calibrated answer confidence; no OCR for scanned PDFs; ChromaDB and SQLite metadata are kept consistent by marking a document `FAILED` whenever vector indexing is incomplete.

## PDF Maintenance Reports (Task 13)

Generate downloadable PDF reports from persisted SQLite records:

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/reports/generate` | Generate a report (returns 201 with metadata) |
| GET | `/api/v1/reports` | History with filters (`report_type`, `machine_id`, `status`) |
| GET | `/api/v1/reports/counts` | Totals by status |
| GET | `/api/v1/reports/{report_id}` | One report's metadata |
| GET | `/api/v1/reports/{report_id}/download` | PDF download (`application/pdf`) |
| DELETE | `/api/v1/reports/{report_id}` | Delete metadata and file |

- **Report types:** `MACHINE`, `FLEET`, `RECOMMENDATIONS`, `ALERTS`, `PREDICTIONS`.
- **Layout:** cover + executive summary with disclaimer, machine overview, sensor analysis with embedded Matplotlib charts, predictive-maintenance findings (predictions and anomalies in separate sections), recommendations with distinct PENDING/APPROVED/REJECTED states, and a limitations/sources page. Every page carries a footer with the report ID and "Page X of Y".
- **Snapshot strategy:** the report row stores the exact JSON snapshot the PDF was rendered from (plus its SHA-256), so later database changes never alter an existing report.
- **Storage:** PDFs live under `REPORTS_DIR` (default `backend/data/reports/`, git-ignored) with UUID filenames only - no user-controlled paths.
- **Validation:** a report is marked `COMPLETED` only after the PDF signature, size, parseability, and page count are verified; failures are stored as `FAILED` with an error message and no file.
- **Troubleshooting:** if generation returns 400, check the machine ID and that `period_end >= period_start`; if 503, the reporting service failed to initialise - check the server log for `reporting_init_failed`.

## Testing

```powershell
$env:DATABASE_URL_TEST="sqlite:///./test_mechpulse.db"
.\.venv\Scripts\python.exe -m pytest -v
```

**Latest verified result:** `313 passed, 15 warnings` (with `DATABASE_URL_TEST` set; database tests skip otherwise). The warnings are third-party deprecations emitted inside `.venv` (Matplotlib/pyparsing and Starlette's anyio alias); none originates in MechPulse code. API tests are skipped automatically if the local model artifacts are absent.

Frontend:

```powershell
cd frontend
npm test          # Vitest + React Testing Library
npm run build     # TypeScript check + production build
```

## Configuration

`.env.example` (copy to `.env`; never commit `.env`):

| Variable | Purpose | Consumed by code |
|---|---|---|
| `GEMINI_API_KEY` | Google Gemini API key for the RAG assistant | Not yet (Task 8) |
| `DATABASE_URL` | Database connection string (`sqlite:///./mechpulse.db`) | Not yet (Task 8) |
| `APP_ENV` | `development` / `staging` / `production` | Yes (`app/core/config.py`) |
| `SECRET_KEY` | Token-signing secret | Not yet (Task 8) |
| `API_KEY_ENABLED` | Enforce the `X-API-Key` header (default `false`) | Yes |
| `API_KEY` | Expected API key when enforcement is enabled | Yes |
| `CORS_ALLOW_ORIGINS` | Comma-separated allowed browser origins | Yes |
| `MODEL_DIR` | Directory with model artifacts and metadata manifests | Yes |
| `FAILURE_MODEL_NAME` | `xgboost` (default) or `random_forest` | Yes |
| `SIMULATOR_SEED` | Deterministic simulator seed (default 42) | Yes |
| `SIMULATOR_INTERVAL_SECONDS` | Delay between simulator cycles (default 1.0) | Yes |
| `TELEMETRY_BUFFER_SIZE` | In-memory ring-buffer capacity (default 2000) | Yes |
| `DATABASE_URL` | SQLAlchemy URL for the development database | Yes |
| `DATABASE_URL_TEST` | Isolated test database (must differ from `DATABASE_URL`) | Tests only |
| `DATABASE_ECHO` | Log SQL statements (development only) | Yes |
| `DATABASE_POOL_SIZE` / `DATABASE_MAX_OVERFLOW` | Connection pool sizing for server databases | Yes |
| `DATABASE_POOL_RECYCLE_SECONDS` | Recycle pooled connections after N seconds | Yes |
| `TELEMETRY_RETENTION_DAYS` | Prune telemetry older than N days (0 = keep) | Retention helper |
| `RAG_DOCUMENTS_DIR` | Where uploaded documents are stored (outside the repo by default is recommended) | Yes |
| `RAG_CHROMA_DIR` | ChromaDB persistence directory (git-ignored) | Yes |
| `EMBEDDING_MODEL_NAME` | Sentence Transformers model (`all-MiniLM-L6-v2`) | Yes |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | Text chunking parameters | Yes |
| `MAX_UPLOAD_SIZE_MB` | Upload limit (default 20) | Yes |
| `RETRIEVAL_TOP_K` | Chunks returned per query | Yes |
| `RETRIEVAL_MIN_SIMILARITY` | Cosine similarity floor for relevance | Yes |
| `GEMINI_API_KEY` | Gemini API key (backend only; empty = answers unavailable) | Yes |
| `GEMINI_MODEL` | Gemini model name (default `gemini-2.0-flash`) | Yes |
| `REPORTS_DIR` | Directory for generated PDF reports (git-ignored) | Yes |
| `REPORT_RETENTION_DAYS` | Delete report files older than N days (0 = keep) | Retention helper |

No secret values belong in this repository.

## Limitations & Security Notes

- **Synthetic data only:** The AI4I dataset and the simulator are synthetic. No real-world industrial validation has been performed.
- **`joblib` trust model:** Loading a joblib artifact executes pickle code. Only load artifacts you trust. MechPulse restricts loads to a trusted model directory and verifies metadata before deserialization, but `joblib.load` itself is not sandboxed.
- **SHA-256 scope:** The recorded checksums detect corruption or accidental mismatch between an artifact and its metadata. They are **not** a defense against an attacker who can modify both the artifact and the metadata.
- **Not certified:** Failure probabilities, anomaly scores, severities, and alerts are decision-support outputs, not certified safety assessments or maintenance authorizations.
- **Local artifacts:** Model binaries, raw data, and simulator output are git-ignored and must be regenerated with the scripts above.
- **Access control:** The API-key check is optional and disabled by default; it is a shared-secret header, not a user identity system. Multi-user authentication and authorization do not exist yet.
- **Deployment scope:** The Docker deployment is for local or trusted-network demonstration only - it is not hardened for public internet exposure. Reviewer identifiers in the approval workflow are self-declared, not authenticated identities.
- **Single-worker only:** The simulator runner and Sentinel alert state live in one process; run `uvicorn --workers 1`. Telemetry now persists in the database across restarts.
- **SQLite in development:** File databases serialize writers and have no native timezone types; production deployments should switch `DATABASE_URL` to PostgreSQL.

## Reports & Figures

| Report | Figures |
|---|---|
| [AI4I_2020_EDA_Report.md](reports/AI4I_2020_EDA_Report.md) | [01](reports/figures/01_machine_failure_distribution.png) [02](reports/figures/02_feature_distributions.png) [03](reports/figures/03_temperature_distribution.png) [04](reports/figures/04_rotational_speed_distribution.png) [05](reports/figures/05_torque_distribution.png) [06](reports/figures/06_tool_wear_distribution.png) [07](reports/figures/07_failure_mode_distribution.png) [08](reports/figures/08_correlation_heatmap.png) [09](reports/figures/09_numerical_feature_boxplots.png) [10](reports/figures/10_machine_type_distribution.png) |
| [ML_Preprocessing_Report.md](reports/ML_Preprocessing_Report.md) | - |
| [ML_Model_Comparison_Report.md](reports/ML_Model_Comparison_Report.md) | [11](reports/figures/11_random_forest_confusion_matrix.png) [12](reports/figures/12_xgboost_confusion_matrix.png) [13](reports/figures/13_model_metric_comparison.png) [14](reports/figures/14_precision_recall_curves.png) [15](reports/figures/15_roc_curves.png) [16](reports/figures/16_feature_importance_comparison.png) |
| [Virtual_Simulator_Report.md](reports/Virtual_Simulator_Report.md) | - |
| [Anomaly_Detection_Report.md](reports/Anomaly_Detection_Report.md) | - |

Notebooks: [01_ai4i_dataset_exploration.ipynb](notebooks/01_ai4i_dataset_exploration.ipynb), [02_model_training_evaluation.ipynb](notebooks/02_model_training_evaluation.ipynb).

## Roadmap

- **Task 7 (implemented):** FastAPI `/api/v1` inference, Sentinel, and managed-simulator endpoints.
- **Task 8 (implemented):** SQLAlchemy 2.0 + Alembic persistence behind the repository seam (SQLite now, PostgreSQL-ready).
- **Task 9+ (planned):** React dashboard, RAG assistant, maintenance recommendations, PDF reports, Docker deployment.
