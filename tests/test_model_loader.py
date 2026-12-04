import json
from pathlib import Path

import joblib
import numpy as np
import pytest
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline

from app.ml.exceptions import (
    ArtifactCorruptedError,
    ArtifactMetadataMismatchError,
    ArtifactNotFoundError,
    InvalidFeatureSchemaError,
)
from app.ml.feature_selection import FEATURE_COLUMNS
from app.ml.model_loader import (
    compute_file_sha256,
    load_model_bundle,
    load_model_pipeline,
    validate_model_pipeline,
)


def test_serialized_model_roundtrip_preserves_predictions(small_random_forest, model_split, tmp_path):
    artifact = tmp_path / "random_forest.joblib"
    joblib.dump(small_random_forest, artifact)
    loaded = load_model_pipeline(artifact)
    sample = model_split[1].head(30)
    np.testing.assert_array_equal(
        small_random_forest.predict_proba(sample),
        loaded.predict_proba(sample),
    )


def test_repository_model_artifacts_load_when_present():
    model_dir = Path(__file__).resolve().parents[1] / "backend" / "trained_models"
    paths = [model_dir / "random_forest_model.joblib", model_dir / "xgboost_model.joblib"]
    if not all(path.is_file() for path in paths):
        pytest.skip("Run backend/scripts/train_models.py to generate model artifacts.")
    for path in paths:
        pipeline = load_model_pipeline(path)
        assert set(pipeline.named_steps) == {"preprocessor", "classifier"}


def test_missing_artifact_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_model_pipeline(tmp_path / "missing.joblib")


def test_non_pipeline_artifact_is_rejected(tmp_path):
    artifact = tmp_path / "invalid.joblib"
    joblib.dump({"not": "a pipeline"}, artifact)
    with pytest.raises(ValueError, match="sklearn Pipeline"):
        load_model_pipeline(artifact)


def test_pipeline_without_required_steps_is_rejected():
    with pytest.raises(ValueError, match="preprocessor"):
        validate_model_pipeline(Pipeline([("classifier", object())]))


def test_pipeline_with_unfitted_classifier_is_rejected(small_random_forest):
    pipeline = Pipeline(
        [
            ("preprocessor", small_random_forest.named_steps["preprocessor"]),
            ("classifier", RandomForestClassifier()),
        ]
    )
    with pytest.raises(ValueError, match="Classifier must be fitted"):
        validate_model_pipeline(pipeline)


def test_corrupt_artifact_is_rejected(tmp_path):
    artifact = tmp_path / "corrupt.joblib"
    artifact.write_bytes(b"not a joblib artifact")
    with pytest.raises(ValueError, match="deserialized"):
        load_model_pipeline(artifact)


def test_preprocessor_feature_schema_mismatch_is_rejected(small_random_forest, model_split):
    preprocessor = clone(small_random_forest.named_steps["preprocessor"])
    reversed_features = model_split[0][list(reversed(FEATURE_COLUMNS))]
    preprocessor.fit(reversed_features)
    pipeline = Pipeline(
        [
            ("preprocessor", preprocessor),
            ("classifier", clone(small_random_forest.named_steps["classifier"])),
        ]
    )
    with pytest.raises(ValueError, match="feature schema"):
        validate_model_pipeline(pipeline)


def test_non_binary_classifier_is_rejected(small_random_forest, model_split):
    preprocessor = small_random_forest.named_steps["preprocessor"]
    transformed = preprocessor.transform(model_split[0])
    target = np.arange(len(transformed)) % 3
    classifier = RandomForestClassifier(n_estimators=2, random_state=42).fit(transformed, target)
    pipeline = Pipeline([("preprocessor", preprocessor), ("classifier", classifier)])
    with pytest.raises(ValueError, match="binary classes"):
        validate_model_pipeline(pipeline)

class _ReversedClassClassifier(ClassifierMixin, BaseEstimator):
    """Fitted-like wrapper exposing classes_ in reversed order [1, 0]."""

    def __init__(self, base):
        self.base = base
        self.classes_ = np.array([1, 0])
        self.n_features_in_ = base.n_features_in_

    def fit(self, features, target):
        return self

    def predict_proba(self, features):
        return self.base.predict_proba(features)[:, ::-1]


def _write_metadata(tmp_path, model_name, artifact, sha256, threshold=0.25):
    metadata = {
        "feature_selection": {
            "target": "Machine failure",
            "raw_features": list(FEATURE_COLUMNS),
        },
        "models": {
            model_name: {
                "model_name": model_name,
                "model_version": "1.0.0",
                "artifact": str(artifact),
                "decision_threshold": threshold,
                "artifact_sha256": sha256,
                "positive_class_label": 1,
            }
        },
    }
    path = tmp_path / "model_metadata.json"
    path.write_text(json.dumps(metadata), encoding="utf-8")
    return path


def test_bundle_loads_with_verified_checksum(small_random_forest, tmp_path):
    artifact = tmp_path / "random_forest.joblib"
    joblib.dump(small_random_forest, artifact)
    metadata_path = _write_metadata(tmp_path, "random_forest", artifact, compute_file_sha256(artifact))

    bundle = load_model_bundle("random_forest", model_dir=tmp_path, metadata_path=metadata_path)

    assert bundle.model_name == "random_forest"
    assert bundle.model_version == "1.0.0"
    assert bundle.decision_threshold == 0.25
    assert bundle.positive_class_index == 1


def test_bundle_rejects_sha256_mismatch(small_random_forest, tmp_path):
    artifact = tmp_path / "random_forest.joblib"
    joblib.dump(small_random_forest, artifact)
    metadata_path = _write_metadata(tmp_path, "random_forest", artifact, "0" * 64)

    with pytest.raises(ArtifactMetadataMismatchError, match="SHA-256 mismatch"):
        load_model_bundle("random_forest", model_dir=tmp_path, metadata_path=metadata_path)


def test_bundle_rejects_artifact_outside_trusted_directory(small_random_forest, tmp_path):
    trusted = tmp_path / "trained_models"
    trusted.mkdir()
    outside = tmp_path / "outside.joblib"
    joblib.dump(small_random_forest, outside)
    metadata_path = _write_metadata(trusted, "random_forest", outside, compute_file_sha256(outside))

    with pytest.raises(ArtifactMetadataMismatchError, match="trusted model directory"):
        load_model_bundle("random_forest", model_dir=trusted, metadata_path=metadata_path)


def test_bundle_rejects_path_traversal_artifact(small_random_forest, tmp_path):
    trusted = tmp_path / "trained_models"
    trusted.mkdir()
    outside = tmp_path / "outside.joblib"
    joblib.dump(small_random_forest, outside)
    traversal = trusted / ".." / "outside.joblib"
    metadata_path = _write_metadata(trusted, "random_forest", traversal, compute_file_sha256(outside))

    with pytest.raises(ArtifactMetadataMismatchError, match="trusted model directory"):
        load_model_bundle("random_forest", model_dir=trusted, metadata_path=metadata_path)


def test_bundle_rejects_missing_metadata(tmp_path):
    with pytest.raises(ArtifactNotFoundError, match="metadata"):
        load_model_bundle("random_forest", model_dir=tmp_path)


def test_bundle_rejects_unknown_model_entry(small_random_forest, tmp_path):
    artifact = tmp_path / "random_forest.joblib"
    joblib.dump(small_random_forest, artifact)
    metadata_path = _write_metadata(tmp_path, "random_forest", artifact, compute_file_sha256(artifact))

    with pytest.raises(ArtifactMetadataMismatchError, match="no entry"):
        load_model_bundle("xgboost", model_dir=tmp_path, metadata_path=metadata_path)


@pytest.mark.parametrize("threshold", [0.0, 1.0, 1.5, -0.1])
def test_bundle_rejects_threshold_outside_open_unit_interval(small_random_forest, tmp_path, threshold):
    artifact = tmp_path / "random_forest.joblib"
    joblib.dump(small_random_forest, artifact)
    metadata_path = _write_metadata(
        tmp_path, "random_forest", artifact, compute_file_sha256(artifact), threshold=threshold
    )

    with pytest.raises(ArtifactMetadataMismatchError, match="failed validation"):
        load_model_bundle("random_forest", model_dir=tmp_path, metadata_path=metadata_path)


def test_bundle_rejects_wrong_feature_order(small_random_forest, tmp_path):
    artifact = tmp_path / "random_forest.joblib"
    joblib.dump(small_random_forest, artifact)
    metadata_path = _write_metadata(tmp_path, "random_forest", artifact, compute_file_sha256(artifact))
    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    payload["feature_selection"]["raw_features"] = list(reversed(FEATURE_COLUMNS))
    metadata_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ArtifactMetadataMismatchError, match="failed validation"):
        load_model_bundle("random_forest", model_dir=tmp_path, metadata_path=metadata_path)


def test_zero_byte_artifact_is_rejected(tmp_path):
    artifact = tmp_path / "empty.joblib"
    artifact.write_bytes(b"")
    with pytest.raises(ArtifactCorruptedError, match="empty"):
        load_model_pipeline(artifact)


def test_truncated_artifact_is_rejected(small_random_forest, tmp_path):
    artifact = tmp_path / "truncated.joblib"
    joblib.dump(small_random_forest, artifact)
    data = artifact.read_bytes()
    artifact.write_bytes(data[: len(data) // 3])
    with pytest.raises(ArtifactCorruptedError, match="deserialized"):
        load_model_pipeline(artifact)


def test_feature_schema_error_is_typed(small_random_forest, model_split):
    preprocessor = clone(small_random_forest.named_steps["preprocessor"])
    reversed_features = model_split[0][list(reversed(FEATURE_COLUMNS))]
    preprocessor.fit(reversed_features)
    pipeline = Pipeline(
        [
            ("preprocessor", preprocessor),
            ("classifier", clone(small_random_forest.named_steps["classifier"])),
        ]
    )
    with pytest.raises(InvalidFeatureSchemaError):
        validate_model_pipeline(pipeline)


def test_reversed_class_order_resolves_positive_class_index(small_random_forest, tmp_path):
    pipeline = Pipeline(
        [
            ("preprocessor", small_random_forest.named_steps["preprocessor"]),
            ("classifier", _ReversedClassClassifier(small_random_forest.named_steps["classifier"])),
        ]
    )
    artifact = tmp_path / "reversed.joblib"
    joblib.dump(pipeline, artifact)
    metadata_path = _write_metadata(tmp_path, "random_forest", artifact, compute_file_sha256(artifact))

    bundle = load_model_bundle("random_forest", model_dir=tmp_path, metadata_path=metadata_path)

    assert list(bundle.pipeline.named_steps["classifier"].classes_) == [1, 0]
    assert bundle.positive_class_index == 0
