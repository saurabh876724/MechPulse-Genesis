"""Evidence collection for a machine from existing services.

Reads only: telemetry repository (readings, predictions, anomalies), the
machine registry, and the RAG retrieval service. Each source is optional and
its absence is recorded explicitly rather than treated as healthy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.rag.qa_service import build_citations
from app.rag.vector_store import RetrievedChunk
from app.services.telemetry_repository import AnomalyDetectionRecord, FailurePredictionRecord, TelemetryRecord
from app.simulator.machine import VirtualMachine

from .trends import analyse_trends

MAX_READINGS = 60
STALE_AFTER_SECONDS = 3600


@dataclass
class MachineEvidence:
    machine_id: str
    equipment_type: str
    product_type: str
    operating_condition: str
    machine_status: str
    collected_at: datetime
    readings: list[TelemetryRecord] = field(default_factory=list)
    latest_prediction: FailurePredictionRecord | None = None
    latest_anomaly: AnomalyDetectionRecord | None = None
    trends: dict = field(default_factory=dict)
    documents: list[dict] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    stale: bool = False
    embedding_model: str | None = None

    def to_snapshot(self) -> dict:
        """Auditable JSON snapshot of everything the rules saw."""
        latest_reading = self.readings[-1].reading if self.readings else None
        return {
            "machine": {
                "machine_id": self.machine_id,
                "equipment_type": self.equipment_type,
                "product_type": self.product_type,
                "operating_condition": self.operating_condition,
                "status": self.machine_status,
            },
            "collected_at": self.collected_at.isoformat(),
            "stale": self.stale,
            "missing": list(self.missing),
            "readings": {
                "count": len(self.readings),
                "first_at": self.readings[0].reading.timestamp.isoformat() if self.readings else None,
                "last_at": latest_reading.timestamp.isoformat() if latest_reading else None,
                "latest": {
                    "air_temperature_k": latest_reading.air_temperature_k,
                    "process_temperature_k": latest_reading.process_temperature_k,
                    "rotational_speed_rpm": latest_reading.rotational_speed_rpm,
                    "torque_nm": latest_reading.torque_nm,
                    "tool_wear_min": latest_reading.tool_wear_min,
                    "pressure_bar": latest_reading.pressure_bar,
                    "vibration_mm_s": latest_reading.vibration_mm_s,
                    "operating_condition": latest_reading.operating_condition.value,
                    "data_source": latest_reading.data_source,
                    "is_synthetic": latest_reading.is_synthetic,
                }
                if latest_reading
                else None,
            },
            "failure_prediction": _prediction_dict(self.latest_prediction),
            "anomaly": _anomaly_dict(self.latest_anomaly),
            "trends": self.trends,
            "documents": self.documents,
        }


def _prediction_dict(record: FailurePredictionRecord | None) -> dict | None:
    if record is None:
        return None
    return {
        "recorded_at": record.recorded_at.isoformat(),
        "failure_probability": record.failure_probability,
        "prediction": record.prediction,
        "decision_threshold": record.decision_threshold,
        "model_version": record.model_version,
        "data_source": record.data_source,
        "is_synthetic": record.is_synthetic,
        "note": "model prediction, not a confirmed failure",
    }


def _anomaly_dict(record: AnomalyDetectionRecord | None) -> dict | None:
    if record is None:
        return None
    return {
        "recorded_at": record.recorded_at.isoformat(),
        "anomaly_score": record.anomaly_score,
        "score_type": "decision_function",
        "anomaly_detected": record.anomaly_detected,
        "severity": record.severity,
        "status": record.status,
        "affected_parameters": list(record.affected_parameters),
        "model_version": record.model_version,
        "note": "anomaly score is not a failure probability",
    }


class EvidenceCollector:
    def __init__(self, telemetry, machines: list[VirtualMachine], assistant=None) -> None:
        self.telemetry = telemetry
        self.machines = {machine.machine_id: machine for machine in machines}
        self.assistant = assistant

    def machine_ids(self) -> list[str]:
        return list(self.machines)

    def collect(self, machine_id: str, *, query_text: str | None = None) -> MachineEvidence:
        machine = self.machines[machine_id]
        now = datetime.now(timezone.utc)
        evidence = MachineEvidence(
            machine_id=machine_id,
            equipment_type=machine.equipment_type,
            product_type=machine.product_type,
            operating_condition=machine.operating_condition.value,
            machine_status=machine.status.value,
            collected_at=now,
        )
        readings = self.telemetry.readings(machine_id=machine_id, limit=MAX_READINGS)
        evidence.readings = readings
        if not readings:
            evidence.missing.append("no sensor readings recorded")
        else:
            latest_at = readings[-1].reading.timestamp
            if latest_at.tzinfo is None:
                latest_at = latest_at.replace(tzinfo=timezone.utc)
            evidence.stale = (now - latest_at).total_seconds() > STALE_AFTER_SECONDS
            values: dict[str, list[float]] = {}
            for record in readings:
                reading = record.reading
                for channel in (
                    "air_temperature_k",
                    "process_temperature_k",
                    "rotational_speed_rpm",
                    "torque_nm",
                    "tool_wear_min",
                    "pressure_bar",
                    "vibration_mm_s",
                ):
                    values.setdefault(channel, []).append(getattr(reading, channel))
            evidence.trends = analyse_trends(values)

        predictions = self.telemetry.predictions(machine_id=machine_id, limit=1)
        evidence.latest_prediction = predictions[-1] if predictions else None
        if evidence.latest_prediction is None:
            evidence.missing.append("no failure prediction recorded")

        anomalies = self.telemetry.anomalies(machine_id=machine_id, limit=1)
        evidence.latest_anomaly = anomalies[-1] if anomalies else None
        if evidence.latest_anomaly is None:
            evidence.missing.append("no anomaly detection recorded")

        if self.assistant is not None:
            evidence.embedding_model = getattr(getattr(self.assistant, "embeddings", None), "model_name", None)
        evidence.documents = self._retrieve_documents(machine_id, evidence, query_text)
        if not evidence.documents:
            evidence.missing.append("no supporting maintenance documentation retrieved")
        return evidence

    def _retrieve_documents(self, machine_id: str, evidence: MachineEvidence, query_text: str | None) -> list[dict]:
        if self.assistant is None:
            return []
        parts = [f"{machine_id} {evidence.equipment_type} maintenance"]
        if evidence.latest_anomaly and evidence.latest_anomaly.affected_parameters:
            parts.append(" ".join(evidence.latest_anomaly.affected_parameters))
        if evidence.latest_anomaly and evidence.latest_anomaly.severity != "NORMAL":
            parts.append(evidence.latest_anomaly.severity.lower())
        if query_text:
            parts.append(query_text)
        try:
            chunks: list[RetrievedChunk] = self.assistant.retrieve(" ".join(parts))
        except Exception:
            return []
        citations = build_citations(chunks)
        return [
            {
                "document_id": citation.document_id,
                "document_name": citation.document_name,
                "page_number": citation.page_number,
                "section": citation.section,
                "chunk_id": citation.chunk_id,
                "excerpt": citation.excerpt,
                "similarity": round(
                    next((chunk.similarity for chunk in chunks if chunk.chunk_id == citation.chunk_id), 0.0), 4
                ),
            }
            for citation in citations
        ]
