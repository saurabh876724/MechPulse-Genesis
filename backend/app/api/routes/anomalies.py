"""Sentinel anomaly detection endpoints (7-channel contract, score is not a probability)."""

from __future__ import annotations

import anyio.to_thread
from fastapi import APIRouter, Depends, Query, Request

from app.api.schemas import AnomalyDetectionRequest, AnomalyDetectionResponse
from app.core.errors import ResourceNotFoundError, ServiceUnavailableError
from app.core.security import require_api_key
from app.services.telemetry_repository import AnomalyDetectionRecord
from app.simulator.schemas import SIMULATOR_VERSION, SensorReading

router = APIRouter(tags=["anomalies"], dependencies=[Depends(require_api_key)])


def _registered_machine_ids(request: Request) -> set[str]:
    return {machine.machine_id for machine in request.app.state.simulator_engine.registry.list_machines()}


@router.post("/anomalies/detect", response_model=AnomalyDetectionResponse)
async def detect_anomaly(request: Request, body: AnomalyDetectionRequest) -> AnomalyDetectionResponse:
    registry = getattr(request.app.state, "model_registry", None)
    if registry is None:
        raise ServiceUnavailableError("Sentinel is not loaded.")
    machines = {machine.machine_id: machine for machine in request.app.state.simulator_engine.registry.list_machines()}
    machine = machines.get(body.machine_id)
    if machine is None:
        raise ResourceNotFoundError(f"Unknown machine: {body.machine_id}")
    if body.machine_id not in registry.sentinel.detector.bundle.models:
        raise ServiceUnavailableError(f"Sentinel has no fitted model for machine {body.machine_id}.")

    reading = SensorReading(
        machine_id=body.machine_id,
        equipment_type=machine.equipment_type,
        product_type=machine.product_type,
        timestamp=body.timestamp,
        air_temperature_k=body.air_temperature_k,
        process_temperature_k=body.process_temperature_k,
        rotational_speed_rpm=body.rotational_speed_rpm,
        torque_nm=body.torque_nm,
        tool_wear_min=body.tool_wear_min,
        pressure_bar=body.pressure_bar,
        vibration_mm_s=body.vibration_mm_s,
        operating_condition=machine.operating_condition,
        session_id="API-DETECTION",
        sequence_number=1,
        simulator_version=SIMULATOR_VERSION,
    )
    outcome = await anyio.to_thread.run_sync(registry.sentinel.process, reading)
    detection = outcome.detection
    request.app.state.telemetry.add_anomaly(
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
    alert = outcome.alert
    telemetry = request.app.state.telemetry
    if alert is not None and hasattr(telemetry, "add_alert"):
        from app.services.telemetry_repository import AlertRecord

        telemetry.add_alert(
            AlertRecord(
                alert_id=alert.alert_id,
                machine_id=alert.machine_id,
                recorded_at=alert.timestamp,
                anomaly_score=alert.anomaly_score,
                severity=alert.severity.value,
                status="OPEN",
                affected_parameters=list(alert.affected_parameters),
                model_version=alert.model_version,
                message=alert.message,
            )
        )
    return AnomalyDetectionResponse(
        machine_id=detection.machine_id,
        timestamp=detection.timestamp,
        anomaly_detected=detection.anomaly_detected,
        anomaly_score=detection.anomaly_score,
        status=detection.status.value,
        severity=detection.severity.value,
        affected_parameters=list(detection.affected_parameters),
        decision_threshold=detection.decision_threshold,
        max_abs_z_score=detection.max_abs_z_score,
        model_version=detection.model_version,
    )


@router.get("/machines/{machine_id}/anomalies", response_model=list[AnomalyDetectionResponse])
async def machine_anomalies(
    request: Request,
    machine_id: str,
    limit: int = Query(default=50, ge=1, le=500),
) -> list[AnomalyDetectionResponse]:
    if machine_id not in _registered_machine_ids(request):
        raise ResourceNotFoundError(f"Unknown machine: {machine_id}")
    records = request.app.state.telemetry.anomalies(machine_id=machine_id, limit=limit)
    return [
        AnomalyDetectionResponse(
            machine_id=record.machine_id,
            timestamp=record.recorded_at,
            anomaly_detected=record.anomaly_detected,
            anomaly_score=record.anomaly_score,
            status=record.status,
            severity=record.severity,
            affected_parameters=record.affected_parameters,
            model_version=record.model_version,
            decision_threshold=record.decision_threshold,
            max_abs_z_score=record.max_abs_z_score,
        )
        for record in records
    ]
