import csv
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.simulator.exporter import export_readings
from app.simulator.registry import create_default_registry
from app.simulator.schemas import SensorReading, SimulationConfig
from app.simulator.simulator import SimulationEngine


def sample_readings():
    config = SimulationConfig(
        interval_seconds=0.001,
        duration_seconds=None,
        max_cycles=1,
        seed=42,
        session_id="EXPORT-SESSION",
        start_time=datetime(2026, 11, 30, tzinfo=timezone.utc),
    )
    engine = SimulationEngine(create_default_registry(seed=42), config)
    engine.run()
    return engine.all_readings()


def test_csv_export_contains_readings_sensors_and_simulation_metadata(tmp_path):
    path = export_readings(sample_readings(), tmp_path / "nested" / "readings.csv")
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    assert path.is_file()
    assert len(rows) == 5
    assert {row["machine_id"] for row in rows} == {
        "MCH-001",
        "MCH-002",
        "MCH-003",
        "MCH-004",
        "MCH-005",
    }
    for row in rows:
        assert row["data_source"] == "SIMULATED"
        assert row["is_synthetic"] == "True"
        assert row["session_id"] == "EXPORT-SESSION"
        assert row["simulator_version"] == "1.0.0"
        assert row["timestamp"].endswith("Z")
        for column in (
            "air_temperature_k",
            "process_temperature_k",
            "rotational_speed_rpm",
            "torque_nm",
            "tool_wear_min",
            "pressure_bar",
            "vibration_mm_s",
        ):
            assert column in row
            assert float(row[column]) >= 0


def test_json_export_round_trips_to_valid_sensor_readings(tmp_path):
    path = export_readings(sample_readings(), tmp_path / "readings.json")
    payload = json.loads(path.read_text(encoding="utf-8"))
    readings = [SensorReading.model_validate(item) for item in payload]

    assert len(readings) == 5
    assert all(reading.data_source == "SIMULATED" for reading in readings)
    assert all(reading.is_synthetic for reading in readings)
    assert {reading.session_id for reading in readings} == {"EXPORT-SESSION"}
    assert {reading.sequence_number for reading in readings} == {1}


def test_invalid_export_format_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="CSV or JSON"):
        export_readings(sample_readings(), tmp_path / "readings.xml")


def test_exporter_rejects_non_reading_objects(tmp_path):
    with pytest.raises(TypeError, match="SensorReading"):
        export_readings([{"machine_id": "MCH-001"}], tmp_path / "readings.json")
