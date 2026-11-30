from datetime import datetime, timedelta, timezone
import threading

import pytest
from pydantic import ValidationError

from app.simulator.registry import create_default_registry
from app.simulator.schemas import OperatingCondition, SimulationConfig
from app.simulator.simulator import SimulationEngine


def make_config(**overrides):
    values = {
        "interval_seconds": 0.001,
        "duration_seconds": None,
        "max_cycles": 2,
        "seed": 42,
        "session_id": "TEST-SESSION",
        "start_time": datetime(2026, 11, 30, 10, 30, tzinfo=timezone.utc),
    }
    values.update(overrides)
    return SimulationConfig(**values)


def test_five_machine_engine_produces_timestamped_cycles():
    engine = SimulationEngine(create_default_registry(seed=42), make_config())
    cycles = engine.run()

    assert len(cycles) == 2
    assert all(len(cycle.readings) == 5 for cycle in cycles)
    assert cycles[0].timestamp == datetime(2026, 11, 30, 10, 30, tzinfo=timezone.utc)
    assert cycles[1].timestamp == cycles[0].timestamp + timedelta(seconds=0.001)
    assert [reading.sequence_number for reading in cycles[1].readings] == [2, 2, 2, 2, 2]
    assert len(engine.all_readings()) == 10


def test_duration_limit_does_not_emit_an_extra_cycle(monkeypatch):
    config = make_config(interval_seconds=1.0, duration_seconds=0.001, max_cycles=None)
    engine = SimulationEngine(create_default_registry(seed=42), config)
    clock = {"now": 0.0}
    monkeypatch.setattr("app.simulator.simulator.time.monotonic", lambda: clock["now"])

    def advance_clock(seconds):
        clock["now"] += seconds

    monkeypatch.setattr(engine._stop_event, "wait", advance_clock)
    cycles = engine.run()
    assert len(cycles) == 1


def test_same_configuration_and_seed_are_reproducible():
    first = SimulationEngine(create_default_registry(seed=42), make_config())
    second = SimulationEngine(create_default_registry(seed=42), make_config())
    first_cycles = first.run()
    second_cycles = second.run()

    assert [cycle.model_dump(mode="json") for cycle in first_cycles] == [
        cycle.model_dump(mode="json") for cycle in second_cycles
    ]


def test_mixed_modes_and_scheduled_condition_changes_work():
    engine = SimulationEngine(create_default_registry(seed=42), make_config())
    engine.set_condition("MCH-002", OperatingCondition.WARNING)
    engine.set_condition("MCH-003", OperatingCondition.CRITICAL)
    engine.schedule_mode("MCH-001", 2, OperatingCondition.WARNING)
    cycles = engine.run()

    first_conditions = {reading.machine_id: reading.operating_condition for reading in cycles[0].readings}
    second_conditions = {reading.machine_id: reading.operating_condition for reading in cycles[1].readings}
    assert first_conditions["MCH-001"] == OperatingCondition.NORMAL
    assert first_conditions["MCH-002"] == OperatingCondition.WARNING
    assert first_conditions["MCH-003"] == OperatingCondition.CRITICAL
    assert second_conditions["MCH-001"] == OperatingCondition.WARNING


def test_stop_prevents_further_cycles():
    engine = SimulationEngine(create_default_registry(seed=42), make_config(max_cycles=5))
    engine.start()
    engine.generate_cycle()
    engine.stop()
    with pytest.raises(RuntimeError, match="not been started"):
        engine.generate_cycle()


def test_concurrent_stop_finishes_active_cycle_gracefully(monkeypatch):
    registry = create_default_registry(seed=42)
    machine = registry.get("MCH-001")
    original_generate = machine.generate_reading
    entered = threading.Event()
    release = threading.Event()

    def blocked_generate(*args, **kwargs):
        entered.set()
        if not release.wait(2):
            raise RuntimeError("test release timed out")
        return original_generate(*args, **kwargs)

    monkeypatch.setattr(machine, "generate_reading", blocked_generate)
    engine = SimulationEngine(registry, make_config(max_cycles=2))
    run_thread = threading.Thread(target=engine.run)
    stop_thread = threading.Thread(target=engine.stop)
    run_thread.start()
    try:
        assert entered.wait(2)
        stop_thread.start()
        assert engine._stop_event.wait(2)
        stop_thread.join(0.05)
        assert stop_thread.is_alive()
    finally:
        release.set()
        run_thread.join(2)
        if stop_thread.ident is not None:
            stop_thread.join(2)

    assert not run_thread.is_alive()
    assert not stop_thread.is_alive()
    cycles = engine.get_history()
    assert len(cycles) == 1
    assert len(cycles[0].readings) == 5
    assert cycles[0].errors == {}
    assert all(item.status.value == "STOPPED" for item in registry.list_machines())


def test_concurrent_stop_between_cycle_dispatch_and_generation_is_graceful(monkeypatch):
    engine = SimulationEngine(create_default_registry(seed=42), make_config(max_cycles=2))
    original_generate_cycle = engine.generate_cycle
    entered = threading.Event()
    release = threading.Event()

    def blocked_generate_cycle():
        entered.set()
        if not release.wait(2):
            raise RuntimeError("test release timed out")
        return original_generate_cycle()

    monkeypatch.setattr(engine, "generate_cycle", blocked_generate_cycle)
    run_thread = threading.Thread(target=engine.run)
    stop_thread = threading.Thread(target=engine.stop)
    run_thread.start()
    try:
        assert entered.wait(2)
        stop_thread.start()
        assert engine._stop_event.wait(2)
        stop_thread.join(0.05)
        assert stop_thread.is_alive()
    finally:
        release.set()
        run_thread.join(2)
        if stop_thread.ident is not None:
            stop_thread.join(2)

    assert not run_thread.is_alive()
    assert not stop_thread.is_alive()
    cycles = engine.get_history()
    assert len(cycles) == 1
    assert len(cycles[0].readings) == 5
    assert cycles[0].errors == {}


def test_machine_error_is_isolated_during_engine_run(monkeypatch):
    registry = create_default_registry(seed=42)
    failed = registry.get("MCH-002")

    def fail_reading(*args, **kwargs):
        raise RuntimeError("sensor unavailable")

    monkeypatch.setattr(failed, "generate_reading", fail_reading)
    engine = SimulationEngine(registry, make_config(max_cycles=1))
    cycles = engine.run()

    assert len(cycles[0].readings) == 4
    assert cycles[0].errors == {"MCH-002": "sensor unavailable"}
    assert {reading.machine_id for reading in cycles[0].readings} == {
        "MCH-001",
        "MCH-003",
        "MCH-004",
        "MCH-005",
    }


@pytest.mark.parametrize(
    "values",
    [
        {"interval_seconds": 0},
        {"duration_seconds": 0},
        {"max_cycles": 0},
        {"seed": -1},
        {"interval_seconds": float("inf")},
        {"duration_seconds": float("inf")},
        {"interval_seconds": "1"},
        {"seed": True},
        {"session_id": "   "},
    ],
)
def test_invalid_simulation_configuration_is_rejected(values):
    with pytest.raises(ValidationError):
        make_config(**values)
