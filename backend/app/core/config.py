"""Environment-driven application settings (no secrets required for local dev)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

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
    api_key: str = ""
    cors_allow_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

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
