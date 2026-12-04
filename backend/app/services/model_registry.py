"""Model registry: loads hardened failure models and Sentinel once at startup."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.anomaly.detector import AnomalyDetector, SentinelService
from app.anomaly.model_loader import ANOMALY_METADATA_FILENAME, ANOMALY_MODEL_FILENAME, load_anomaly_model
from app.ml.model_loader import ModelBundle, load_model_bundle


@dataclass
class ModelRegistry:
    failure_bundle: ModelBundle
    sentinel: SentinelService
    loaded: bool = True


def load_registry(model_dir: str | Path, failure_model_name: str = "xgboost") -> ModelRegistry:
    """Load both hardened artifacts from the trusted directory."""
    directory = Path(model_dir)
    failure_bundle = load_model_bundle(failure_model_name, model_dir=directory)
    anomaly_bundle = load_anomaly_model(
        directory / ANOMALY_MODEL_FILENAME,
        directory / ANOMALY_METADATA_FILENAME,
        trusted_dir=directory,
    )
    sentinel = SentinelService(AnomalyDetector(anomaly_bundle))
    return ModelRegistry(failure_bundle=failure_bundle, sentinel=sentinel)
