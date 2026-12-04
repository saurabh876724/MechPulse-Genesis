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
    models_loaded = registry is not None and getattr(registry, "loaded", False)
    return ReadinessResponse(
        status="ready" if models_loaded else "not_ready",
        models_loaded=models_loaded,
        simulator_running=bool(runner and runner.running),
    )
