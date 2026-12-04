from datetime import datetime, timezone

import numpy as np
import pytest

from app.anomaly import (
    AlertConfig,
    AlertManager,
    AnomalyDetectionResult,
    AnomalyDetector,
    AnomalyHistory,
    AnomalyModelMetadata,
    AnomalySeverity,
    AnomalyTrainingConfig,
    ConfigurationEvaluation,
    SentinelService,
    SeverityConfig,
    generate_condition_readings,
    select_configuration,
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
    models, metadata = train_anomaly_model(
        readings,
        config,
        max_normal_flag_rate=0.10,
    )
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


def test_calibration_is_per_machine_and_covers_normal_readings(trained_detector):
    detector, _, _ = trained_detector
    metadata = detector.bundle.metadata

    assert metadata.calibration_data_source == "NORMAL_TRAINING"
    assert set(metadata.machine_calibration) == set(metadata.machine_ids)
    for calibration in metadata.machine_calibration.values():
        assert calibration.sample_count == 30
        assert calibration.anomaly_flag_count <= calibration.sample_count
        assert calibration.anomaly_flag_rate <= metadata.max_normal_flag_rate
        assert calibration.score_min <= calibration.score_p01 <= calibration.score_p50
        assert calibration.score_p50 <= calibration.score_p99 <= calibration.score_max


def test_calibration_rejects_warning_readings(trained_detector):
    _, _, config = trained_detector
    warning = generate_condition_readings(
        "WARNING",
        2,
        42,
        "INVALID-CALIBRATION",
        datetime(2026, 11, 30, tzinfo=timezone.utc),
    )
    normal = generate_condition_readings(
        "NORMAL",
        30,
        42,
        "VALID-CALIBRATION",
        datetime(2026, 11, 30, tzinfo=timezone.utc),
    )
    with pytest.raises(ValueError, match="NORMAL"):
        train_anomaly_model(normal, config, calibration_readings=warning)


def test_per_machine_normal_flag_rate_limit_is_enforced():
    config = AnomalyTrainingConfig(n_estimators=5, max_samples=2, n_jobs=1)
    evaluations = [
        ConfigurationEvaluation(
            config=config,
            normal_flag_rate=0.04,
            warning_flag_rate=0.9,
            critical_flag_rate=1.0,
            normal_flag_rate_by_machine={"MCH-001": 0.01, "MCH-002": 0.09},
            utility_score=1.4,
            fit_seconds=0.1,
        ),
        ConfigurationEvaluation(
            config=config.model_copy(update={"contamination": 0.02}),
            normal_flag_rate=0.05,
            warning_flag_rate=0.8,
            critical_flag_rate=1.0,
            normal_flag_rate_by_machine={"MCH-001": 0.05, "MCH-002": 0.05},
            utility_score=1.2,
            fit_seconds=0.1,
        ),
    ]

    selected, rationale = select_configuration(evaluations, max_normal_flag_rate=0.05)

    assert selected.contamination == 0.02
    assert "per-machine" in rationale


def test_calibration_metadata_boundaries_are_rejected(trained_detector):
    detector, _, _ = trained_detector
    metadata = detector.bundle.metadata
    first_machine = metadata.machine_ids[0]
    calibration = metadata.machine_calibration[first_machine]

    payload = metadata.model_dump(mode="json")
    payload["machine_calibration"][first_machine]["anomaly_flag_rate"] = 1.0
    with pytest.raises(ValueError, match="flag rate"):
        AnomalyModelMetadata.model_validate(payload)

    payload = metadata.model_dump(mode="json")
    payload["machine_calibration"][first_machine]["score_p50"] = calibration.score_min - 1.0
    with pytest.raises(ValueError, match="ascending"):
        AnomalyModelMetadata.model_validate(payload)

    payload = metadata.model_dump(mode="json")
    payload["machine_calibration"].pop(first_machine)
    with pytest.raises(ValueError, match="calibration"):
        AnomalyModelMetadata.model_validate(payload)


def test_repeated_training_with_same_seed_is_reproducible(trained_detector):
    detector, readings, config = trained_detector
    models, metadata = train_anomaly_model(readings, config, max_normal_flag_rate=0.10)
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


def test_severity_thresholds_require_monotone_ordering():
    from app.anomaly.schemas import SeverityThresholds

    with pytest.raises(ValueError, match="critical_score < warning_score"):
        SeverityThresholds(warning_score=-0.2, critical_score=-0.1, critical_z=5.0)
    with pytest.raises(ValueError):
        SeverityThresholds(warning_score=0.1, critical_score=-0.2, critical_z=5.0)
    with pytest.raises(ValueError, match="critical_score < warning_score"):
        SeverityThresholds(warning_score=-0.1, critical_score=-0.1, critical_z=5.0)
    thresholds = SeverityThresholds(warning_score=-0.04, critical_score=-0.15, critical_z=5.0)
    assert thresholds.critical_score < thresholds.warning_score <= 0


def test_metadata_rejects_non_monotone_threshold_manifest(trained_detector):
    from app.anomaly.schemas import SeverityThresholds

    detector, _, _ = trained_detector
    payload = detector.bundle.metadata.model_dump(mode="json")
    first_machine = payload["machine_ids"][0]
    payload["severity_thresholds_by_machine"][first_machine] = SeverityThresholds(
        warning_score=-0.01, critical_score=-0.2, critical_z=5.0
    ).model_dump(mode="json")
    with pytest.raises(ValueError, match="threshold mismatch"):
        AnomalyModelMetadata.model_validate(payload)

    payload = detector.bundle.metadata.model_dump(mode="json")
    payload["severity_thresholds_by_machine"].pop(first_machine)
    with pytest.raises(ValueError, match="Severity thresholds must cover"):
        AnomalyModelMetadata.model_validate(payload)


def test_metadata_requires_normal_only_training_declaration(trained_detector):
    detector, _, _ = trained_detector
    payload = detector.bundle.metadata.model_dump(mode="json")
    payload["is_normal_only_training"] = False
    with pytest.raises(ValueError, match="NORMAL-only"):
        AnomalyModelMetadata.model_validate(payload)


def test_per_machine_thresholds_are_loaded_from_metadata(trained_detector):
    detector, _, _ = trained_detector
    metadata = detector.bundle.metadata

    assert set(detector.severity_thresholds) == set(metadata.machine_ids)
    for thresholds in detector.severity_thresholds.values():
        assert thresholds.critical_score == metadata.severity_configuration.critical_score
        assert thresholds.warning_score == metadata.severity_configuration.warning_score
        assert thresholds.critical_z == metadata.severity_configuration.critical_z


def test_explicit_severity_config_overrides_per_machine_thresholds(trained_detector):
    detector, _, _ = trained_detector
    override = SeverityConfig(warning_score=-0.02, critical_score=-0.10, critical_z=4.0)
    overridden = AnomalyDetector(detector.bundle, severity_config=override)

    assert {thresholds.critical_score for thresholds in overridden.severity_thresholds.values()} == {-0.10}
    assert {thresholds.critical_z for thresholds in overridden.severity_thresholds.values()} == {4.0}


def test_severity_boundary_values_are_exact():
    from app.anomaly.severity import classify_severity
    from app.anomaly.schemas import SeverityThresholds

    thresholds = SeverityThresholds(warning_score=-0.04, critical_score=-0.15, critical_z=5.0)
    assert classify_severity(True, -0.15, 0.0, thresholds) == AnomalySeverity.CRITICAL
    assert classify_severity(True, -0.149999, 0.0, thresholds) == AnomalySeverity.WARNING
    assert classify_severity(True, -0.04, 0.0, thresholds) == AnomalySeverity.WARNING
    assert classify_severity(True, -0.039999, 0.0, thresholds) == AnomalySeverity.WARNING
    assert classify_severity(True, 0.2, 5.0, thresholds) == AnomalySeverity.CRITICAL
    assert classify_severity(False, -0.5, 99.0, thresholds) == AnomalySeverity.NORMAL


def test_three_scenarios_separate_across_all_five_machines(trained_detector):
    detector, _, _ = trained_detector
    start = datetime(2026, 11, 30, tzinfo=timezone.utc)
    rates = {}
    for offset, condition in enumerate(("NORMAL", "WARNING", "CRITICAL")):
        readings = generate_condition_readings(condition, 30, 442 + offset, f"SEP-{condition}", start)
        results = detector.detect_many(readings)
        per_machine = {}
        for result in results:
            per_machine.setdefault(result.machine_id, []).append(result.anomaly_detected)
        assert set(per_machine) == {f"MCH-{index:03d}" for index in range(1, 6)}
        rates[condition] = {machine: sum(flags) / len(flags) for machine, flags in per_machine.items()}
    assert max(rates["NORMAL"].values()) <= 0.20
    assert min(rates["CRITICAL"].values()) >= 0.50
    assert sum(rates["CRITICAL"].values()) >= sum(rates["WARNING"].values()) >= sum(rates["NORMAL"].values())


def test_detection_never_presents_score_as_failure_probability(trained_detector):
    detector, readings, _ = trained_detector
    results = detector.detect_many(readings[:10])

    for result in results:
        payload = result.model_dump()
        assert result.score_type == "decision_function"
        assert "failure_probability" not in payload
        assert "probability" not in payload

    schema_fields = set(AnomalyDetectionResult.model_fields)
    assert not any("failure" in field or "probability" in field for field in schema_fields)
