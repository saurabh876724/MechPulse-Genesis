# MechPulse Genesis

**Application:** MechPulse AI

**Tagline:** Predict Failures. Prevent Downtime. Improve Performance.

**Intelligent Predictive Maintenance & Industrial Intelligence Platform**

## Objective

Predict equipment failures before they happen, detect abnormal machine behaviour in real time, and give maintenance teams an AI assistant that answers questions grounded in their own technical documentation.

## Description

MechPulse AI ingests industrial sensor data (live or simulated), runs machine-learning models for failure prediction and anomaly detection, and exposes results through a REST API and a web dashboard. A Retrieval-Augmented Generation (RAG) module, powered by Google Gemini, lets users query maintenance manuals and reports in natural language.

> Status: **Task 2 - AI4I dataset exploration and EDA.** The foundation, reproducible dataset download, executed notebook, ten figures, and EDA report are in place. No models, custom endpoints, simulator, frontend or RAG are implemented yet.

## Technology Stack

| Layer | Technology |
|---|---|
| Language | Python 3.10 |
| Backend API | FastAPI, Uvicorn |
| Configuration | pydantic-settings, python-dotenv |
| Data exploration | pandas, NumPy, Matplotlib, Seaborn, Jupyter |
| Machine Learning | scikit-learn / PyTorch *(planned)* |
| Anomaly Detection | Statistical + ML methods *(planned)* |
| LLM / RAG | Google Gemini + vector store *(planned)* |
| Database | SQLite (dev) -> PostgreSQL *(planned)* |
| Frontend | React *(planned)* |
| Containerisation | Docker, Docker Compose *(planned)* |

## Folder Structure

```
MechPulse/
├── backend/
│   ├── app/
│   │   ├── api/routes/      # API route modules
│   │   ├── core/            # config, settings, security
│   │   ├── database/        # DB models & sessions
│   │   ├── ml/              # predictive-maintenance models
│   │   ├── simulator/       # sensor data simulator
│   │   ├── anomaly/         # anomaly detection
│   │   ├── rag/             # Gemini RAG pipeline
│   │   ├── services/        # business logic
│   │   └── main.py          # FastAPI entry point
│   ├── data/
│   │   ├── raw/             # raw datasets (git-ignored)
│   │   └── processed/       # processed datasets (git-ignored)
│   ├── scripts/             # reproducible dataset utilities
│   ├── trained_models/      # saved models (git-ignored)
│   └── requirements.txt
├── frontend/                # React app (later)
├── documents/               # manuals / docs for RAG
├── notebooks/               # Jupyter experiments
├── reports/                 # EDA report and generated figures
├── tests/                   # test suite
├── docker/                  # Dockerfiles
├── .env.example
├── .gitignore
├── README.md
└── docker-compose.yml
```

## Initial Setup (Windows 11, PowerShell)

```powershell
cd C:\Users\Saurabh\OneDrive\Desktop\MechPulse

# 1. Create the virtual environment (Python 3.10)
py -3.10 -m venv .venv

# 2. Activate it
.\.venv\Scripts\Activate.ps1
#    If blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

# 3. Install backend dependencies
python -m pip install --upgrade pip
pip install -r backend\requirements.txt

# 4. Create your local environment file
Copy-Item .env.example .env
#    then edit .env with real values

# 5. Sanity check
cd backend
python -c "from app.main import app; print(app.title)"
```

In VS Code: `Ctrl+Shift+P` -> **Python: Select Interpreter** -> `.venv\Scripts\python.exe`.

## Task 2: AI4I Dataset Exploration

Use the existing project `.venv`; do not create a second environment.

```powershell
# Download the official CSV unchanged (an existing file is preserved)
.\.venv\Scripts\python.exe backend\scripts\download_ai4i2020.py

# Open notebooks\01_ai4i_dataset_exploration.ipynb, select the .venv kernel,
# and run all cells to regenerate the report and ten figures.
```

- **Dataset:** AI4I 2020 Predictive Maintenance Dataset, UCI Machine Learning Repository
- **DOI:** 10.24432/C5HS5C
- **License:** CC BY 4.0
- **Raw file:** `backend/data/raw/ai4i2020.csv` (intentionally excluded from Git)
- **Notebook:** `notebooks/01_ai4i_dataset_exploration.ipynb`
- **Report:** `reports/AI4I_2020_EDA_Report.md`
- **Figures:** `reports/figures/`

The notebook computes every reported statistic from the CSV, preserves all original records, and documents identifier handling, target leakage, class imbalance, label consistency, synthetic-data limitations, and the absence of verified chronology.
