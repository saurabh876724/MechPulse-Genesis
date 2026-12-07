"""Managed in-process simulator runner.

The runner owns one asyncio.Task that generates simulator cycles and feeds
readings through Sentinel. CPU-bound inference runs in the threadpool via
anyio.to_thread.run_sync so the event loop stays responsive.

Single-worker deployment is required (uvicorn --workers 1): the runner,
telemetry buffer, and alert state are in-process, so multiple workers would
each hold divergent state.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import anyio.to_thread

from app.services.model_registry import ModelRegistry
from app.services.telemetry_repository import AnomalyDetectionRecord, InMemoryTelemetryRepository
from app.simulator.simulator import SimulationEngine


class SimulatorRunner:
    def __init__(
        self,
        engine: SimulationEngine,
        repository,
        registry: ModelRegistry,
        interval_seconds: float = 1.0,
        seed: int | None = None,
    ) -> None:
        self.engine = engine
        self.repository = repository
        self.registry = registry
        self.interval_seconds = interval_seconds
        self.seed = seed
        self._task: asyncio.Task | None = None
        self._lock = asyncio.Lock()
        self._stop_event = asyncio.Event()
        self._cycles = 0
        self._readings = 0
        self._started_at: datetime | None = None
        self._last_error: str | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> dict:
        async with self._lock:
            if self.running:
                raise RuntimeError("Simulator is already running.")
            self._stop_event.clear()
            self._cycles = 0
            self._readings = 0
            self._last_error = None
            self._started_at = datetime.now(timezone.utc)
            self.engine.start()
            self.registry.sentinel.alerts.clear()  # alert ids restart per session
            if hasattr(self.repository, "ensure_session"):
                await anyio.to_thread.run_sync(
                    lambda: self.repository.ensure_session(
                        self.engine.session_id,
                        simulator_version=self.engine.config.simulator_version,
                        started_at=self._started_at,
                        seed=self.seed,
                        interval_seconds=self.interval_seconds,
                        first_machine_id=self.engine.registry.list_machines()[0].machine_id,
                    )
                )
            self._task = asyncio.create_task(self._run(), name="mechpulse-simulator")
        return self.status()

    async def stop(self) -> dict:
        async with self._lock:
            if not self.running:
                raise RuntimeError("Simulator is not running.")
            self._stop_event.set()
            task = self._task
        if task is not None:
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=10)
            except asyncio.TimeoutError:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        self.engine.stop()
        if hasattr(self.repository, "finish_session"):
            await anyio.to_thread.run_sync(
                lambda: self.repository.finish_session(
                    self.engine.session_id, stopped_at=datetime.now(timezone.utc)
                )
            )
        async with self._lock:
            self._task = None
        return self.status()

    async def shutdown(self) -> None:
        """Best-effort stop used by the application lifespan."""
        if self.running:
            try:
                await self.stop()
            except RuntimeError:
                pass

    async def _run(self) -> None:
        try:
            while not self._stop_event.is_set():
                cycle = await anyio.to_thread.run_sync(self.engine.generate_cycle)
                self._cycles = cycle.cycle_number
                detections: list[tuple] = []
                for reading in cycle.readings:
                    outcome = await anyio.to_thread.run_sync(self.registry.sentinel.process, reading)
                    detection = outcome.detection
                    alert = outcome.alert
                    detections.append(
                        (
                            reading,
                            AnomalyDetectionRecord(
                                machine_id=detection.machine_id,
                                recorded_at=detection.timestamp,
                                anomaly_score=detection.anomaly_score,
                                anomaly_detected=detection.anomaly_detected,
                                severity=detection.severity.value,
                                status=detection.status.value,
                                affected_parameters=list(detection.affected_parameters),
                                model_version=detection.model_version,
                                decision_threshold=detection.decision_threshold,
                                max_abs_z_score=detection.max_abs_z_score,
                            ),
                            alert.alert_id if alert is not None else None,
                        )
                    )
                await anyio.to_thread.run_sync(
                    lambda: self.repository.record_cycle(
                        cycle,
                        detections,
                        machine_states={
                            machine.machine_id: {
                                "operating_condition": machine.operating_condition.value,
                                "status": machine.status.value,
                            }
                            for machine in self.engine.registry.list_machines()
                        },
                    )
                )
                self._readings += len(cycle.readings)
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=self.interval_seconds)
                except asyncio.TimeoutError:
                    pass
        except asyncio.CancelledError:
            raise
        except Exception as error:  # surface through status instead of losing the task
            self._last_error = str(error)
        finally:
            self.engine.stop()

    def status(self) -> dict:
        return {
            "running": self.running,
            "cycles": self._cycles,
            "readings": self._readings,
            "started_at": self._started_at.isoformat() if self._started_at else None,
            "interval_seconds": self.interval_seconds,
            "last_error": self._last_error,
        }
