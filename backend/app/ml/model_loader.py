"""Loading and validation of serialized end-to-end inference pipelines.

Two levels are provided:

- ``load_model_pipeline`` validates a standalone pipeline artifact.
- ``load_model_bundle`` additionally requires the per-model metadata manifest,
  restricts artifacts to the trusted model directory, and verifies the
  artifact SHA-256 checksum before deserialization.

SHA-256 verification detects corruption or mismatch between the artifact and
its recorded digest. It is not a defense against an attacker who can modify
both the artifact and the metadata.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import joblib
from sklearn.pipeline import Pipeline
from sklearn.utils.validation import check_is_fitted

from .exceptions import (
    ArtifactCorruptedError,
    ArtifactMetadataMismatchError,
    ArtifactNotFoundError,
    InvalidFeatureSchemaError,
)
from .feature_selection import FEATURE_COLUMNS
from .inference_schemas import POSITIVE_CLASS_LABEL, ModelArtifactMetadata

TRUSTED_MODEL_DIR = Path(__file__).resolve().parents[2] / "trained_models"
MODEL_METADATA_FILENAME = "model_metadata.json"


def validate_model_pipeline(pipeline) -> Pipeline:
    """Validate that an object is a fitted end-to-end preprocessing/classifier pipeline."""
    if not isinstance(pipeline, Pipeline):
        raise ValueError("Model artifact must be a sklearn Pipeline.")
    required_steps = {"preprocessor", "classifier"}
    if not required_steps.issubset(pipeline.named_steps):
        raise ValueError("Model artifact must contain 'preprocessor' and 'classifier' steps.")
    if pipeline.steps[-1][0] != "classifier":
        raise ValueError("The classifier step must be the final pipeline step.")
    preprocessor = pipeline.named_steps["preprocessor"]
    if not hasattr(preprocessor, "transform"):
        raise ValueError("Preprocessor step does not expose transform().")
    classifier = pipeline.named_steps["classifier"]
    if not hasattr(classifier, "predict_proba"):
        raise ValueError("Classifier step must expose predict_proba().")
    try:
        check_is_fitted(preprocessor)
        feature_names_out = tuple(preprocessor.get_feature_names_out())
    except Exception as error:
        raise ValueError("Preprocessor must be fitted before inference.") from error
    try:
        feature_names_in = tuple(preprocessor.feature_names_in_)
    except AttributeError as error:
        raise InvalidFeatureSchemaError(
            "Preprocessor must be fitted with named prediction features."
        ) from error
    if feature_names_in != FEATURE_COLUMNS:
        raise InvalidFeatureSchemaError(
            "Preprocessor feature schema does not match the prediction contract."
        )
    if not feature_names_out or len(set(feature_names_out)) != len(feature_names_out):
        raise ValueError("Preprocessor must produce unique named output features.")
    try:
        check_is_fitted(classifier)
    except Exception as error:
        raise ValueError("Classifier must be fitted before inference.") from error
    classes = list(classifier.classes_)
    if sorted(classes) != [0, POSITIVE_CLASS_LABEL]:
        raise ValueError("Classifier must be fitted for binary classes 0 and 1.")
    if classifier.n_features_in_ != len(feature_names_out):
        raise ValueError("Classifier input width does not match preprocessor output width.")
    return pipeline


def positive_class_index(pipeline: Pipeline) -> int:
    """Return the predict_proba column that corresponds to failure (class 1)."""
    classes = list(pipeline.named_steps["classifier"].classes_)
    if POSITIVE_CLASS_LABEL not in classes:
        raise ValueError("Classifier classes do not contain the positive failure class 1.")
    return classes.index(POSITIVE_CLASS_LABEL)


def compute_file_sha256(path: str | Path) -> str:
    """Return the lowercase hexadecimal SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_model_pipeline(path: str | Path) -> Pipeline:
    """Load and validate a serialized end-to-end model pipeline."""
    model_path = Path(path)
    if not model_path.is_file():
        raise ArtifactNotFoundError(f"Model artifact not found: {model_path}")
    if model_path.stat().st_size == 0:
        raise ArtifactCorruptedError(f"Model artifact is empty: {model_path}")
    try:
        artifact = joblib.load(model_path)
    except Exception as error:
        raise ArtifactCorruptedError(
            f"Model artifact could not be deserialized: {model_path}"
        ) from error
    return validate_model_pipeline(artifact)


def _resolve_trusted_artifact(trusted_dir: Path, artifact: str) -> Path:
    """Resolve a metadata artifact path and require it to stay inside the trusted directory."""
    trusted_root = trusted_dir.resolve()
    candidate = Path(artifact)
    if not candidate.is_absolute():
        repository_root = trusted_root.parents[1]
        candidate = repository_root / candidate
    candidate = candidate.resolve()
    if not candidate.is_relative_to(trusted_root):
        raise ArtifactMetadataMismatchError(
            f"Artifact path escapes the trusted model directory: {artifact}"
        )
    return candidate


def load_model_metadata(
    model_name: str,
    metadata_path: str | Path,
) -> ModelArtifactMetadata:
    """Read and validate the metadata manifest for one model."""
    path = Path(metadata_path)
    if not path.is_file():
        raise ArtifactNotFoundError(f"Model metadata not found: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ArtifactMetadataMismatchError(f"Model metadata is not valid JSON: {path}") from error
    models = payload.get("models", {}) if isinstance(payload, dict) else {}
    entry = models.get(model_name)
    if not isinstance(entry, dict):
        raise ArtifactMetadataMismatchError(f"Model metadata has no entry for {model_name!r}.")
    feature_selection = payload.get("feature_selection", {})
    merged = {
        "model_name": entry.get("model_name"),
        "model_version": entry.get("model_version"),
        "feature_names": feature_selection.get("raw_features"),
        "target": feature_selection.get("target"),
        "positive_class_label": entry.get("positive_class_label", POSITIVE_CLASS_LABEL),
        "decision_threshold": entry.get("decision_threshold"),
        "artifact_sha256": entry.get("artifact_sha256"),
    }
    try:
        metadata = ModelArtifactMetadata.model_validate(merged)
    except Exception as error:
        raise ArtifactMetadataMismatchError(
            f"Model metadata for {model_name!r} failed validation: {error}"
        ) from error
    if metadata.model_name != model_name:
        raise ArtifactMetadataMismatchError(
            f"Metadata model_name {metadata.model_name!r} does not match requested {model_name!r}."
        )
    return metadata


@dataclass(frozen=True)
class ModelBundle:
    """A validated pipeline together with its validated metadata manifest."""

    model_name: str
    pipeline: Pipeline
    metadata: ModelArtifactMetadata
    positive_class_index: int

    @property
    def decision_threshold(self) -> float:
        return self.metadata.decision_threshold

    @property
    def model_version(self) -> str:
        return self.metadata.model_version


def load_model_bundle(
    model_name: str,
    model_dir: str | Path = TRUSTED_MODEL_DIR,
    metadata_path: str | Path | None = None,
) -> ModelBundle:
    """Load a model only after trusted-path, metadata, and checksum verification."""
    trusted_dir = Path(model_dir)
    metadata_file = Path(metadata_path) if metadata_path is not None else trusted_dir / MODEL_METADATA_FILENAME
    metadata = load_model_metadata(model_name, metadata_file)

    payload = json.loads(metadata_file.read_text(encoding="utf-8"))
    artifact = payload["models"][model_name].get("artifact")
    if not isinstance(artifact, str) or not artifact.strip():
        raise ArtifactMetadataMismatchError(f"Model metadata for {model_name!r} has no artifact path.")
    artifact_path = _resolve_trusted_artifact(trusted_dir, artifact)
    if not artifact_path.is_file():
        raise ArtifactNotFoundError(f"Model artifact not found: {artifact_path}")
    if artifact_path.stat().st_size == 0:
        raise ArtifactCorruptedError(f"Model artifact is empty: {artifact_path}")

    actual_sha256 = compute_file_sha256(artifact_path)
    if actual_sha256 != metadata.artifact_sha256:
        raise ArtifactMetadataMismatchError(
            f"Artifact SHA-256 mismatch for {model_name!r}: "
            f"expected {metadata.artifact_sha256}, computed {actual_sha256}."
        )

    pipeline = load_model_pipeline(artifact_path)
    classifier_classes = list(pipeline.named_steps["classifier"].classes_)
    if POSITIVE_CLASS_LABEL not in classifier_classes:
        raise ArtifactMetadataMismatchError("Classifier does not contain the positive class label 1.")
    return ModelBundle(
        model_name=model_name,
        pipeline=pipeline,
        metadata=metadata,
        positive_class_index=classifier_classes.index(POSITIVE_CLASS_LABEL),
    )
