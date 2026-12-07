"""Task 8: SQLite persistence, migrations, constraints, and API integration.

Database tests run against an isolated database resolved from
DATABASE_URL_TEST only; they are skipped when it is unset and fail if it
matches the development DATABASE_URL. Each test runs inside a SAVEPOINT that
is rolled back afterwards.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.database.models import (
    AnomalyDetectionRow,
    FailurePredictionRow,
    Machine,
    MaintenanceAlertRow,
    ModelMetadata,
    SensorReadingRow,
    SimulatorSession,
)

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _machine(machine_id: str = "MCH-001") -> Machine:
    return Machine(
        machine_id=machine_id,
        equipment_type="Industrial Motor",
        product_type="M",
        operating_condition="NORMAL",
        status="STOPPED",
    )


def _session(session_id: str = "SIM-TEST-1") -> SimulatorSession:
    return SimulatorSession(
        session_id=session_id,
        simulator_version="1.0.0",
        started_at=T0,
        status="RUNNING",
        first_machine_id="MCH-001",
    )


def _model(name: str = "xgboost") -> ModelMetadata:
    return ModelMetadata(
        model_name=name,
        model_version="1.0.0",
        model_kind="FAILURE_PREDICTION",
        target="Machine failure",
        feature_names=["Type", "Air temperature [K]"],
        positive_class_label=1,
        decision_threshold=0.29,
        artifact_sha256="a" * 64,
        is_active=True,
    )


def _reading(session: object, machine_id: str = "MCH-001", recorded_at: datetime = T0) -> SensorReadingRow:
    return SensorReadingRow(
        machine_id=machine_id,
        session_id="SIM-TEST-1",
        recorded_at=recorded_at,
        sequence_number=1,
        operating_condition="NORMAL",
        air_temperature_k=298.0,
        process_temperature_k=308.0,
        rotational_speed_rpm=1500.0,
        torque_nm=40.0,
        tool_wear_min=10.0,
        pressure_bar=5.0,
        vibration_mm_s=2.0,
        data_source="SIMULATED",
        is_synthetic=True,
        simulator_version="1.0.0",
    )


def _seed_reference(session) -> None:
    session.add(_machine())
    session.flush()
    session.add(_session())
    session.add(_model())
    session.flush()


def _commit_and_expect_integrity_error(session) -> None:
    with pytest.raises(IntegrityError):
        session.flush()


# --------------------------------------------------------------------------
# Connection, schema, and migrations
# --------------------------------------------------------------------------
def test_database_connection_and_schema(database_manager):
    with database_manager.engine.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar() == 1
    tables = set(inspect(database_manager.engine).get_table_names())
    assert {
        "machines",
        "simulator_sessions",
        "model_metadata",
        "sensor_readings",
        "failure_predictions",
        "anomaly_detections",
        "maintenance_alerts",
        "alembic_version",
    } <= tables
    fk_enforced = database_manager.engine.connect().execute(text("PRAGMA foreign_keys")).scalar()
    assert fk_enforced == 1


def test_migration_round_trip_upgrade_downgrade_upgrade(test_database_url, tmp_path):
    from alembic import command
    from alembic.config import Config

    from app.database.session import DatabaseManager

    scratch = f"sqlite:///{(tmp_path / 'migration_roundtrip.db').as_posix()}"
    config = Config()
    config.set_main_option("script_location", str(__import__("pathlib").Path(__file__).resolve().parents[1] / "backend" / "alembic"))
    config.cmd_opts = type("Opts", (), {"x": [f"dburl={scratch}"]})()
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    manager = DatabaseManager(scratch)
    try:
        tables = set(inspect(manager.engine).get_table_names())
    finally:
        manager.dispose()
    assert {"machines", "maintenance_alerts", "alembic_version"} <= tables


# --------------------------------------------------------------------------
# CRUD and relationships across all 7 tables
# --------------------------------------------------------------------------
def test_crud_relationships_across_all_tables(db_session):
    _seed_reference(db_session)
    db_session.add(
        ModelMetadata(
            model_name="isolation_forest",
            model_version="1.0.0",
            model_kind="ANOMALY_DETECTION",
            feature_names=["air_temperature_k"],
            is_active=True,
        )
    )
    db_session.flush()
    reading = _reading(db_session)
    db_session.add(reading)
    db_session.flush()

    prediction = FailurePredictionRow(
        machine_id="MCH-001",
        sensor_reading_id=reading.id,
        model_name="xgboost",
        recorded_at=T0,
        failure_probability=0.42,
        prediction=1,
        decision_threshold=0.29,
        model_version="1.0.0",
        data_source="SIMULATED",
        is_synthetic=True,
    )
    detection = AnomalyDetectionRow(
        machine_id="MCH-001",
        sensor_reading_id=reading.id,
        model_name="isolation_forest",
        recorded_at=T0,
        anomaly_score=-0.12,
        anomaly_detected=True,
        status="ANOMALY",
        severity="WARNING",
        affected_parameters=["torque_nm"],
        decision_threshold=-0.04,
        max_abs_z_score=3.2,
        model_version="1.0.0",
        data_source="SIMULATED",
        is_synthetic=True,
    )
    db_session.add_all([prediction, detection])
    db_session.flush()
    alert = MaintenanceAlertRow(
        alert_id="ALERT-000001",
        machine_id="MCH-001",
        anomaly_detection_id=detection.id,
        recorded_at=T0,
        anomaly_score=-0.12,
        severity="WARNING",
        status="OPEN",
        affected_parameters=["torque_nm"],
        model_version="1.0.0",
        message="Sentinel anomaly",
        data_source="SIMULATED",
        is_synthetic=True,
    )
    db_session.add(alert)
    db_session.flush()

    machine = db_session.get(Machine, "MCH-001")
    assert machine.sensor_readings[0].id == reading.id
    assert machine.simulator_sessions[0].session_id == "SIM-TEST-1"
    assert db_session.get(MaintenanceAlertRow, "ALERT-000001").anomaly_detection_id == detection.id
    assert db_session.get(FailurePredictionRow, prediction.id).failure_probability == pytest.approx(0.42)

    machine.status = "RUNNING"
    db_session.flush()
    assert db_session.get(Machine, "MCH-001").status == "RUNNING"

    db_session.delete(alert)
    db_session.flush()
    assert db_session.get(MaintenanceAlertRow, "ALERT-000001") is None


# --------------------------------------------------------------------------
# Constraint rejections
# --------------------------------------------------------------------------
def test_fk_rejection_for_unknown_machine(db_session):
    db_session.add(_reading(db_session, machine_id="MCH-999"))
    _commit_and_expect_integrity_error(db_session)


def test_fk_rejection_for_unknown_model(db_session):
    _seed_reference(db_session)
    db_session.add(
        FailurePredictionRow(
            machine_id="MCH-001",
            model_name="does-not-exist",
            recorded_at=T0,
            failure_probability=0.5,
            prediction=0,
            decision_threshold=0.29,
            model_version="1.0.0",
        )
    )
    _commit_and_expect_integrity_error(db_session)


@pytest.mark.parametrize(
    "overrides",
    [
        {"failure_probability": 1.5},
        {"failure_probability": -0.1},
        {"decision_threshold": 0.0},
        {"decision_threshold": 1.0},
        {"prediction": 2},
        {"data_source": "SIMULATED", "is_synthetic": False},
        {"data_source": "REAL", "is_synthetic": True},
    ],
)
def test_failure_prediction_check_rejections(db_session, overrides):
    _seed_reference(db_session)
    values = dict(
        machine_id="MCH-001",
        model_name="xgboost",
        recorded_at=T0,
        failure_probability=0.5,
        prediction=0,
        decision_threshold=0.29,
        model_version="1.0.0",
        data_source="SIMULATED",
        is_synthetic=True,
    )
    values.update(overrides)
    db_session.add(FailurePredictionRow(**values))
    _commit_and_expect_integrity_error(db_session)


@pytest.mark.parametrize(
    "column, value",
    [
        ("tool_wear_min", -1.0),
        ("torque_nm", 0.0),
        ("pressure_bar", -0.5),
        ("vibration_mm_s", -2.0),
    ],
)
def test_sensor_reading_check_rejections(db_session, column, value):
    _seed_reference(db_session)
    reading = _reading(db_session)
    setattr(reading, column, value)
    db_session.add(reading)
    _commit_and_expect_integrity_error(db_session)


def test_contradictory_provenance_on_reading(db_session):
    _seed_reference(db_session)
    reading = _reading(db_session)
    reading.is_synthetic = False
    db_session.add(reading)
    _commit_and_expect_integrity_error(db_session)


def test_anomaly_status_and_severity_rejections(db_session):
    _seed_reference(db_session)
    db_session.add(
        AnomalyDetectionRow(
            machine_id="MCH-001",
            recorded_at=T0,
            anomaly_score=-0.2,
            anomaly_detected=True,
            status="NORMAL",
            severity="WARNING",
            model_version="1.0.0",
        )
    )
    _commit_and_expect_integrity_error(db_session)


def test_trigger_rejects_prediction_provenance_mismatch(db_session):
    _seed_reference(db_session)
    reading = _reading(db_session)
    reading.data_source = "REAL"
    reading.is_synthetic = False
    db_session.add(reading)
    db_session.flush()
    db_session.add(
        FailurePredictionRow(
            machine_id="MCH-001",
            sensor_reading_id=reading.id,
            model_name="xgboost",
            recorded_at=T0,
            failure_probability=0.5,
            prediction=0,
            decision_threshold=0.29,
            model_version="1.0.0",
            data_source="SIMULATED",
            is_synthetic=True,
        )
    )
    with pytest.raises(IntegrityError, match="provenance contradicts"):
        db_session.flush()


# --------------------------------------------------------------------------
# Repository behavior
# --------------------------------------------------------------------------
def test_simulation_provenance_persists(db_repository, db_session):
    _seed_reference(db_session)
    from app.simulator.schemas import SensorReading

    reading = SensorReading(
        machine_id="MCH-001",
        equipment_type="Industrial Motor",
        product_type="M",
        timestamp=T0,
        air_temperature_k=298.0,
        process_temperature_k=308.0,
        rotational_speed_rpm=1500.0,
        torque_nm=40.0,
        tool_wear_min=10.0,
        pressure_bar=5.0,
        vibration_mm_s=2.0,
        operating_condition="NORMAL",
        session_id="SIM-TEST-1",
        sequence_number=1,
        simulator_version="1.0.0",
    )
    db_repository.add_reading(reading)
    db_session.expire_all()
    stored = db_session.scalar(select(SensorReadingRow))
    assert stored.data_source == "SIMULATED"
    assert stored.is_synthetic is True
    assert stored.recorded_at.utcoffset() == timedelta(0)


def test_transaction_rollback_on_mid_tick_failure(db_repository, db_session):
    _seed_reference(db_session)
    from app.simulator.schemas import SimulationCycle, SensorReading

    good = SensorReading(
        machine_id="MCH-001",
        equipment_type="Industrial Motor",
        product_type="M",
        timestamp=T0,
        air_temperature_k=298.0,
        process_temperature_k=308.0,
        rotational_speed_rpm=1500.0,
        torque_nm=40.0,
        tool_wear_min=10.0,
        pressure_bar=5.0,
        vibration_mm_s=2.0,
        operating_condition="NORMAL",
        session_id="SIM-TEST-1",
        sequence_number=1,
        simulator_version="1.0.0",
    )
    bad = good.model_copy(update={"machine_id": "MCH-999"})  # FK violation mid-tick
    cycle = SimulationCycle(
        session_id="SIM-TEST-1",
        cycle_number=1,
        timestamp=T0,
        readings=[good, bad],
        errors={},
    )
    with pytest.raises(IntegrityError):
        db_repository.record_cycle(cycle, [])
    assert db_session.scalar(select(SensorReadingRow)) is None


def test_cursor_pagination_orders_desc_without_duplicates(db_repository, db_session):
    _seed_reference(db_session)
    from app.simulator.schemas import SensorReading

    for index in range(5):
        db_repository.add_reading(
            SensorReading(
                machine_id="MCH-001",
                equipment_type="Industrial Motor",
                product_type="M",
                timestamp=T0 + timedelta(minutes=index),
                air_temperature_k=298.0,
                process_temperature_k=308.0,
                rotational_speed_rpm=1500.0,
                torque_nm=40.0,
                tool_wear_min=10.0,
                pressure_bar=5.0,
                vibration_mm_s=2.0,
                operating_condition="NORMAL",
                session_id="SIM-TEST-1",
                sequence_number=index + 1,
                simulator_version="1.0.0",
            )
        )
    first = db_repository.readings_page("MCH-001", limit=2)
    assert [item.reading.sequence_number for item in first.items] == [5, 4]
    assert first.next_cursor is not None
    second = db_repository.readings_page("MCH-001", limit=2, cursor=first.next_cursor)
    assert [item.reading.sequence_number for item in second.items] == [3, 2]
    third = db_repository.readings_page("MCH-001", limit=2, cursor=second.next_cursor)
    assert [item.reading.sequence_number for item in third.items] == [1]
    assert third.next_cursor is None


def test_seeding_is_idempotent(database_manager, db_session):
    from contextlib import contextmanager

    from app.database.repository import DatabaseTelemetryRepository

    repository = DatabaseTelemetryRepository(database_manager.session_factory)

    @contextmanager
    def _session():
        yield db_session

    repository.SessionLocal = _session
    machines = [
        {"machine_id": "MCH-001", "equipment_type": "Industrial Motor", "product_type": "M"},
        {"machine_id": "MCH-002", "equipment_type": "Industrial Pump", "product_type": "L"},
    ]
    models = [
        {
            "model_name": "xgboost",
            "model_version": "1.0.0",
            "model_kind": "FAILURE_PREDICTION",
            "feature_names": ["Type"],
            "is_active": True,
        }
    ]
    repository.seed_reference_data(machines, models)
    repository.seed_reference_data(machines, models)
    assert db_session.query(Machine).count() == 2
    assert db_session.query(ModelMetadata).count() == 1


# --------------------------------------------------------------------------
# End-to-end FastAPI + SQLite
# --------------------------------------------------------------------------
def test_end_to_end_api_persistence(database_manager, tmp_path):
    from pathlib import Path

    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    model_dir = Path(__file__).resolve().parents[1] / "backend" / "trained_models"
    if not (model_dir / "xgboost_model.joblib").is_file():
        pytest.skip("Trained model artifacts are required for the end-to-end API test.")
    settings = Settings(
        model_dir=model_dir,
        simulator_seed=42,
        simulator_interval_seconds=0.01,
        database_url=database_manager.database_url,
    )
    with TestClient(create_app(settings)) as client:
        ready = client.get("/api/v1/health/ready").json()
        assert ready["database_connected"] is True
        assert ready["models_loaded"] is True
        assert client.get("/api/v1/machines").status_code == 200
        assert client.post("/api/v1/simulator/start", json={}).status_code == 202
        import time

        deadline = time.monotonic() + 10
        readings = []
        while not readings and time.monotonic() < deadline:
            time.sleep(0.05)
            readings = client.get("/api/v1/machines/MCH-001/readings").json()
        client.post("/api/v1/simulator/stop")
    assert readings

    # Fresh app instance: data survives because it lives in SQLite, not memory.
    from app.database.session import DatabaseManager

    manager = DatabaseManager(database_manager.database_url)
    try:
        with manager.session_factory() as session:
            assert session.scalar(select(SensorReadingRow)) is not None
            assert session.scalar(select(SimulatorSession)) is not None
    finally:
        manager.dispose()
