from datetime import datetime, timezone

import pytest

from app.simulator.profiles import DEFAULT_EQUIPMENT_PROFILES
from app.simulator.registry import MachineRegistry, create_default_registry
from app.simulator.schemas import MachineConfig, SimulationStatus


def test_default_registry_contains_five_unique_machines():
    registry = create_default_registry(seed=42)
    machines = registry.list_machines()
    assert [machine.machine_id for machine in machines] == [
        "MCH-001",
        "MCH-002",
        "MCH-003",
        "MCH-004",
        "MCH-005",
    ]
    assert len({machine.machine_id for machine in machines}) == 5
    assert [machine.equipment_type for machine in machines] == [
        "Industrial Motor",
        "Industrial Pump",
        "Industrial Compressor",
        "Industrial Fan",
        "Industrial Conveyor",
    ]


def test_duplicate_machine_id_is_rejected():
    registry = create_default_registry(seed=42)
    duplicate = registry.list_machines()[0]
    with pytest.raises(ValueError, match="already registered"):
        registry.register(duplicate)


def test_registry_controls_machines_independently():
    registry = create_default_registry(seed=42)
    registry.start("MCH-001")
    registry.set_condition("MCH-001", "WARNING")
    timestamp = datetime(2026, 11, 30, tzinfo=timezone.utc)
    readings, errors = registry.generate_all(timestamp, "SESSION", "1.0.0")

    assert len(readings) == 1
    assert readings[0].machine_id == "MCH-001"
    assert readings[0].operating_condition.value == "WARNING"
    assert set(errors) == {"MCH-002", "MCH-003", "MCH-004", "MCH-005"}
    assert registry.get("MCH-001").status == SimulationStatus.RUNNING
    assert registry.get("MCH-002").status == SimulationStatus.ERROR


def test_one_machine_failure_does_not_stop_other_machines(monkeypatch):
    registry = create_default_registry(seed=42)
    registry.start_all()
    failed = registry.get("MCH-001")

    def fail_reading(*args, **kwargs):
        raise RuntimeError("simulated sensor fault")

    monkeypatch.setattr(failed, "generate_reading", fail_reading)
    timestamp = datetime(2026, 11, 30, tzinfo=timezone.utc)
    readings, errors = registry.generate_all(timestamp, "SESSION", "1.0.0")

    assert len(readings) == 4
    assert {reading.machine_id for reading in readings} == {
        "MCH-002",
        "MCH-003",
        "MCH-004",
        "MCH-005",
    }
    assert errors == {"MCH-001": "simulated sensor fault"}
    assert all(machine.current_reading is not None for machine in registry.list_machines()[1:])


def test_create_machine_rejects_profile_mismatch():
    registry = MachineRegistry()
    profile = DEFAULT_EQUIPMENT_PROFILES["MCH-001"]
    config = MachineConfig(
        machine_id="MCH-999",
        equipment_type="Industrial Pump",
        product_type="M",
    )
    with pytest.raises(ValueError, match="equipment_type"):
        registry.create_machine(config, profile, seed=1)
