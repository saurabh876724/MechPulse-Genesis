"""Simulator start/stop/status endpoints backed by the managed runner."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.api.schemas import SimulatorStartRequest, SimulatorStatusResponse
from app.core.errors import ConflictError, ServiceUnavailableError
from app.core.security import require_api_key

router = APIRouter(prefix="/simulator", tags=["simulator"], dependencies=[Depends(require_api_key)])


@router.post("/start", response_model=SimulatorStatusResponse, status_code=202)
async def start_simulator(request: Request, body: SimulatorStartRequest | None = None) -> SimulatorStatusResponse:
    runner = request.app.state.simulator_runner
    if runner.running:
        raise ConflictError("Simulator is already running.")
    if request.app.state.model_registry is None:
        raise ServiceUnavailableError("Models are not loaded; the simulator cannot run.")
    if body and body.interval_seconds is not None:
        runner.interval_seconds = body.interval_seconds
    try:
        status = await runner.start()
    except RuntimeError as error:
        raise ConflictError(str(error)) from error
    return SimulatorStatusResponse(**status)


@router.post("/stop", response_model=SimulatorStatusResponse)
async def stop_simulator(request: Request) -> SimulatorStatusResponse:
    runner = request.app.state.simulator_runner
    if not runner.running:
        raise ConflictError("Simulator is not running.")
    try:
        status = await runner.stop()
    except RuntimeError as error:
        raise ConflictError(str(error)) from error
    return SimulatorStatusResponse(**status)


@router.get("/status", response_model=SimulatorStatusResponse)
async def simulator_status(request: Request) -> SimulatorStatusResponse:
    return SimulatorStatusResponse(**request.app.state.simulator_runner.status())
