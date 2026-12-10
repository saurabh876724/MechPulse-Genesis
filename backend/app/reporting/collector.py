"""Gathers the persisted application data for one report into a snapshot.

Reads only: machines from the simulator registry, and readings, predictions,
anomalies, alerts, and recommendations from existing repository/services.
Every record is converted to JSON-safe primitives so the snapshot is both the
renderer's input and the stored reproducibility record.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.maintenance.recommendation_service import RecommendationService
from app.simulator.machine import VirtualMachine

REPORT_TYPES = ("MACHINE", "FLEET", "RECOMMENDATIONS", "ALERTS", "PREDICTIONS")
MAX_ROWS_PER_SOURCE = 200


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _reading_dict(record) -> dict:
    reading = record.reading
    return {
        "timestamp": _iso(reading.timestamp),
        "machine_id": reading.machine_id,
        "operating_condition": reading.operating_condition.value,
        "sequence_number": reading.sequence_number,
        "air_temperature_k": reading.air_temperature_k,
        "process_temperature_k": reading.process_temperature_k,
        "rotational_speed_rpm": reading.rotational_speed_rpm,
        "torque_nm": reading.torque_nm,
        "tool_wear_min": reading.tool_wear_min,
        "pressure_bar": reading.pressure_bar,
        "vibration_mm_s": reading.vibration_mm_s,
        "data_source": reading.data_source,
        "is_synthetic": reading.is_synthetic,
    }


def _prediction_dict(record) -> dict:
    return {
        "recorded_at": _iso(record.recorded_at),
        "machine_id": record.machine_id,
        "failure_probability": record.failure_probability,
        "prediction": record.prediction,
        "decision_threshold": record.decision_threshold,
        "model_version": record.model_version,
        "data_source": record.data_source,
        "is_synthetic": record.is_synthetic,
    }


def _anomaly_dict(record) -> dict:
    return {
        "recorded_at": _iso(record.recorded_at),
        "machine_id": record.machine_id,
        "anomaly_score": record.anomaly_score,
        "score_type": "decision_function",
        "anomaly_detected": record.anomaly_detected,
        "severity": record.severity,
        "status": record.status,
        "affected_parameters": list(record.affected_parameters),
        "model_version": record.model_version,
    }


def _alert_dict(row) -> dict:
    return {
        "alert_id": row.alert_id,
        "machine_id": row.machine_id,
        "recorded_at": _iso(row.recorded_at),
        "severity": row.severity,
        "status": row.status,
        "anomaly_score": row.anomaly_score,
        "affected_parameters": list(row.affected_parameters or []),
        "model_version": row.model_version,
        "message": row.message,
    }


def _recommendation_dict(row) -> dict:
    return {
        "recommendation_id": row.recommendation_id,
        "machine_id": row.machine_id,
        "category": row.category,
        "title": row.title,
        "description": row.description,
        "proposed_action": row.proposed_action,
        "priority": row.priority,
        "rule_id": row.rule_id,
        "rule_version": row.rule_version,
        "status": row.status,
        "approval_status": row.approval_status,
        "reviewer": row.reviewer,
        "review_comment": row.review_comment,
        "reviewed_at": _iso(row.reviewed_at),
        "explanation_source": row.explanation_source,
        "model_versions": row.model_versions,
        "generated_at": _iso(row.generated_at),
        "evidence_snapshot": row.evidence_snapshot,
    }


@dataclass
class ReportSnapshot:
    report_type: str
    machines: list[dict] = field(default_factory=list)
    readings: dict[str, list[dict]] = field(default_factory=dict)
    predictions: dict[str, list[dict]] = field(default_factory=dict)
    anomalies: dict[str, list[dict]] = field(default_factory=dict)
    alerts: list[dict] = field(default_factory=list)
    recommendations: list[dict] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    def model_versions(self) -> dict:
        versions: set[str] = set()
        for rows in self.predictions.values():
            versions.update(f"failure:{row['model_version']}" for row in rows)
        for rows in self.anomalies.values():
            versions.update(f"anomaly:{row['model_version']}" for row in rows)
        return {"models": sorted(versions)}

    def to_dict(self) -> dict:
        return {
            "report_type": self.report_type,
            "machines": self.machines,
            "readings": self.readings,
            "predictions": self.predictions,
            "anomalies": self.anomalies,
            "alerts": self.alerts,
            "recommendations": self.recommendations,
            "missing": self.missing,
        }

    def fingerprint(self) -> str:
        return hashlib.sha256(json.dumps(self.to_dict(), sort_keys=True).encode("utf-8")).hexdigest()


def _within(value: datetime, start: datetime, end: datetime) -> bool:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return start <= value <= end


class ReportDataCollector:
    def __init__(self, telemetry, machines: list[VirtualMachine], recommendations: RecommendationService | None = None) -> None:
        self.telemetry = telemetry
        self.machines = {machine.machine_id: machine for machine in machines}
        self.recommendations = recommendations

    def machine_ids(self) -> list[str]:
        return list(self.machines)

    def collect(
        self,
        report_type: str,
        machine_ids: list[str],
        period_start: datetime,
        period_end: datetime,
    ) -> ReportSnapshot:
        if report_type not in REPORT_TYPES:
            raise ValueError(f"Unsupported report type: {report_type}")
        unknown = [machine_id for machine_id in machine_ids if machine_id not in self.machines]
        if unknown:
            raise ValueError(f"Unknown machine IDs: {', '.join(unknown)}")
        if period_end < period_start:
            raise ValueError("period_end must not be before period_start")

        snapshot = ReportSnapshot(report_type=report_type)
        for machine_id in machine_ids:
            machine = self.machines[machine_id]
            snapshot.machines.append(
                {
                    "machine_id": machine_id,
                    "equipment_type": machine.equipment_type,
                    "product_type": machine.product_type,
                    "operating_condition": machine.operating_condition.value,
                    "status": machine.status.value,
                }
            )
            readings = [
                _reading_dict(record)
                for record in self.telemetry.readings(machine_id=machine_id, limit=MAX_ROWS_PER_SOURCE)
                if _within(record.reading.timestamp, period_start, period_end)
            ]
            snapshot.readings[machine_id] = readings
            if not readings:
                snapshot.missing.append(f"{machine_id}: no sensor readings in the reporting period")
            if report_type in ("MACHINE", "FLEET", "PREDICTIONS"):
                snapshot.predictions[machine_id] = [
                    _prediction_dict(record)
                    for record in self.telemetry.predictions(machine_id=machine_id, limit=MAX_ROWS_PER_SOURCE)
                    if _within(record.recorded_at, period_start, period_end)
                ]
            if report_type in ("MACHINE", "FLEET", "ALERTS"):
                snapshot.anomalies[machine_id] = [
                    _anomaly_dict(record)
                    for record in self.telemetry.anomalies(machine_id=machine_id, limit=MAX_ROWS_PER_SOURCE)
                    if _within(record.recorded_at, period_start, period_end)
                ]

        if report_type in ("FLEET", "ALERTS"):
            snapshot.alerts = [
                _alert_dict(row)
                for row in self.telemetry.alerts(limit=MAX_ROWS_PER_SOURCE)
                if _within(row.recorded_at, period_start, period_end)
                and (not machine_ids or row.machine_id in machine_ids)
            ]
        if report_type in ("MACHINE", "FLEET", "RECOMMENDATIONS") and self.recommendations is not None:
            for machine_id in machine_ids:
                rows, _ = self.recommendations.list(machine_id=machine_id, limit=MAX_ROWS_PER_SOURCE)
                snapshot.recommendations.extend(_recommendation_dict(row) for row in rows)
        return snapshot
