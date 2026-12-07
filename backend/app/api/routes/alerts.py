"""Alert retrieval and acknowledgement endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.api.schemas import AlertStatusUpdate, AlertView
from app.core.errors import ResourceNotFoundError
from app.core.security import require_api_key

router = APIRouter(prefix="/alerts", tags=["alerts"], dependencies=[Depends(require_api_key)])


def _view(alert, status: str) -> AlertView:
    timestamp = getattr(alert, "timestamp", None) or alert.recorded_at
    return AlertView(
        alert_id=alert.alert_id,
        machine_id=alert.machine_id,
        timestamp=timestamp,
        anomaly_score=alert.anomaly_score,
        severity=alert.severity.value if hasattr(alert.severity, "value") else alert.severity,
        status=status,
        affected_parameters=list(alert.affected_parameters),
        model_version=alert.model_version,
        data_source=alert.data_source,
        message=alert.message,
    )


def _uses_database(request: Request) -> bool:
    return hasattr(request.app.state.telemetry, "alerts")


def _status_of(request: Request, alert_id: str) -> str:
    if _uses_database(request):
        for row in request.app.state.telemetry.alerts(limit=500):
            if row.alert_id == alert_id:
                return row.status
    return request.app.state.alert_status.get(alert_id, "OPEN")


@router.get("", response_model=list[AlertView])
async def list_alerts(
    request: Request,
    machine_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[AlertView]:
    if _uses_database(request):
        rows = request.app.state.telemetry.alerts(machine_id, limit)
        return [_view(row, row.status) for row in rows]
    alerts = request.app.state.model_registry.sentinel.alerts.get_alerts(machine_id)[-limit:]
    return [_view(alert, _status_of(request, alert.alert_id)) for alert in alerts]


@router.get("/{alert_id}", response_model=AlertView)
async def get_alert(request: Request, alert_id: str) -> AlertView:
    if _uses_database(request):
        for row in request.app.state.telemetry.alerts(limit=500):
            if row.alert_id == alert_id:
                return _view(row, row.status)
        raise ResourceNotFoundError(f"Unknown alert: {alert_id}")
    for alert in request.app.state.model_registry.sentinel.alerts.get_alerts():
        if alert.alert_id == alert_id:
            return _view(alert, _status_of(request, alert_id))
    raise ResourceNotFoundError(f"Unknown alert: {alert_id}")


@router.patch("/{alert_id}", response_model=AlertView)
async def patch_alert(request: Request, alert_id: str, body: AlertStatusUpdate) -> AlertView:
    if _uses_database(request):
        if not request.app.state.telemetry.update_alert_status(alert_id, body.status):
            raise ResourceNotFoundError(f"Unknown alert: {alert_id}")
        for row in request.app.state.telemetry.alerts(limit=500):
            if row.alert_id == alert_id:
                return _view(row, row.status)
        raise ResourceNotFoundError(f"Unknown alert: {alert_id}")
    for alert in request.app.state.model_registry.sentinel.alerts.get_alerts():
        if alert.alert_id == alert_id:
            request.app.state.alert_status[alert_id] = body.status
            return _view(alert, body.status)
    raise ResourceNotFoundError(f"Unknown alert: {alert_id}")
