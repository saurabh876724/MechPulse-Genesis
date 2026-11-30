"""Loading and validation of serialized per-machine Isolation Forest models."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import joblib
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.utils.validation import check_is_fitted

from .schemas import ANOMALY_FEATURES, AnomalyModelMetadata


@dataclass(frozen=True)
class AnomalyModelBundle:
    models: dict[str, Pipeline]
    metadata: AnomalyModelMetadata


def validate_anomaly_model(
    models: dict[str, Pipeline],
    metadata: AnomalyModelMetadata,
) -> AnomalyModelBundle:
    if not isinstance(metadata, AnomalyModelMetadata):
        raise ValueError("metadata must be an AnomalyModelMetadata instance.")
    if not isinstance(models, dict) or not models:
        raise ValueError("Anomaly artifact must be a non-empty machine-to-pipeline mapping.")
    if set(models) != set(metadata.machine_ids):
        raise ValueError("Serialized models must match metadata.machine_ids exactly.")

    for machine_id, pipeline in models.items():
        if not isinstance(pipeline, Pipeline):
            raise ValueError(f"Model for {machine_id} must be a sklearn Pipeline.")
        if pipeline.steps[-1][0] != "isolation_forest":
            raise ValueError(f"Model for {machine_id} must end with 'isolation_forest'.")
        model = pipeline.named_steps["isolation_forest"]
        if not isinstance(model, IsolationForest):
            raise ValueError(f"Model for {machine_id} must contain IsolationForest.")
        try:
            check_is_fitted(model)
        except Exception as error:
            raise ValueError(f"Isolation Forest for {machine_id} is not fitted.") from error
        if model.n_features_in_ != len(ANOMALY_FEATURES):
            raise ValueError(f"Model for {machine_id} has an invalid feature count.")
        if tuple(model.feature_names_in_) != ANOMALY_FEATURES:
            raise ValueError(f"Model for {machine_id} has an invalid anomaly feature schema.")
        expected = metadata.hyperparameters
        actual = model.get_params()
        for name in ("n_estimators", "max_samples", "contamination", "random_state", "n_jobs"):
            if actual[name] != getattr(expected, name):
                raise ValueError(f"Model parameter {name!r} does not match metadata for {machine_id}.")
    return AnomalyModelBundle(models=models, metadata=metadata)


def load_anomaly_model(
    model_path: str | Path,
    metadata_path: str | Path,
) -> AnomalyModelBundle:
    model_file = Path(model_path)
    metadata_file = Path(metadata_path)
    if not model_file.is_file():
        raise FileNotFoundError(f"Anomaly model artifact not found: {model_file}")
    if not metadata_file.is_file():
        raise FileNotFoundError(f"Anomaly model metadata not found: {metadata_file}")
    try:
        metadata = AnomalyModelMetadata.model_validate_json(metadata_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, ValueError) as error:
        raise ValueError("Anomaly model metadata is invalid.") from error
    return validate_anomaly_model(joblib.load(model_file), metadata)
