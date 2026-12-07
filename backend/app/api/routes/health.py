"""Liveness and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.api.schemas import HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", version="0.1.0")


@router.get("/health/ready", response_model=ReadinessResponse)
async def readiness(request: Request) -> ReadinessResponse:
    registry = getattr(request.app.state, "model_registry", None)
    runner = getattr(request.app.state, "simulator_runner", None)
    telemetry = getattr(request.app.state, "telemetry", None)
    models_loaded = registry is not None and getattr(registry, "loaded", False)
    database_connected = bool(
        telemetry is not None
        and hasattr(telemetry, "check_connectivity")
        and telemetry.check_connectivity()
    )
    return ReadinessResponse(
        status="ready" if models_loaded and database_connected else "not_ready",
        models_loaded=models_loaded,
        simulator_running=bool(runner and runner.running),
        database_connected=database_connected,
    )
