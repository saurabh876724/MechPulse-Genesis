"""Configurable, reproducible simulation engine with graceful shutdown."""

from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone

from .registry import MachineRegistry
from .schemas import OperatingCondition, SimulationConfig, SimulationCycle


class SimulationEngine:
    def __init__(self, registry: MachineRegistry, config: SimulationConfig) -> None:
        self.registry = registry
        self.config = config
        self.start_time = config.start_time or datetime.now(timezone.utc)
        self.session_id = config.session_id or (
            f"SIM-{config.seed}-{self.start_time.strftime('%Y%m%dT%H%M%SZ')}"
        )
        self._stop_event = threading.Event()
        self._state_lock = threading.RLock()
        self._started = False
        self._cycle_number = 0
        self._mode_schedule: dict[str, dict[int, OperatingCondition]] = {}
        self._history: list[SimulationCycle] = []

    def schedule_mode(
        self,
        machine_id: str,
        cycle_number: int,
        condition: OperatingCondition | str,
    ) -> None:
        if cycle_number < 1:
            raise ValueError("Scheduled cycle number must be at least 1.")
        self.registry.get(machine_id)
        self._mode_schedule.setdefault(machine_id, {})[cycle_number] = OperatingCondition(condition)

    def set_condition(self, machine_id: str, condition: OperatingCondition | str) -> None:
        with self._state_lock:
            self.registry.set_condition(machine_id, condition)

    def start(self) -> None:
        with self._state_lock:
            self._stop_event.clear()
            self._started = True
            self.registry.start_all()

    def stop(self) -> None:
        self._stop_event.set()
        with self._state_lock:
            self._started = False
            self.registry.stop_all()

    def generate_cycle(self) -> SimulationCycle:
        with self._state_lock:
            if not self._started:
                raise RuntimeError("Simulation engine has not been started.")
            cycle_number = self._cycle_number + 1
            for machine_id, schedule in self._mode_schedule.items():
                condition = schedule.get(cycle_number)
                if condition is not None:
                    self.registry.set_condition(machine_id, condition)
            timestamp = self.start_time + timedelta(seconds=self._cycle_number * self.config.interval_seconds)
            readings, errors = self.registry.generate_all(
                timestamp,
                self.session_id,
                self.config.simulator_version,
            )
            cycle = SimulationCycle(
                session_id=self.session_id,
                cycle_number=cycle_number,
                timestamp=timestamp,
                readings=readings,
                errors=errors,
            )
            self._cycle_number = cycle_number
            self._history.append(cycle)
            return cycle

    def run(self) -> list[SimulationCycle]:
        self.start()
        started_at = time.monotonic()
        try:
            while True:
                with self._state_lock:
                    if self._stop_event.is_set():
                        break
                    elapsed = time.monotonic() - started_at
                    if self.config.duration_seconds is not None and elapsed >= self.config.duration_seconds:
                        break
                    if self.config.max_cycles is not None and self._cycle_number >= self.config.max_cycles:
                        break
                    self.generate_cycle()
                elapsed = time.monotonic() - started_at
                wait_seconds = self.config.interval_seconds
                if self.config.duration_seconds is not None:
                    wait_seconds = min(wait_seconds, self.config.duration_seconds - elapsed)
                if wait_seconds > 0:
                    self._stop_event.wait(wait_seconds)
        except KeyboardInterrupt:
            self.stop()
        finally:
            self.stop()
        return list(self._history)

    def get_history(self) -> list[SimulationCycle]:
        return list(self._history)

    def all_readings(self):
        return [reading for cycle in self._history for reading in cycle.readings]
