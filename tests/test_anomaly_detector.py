from datetime import datetime, timezone

import numpy as np
import pytest

from app.anomaly import (
    AlertConfig,
    AlertManager,
    AnomalyDetector,
    AnomalyHistory,
    AnomalyTrainingConfig,
    SentinelService,
    generate_condition_readings,
    train_anomaly_model,
    validate_anomaly_model,
)
from app.anomaly.feature_extractor import extract_feature_frame
from app.ml.feature_selection import FEATURE_COLUMNS
from app.ml.model_loader import load_model_pipeline
from app.simulator.schemas import OperatingCondition


@pytest.fixture(scope="module")
def trained_detector():
    readings = generate_condition_readings(
        "NORMAL",
        30,
        42,
        "TEST-SENTINEL-TRAINING",
        datetime(2026, 11, 30, tzinfo=timezone.utc),
    )
    config = AnomalyTrainingConfig(
        n_estimators=30,
        max_samples=16,
        contamination=0.05,
        n_jobs=1,
    )
    models, metadata = train_anomaly_model(readings, config)
    return AnomalyDetector(validate_anomaly_model(models, metadata)), readings, config


def test_training_uses_all_machines_and_normal_readings_only(trained_detector):
    detector, readings, _ = trained_detector
    metadata = detector.bundle.metadata

    assert set(detector.bundle.models) == {f"MCH-{index:03d}" for index in range(1, 6)}
    assert metadata.training_data_source == "SYNTHETIC_SIMULATOR_NORMAL"
    assert metadata.training_sample_count == 150
    assert metadata.unique_training_sample_count == 150
    assert all(reading.operating_condition == OperatingCondition.NORMAL for reading in readings)
    assert sum(metadata.training_samples_per_machine.values()) == 150


def test_warning_or_critical_training_readings_are_rejected():
    warning = generate_condition_readings(
        "WARNING",
        2,
        42,
        "INVALID-TRAINING",
        datetime(2026, 11, 30, tzinfo=timezone.utc),
    )
    with pytest.raises(ValueError, match="NORMAL"):
        train_anomaly_model(warning, AnomalyTrainingConfig(n_estimators=5, max_samples=2))


def test_unvalidated_training_rows_are_rejected():
    with pytest.raises(TypeError, match="SensorReading"):
        train_anomaly_model(
            [{"operating_condition": "NORMAL"}],
            AnomalyTrainingConfig(n_estimators=5, max_samples=2),
        )


def test_service_preserves_injected_empty_history_and_alert_manager(trained_detector):
    detector, readings, _ = trained_detector
    history = AnomalyHistory()
    alerts = AlertManager(AlertConfig(cooldown_seconds=0))
    service = SentinelService(detector, history=history, alert_manager=alerts)

    assert service.history is history
    assert service.alerts is alerts
    service.process(readings[0])
    assert len(history) == 1


def test_normal_and_critical_scenarios_have_distinct_detection_behavior(trained_detector):
    detector, _, _ = trained_detector
    start = datetime(2026, 11, 30, tzinfo=timezone.utc)
    normal = generate_condition_readings("NORMAL", 30, 142, "TEST-NORMAL", start)
    critical = generate_condition_readings("CRITICAL", 30, 242, "TEST-CRITICAL", start)
    normal_results = detector.detect_many(normal)
    critical_results = detector.detect_many(critical)

    normal_flag_rate = sum(result.anomaly_detected for result in normal_results) / len(normal_results)
    critical_flag_rate = sum(result.anomaly_detected for result in critical_results) / len(critical_results)
    assert normal_flag_rate <= 0.20
    assert critical_flag_rate >= 0.50
    assert all(np.isfinite(result.anomaly_score) for result in normal_results + critical_results)
    assert all(result.severity.value == "NORMAL" for result in normal_results if not result.anomaly_detected)


def test_exposed_anomaly_score_is_the_model_decision_function(trained_detector):
    detector, readings, _ = trained_detector
    reading = readings[0]
    features = extract_feature_frame(reading)
    expected = detector.bundle.models[reading.machine_id].decision_function(features)[0]
    result = detector.detect(reading)

    assert result.anomaly_score == pytest.approx(float(expected), rel=1e-12, abs=1e-12)
    assert result.score_type == "decision_function"
    assert result.anomaly_detected == (result.anomaly_score < 0)


def test_affected_parameters_are_sensor_channels_and_severity_is_separate(trained_detector):
    detector, _, _ = trained_detector
    critical = generate_condition_readings(
        "CRITICAL",
        20,
        342,
        "TEST-EXPLANATION",
        datetime(2026, 11, 30, tzinfo=timezone.utc),
    )
    results = detector.detect_many(critical)
    anomalies = [result for result in results if result.anomaly_detected]

    assert anomalies
    assert all(result.affected_parameters for result in anomalies)
    assert all(set(result.affected_parameters) <= set(detector.bundle.metadata.input_feature_names) for result in anomalies)
    assert all(result.severity.value in {"WARNING", "CRITICAL"} for result in anomalies)


def test_repeated_training_with_same_seed_is_reproducible(trained_detector):
    detector, readings, config = trained_detector
    models, metadata = train_anomaly_model(readings, config)
    repeated = AnomalyDetector(validate_anomaly_model(models, metadata))
    sample = readings[:15]

    np.testing.assert_allclose(
        [result.anomaly_score for result in detector.detect_many(sample)],
        [result.anomaly_score for result in repeated.detect_many(sample)],
        rtol=0,
        atol=1e-12,
    )


def test_anomaly_features_are_isolated_from_failure_prediction_schema(trained_detector, tmp_path):
    from app.anomaly import save_anomaly_model

    detector, _, _ = trained_detector
    assert len(detector.bundle.metadata.input_feature_names) == 7
    assert "pressure_bar" in detector.bundle.metadata.input_feature_names
    assert "vibration_mm_s" in detector.bundle.metadata.input_feature_names
    assert set(detector.bundle.metadata.input_feature_names).isdisjoint(FEATURE_COLUMNS)
    assert "machine_id" not in detector.bundle.metadata.input_feature_names
    assert "timestamp" not in detector.bundle.metadata.input_feature_names

    model_path, metadata_path = save_anomaly_model(
        detector.bundle.models,
        detector.bundle.metadata,
        tmp_path,
    )
    with pytest.raises(ValueError, match="Pipeline"):
        load_model_pipeline(model_path)
    assert metadata_path.is_file()
