import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pytest

from app.anomaly import (
    ANOMALY_FEATURES,
    AnomalyTrainingConfig,
    build_isolation_forest_pipeline,
    generate_condition_readings,
    load_anomaly_model,
    save_anomaly_model,
    train_anomaly_model,
    validate_anomaly_model,
)
from app.anomaly.feature_extractor import extract_feature_frame


@pytest.fixture(scope="module")
def saved_bundle(tmp_path_factory):
    readings = generate_condition_readings(
        "NORMAL",
        20,
        42,
        "LOADER-TRAINING",
        datetime(2026, 11, 30, tzinfo=timezone.utc),
    )
    config = AnomalyTrainingConfig(
        n_estimators=20,
        max_samples=16,
        contamination=0.05,
        n_jobs=1,
    )
    models, metadata = train_anomaly_model(readings, config)
    directory = tmp_path_factory.mktemp("anomaly-loader")
    model_path, metadata_path = save_anomaly_model(models, metadata, directory)
    return models, metadata, readings, model_path, metadata_path


def test_serialized_models_roundtrip_with_exact_scores(saved_bundle):
    models, _, readings, model_path, metadata_path = saved_bundle
    loaded = load_anomaly_model(model_path, metadata_path)

    assert set(loaded.models) == set(models)
    for reading in readings[:10]:
        features = extract_feature_frame(reading)
        np.testing.assert_allclose(
            models[reading.machine_id].decision_function(features),
            loaded.models[reading.machine_id].decision_function(features),
            rtol=0,
            atol=1e-12,
        )


def test_missing_model_or_metadata_is_rejected(tmp_path):
    with pytest.raises(FileNotFoundError, match="artifact"):
        load_anomaly_model(tmp_path / "missing.joblib", tmp_path / "missing.json")


def test_non_mapping_artifact_is_rejected(saved_bundle, tmp_path):
    _, metadata, _, _, _ = saved_bundle
    path = tmp_path / "invalid.joblib"
    joblib.dump(["not", "a", "mapping"], path)
    with pytest.raises(ValueError, match="mapping"):
        validate_anomaly_model(joblib.load(path), metadata)


def test_unfitted_pipeline_is_rejected(saved_bundle):
    _, metadata, _, _, _ = saved_bundle
    config = AnomalyTrainingConfig(n_estimators=5, max_samples=2, n_jobs=1)
    pipeline = build_isolation_forest_pipeline(config)
    reduced_metadata = metadata.model_copy(update={"machine_ids": ("MCH-001",)})
    with pytest.raises(ValueError, match="not fitted"):
        validate_anomaly_model({"MCH-001": pipeline}, reduced_metadata)


def test_model_with_wrong_feature_order_is_rejected(saved_bundle):
    _, metadata, readings, _, _ = saved_bundle
    config = AnomalyTrainingConfig(n_estimators=5, max_samples=2, n_jobs=1)
    pipeline = build_isolation_forest_pipeline(config)
    machine_readings = [reading for reading in readings if reading.machine_id == "MCH-001"][:5]
    features = extract_feature_frame(machine_readings)
    pipeline.fit(features.loc[:, list(reversed(ANOMALY_FEATURES))])
    reduced_metadata = metadata.model_copy(update={"machine_ids": ("MCH-001",)})

    with pytest.raises(ValueError, match="feature schema"):
        validate_anomaly_model({"MCH-001": pipeline}, reduced_metadata)


def test_metadata_hyperparameter_mismatch_is_rejected(saved_bundle):
    models, metadata, _, _, _ = saved_bundle
    altered = metadata.hyperparameters.model_copy(update={"n_estimators": 31})
    with pytest.raises(ValueError, match="n_estimators"):
        validate_anomaly_model(models, metadata.model_copy(update={"hyperparameters": altered}))


def test_invalid_metadata_json_is_rejected(saved_bundle, tmp_path):
    _, _, _, model_path, _ = saved_bundle
    metadata_path = tmp_path / "metadata.json"
    metadata_path.write_text("{invalid", encoding="utf-8")
    with pytest.raises(ValueError, match="metadata"):
        load_anomaly_model(model_path, metadata_path)


def test_repository_anomaly_artifact_loads_when_present():
    model_dir = Path(__file__).resolve().parents[1] / "backend" / "trained_models"
    model_path = model_dir / "isolation_forest_model.joblib"
    metadata_path = model_dir / "anomaly_model_metadata.json"
    if not model_path.is_file() or not metadata_path.is_file():
        pytest.skip("Run backend/scripts/train_anomaly_detector.py to generate artifacts.")
    loaded = load_anomaly_model(model_path, metadata_path)
    assert len(loaded.models) == 5
    assert json.loads(metadata_path.read_text(encoding="utf-8"))["model_name"] == "IsolationForest"
