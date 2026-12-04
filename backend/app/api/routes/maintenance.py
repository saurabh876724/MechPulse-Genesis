"""Maintenance-status endpoints keeping failure probability and anomaly score separate."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.api.schemas import MaintenanceOverview, MaintenanceStatus
from app.core.errors import ResourceNotFoundError
from app.core.security import require_api_key

router = APIRouter(tags=["maintenance"], dependencies=[Depends(require_api_key)])


def _status_for(request: Request, machine_id: str) -> MaintenanceStatus:
    registry = request.app.state.model_registry
    telemetry = request.app.state.telemetry
    predictions = telemetry.predictions(machine_id=machine_id, limit=1)
    anomalies = telemetry.anomalies(machine_id=machine_id, limit=1)
    open_alerts = sum(
        1
        for alert in registry.sentinel.alerts.get_alerts(machine_id)
        if request.app.state.alert_status.get(alert.alert_id, "OPEN") == "OPEN"
    )
    prediction = predictions[-1] if predictions else None
    anomaly = anomalies[-1] if anomalies else None
    return MaintenanceStatus(
        machine_id=machine_id,
        predicted_failure_probability=prediction.failure_probability if prediction else None,
        failure_threshold=prediction.decision_threshold if prediction else None,
        failure_prediction=prediction.prediction if prediction else None,
        latest_anomaly_score=anomaly.anomaly_score if anomaly else None,
        latest_severity=anomaly.severity if anomaly else None,
        latest_anomaly_detected=anomaly.anomaly_detected if anomaly else None,
        open_alerts=open_alerts,
    )


def _machine_ids(request: Request) -> list[str]:
    return [machine.machine_id for machine in request.app.state.simulator_engine.registry.list_machines()]


@router.get("/machines/{machine_id}/maintenance-status", response_model=MaintenanceStatus)
async def machine_maintenance_status(request: Request, machine_id: str) -> MaintenanceStatus:
    if machine_id not in _machine_ids(request):
        raise ResourceNotFoundError(f"Unknown machine: {machine_id}")
    return _status_for(request, machine_id)


@router.get("/maintenance/overview", response_model=MaintenanceOverview)
async def maintenance_overview(request: Request) -> MaintenanceOverview:
    statuses = [_status_for(request, machine_id) for machine_id in _machine_ids(request)]
    return MaintenanceOverview(
        machines=statuses,
        total_open_alerts=sum(status.open_alerts for status in statuses),
    )
