"""Failure prediction endpoints using the hardened Task 6.1 bundle."""

from __future__ import annotations

from datetime import datetime, timezone

import anyio.to_thread
from fastapi import APIRouter, Depends, Query, Request

from app.api.schemas import FailurePredictionRequest, FailurePredictionResponse
from app.core.errors import ResourceNotFoundError, ServiceUnavailableError
from app.core.security import require_api_key
from app.ml.prediction import predict_failure_from_bundle
from app.services.telemetry_repository import FailurePredictionRecord

router = APIRouter(tags=["predictions"], dependencies=[Depends(require_api_key)])


def _registered_machine_ids(request: Request) -> set[str]:
    return {machine.machine_id for machine in request.app.state.simulator_engine.registry.list_machines()}


@router.post("/predictions/failure", response_model=FailurePredictionResponse)
async def predict_failure(request: Request, body: FailurePredictionRequest) -> FailurePredictionResponse:
    registry = getattr(request.app.state, "model_registry", None)
    if registry is None:
        raise ServiceUnavailableError("Failure model is not loaded.")
    if body.provenance and body.provenance.machine_id:
        if body.provenance.machine_id not in _registered_machine_ids(request):
            raise ResourceNotFoundError(f"Unknown machine: {body.provenance.machine_id}")

    frame = await anyio.to_thread.run_sync(
        lambda: predict_failure_from_bundle(
            registry.failure_bundle,
            body.features.to_frame_row(),
            body.provenance.model_dump() if body.provenance else None,
        )
    )
    row = frame.iloc[0]
    recorded = row["recorded_at_utc"]
    is_synthetic = row.get("is_synthetic")
    response = FailurePredictionResponse(
        failure_probability=float(row["failure_probability"]),
        prediction=int(row["prediction"]),
        decision_threshold=float(row["decision_threshold"]),
        model_version=str(row["model_version"]),
        model_name=registry.failure_bundle.model_name,
        machine_id=row.get("machine_id"),
        data_source=row.get("data_source"),
        is_synthetic=None if is_synthetic is None else bool(is_synthetic),
        recorded_at_utc=recorded.to_pydatetime() if hasattr(recorded, "to_pydatetime") else recorded,
    )
    if response.machine_id:
        request.app.state.telemetry.add_prediction(
            FailurePredictionRecord(
                machine_id=response.machine_id,
                recorded_at=response.recorded_at_utc or datetime.now(timezone.utc),
                failure_probability=response.failure_probability,
                prediction=response.prediction,
                decision_threshold=response.decision_threshold,
                model_version=response.model_version,
                data_source=response.data_source,
                is_synthetic=response.is_synthetic,
            )
        )
    return response


@router.get("/machines/{machine_id}/predictions", response_model=list[FailurePredictionResponse])
async def machine_predictions(
    request: Request,
    machine_id: str,
    limit: int = Query(default=50, ge=1, le=500),
) -> list[FailurePredictionResponse]:
    if machine_id not in _registered_machine_ids(request):
        raise ResourceNotFoundError(f"Unknown machine: {machine_id}")
    registry = request.app.state.model_registry
    records = request.app.state.telemetry.predictions(machine_id=machine_id, limit=limit)
    return [
        FailurePredictionResponse(
            failure_probability=record.failure_probability,
            prediction=record.prediction,
            decision_threshold=record.decision_threshold,
            model_version=record.model_version,
            model_name=registry.failure_bundle.model_name,
            machine_id=record.machine_id,
            data_source=record.data_source,
            is_synthetic=record.is_synthetic,
            recorded_at_utc=record.recorded_at,
        )
        for record in records
    ]
