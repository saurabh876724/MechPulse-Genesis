"""Loading and validation of serialized per-machine Isolation Forest models.

``load_anomaly_model`` validates the artifact and metadata together. When an
artifact SHA-256 is recorded in metadata it is verified before
deserialization, and artifacts may be restricted to a trusted directory.
SHA-256 detects corruption or mismatch; it is not a defense against an
attacker who can modify both the artifact and the metadata.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import joblib
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.utils.validation import check_is_fitted

from .exceptions import (
    SentinelArtifactCorruptedError,
    SentinelArtifactIntegrityError,
    SentinelArtifactNotFoundError,
    SentinelFeatureSchemaError,
    SentinelMetadataMismatchError,
)
from .schemas import ANOMALY_FEATURES, AnomalyModelMetadata

ANOMALY_MODEL_FILENAME = "isolation_forest_model.joblib"
ANOMALY_METADATA_FILENAME = "anomaly_model_metadata.json"


@dataclass(frozen=True)
class AnomalyModelBundle:
    models: dict[str, Pipeline]
    metadata: AnomalyModelMetadata


def compute_anomaly_artifact_sha256(path: str | Path) -> str:
    """Return the lowercase hexadecimal SHA-256 digest of a Sentinel artifact."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_anomaly_model(
    models: dict[str, Pipeline],
    metadata: AnomalyModelMetadata,
) -> AnomalyModelBundle:
    if not isinstance(metadata, AnomalyModelMetadata):
        raise SentinelMetadataMismatchError("metadata must be an AnomalyModelMetadata instance.")
    if not isinstance(models, dict) or not models:
        raise SentinelMetadataMismatchError(
            "Anomaly artifact must be a non-empty machine-to-pipeline mapping."
        )
    if set(models) != set(metadata.machine_ids):
        raise SentinelMetadataMismatchError(
            "Serialized models must match metadata.machine_ids exactly."
        )

    for machine_id, pipeline in models.items():
        if not isinstance(pipeline, Pipeline):
            raise SentinelMetadataMismatchError(f"Model for {machine_id} must be a sklearn Pipeline.")
        if pipeline.steps[-1][0] != "isolation_forest":
            raise SentinelMetadataMismatchError(
                f"Model for {machine_id} must end with 'isolation_forest'."
            )
        model = pipeline.named_steps["isolation_forest"]
        if not isinstance(model, IsolationForest):
            raise SentinelMetadataMismatchError(
                f"Model for {machine_id} must contain IsolationForest."
            )
        try:
            check_is_fitted(model)
        except Exception as error:
            raise SentinelMetadataMismatchError(
                f"Isolation Forest for {machine_id} is not fitted."
            ) from error
        if model.n_features_in_ != len(ANOMALY_FEATURES):
            raise SentinelFeatureSchemaError(
                f"Model for {machine_id} has {model.n_features_in_} features; "
                f"exactly {len(ANOMALY_FEATURES)} are required."
            )
        try:
            feature_names = tuple(model.feature_names_in_)
        except AttributeError as error:
            raise SentinelFeatureSchemaError(
                f"Model for {machine_id} was fitted without named features."
            ) from error
        if feature_names != ANOMALY_FEATURES:
            raise SentinelFeatureSchemaError(
                f"Model for {machine_id} has an invalid anomaly feature schema."
            )
        expected = metadata.hyperparameters
        actual = model.get_params()
        for name in ("n_estimators", "max_samples", "contamination", "random_state", "n_jobs"):
            if actual[name] != getattr(expected, name):
                raise SentinelMetadataMismatchError(
                    f"Model parameter {name!r} does not match metadata for {machine_id}."
                )
        if float(model.contamination) != float(metadata.contamination):
            raise SentinelMetadataMismatchError(
                f"Model contamination does not match metadata for {machine_id}."
            )
    return AnomalyModelBundle(models=models, metadata=metadata)


def _resolve_within(directory: Path, path: Path) -> Path:
    root = directory.resolve()
    resolved = path.resolve()
    if not resolved.is_relative_to(root):
        raise SentinelMetadataMismatchError(
            f"Sentinel artifact escapes the trusted directory: {path}"
        )
    return resolved


def load_anomaly_model(
    model_path: str | Path,
    metadata_path: str | Path,
    trusted_dir: str | Path | None = None,
) -> AnomalyModelBundle:
    model_file = Path(model_path)
    metadata_file = Path(metadata_path)
    if trusted_dir is not None:
        model_file = _resolve_within(Path(trusted_dir), model_file)
        metadata_file = _resolve_within(Path(trusted_dir), metadata_file)
    if not model_file.is_file():
        raise SentinelArtifactNotFoundError(f"Anomaly model artifact not found: {model_file}")
    if not metadata_file.is_file():
        raise SentinelArtifactNotFoundError(f"Anomaly model metadata not found: {metadata_file}")
    try:
        metadata_payload = json.loads(metadata_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SentinelMetadataMismatchError(
            f"Anomaly model metadata is not valid JSON: {metadata_file}"
        ) from error
    try:
        metadata = AnomalyModelMetadata.model_validate(metadata_payload)
    except ValueError as error:
        raise SentinelMetadataMismatchError(
            f"Anomaly model metadata is invalid: {error}"
        ) from error

    recorded_sha256 = metadata_payload.get("artifact_sha256")
    if recorded_sha256 is not None:
        actual_sha256 = compute_anomaly_artifact_sha256(model_file)
        if str(recorded_sha256).lower() != actual_sha256:
            raise SentinelArtifactIntegrityError(
                "Anomaly artifact SHA-256 mismatch: "
                f"expected {recorded_sha256}, computed {actual_sha256}."
            )
    if model_file.stat().st_size == 0:
        raise SentinelArtifactCorruptedError(f"Anomaly model artifact is empty: {model_file}")
    try:
        artifact = joblib.load(model_file)
    except Exception as error:
        raise SentinelArtifactCorruptedError(
            f"Anomaly model artifact could not be deserialized: {model_file}"
        ) from error
    return validate_anomaly_model(artifact, metadata)
