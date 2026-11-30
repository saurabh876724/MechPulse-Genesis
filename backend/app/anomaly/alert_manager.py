"""Structured anomaly alerts with per-machine cooldown and escalation."""

from __future__ import annotations

import threading

from .schemas import (
    AlertConfig,
    AnomalyDetectionResult,
    AnomalySeverity,
    DetectionStatus,
    SentinelAlert,
)

_SEVERITY_RANK = {
    AnomalySeverity.NORMAL: 0,
    AnomalySeverity.WARNING: 1,
    AnomalySeverity.CRITICAL: 2,
}


class AlertManager:
    def __init__(self, config: AlertConfig | None = None) -> None:
        self.config = config or AlertConfig()
        self._alerts: list[SentinelAlert] = []
        self._active_by_machine: dict[str, SentinelAlert] = {}
        self._lock = threading.RLock()

    def record_detection(self, result: AnomalyDetectionResult) -> SentinelAlert | None:
        if not isinstance(result, AnomalyDetectionResult):
            raise TypeError("Expected an AnomalyDetectionResult.")
        with self._lock:
            if result.status != DetectionStatus.ANOMALY:
                self._active_by_machine.pop(result.machine_id, None)
                return None

            previous = self._active_by_machine.get(result.machine_id)
            if previous is not None:
                elapsed = (result.timestamp - previous.timestamp).total_seconds()
                escalated = _SEVERITY_RANK[result.severity] > _SEVERITY_RANK[previous.severity]
                if not escalated and elapsed < self.config.cooldown_seconds:
                    return None

            affected = ", ".join(result.affected_parameters) or "multiple sensor channels"
            alert = SentinelAlert(
                alert_id=f"ALERT-{len(self._alerts) + 1:06d}",
                machine_id=result.machine_id,
                timestamp=result.timestamp,
                anomaly_score=result.anomaly_score,
                status=result.status,
                severity=result.severity,
                affected_parameters=list(result.affected_parameters),
                detection_method=result.detection_method,
                model_version=result.model_version,
                message=(
                    "MECHPULSE SENTINEL ALERT\n"
                    f"Machine: {result.machine_id}\n"
                    "Detection: ANOMALY DETECTED\n"
                    f"Affected Parameter: {affected}\n"
                    f"Anomaly Score: {result.anomaly_score:.6f}\n"
                    f"Severity: {result.severity.value}\n"
                    f"Detection Method: {result.detection_method}\n"
                    f"Timestamp: {result.timestamp.isoformat()}\n"
                    "Data Source: SIMULATED"
                ),
            )
            self._alerts.append(alert)
            self._active_by_machine[result.machine_id] = alert
            return alert

    def get_alerts(self, machine_id: str | None = None) -> list[SentinelAlert]:
        with self._lock:
            alerts = list(self._alerts)
        if machine_id is not None:
            alerts = [alert for alert in alerts if alert.machine_id == machine_id]
        return alerts

    def latest_alert(self, machine_id: str) -> SentinelAlert | None:
        with self._lock:
            return self._active_by_machine.get(machine_id)

    def clear(self) -> None:
        with self._lock:
            self._alerts.clear()
            self._active_by_machine.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._alerts)
