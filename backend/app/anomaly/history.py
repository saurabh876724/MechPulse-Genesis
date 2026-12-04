"""Thread-safe in-memory machine-wise anomaly history."""

from __future__ import annotations

import threading
from datetime import datetime, timezone

from .schemas import AnomalyRecord


def _normalize_timestamp(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError("Timestamp must be a datetime.")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp must include a timezone.")
    return value.astimezone(timezone.utc)


class AnomalyHistory:
    def __init__(self, max_records: int | None = None) -> None:
        if max_records is not None and max_records < 1:
            raise ValueError("max_records must be a positive integer or None.")
        self._max_records = max_records
        self._records: list[AnomalyRecord] = []
        self._lock = threading.RLock()

    def record(self, record: AnomalyRecord) -> AnomalyRecord:
        if not isinstance(record, AnomalyRecord):
            raise TypeError("History entries must be AnomalyRecord instances.")
        with self._lock:
            self._records.append(record)
            if self._max_records is not None and len(self._records) > self._max_records:
                overflow = len(self._records) - self._max_records
                del self._records[:overflow]
        return record

    @property
    def max_records(self) -> int | None:
        return self._max_records

    def add(self, record: AnomalyRecord) -> AnomalyRecord:
        return self.record(record)

    def get_history(
        self,
        machine_id: str | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
    ) -> list[AnomalyRecord]:
        start = _normalize_timestamp(start_time) if start_time is not None else None
        end = _normalize_timestamp(end_time) if end_time is not None else None
        if start is not None and end is not None and start > end:
            raise ValueError("start_time must not be later than end_time.")
        with self._lock:
            records = list(self._records)
        if machine_id is not None:
            records = [record for record in records if record.reading.machine_id == machine_id]
        if start is not None:
            records = [record for record in records if record.reading.timestamp >= start]
        if end is not None:
            records = [record for record in records if record.reading.timestamp <= end]
        return records

    def latest(self, machine_id: str, anomaly_only: bool = False) -> AnomalyRecord | None:
        with self._lock:
            for record in reversed(self._records):
                if record.reading.machine_id != machine_id:
                    continue
                if anomaly_only and not record.result.anomaly_detected:
                    continue
                return record
        return None

    def count_anomalies(
        self,
        machine_id: str | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
    ) -> int:
        return sum(
            record.result.anomaly_detected
            for record in self.get_history(machine_id, start_time, end_time)
        )

    def clear(self, machine_id: str | None = None) -> None:
        with self._lock:
            if machine_id is None:
                self._records.clear()
            else:
                self._records = [
                    record for record in self._records if record.reading.machine_id != machine_id
                ]

    def __len__(self) -> int:
        with self._lock:
            return len(self._records)
