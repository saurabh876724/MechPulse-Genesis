# syntax=docker/dockerfile:1
# MechPulse AI backend - FastAPI + ML + Sentinel + RAG, CPU-only.
FROM python:3.10-slim AS base
ARG PIP_EXTRA_INDEX_URL=
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

FROM base AS dependencies
COPY backend/requirements.txt ./backend/requirements.txt
# CPU-only torch index keeps the image free of multi-GB CUDA wheels.
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu \
    -r backend/requirements.txt

FROM dependencies AS runtime
COPY backend/app ./backend/app
COPY backend/alembic ./backend/alembic
COPY backend/alembic.ini ./backend/alembic.ini
COPY backend/trained_models ./backend/trained_models
RUN useradd --create-home --uid 10001 mechpulse \
    && mkdir -p /app/backend/data \
    && chown -R mechpulse:mechpulse /app
USER mechpulse
ENV DATABASE_URL=sqlite:////app/backend/data/mechpulse.db \
    RAG_DOCUMENTS_DIR=/app/backend/data/documents \
    RAG_CHROMA_DIR=/app/backend/data/chroma \
    REPORTS_DIR=/app/backend/data/reports \
    HF_HOME=/home/mechpulse/.cache/huggingface
WORKDIR /app/backend
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/v1/health || exit 1
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
