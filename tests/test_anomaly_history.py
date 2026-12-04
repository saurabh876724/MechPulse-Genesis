from datetime import datetime, timedelta, timezone

import pytest

from app.anomaly.history import AnomalyHistory
from app.anomaly.schemas import (
    AnomalyDetectionResult,
    AnomalyRecord,
    AnomalySeverity,
    DetectionStatus,
)
from app.simulator.machine import VirtualMachine
from app.simulator.profiles import DEFAULT_EQUIPMENT_PROFILES
from app.simulator.schemas import MachineConfig


def make_record(
    machine_id: str,
    timestamp: datetime,
    anomaly: bool,
    severity: AnomalySeverity | None = None,
) -> AnomalyRecord:
    profile = DEFAULT_EQUIPMENT_PROFILES[machine_id]
    machine = VirtualMachine(
        MachineConfig(
            machine_id=machine_id,
            equipment_type=profile.equipment_type,
            product_type=profile.product_type,
        ),
        profile,
        42,
    )
    machine.start()
    reading = machine.generate_reading(timestamp, "HISTORY-TEST", "1.0.0")
    result = AnomalyDetectionResult(
        machine_id=machine_id,
        timestamp=timestamp,
        anomaly_detected=anomaly,
        anomaly_score=-0.2 if anomaly else 0.1,
        status=DetectionStatus.ANOMALY if anomaly else DetectionStatus.NORMAL,
        severity=severity or (AnomalySeverity.WARNING if anomaly else AnomalySeverity.NORMAL),
        affected_parameters=["vibration_mm_s"] if anomaly else [],
        model_version="1.0.0",
        max_abs_z_score=4.0 if anomaly else 1.0,
    )
    return AnomalyRecord(reading=reading, result=result)


def test_machine_wise_history_latest_and_anomaly_counts():
    history = AnomalyHistory()
    start = datetime(2026, 11, 30, tzinfo=timezone.utc)
    first = make_record("MCH-001", start, True)
    other = make_record("MCH-002", start + timedelta(seconds=1), False)
    latest = make_record("MCH-001", start + timedelta(seconds=2), True, AnomalySeverity.CRITICAL)
    for record in (first, other, latest):
        history.record(record)

    assert len(history) == 3
    assert history.get_history("MCH-001") == [first, latest]
    assert history.latest("MCH-001") == latest
    assert history.latest("MCH-001", anomaly_only=True) == latest
    assert history.latest("MCH-002", anomaly_only=True) is None
    assert history.latest("MCH-999") is None
    assert history.count_anomalies() == 2
    assert history.count_anomalies("MCH-001") == 2
    assert history.count_anomalies("MCH-002") == 0


def test_time_range_filtering_and_clear():
    history = AnomalyHistory()
    start = datetime(2026, 11, 30, tzinfo=timezone.utc)
    first = make_record("MCH-001", start, True)
    second = make_record("MCH-001", start + timedelta(seconds=10), False)
    history.add(first)
    history.add(second)

    assert history.get_history(start_time=start + timedelta(seconds=1)) == [second]
    assert history.get_history(end_time=start) == [first]
    assert history.get_history(
        start_time=start,
        end_time=start + timedelta(seconds=10),
    ) == [first, second]

    history.clear("MCH-001")
    assert len(history) == 0
    history.add(first)
    history.clear()
    assert len(history) == 0


def test_invalid_time_range_and_naive_timestamp_are_rejected():
    history = AnomalyHistory()
    start = datetime(2026, 11, 30, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match="later"):
        history.get_history(start_time=start + timedelta(seconds=1), end_time=start)
    with pytest.raises(ValueError, match="timezone"):
        history.get_history(start_time=datetime(2026, 11, 30))


def test_history_buffer_bound_keeps_most_recent_records():
    history = AnomalyHistory(max_records=3)
    start = datetime(2026, 11, 30, tzinfo=timezone.utc)
    records = [
        make_record("MCH-001", start + timedelta(seconds=index), index % 2 == 0)
        for index in range(5)
    ]
    for record in records:
        history.record(record)

    assert len(history) == 3
    assert history.max_records == 3
    assert history.get_history() == records[-3:]
    assert history.latest("MCH-001") == records[-1]


def test_unbounded_history_by_default_and_invalid_bound_rejected():
    assert AnomalyHistory().max_records is None
    with pytest.raises(ValueError, match="max_records"):
        AnomalyHistory(max_records=0)
