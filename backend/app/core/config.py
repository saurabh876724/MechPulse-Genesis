"""Environment-driven application settings (no secrets required for local dev)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_MODEL_DIR = BACKEND_DIR / "trained_models"
DEFAULT_DATABASE_URL = "sqlite:///./mechpulse.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "MechPulse AI"
    app_env: str = Field(default="development", alias="APP_ENV")
    api_v1_prefix: str = "/api/v1"

    model_dir: Path = DEFAULT_MODEL_DIR
    failure_model_name: str = "xgboost"

    simulator_seed: int = 42
    simulator_interval_seconds: float = 1.0
    telemetry_buffer_size: int = 2000

    database_url: str = DEFAULT_DATABASE_URL
    database_url_test: str | None = None
    database_echo: bool = False
    database_pool_size: int = 5
    database_max_overflow: int = 10
    database_pool_recycle_seconds: int = 1800
    telemetry_retention_days: int = 0

    api_key_enabled: bool = False
    api_key: SecretStr = SecretStr("")
    # NoDecode: accept a comma-separated string from the environment (split below)
    # instead of requiring JSON.
    cors_allow_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )

    rag_documents_dir: Path = BACKEND_DIR / "data" / "documents"
    rag_chroma_dir: Path = BACKEND_DIR / "data" / "chroma"
    embedding_model_name: str = "all-MiniLM-L6-v2"
    embedding_device: str = "cpu"
    chroma_collection_name: str = "mechpulse_maintenance_chunks"
    chunk_size: int = 800
    chunk_overlap: int = 120
    max_upload_size_mb: int = 20
    retrieval_top_k: int = 4
    retrieval_min_similarity: float = 0.25
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-2.0-flash"
    gemini_timeout_seconds: float = 30.0

    reports_dir: Path = BACKEND_DIR / "data" / "reports"
    report_retention_days: int = 0

    @field_validator("chunk_overlap")
    @classmethod
    def overlap_below_chunk_size(cls, value: int, info) -> int:
        chunk_size = info.data.get("chunk_size", 800)
        if value < 0 or value >= chunk_size:
            raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size.")
        return value

    @field_validator("retrieval_min_similarity")
    @classmethod
    def similarity_in_range(cls, value: float) -> float:
        if not -1.0 <= value <= 1.0:
            raise ValueError("retrieval_min_similarity must be within [-1, 1].")
        return value

    @field_validator("max_upload_size_mb")
    @classmethod
    def positive_upload_limit(cls, value: int) -> int:
        if value < 1:
            raise ValueError("max_upload_size_mb must be positive.")
        return value

    @field_validator("database_url")
    @classmethod
    def require_database_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("database_url must not be blank.")
        return cleaned

    @field_validator("telemetry_retention_days")
    @classmethod
    def non_negative_retention(cls, value: int) -> int:
        if value < 0:
            raise ValueError("telemetry_retention_days must be >= 0 (0 disables pruning).")
        return value

    @field_validator("cors_allow_origins", mode="before")
    @classmethod
    def split_origins(cls, value):
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                return []
            return [origin.strip() for origin in cleaned.split(",") if origin.strip()]
        return value

    @field_validator("simulator_interval_seconds")
    @classmethod
    def positive_interval(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("simulator_interval_seconds must be positive.")
        return value

    @field_validator("telemetry_buffer_size")
    @classmethod
    def positive_buffer(cls, value: int) -> int:
        if value < 1:
            raise ValueError("telemetry_buffer_size must be positive.")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
