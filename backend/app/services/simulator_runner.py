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
        repository: InMemoryTelemetryRepository,
        registry: ModelRegistry,
        interval_seconds: float = 1.0,
    ) -> None:
        self.engine = engine
        self.repository = repository
        self.registry = registry
        self.interval_seconds = interval_seconds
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
                for reading in cycle.readings:
                    self.repository.add_reading(reading)
                    outcome = await anyio.to_thread.run_sync(self.registry.sentinel.process, reading)
                    detection = outcome.detection
                    self.repository.add_anomaly(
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
                        )
                    )
                    self._readings += 1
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
