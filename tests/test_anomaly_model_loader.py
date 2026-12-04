import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pytest

from app.anomaly import (
    ANOMALY_FEATURES,
    AnomalyDetector,
    AnomalyModelMetadata,
    AnomalyTrainingConfig,
    SentinelArtifactCorruptedError,
    SentinelArtifactIntegrityError,
    SentinelFeatureSchemaError,
    SentinelMetadataMismatchError,
    UnknownMachineError,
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


def test_metadata_calibration_machine_mismatch_is_rejected(saved_bundle):
    _, metadata, _, _, _ = saved_bundle
    first_machine = metadata.machine_ids[0]
    payload = metadata.model_dump(mode="json")
    payload["machine_calibration"].pop(first_machine)
    with pytest.raises(ValueError, match="calibration"):
        AnomalyModelMetadata.model_validate(payload)


def test_corrupt_anomaly_artifact_is_rejected(saved_bundle, tmp_path):
    _, _, _, _, metadata_path = saved_bundle
    artifact = tmp_path / "corrupt.joblib"
    artifact.write_bytes(b"not a joblib artifact")
    with pytest.raises(SentinelArtifactIntegrityError, match="SHA-256"):
        load_anomaly_model(artifact, metadata_path)


def test_corrupt_artifact_without_recorded_digest_is_rejected(saved_bundle, tmp_path):
    _, _, _, _, metadata_path = saved_bundle
    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    payload.pop("artifact_sha256")
    stripped = tmp_path / "metadata.json"
    stripped.write_text(json.dumps(payload), encoding="utf-8")
    artifact = tmp_path / "corrupt.joblib"
    artifact.write_bytes(b"not a joblib artifact")
    with pytest.raises(SentinelArtifactCorruptedError, match="deserialized"):
        load_anomaly_model(artifact, stripped)


def test_truncated_anomaly_artifact_is_rejected(saved_bundle, tmp_path):
    _, _, _, model_path, metadata_path = saved_bundle
    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    payload.pop("artifact_sha256")
    stripped = tmp_path / "metadata.json"
    stripped.write_text(json.dumps(payload), encoding="utf-8")
    truncated = tmp_path / "truncated.joblib"
    data = model_path.read_bytes()
    truncated.write_bytes(data[: len(data) // 3])
    with pytest.raises(SentinelArtifactCorruptedError, match="deserialized"):
        load_anomaly_model(truncated, stripped)


def test_empty_anomaly_artifact_is_rejected(saved_bundle, tmp_path):
    _, _, _, _, metadata_path = saved_bundle
    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    payload.pop("artifact_sha256")
    stripped = tmp_path / "metadata.json"
    stripped.write_text(json.dumps(payload), encoding="utf-8")
    empty = tmp_path / "empty.joblib"
    empty.write_bytes(b"")
    with pytest.raises(SentinelArtifactCorruptedError, match="empty"):
        load_anomaly_model(empty, stripped)


def test_sha256_mismatch_is_rejected(saved_bundle, tmp_path):
    _, _, _, model_path, metadata_path = saved_bundle
    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    payload["artifact_sha256"] = "0" * 64
    tampered = tmp_path / "metadata.json"
    tampered.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(SentinelArtifactIntegrityError, match="SHA-256"):
        load_anomaly_model(model_path, tampered)


def test_artifact_outside_trusted_directory_is_rejected(saved_bundle, tmp_path):
    _, _, _, model_path, metadata_path = saved_bundle
    trusted = tmp_path / "trusted"
    trusted.mkdir()
    with pytest.raises(SentinelMetadataMismatchError, match="trusted directory"):
        load_anomaly_model(model_path, metadata_path, trusted_dir=trusted)


def test_six_feature_model_is_rejected(saved_bundle):
    models, metadata, readings, _, _ = saved_bundle
    config = AnomalyTrainingConfig(n_estimators=5, max_samples=2, n_jobs=1)
    pipeline = build_isolation_forest_pipeline(config)
    machine_readings = [reading for reading in readings if reading.machine_id == "MCH-001"][:5]
    features = extract_feature_frame(machine_readings)
    pipeline.fit(features.loc[:, list(ANOMALY_FEATURES[:6])])
    reduced_metadata = metadata.model_copy(update={"machine_ids": ("MCH-001",)})

    with pytest.raises(SentinelFeatureSchemaError, match="7|feature"):
        validate_anomaly_model({"MCH-001": pipeline}, reduced_metadata)


def test_nan_and_inf_features_are_rejected(saved_bundle):
    _, _, readings, _, _ = saved_bundle
    machine_reading = next(reading for reading in readings if reading.machine_id == "MCH-001")
    frame = extract_feature_frame(machine_reading)
    for invalid, message in ((np.nan, "missing or non-numeric"), (np.inf, "finite"), (-np.inf, "finite")):
        corrupted = frame.copy()
        corrupted.loc[0, ANOMALY_FEATURES[0]] = invalid
        with pytest.raises(ValueError, match=message):
            extract_feature_frame(corrupted)


def test_unknown_machine_is_rejected(saved_bundle):
    _, _, readings, _, _ = saved_bundle
    bundle = validate_anomaly_model(
        {machine_id: pipeline for machine_id, pipeline in saved_bundle[0].items()},
        saved_bundle[1],
    )
    detector = AnomalyDetector(bundle)
    reading = readings[0]
    unknown = reading.model_copy(update={"machine_id": "MCH-999"})
    with pytest.raises(UnknownMachineError, match="MCH-999"):
        detector.detect(unknown)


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
