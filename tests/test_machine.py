from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
from pydantic import ValidationError

from app.ml.feature_selection import FEATURE_COLUMNS
from app.simulator.machine import VirtualMachine
from app.simulator.profiles import DEFAULT_EQUIPMENT_PROFILES
from app.simulator.schemas import MachineConfig, OperatingCondition, SensorReading, SimulationStatus


def make_machine(machine_id: str = "MCH-001", seed: int = 10) -> VirtualMachine:
    profile = DEFAULT_EQUIPMENT_PROFILES[machine_id]
    config = MachineConfig(
        machine_id=machine_id,
        equipment_type=profile.equipment_type,
        product_type=profile.product_type,
    )
    return VirtualMachine(config, profile, seed)


def test_machine_generates_valid_readings_and_history():
    machine = make_machine()
    machine.start()
    start = datetime(2026, 11, 30, 10, 30, tzinfo=timezone.utc)
    first = machine.generate_reading(start, "SESSION-1", "1.0.0")
    second = machine.generate_reading(start + timedelta(seconds=1), "SESSION-1", "1.0.0")

    assert first.sequence_number == 1
    assert second.sequence_number == 2
    assert first.timestamp.tzinfo is not None
    assert first.timestamp.utcoffset() == timedelta(0)
    assert first.data_source == "SIMULATED"
    assert first.is_synthetic is True
    assert first.session_id == "SESSION-1"
    assert first.simulator_version == "1.0.0"
    assert machine.current_reading == second
    assert machine.get_history() == [first, second]
    assert len(machine.get_history()) == 2


def test_machine_must_be_started_before_generating():
    machine = make_machine()
    with pytest.raises(RuntimeError, match="not running"):
        machine.generate_reading(datetime(2026, 11, 30, tzinfo=timezone.utc), "SESSION", "1.0.0")
    machine.start()
    machine.stop()
    assert machine.status == SimulationStatus.STOPPED


def test_machine_condition_changes_do_not_affect_another_machine():
    motor = make_machine("MCH-001", seed=1)
    pump = make_machine("MCH-002", seed=2)
    motor.start()
    pump.start()
    motor.set_condition(OperatingCondition.CRITICAL)
    timestamp = datetime(2026, 11, 30, tzinfo=timezone.utc)
    motor_reading = motor.generate_reading(timestamp, "SESSION", "1.0.0")
    pump_reading = pump.generate_reading(timestamp, "SESSION", "1.0.0")

    assert motor_reading.operating_condition == OperatingCondition.CRITICAL
    assert pump_reading.operating_condition == OperatingCondition.NORMAL


def test_ml_feature_conversion_matches_exact_model_schema():
    machine = make_machine()
    machine.start()
    reading = machine.generate_reading(datetime(2026, 11, 30, tzinfo=timezone.utc), "SESSION", "1.0.0")
    features = reading.to_model_features()
    frame = pd.DataFrame([features])

    assert list(frame.columns) == list(FEATURE_COLUMNS)
    assert frame.loc[0, "Type"] == reading.product_type
    assert "pressure_bar" not in features
    assert "vibration_mm_s" not in features
    assert "machine_id" not in features
    assert "timestamp" not in features
    assert "operating_condition" not in features


@pytest.mark.parametrize(
    "overrides",
    [
        {"machine_id": "   "},
        {"product_type": "X"},
        {"equipment_type": ""},
    ],
)
def test_invalid_machine_configuration_is_rejected(overrides):
    values = {"machine_id": "MCH-001", "equipment_type": "Industrial Motor", "product_type": "M"}
    values.update(overrides)
    with pytest.raises(ValidationError):
        MachineConfig(**values)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("torque_nm", float("inf")),
        ("torque_nm", float("nan")),
        ("torque_nm", True),
        ("sequence_number", 1.0),
        ("session_id", "   "),
        ("simulator_version", ""),
    ],
)
def test_invalid_sensor_values_are_rejected(field, value):
    machine = make_machine()
    machine.start()
    payload = machine.generate_reading(
        datetime(2026, 11, 30, tzinfo=timezone.utc), "SESSION-1", "1.0.0"
    ).model_dump()
    payload[field] = value
    with pytest.raises(ValidationError):
        SensorReading.model_validate(payload)
