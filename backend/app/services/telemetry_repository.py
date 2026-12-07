"""Telemetry persistence seam: protocol plus bounded in-memory ring buffer."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol, runtime_checkable

from app.simulator.schemas import SensorReading


@dataclass(frozen=True)
class TelemetryRecord:
    reading: SensorReading
    received_at: datetime

    @property
    def machine_id(self) -> str:
        return self.reading.machine_id


@dataclass(frozen=True)
class FailurePredictionRecord:
    machine_id: str
    recorded_at: datetime
    failure_probability: float
    prediction: int
    decision_threshold: float
    model_version: str
    data_source: str | None
    is_synthetic: bool | None


@dataclass(frozen=True)
class AnomalyDetectionRecord:
    machine_id: str
    recorded_at: datetime
    anomaly_score: float
    anomaly_detected: bool
    severity: str
    status: str
    affected_parameters: list[str] = field(default_factory=list)
    model_version: str = "1.0.0"
    decision_threshold: float = 0.0
    max_abs_z_score: float = 0.0


@dataclass(frozen=True)
class AlertRecord:
    alert_id: str
    machine_id: str
    recorded_at: datetime
    anomaly_score: float
    severity: str
    status: str
    affected_parameters: list[str] = field(default_factory=list)
    model_version: str = "1.0.0"
    message: str = ""


@runtime_checkable
class TelemetryRepositoryProtocol(Protocol):
    """Storage seam; Task 8 can provide a PostgreSQL implementation."""

    def add_reading(self, reading: SensorReading) -> None: ...

    def add_prediction(self, record: FailurePredictionRecord) -> None: ...

    def add_anomaly(self, record: AnomalyDetectionRecord) -> None: ...

    def readings(self, machine_id: str | None = None, limit: int | None = None) -> list[TelemetryRecord]: ...

    def predictions(self, machine_id: str | None = None, limit: int | None = None) -> list[FailurePredictionRecord]: ...

    def anomalies(self, machine_id: str | None = None, limit: int | None = None) -> list[AnomalyDetectionRecord]: ...

    def clear(self) -> None: ...


class InMemoryTelemetryRepository:
    """Thread-safe bounded ring buffer for readings, predictions, and anomalies."""

    def __init__(self, max_records: int = 2000) -> None:
        if max_records < 1:
            raise ValueError("max_records must be positive.")
        self._readings: deque[TelemetryRecord] = deque(maxlen=max_records)
        self._predictions: deque[FailurePredictionRecord] = deque(maxlen=max_records)
        self._anomalies: deque[AnomalyDetectionRecord] = deque(maxlen=max_records)

    def add_reading(self, reading: SensorReading) -> None:
        self._readings.append(TelemetryRecord(reading=reading, received_at=reading.timestamp))

    def add_prediction(self, record: FailurePredictionRecord) -> None:
        self._predictions.append(record)

    def add_anomaly(self, record: AnomalyDetectionRecord) -> None:
        self._anomalies.append(record)

    @staticmethod
    def _filter(records, machine_id: str | None, limit: int | None):
        selected = [record for record in records if machine_id is None or record.machine_id == machine_id]
        if limit is not None:
            selected = selected[-limit:]
        return selected

    def readings(self, machine_id: str | None = None, limit: int | None = None) -> list[TelemetryRecord]:
        return self._filter(list(self._readings), machine_id, limit)

    def predictions(self, machine_id: str | None = None, limit: int | None = None) -> list[FailurePredictionRecord]:
        return self._filter(list(self._predictions), machine_id, limit)

    def anomalies(self, machine_id: str | None = None, limit: int | None = None) -> list[AnomalyDetectionRecord]:
        return self._filter(list(self._anomalies), machine_id, limit)

    def clear(self) -> None:
        self._readings.clear()
        self._predictions.clear()
        self._anomalies.clear()
