from pathlib import Path

import joblib
import numpy as np
import pytest
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline

from app.ml.model_loader import load_model_pipeline, validate_model_pipeline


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