from datetime import datetime, timedelta, timezone

import pytest

from app.anomaly.alert_manager import AlertManager
from app.anomaly.schemas import (
    AlertConfig,
    AnomalyDetectionResult,
    AnomalySeverity,
    DetectionStatus,
)


def make_result(
    timestamp: datetime,
    machine_id: str = "MCH-003",
    severity: AnomalySeverity = AnomalySeverity.WARNING,
) -> AnomalyDetectionResult:
    anomaly = severity != AnomalySeverity.NORMAL
    return AnomalyDetectionResult(
        machine_id=machine_id,
        timestamp=timestamp,
        anomaly_detected=anomaly,
        anomaly_score=0.1 if not anomaly else (-0.2 if severity == AnomalySeverity.CRITICAL else -0.08),
        status=DetectionStatus.ANOMALY if anomaly else DetectionStatus.NORMAL,
        severity=severity,
        affected_parameters=["vibration_mm_s"] if anomaly else [],
        model_version="1.0.0",
        max_abs_z_score=4.0 if anomaly else 1.0,
    )


def test_alert_contains_actual_detection_fields_and_original_timestamp():
    manager = AlertManager(AlertConfig(cooldown_seconds=300))
    timestamp = datetime(2026, 11, 30, 10, 30, tzinfo=timezone.utc)
    alert = manager.record_detection(make_result(timestamp))

    assert alert is not None
    assert alert.timestamp == timestamp
    assert alert.machine_id == "MCH-003"
    assert alert.anomaly_score == -0.08
    assert alert.severity == AnomalySeverity.WARNING
    assert alert.data_source == "SIMULATED"
    assert alert.detection_method == "IsolationForest"
    assert "Affected Parameter: vibration_mm_s" in alert.message
    assert "MECHPULSE SENTINEL ALERT" in alert.message


def test_consecutive_anomalies_are_suppressed_during_cooldown():
    manager = AlertManager(AlertConfig(cooldown_seconds=60))
    start = datetime(2026, 11, 30, tzinfo=timezone.utc)

    assert manager.record_detection(make_result(start)) is not None
    assert manager.record_detection(make_result(start + timedelta(seconds=1))) is None
    assert manager.record_detection(make_result(start + timedelta(seconds=59))) is None
    assert len(manager) == 1


def test_new_alert_is_created_after_cooldown_expires():
    manager = AlertManager(AlertConfig(cooldown_seconds=60))
    start = datetime(2026, 11, 30, tzinfo=timezone.utc)

    manager.record_detection(make_result(start))
    alert = manager.record_detection(make_result(start + timedelta(seconds=60)))

    assert alert is not None
    assert alert.timestamp == start + timedelta(seconds=60)
    assert len(manager) == 2


def test_severity_escalation_bypasses_cooldown():
    manager = AlertManager(AlertConfig(cooldown_seconds=300))
    start = datetime(2026, 11, 30, tzinfo=timezone.utc)
    manager.record_detection(make_result(start, severity=AnomalySeverity.WARNING))

    alert = manager.record_detection(
        make_result(start + timedelta(seconds=1), severity=AnomalySeverity.CRITICAL)
    )

    assert alert is not None
    assert alert.severity == AnomalySeverity.CRITICAL
    assert len(manager) == 2


def test_normal_reading_closes_event_and_alerts_are_machine_independent():
    manager = AlertManager(AlertConfig(cooldown_seconds=300))
    start = datetime(2026, 11, 30, tzinfo=timezone.utc)
    manager.record_detection(make_result(start, "MCH-001"))
    assert manager.record_detection(make_result(start + timedelta(seconds=1), "MCH-002")) is not None
    assert manager.record_detection(
        make_result(start + timedelta(seconds=2), "MCH-001", AnomalySeverity.NORMAL)
    ) is None
    assert manager.record_detection(make_result(start + timedelta(seconds=3), "MCH-001")) is not None

    assert len(manager.get_alerts("MCH-001")) == 2
    assert len(manager.get_alerts("MCH-002")) == 1
    manager.clear()
    assert len(manager) == 0
    assert manager.latest_alert("MCH-001") is None


def test_zero_cooldown_allows_each_anomaly_alert():
    manager = AlertManager(AlertConfig(cooldown_seconds=0))
    timestamp = datetime(2026, 11, 30, tzinfo=timezone.utc)
    assert manager.record_detection(make_result(timestamp)) is not None
    assert manager.record_detection(make_result(timestamp)) is not None
    assert len(manager) == 2


def test_invalid_cooldown_is_rejected():
    with pytest.raises(ValueError):
        AlertConfig(cooldown_seconds=-1)


def test_cooldown_boundary_is_exclusive_before_and_inclusive_at_limit():
    manager = AlertManager(AlertConfig(cooldown_seconds=60))
    start = datetime(2026, 11, 30, tzinfo=timezone.utc)

    assert manager.record_detection(make_result(start)) is not None
    assert manager.record_detection(make_result(start + timedelta(seconds=59, milliseconds=999))) is None
    assert manager.record_detection(make_result(start + timedelta(seconds=60))) is not None
    assert len(manager) == 2
