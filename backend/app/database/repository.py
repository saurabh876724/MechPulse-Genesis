"""Database-backed telemetry repository implementing TelemetryRepositoryProtocol.

The same implementation serves SQLite today and PostgreSQL later because all
backend differences live in the engine URL (see ``app.database.session``).

Write path: every method opens a short-lived session from the injected
``SessionLocal`` factory, so simulator background ticks never share the HTTP
request session. ``record_cycle`` writes one simulator tick atomically: either
all readings, detections, alerts, and session counters land, or none do.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.services.telemetry_repository import (
    AlertRecord,
    AnomalyDetectionRecord,
    FailurePredictionRecord,
    TelemetryRecord,
)
from app.simulator.schemas import SensorReading, SimulationCycle

from .models import (
    AnomalyDetectionRow,
    FailurePredictionRow,
    Machine,
    MaintenanceAlertRow,
    ModelMetadata,
    SensorReadingRow,
    SimulatorSession,
)


@dataclass(frozen=True)
class ReadingPage:
    items: list[TelemetryRecord]
    next_cursor: str | None


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _encode_cursor(recorded_at: datetime, row_id: int) -> str:
    return f"{_utc(recorded_at).isoformat()}|{row_id}"


def _decode_cursor(cursor: str) -> tuple[datetime, int]:
    timestamp, _, row_id = cursor.partition("|")
    return datetime.fromisoformat(timestamp), int(row_id)


class DatabaseTelemetryRepository:
    """Persistence-backed repository for readings, predictions, anomalies, and alerts."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        failure_model_name: str = "xgboost",
        anomaly_model_name: str = "isolation_forest",
    ) -> None:
        self.SessionLocal = session_factory
        self.failure_model_name = failure_model_name
        self.anomaly_model_name = anomaly_model_name

    # -- infrastructure ---------------------------------------------------
    def _session(self) -> Session:
        return self.SessionLocal()

    def check_connectivity(self) -> bool:
        try:
            with self._session() as session:
                session.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    # -- seeding ----------------------------------------------------------
    def seed_reference_data(
        self,
        machines: list[dict[str, Any]],
        model_entries: list[dict[str, Any]],
    ) -> None:
        """Idempotent upsert of the 5 virtual machines and active model metadata."""
        with self._session() as session, session.begin():
            for info in machines:
                row = session.get(Machine, info["machine_id"])
                if row is None:
                    session.add(Machine(**info))
                else:
                    row.equipment_type = info["equipment_type"]
                    row.product_type = info["product_type"]
                    row.operating_condition = info.get("operating_condition", row.operating_condition)
                    row.status = info.get("status", row.status)
            for entry in model_entries:
                row = session.get(ModelMetadata, entry["model_name"])
                if row is None:
                    session.add(ModelMetadata(**entry))
                else:
                    for key, value in entry.items():
                        setattr(row, key, value)

    # -- simulator sessions -------------------------------------------------
    def ensure_session(
        self,
        session_id: str,
        *,
        simulator_version: str,
        started_at: datetime,
        seed: int | None = None,
        interval_seconds: float | None = None,
        first_machine_id: str | None = None,
    ) -> None:
        with self._session() as session, session.begin():
            if session.get(SimulatorSession, session_id) is None:
                session.add(
                    SimulatorSession(
                        session_id=session_id,
                        simulator_version=simulator_version,
                        seed=seed,
                        interval_seconds=interval_seconds,
                        started_at=_utc(started_at),
                        status="RUNNING",
                        first_machine_id=first_machine_id,
                    )
                )

    def finish_session(self, session_id: str, *, stopped_at: datetime, status: str = "STOPPED") -> None:
        with self._session() as session, session.begin():
            row = session.get(SimulatorSession, session_id)
            if row is not None:
                row.stopped_at = _utc(stopped_at) if row.stopped_at is None else row.stopped_at
                row.status = status

    # -- protocol methods ----------------------------------------------------
    def add_reading(self, reading: SensorReading) -> None:
        with self._session() as session, session.begin():
            session.add(self._reading_row(reading))

    def add_prediction(self, record: FailurePredictionRecord) -> None:
        with self._session() as session, session.begin():
            session.add(self._prediction_row(session, record))

    def add_anomaly(self, record: AnomalyDetectionRecord) -> None:
        with self._session() as session, session.begin():
            session.add(
                AnomalyDetectionRow(
                    machine_id=record.machine_id,
                    model_name=self.anomaly_model_name,
                    recorded_at=_utc(record.recorded_at),
                    anomaly_score=record.anomaly_score,
                    anomaly_detected=record.anomaly_detected,
                    status=record.status,
                    severity=record.severity,
                    affected_parameters=list(record.affected_parameters),
                    decision_threshold=record.decision_threshold,
                    max_abs_z_score=record.max_abs_z_score,
                    model_version=record.model_version,
                    data_source="SIMULATED",
                    is_synthetic=True,
                )
            )

    def add_alert(self, record: AlertRecord) -> None:
        with self._session() as session, session.begin():
            session.merge(
                MaintenanceAlertRow(
                    alert_id=record.alert_id,
                    machine_id=record.machine_id,
                    recorded_at=_utc(record.recorded_at),
                    anomaly_score=record.anomaly_score,
                    severity=record.severity,
                    status=record.status,
                    affected_parameters=list(record.affected_parameters),
                    model_version=record.model_version,
                    message=record.message,
                    data_source="SIMULATED",
                    is_synthetic=True,
                )
            )

    def readings(self, machine_id: str | None = None, limit: int | None = None) -> list[TelemetryRecord]:
        with self._session() as session:
            statement = (
                select(SensorReadingRow, Machine.equipment_type, Machine.product_type)
                .join(Machine, Machine.machine_id == SensorReadingRow.machine_id)
                .order_by(SensorReadingRow.recorded_at.desc(), SensorReadingRow.id.desc())
            )
            if machine_id is not None:
                statement = statement.where(SensorReadingRow.machine_id == machine_id)
            if limit is not None:
                statement = statement.limit(limit)
            rows = session.execute(statement).all()
        return [self._telemetry_record(row, equipment, product) for row, equipment, product in reversed(rows)]

    def predictions(
        self, machine_id: str | None = None, limit: int | None = None
    ) -> list[FailurePredictionRecord]:
        with self._session() as session:
            statement = select(FailurePredictionRow).order_by(
                FailurePredictionRow.recorded_at.desc(), FailurePredictionRow.id.desc()
            )
            if machine_id is not None:
                statement = statement.where(FailurePredictionRow.machine_id == machine_id)
            if limit is not None:
                statement = statement.limit(limit)
            rows = session.scalars(statement).all()
        return [self._prediction_record(row) for row in reversed(rows)]

    def anomalies(
        self, machine_id: str | None = None, limit: int | None = None
    ) -> list[AnomalyDetectionRecord]:
        with self._session() as session:
            statement = select(AnomalyDetectionRow).order_by(
                AnomalyDetectionRow.recorded_at.desc(), AnomalyDetectionRow.id.desc()
            )
            if machine_id is not None:
                statement = statement.where(AnomalyDetectionRow.machine_id == machine_id)
            if limit is not None:
                statement = statement.limit(limit)
            rows = session.scalars(statement).all()
        return [self._anomaly_record(row) for row in reversed(rows)]

    def clear(self) -> None:
        with self._session() as session, session.begin():
            for model in (
                MaintenanceAlertRow,
                AnomalyDetectionRow,
                FailurePredictionRow,
                SensorReadingRow,
                SimulatorSession,
            ):
                session.query(model).delete()

    # -- atomic per-tick batch ------------------------------------------------
    def record_cycle(
        self,
        cycle: SimulationCycle,
        detections: list[tuple[SensorReading, AnomalyDetectionRecord, str | None]],
        *,
        machine_states: dict[str, dict[str, str]] | None = None,
    ) -> None:
        """Persist one simulator tick in a single transaction.

        ``detections`` holds (reading, detection record, alert id or None).
        Any error rolls the whole tick back.
        """
        with self._session() as session, session.begin():
            if session.get(SimulatorSession, cycle.session_id) is None:
                session.add(
                    SimulatorSession(
                        session_id=cycle.session_id,
                        simulator_version=cycle.readings[0].simulator_version
                        if cycle.readings
                        else "unknown",
                        started_at=_utc(cycle.timestamp),
                    )
                )
            reading_ids: dict[int, int] = {}
            for reading in cycle.readings:
                row = self._reading_row(reading)
                session.add(row)
                session.flush()
                reading_ids[id(reading)] = row.id
            for reading, detection, alert_id in detections:
                session.add(
                    AnomalyDetectionRow(
                        machine_id=detection.machine_id,
                        sensor_reading_id=reading_ids.get(id(reading)),
                        model_name=self.anomaly_model_name,
                        recorded_at=_utc(detection.recorded_at),
                        anomaly_score=detection.anomaly_score,
                        anomaly_detected=detection.anomaly_detected,
                        status=detection.status,
                        severity=detection.severity,
                        affected_parameters=list(detection.affected_parameters),
                        decision_threshold=detection.decision_threshold,
                        max_abs_z_score=detection.max_abs_z_score,
                        model_version=detection.model_version,
                        data_source="SIMULATED",
                        is_synthetic=True,
                    )
                )
                if alert_id is not None:
                    session.merge(
                        MaintenanceAlertRow(
                            alert_id=alert_id,
                            machine_id=detection.machine_id,
                            recorded_at=_utc(detection.recorded_at),
                            anomaly_score=detection.anomaly_score,
                            severity=detection.severity,
                            status="OPEN",
                            affected_parameters=list(detection.affected_parameters),
                            model_version=detection.model_version,
                            message=f"Sentinel anomaly on {detection.machine_id}",
                            data_source="SIMULATED",
                            is_synthetic=True,
                        )
                    )
            for machine_id, state in (machine_states or {}).items():
                machine = session.get(Machine, machine_id)
                if machine is not None:
                    machine.operating_condition = state.get("operating_condition", machine.operating_condition)
                    machine.status = state.get("status", machine.status)
            session_row = session.get(SimulatorSession, cycle.session_id)
            if session_row is not None:
                session_row.cycles_recorded += 1

    # -- alerts ---------------------------------------------------------------
    def update_alert_status(self, alert_id: str, status: str, *, updated_at: datetime | None = None) -> bool:
        with self._session() as session, session.begin():
            row = session.get(MaintenanceAlertRow, alert_id)
            if row is None:
                return False
            row.status = status
            row.status_updated_at = _utc(updated_at or datetime.now(timezone.utc))
            return True

    def alerts(self, machine_id: str | None = None, limit: int = 100) -> list[MaintenanceAlertRow]:
        with self._session() as session:
            statement = select(MaintenanceAlertRow).order_by(
                MaintenanceAlertRow.recorded_at.desc(), MaintenanceAlertRow.alert_id.desc()
            )
            if machine_id is not None:
                statement = statement.where(MaintenanceAlertRow.machine_id == machine_id)
            return list(session.scalars(statement.limit(limit)).all())

    # -- pagination & retention ------------------------------------------------
    def readings_page(self, machine_id: str, *, limit: int = 50, cursor: str | None = None) -> ReadingPage:
        with self._session() as session:
            statement = (
                select(SensorReadingRow, Machine.equipment_type, Machine.product_type)
                .join(Machine, Machine.machine_id == SensorReadingRow.machine_id)
                .where(SensorReadingRow.machine_id == machine_id)
                .order_by(SensorReadingRow.recorded_at.desc(), SensorReadingRow.id.desc())
                .limit(limit + 1)
            )
            if cursor is not None:
                cursor_ts, cursor_id = _decode_cursor(cursor)
                statement = statement.where(
                    (SensorReadingRow.recorded_at < cursor_ts)
                    | ((SensorReadingRow.recorded_at == cursor_ts) & (SensorReadingRow.id < cursor_id))
                )
            rows = session.execute(statement).all()
        has_more = len(rows) > limit
        page = rows[:limit]
        items = [self._telemetry_record(row, equipment, product) for row, equipment, product in page]
        next_cursor = None
        if has_more and page:
            last_row = page[-1][0]
            next_cursor = _encode_cursor(last_row.recorded_at, last_row.id)
        return ReadingPage(items=items, next_cursor=next_cursor)

    def prune_older_than(self, cutoff: datetime) -> int:
        """Delete time-series rows older than ``cutoff`` (children first). Returns rows deleted."""
        cutoff = _utc(cutoff)
        deleted = 0
        with self._session() as session, session.begin():
            stale_readings = select(SensorReadingRow.id).where(SensorReadingRow.recorded_at < cutoff)
            for model in (AnomalyDetectionRow, FailurePredictionRow):
                deleted += session.query(model).filter(
                    model.recorded_at < cutoff
                ).delete(synchronize_session=False)
            deleted += session.query(SensorReadingRow).filter(
                SensorReadingRow.recorded_at < cutoff
            ).delete(synchronize_session=False)
            deleted += session.query(MaintenanceAlertRow).filter(
                MaintenanceAlertRow.recorded_at < cutoff
            ).delete(synchronize_session=False)
            stale_readings.close()
        return deleted

    def counts(self) -> dict[str, int]:
        with self._session() as session:
            return {
                "machines": session.scalar(select(func.count()).select_from(Machine)) or 0,
                "sessions": session.scalar(select(func.count()).select_from(SimulatorSession)) or 0,
                "models": session.scalar(select(func.count()).select_from(ModelMetadata)) or 0,
                "readings": session.scalar(select(func.count()).select_from(SensorReadingRow)) or 0,
                "predictions": session.scalar(select(func.count()).select_from(FailurePredictionRow)) or 0,
                "anomalies": session.scalar(select(func.count()).select_from(AnomalyDetectionRow)) or 0,
                "alerts": session.scalar(select(func.count()).select_from(MaintenanceAlertRow)) or 0,
            }

    # -- row mappers ------------------------------------------------------------
    @staticmethod
    def _reading_row(reading: SensorReading) -> SensorReadingRow:
        return SensorReadingRow(
            machine_id=reading.machine_id,
            session_id=reading.session_id,
            recorded_at=_utc(reading.timestamp),
            sequence_number=reading.sequence_number,
            operating_condition=reading.operating_condition.value,
            air_temperature_k=reading.air_temperature_k,
            process_temperature_k=reading.process_temperature_k,
            rotational_speed_rpm=reading.rotational_speed_rpm,
            torque_nm=reading.torque_nm,
            tool_wear_min=reading.tool_wear_min,
            pressure_bar=reading.pressure_bar,
            vibration_mm_s=reading.vibration_mm_s,
            data_source=reading.data_source,
            is_synthetic=reading.is_synthetic,
            simulator_version=reading.simulator_version,
        )

    def _prediction_row(self, session: Session, record: FailurePredictionRecord) -> FailurePredictionRow:
        model_name = session.scalar(
            select(ModelMetadata.model_name).where(
                ModelMetadata.model_kind == "FAILURE_PREDICTION", ModelMetadata.is_active.is_(True)
            ).limit(1)
        ) or self.failure_model_name
        return FailurePredictionRow(
            machine_id=record.machine_id,
            model_name=model_name,
            recorded_at=_utc(record.recorded_at),
            failure_probability=record.failure_probability,
            prediction=record.prediction,
            decision_threshold=record.decision_threshold,
            model_version=record.model_version,
            data_source=record.data_source,
            is_synthetic=record.is_synthetic,
        )

    @staticmethod
    def _telemetry_record(row: SensorReadingRow, equipment_type: str, product_type: str) -> TelemetryRecord:
        reading = SensorReading(
            machine_id=row.machine_id,
            equipment_type=equipment_type,
            product_type=product_type,
            timestamp=_utc(row.recorded_at),
            air_temperature_k=row.air_temperature_k,
            process_temperature_k=row.process_temperature_k,
            rotational_speed_rpm=row.rotational_speed_rpm,
            torque_nm=row.torque_nm,
            tool_wear_min=row.tool_wear_min,
            pressure_bar=row.pressure_bar,
            vibration_mm_s=row.vibration_mm_s,
            operating_condition=row.operating_condition,
            data_source=row.data_source,
            is_synthetic=bool(row.is_synthetic),
            session_id=row.session_id or "PERSISTED",
            sequence_number=row.sequence_number,
            simulator_version=row.simulator_version,
        )
        return TelemetryRecord(reading=reading, received_at=_utc(row.recorded_at))

    @staticmethod
    def _prediction_record(row: FailurePredictionRow) -> FailurePredictionRecord:
        return FailurePredictionRecord(
            machine_id=row.machine_id,
            recorded_at=_utc(row.recorded_at),
            failure_probability=row.failure_probability,
            prediction=row.prediction,
            decision_threshold=row.decision_threshold,
            model_version=row.model_version,
            data_source=row.data_source,
            is_synthetic=None if row.is_synthetic is None else bool(row.is_synthetic),
        )

    @staticmethod
    def _anomaly_record(row: AnomalyDetectionRow) -> AnomalyDetectionRecord:
        return AnomalyDetectionRecord(
            machine_id=row.machine_id,
            recorded_at=_utc(row.recorded_at),
            anomaly_score=row.anomaly_score,
            anomaly_detected=bool(row.anomaly_detected),
            severity=row.severity,
            status=row.status,
            affected_parameters=list(row.affected_parameters or []),
            model_version=row.model_version,
            decision_threshold=row.decision_threshold,
            max_abs_z_score=row.max_abs_z_score,
        )


def session_scope(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """Context manager yielding a session with commit/rollback semantics."""
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
