"""Task 12: evidence-based maintenance recommendation engine.

Uses the isolated DATABASE_URL_TEST database with SAVEPOINT rollback per test.
The evidence collector is fed deterministic in-memory fixtures.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.database.models import MaintenanceRecommendationRow
from app.maintenance.evidence import EvidenceCollector, MachineEvidence
from app.maintenance.explanation import RecommendationExplainer
from app.maintenance.recommendation_service import RecommendationService
from app.maintenance.rules import RULES, RULE_VERSION, evaluate
from app.maintenance.trends import MIN_READINGS_FOR_TREND, analyse_trends
from app.services.telemetry_repository import AnomalyDetectionRecord, FailurePredictionRecord, TelemetryRecord
from app.simulator.machine import VirtualMachine

T0 = datetime.now(timezone.utc) - timedelta(minutes=10)


# -- fixtures ------------------------------------------------------------------
def _machine() -> VirtualMachine:
    from app.simulator.profiles import DEFAULT_EQUIPMENT_PROFILES
    from app.simulator.registry import create_default_registry

    registry = create_default_registry(seed=42)
    return registry.list_machines()[0]


def _reading(sequence: int, *, wear: float = 10.0, vibration: float = 2.0) -> TelemetryRecord:
    from app.simulator.schemas import SensorReading

    timestamp = T0 + timedelta(seconds=sequence)
    reading = SensorReading(
        machine_id="MCH-001",
        equipment_type="Industrial Motor",
        product_type="M",
        timestamp=timestamp,
        air_temperature_k=298.0 + sequence * 0.1,
        process_temperature_k=308.0,
        rotational_speed_rpm=1500.0,
        torque_nm=40.0,
        tool_wear_min=wear + sequence,
        pressure_bar=5.0,
        vibration_mm_s=vibration,
        operating_condition="NORMAL",
        session_id="SIM-TEST",
        sequence_number=sequence,
        simulator_version="1.0.0",
    )
    return TelemetryRecord(reading=reading, received_at=timestamp)


class FakeTelemetry:
    def __init__(
        self,
        readings: list[TelemetryRecord],
        prediction: FailurePredictionRecord | None = None,
        anomaly: AnomalyDetectionRecord | None = None,
    ) -> None:
        self._readings = readings
        self._prediction = prediction
        self._anomaly = anomaly

    def readings(self, machine_id=None, limit=None):
        return self._readings[-limit:] if limit else list(self._readings)

    def predictions(self, machine_id=None, limit=None):
        return [self._prediction] if self._prediction else []

    def anomalies(self, machine_id=None, limit=None):
        return [self._anomaly] if self._anomaly else []


def _prediction(probability: float = 0.9, label: int = 1) -> FailurePredictionRecord:
    return FailurePredictionRecord(
        machine_id="MCH-001",
        recorded_at=T0,
        failure_probability=probability,
        prediction=label,
        decision_threshold=0.2899,
        model_version="1.0.0",
        data_source="SIMULATED",
        is_synthetic=True,
    )


def _anomaly(severity: str = "WARNING", detected: bool = True) -> AnomalyDetectionRecord:
    return AnomalyDetectionRecord(
        machine_id="MCH-001",
        recorded_at=T0,
        anomaly_score=-0.12,
        anomaly_detected=detected,
        severity=severity,
        status="ANOMALY" if detected else "NORMAL",
        affected_parameters=["vibration_mm_s"],
        model_version="1.0.0",
        decision_threshold=-0.04,
        max_abs_z_score=3.2,
    )


class FakeAssistant:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def retrieve(self, question: str):
        if self.fail:
            raise RuntimeError("vector store down")
        from app.rag.vector_store import RetrievedChunk

        return [
            RetrievedChunk(
                chunk_id="doc1:0",
                document_id="doc1",
                document_name="motor_manual.pdf",
                chunk_index=0,
                page_number=12,
                section="Bearings",
                content="Inspect bearings every 500 hours.",
                similarity=0.61,
            )
        ]


def _collector(readings=None, prediction=None, anomaly=None, assistant=None) -> EvidenceCollector:
    return EvidenceCollector(
        FakeTelemetry(readings if readings is not None else [_reading(i) for i in range(1, 8)], prediction, anomaly),
        [_machine()],
        assistant=assistant,
    )


# -- trend analysis ---------------------------------------------------------------
def test_trends_require_minimum_readings():
    too_few = {"tool_wear_min": [10.0, 11.0, 12.0]}
    assert analyse_trends(too_few) == {}
    enough = {"tool_wear_min": [100.0 + value * 5 for value in range(MIN_READINGS_FOR_TREND)]}
    trend = analyse_trends(enough)["tool_wear_min"]
    assert trend["direction"] == "RISING"
    assert trend["samples"] == MIN_READINGS_FOR_TREND


def test_trends_omitted_for_missing_channels():
    trends = analyse_trends({"pressure_bar": [5.0] * 10})  # other channels absent
    assert set(trends) == {"pressure_bar"}


# -- evidence collection -------------------------------------------------------------
def test_evidence_records_missing_sources_explicitly():
    collector = _collector(readings=[])
    evidence = collector.collect("MCH-001")
    assert "no sensor readings recorded" in evidence.missing
    assert "no failure prediction recorded" in evidence.missing
    assert "no anomaly detection recorded" in evidence.missing
    snapshot = evidence.to_snapshot()
    assert snapshot["readings"]["count"] == 0
    assert snapshot["failure_prediction"] is None
    assert snapshot["anomaly"] is None


def test_evidence_flags_stale_readings():
    old_timestamp = datetime.now(timezone.utc) - timedelta(hours=3)
    old = [TelemetryRecord(reading=_reading(1).reading.model_copy(update={"timestamp": old_timestamp}), received_at=old_timestamp)]
    evidence = _collector(readings=old).collect("MCH-001")
    assert evidence.stale is True
    fresh = _collector().collect("MCH-001")
    assert fresh.stale is False


def test_evidence_preserves_provenance_and_separates_scores():
    evidence = _collector(prediction=_prediction(), anomaly=_anomaly()).collect("MCH-001")
    snapshot = evidence.to_snapshot()
    assert snapshot["readings"]["latest"]["data_source"] == "SIMULATED"
    assert snapshot["readings"]["latest"]["is_synthetic"] is True
    assert snapshot["failure_prediction"]["decision_threshold"] == 0.2899
    assert "not a confirmed failure" in snapshot["failure_prediction"]["note"]
    assert snapshot["anomaly"]["score_type"] == "decision_function"
    assert "not a failure probability" in snapshot["anomaly"]["note"]


def test_rag_failure_is_tolerated_and_documented():
    evidence = _collector(assistant=FakeAssistant(fail=True)).collect("MCH-001")
    assert evidence.documents == []
    assert "no supporting maintenance documentation retrieved" in evidence.missing


def test_document_citations_come_from_retrieval():
    evidence = _collector(assistant=FakeAssistant()).collect("MCH-001")
    assert evidence.documents[0]["document_name"] == "motor_manual.pdf"
    assert evidence.documents[0]["page_number"] == 12
    assert evidence.documents[0]["chunk_id"] == "doc1:0"


# -- rules ----------------------------------------------------------------------------
def test_rule_insufficient_data_is_not_healthy():
    draft = evaluate(_collector(readings=[]).collect("MCH-001"))
    assert draft.category == "DATA_REVIEW_REQUIRED"
    assert "R001" in draft.rule_ids


def test_rule_critical_anomaly_recommends_inspection():
    draft = evaluate(_collector(anomaly=_anomaly("CRITICAL")).collect("MCH-001"))
    assert draft.category == "HUMAN_INSPECTION_RECOMMENDED"
    assert draft.priority == "HIGH"


def test_rule_positive_prediction_review():
    draft = evaluate(_collector(prediction=_prediction()).collect("MCH-001"))
    assert draft.category == "REVIEW_FAILURE_PREDICTION"


def test_rule_missing_documentation():
    draft = evaluate(_collector(prediction=_prediction()).collect("MCH-001"))
    assert "R006" in draft.rule_ids
    assert "official machine manual" in draft.proposed_action


def test_rule_documented_evidence_points_to_citations():
    draft = evaluate(_collector(prediction=_prediction(), assistant=FakeAssistant()).collect("MCH-001"))
    assert "cited maintenance document" in draft.proposed_action
    assert "R006" not in draft.rule_ids


def test_rule_quiet_machine_is_monitor_only():
    flat = [TelemetryRecord(reading=_reading(i).reading.model_copy(update={"tool_wear_min": 100.0}), received_at=T0) for i in range(1, 8)]
    draft = evaluate(_collector(readings=flat).collect("MCH-001"))
    assert draft.category == "MONITOR_MACHINE"
    assert draft.rule_ids == ["R008"]


def test_rule_tool_wear_trend_is_grouped_not_duplicated():
    draft = evaluate(_collector().collect("MCH-001"))
    assert "R007" in draft.rule_ids
    assert len(draft.rule_ids) == len(set(draft.rule_ids))


def test_every_rule_is_documented():
    for rule_id in ("R001", "R002", "R003", "R004", "R005", "R006", "R007", "R008"):
        rule = RULES[rule_id]
        assert rule.description and rule.limitations and rule.category
    assert RULE_VERSION == "1.0"


# -- service: dedupe, supersede, lifecycle ------------------------------------------------
def _seed_machine(db_session) -> None:
    from app.database.models import Machine

    if db_session.get(Machine, "MCH-001") is None:
        db_session.add(
            Machine(
                machine_id="MCH-001",
                equipment_type="Industrial Motor",
                product_type="M",
                operating_condition="NORMAL",
                status="STOPPED",
            )
        )
        db_session.flush()


@pytest.fixture()
def service(database_manager, db_session):
    from contextlib import contextmanager

    _seed_machine(db_session)

    @contextmanager
    def _session():
        yield db_session

    recommendation_service = RecommendationService(_session, _collector(prediction=_prediction()))
    return recommendation_service


def test_generate_persists_evidence_snapshot(service, db_session):
    row, created = service.generate("MCH-001")
    assert created is True
    assert row.status == "PROPOSED"
    assert row.approval_status == "PENDING"
    assert row.explanation_source == "UNAVAILABLE"  # no Gemini key
    assert row.evidence_snapshot["machine"]["machine_id"] == "MCH-001"
    assert row.evidence_fingerprint


def test_duplicate_generation_returns_existing(service):
    first, _ = service.generate("MCH-001")
    second, created = service.generate("MCH-001")
    assert created is False
    assert second.recommendation_id == first.recommendation_id


def test_changed_evidence_supersedes_previous(database_manager, db_session):
    from contextlib import contextmanager

    _seed_machine(db_session)

    @contextmanager
    def _session():
        yield db_session

    warm = RecommendationService(_session, _collector(anomaly=_anomaly("WARNING")))
    first, _ = warm.generate("MCH-001")
    hot_service = RecommendationService(_session, _collector(anomaly=_anomaly("CRITICAL")))
    second, created = hot_service.generate("MCH-001")
    assert created is True
    assert second.recommendation_id != first.recommendation_id
    refreshed = db_session.get(MaintenanceRecommendationRow, first.recommendation_id)
    db_session.refresh(refreshed)
    assert refreshed.status == "SUPERSEDED"
    assert refreshed.superseded_by == second.recommendation_id


def test_approve_requires_reviewer_and_valid_transition(service):
    from app.core.errors import ConflictError

    row, _ = service.generate("MCH-001")
    with pytest.raises(ConflictError):
        service.review(row.recommendation_id, reviewer="  ", decision="ACCEPT")
    approved = service.review(row.recommendation_id, reviewer="operator-1", decision="ACCEPT", comment="checked")
    assert approved.status == "ACCEPTED"
    assert approved.approval_status == "APPROVED"
    assert approved.reviewer == "operator-1"
    assert approved.reviewed_at is not None
    with pytest.raises(ConflictError):  # cannot re-decide
        service.review(row.recommendation_id, reviewer="operator-2", decision="REJECT")


def test_reject_flow_and_under_review(service):
    from app.core.errors import ConflictError

    row, _ = service.generate("MCH-001")
    under = service.mark_under_review(row.recommendation_id, "operator-3")
    assert under.status == "UNDER_REVIEW"
    with pytest.raises(ConflictError):
        service.mark_under_review(row.recommendation_id, "operator-3")  # only PROPOSED can move
    rejected = service.review(row.recommendation_id, reviewer="operator-3", decision="REJECT", comment="not needed")
    assert rejected.status == "REJECTED"
    assert rejected.approval_status == "REJECTED"


def test_counts_reflect_real_rows(service):
    service.generate("MCH-001")
    rows, total = service.list(machine_id="MCH-001")
    assert total >= 1
    counts = service.counts()
    assert counts["total"] >= total
    assert counts["pending_review"] >= 1
    assert {row.approval_status for row in rows} <= {"PENDING", "APPROVED", "REJECTED"}


# -- Gemini explanation -------------------------------------------------------------------
class _StubProvider:
    def __init__(self, text: str | None = None, configured: bool = True) -> None:
        self.configured = configured
        self.text = text
        from app.rag.llm import LlmAnswer

        self._Answer = LlmAnswer

    def answer(self, question, excerpts):
        if self.text is None:
            raise RuntimeError("boom")
        return self._Answer(text=self.text, model="gemini-2.0-flash")


def test_explainer_unavailable_without_key():
    from app.rag.llm import GeminiProvider

    explainer = RecommendationExplainer(GeminiProvider(api_key=""))
    draft = evaluate(_collector().collect("MCH-001"))
    text, source = explainer.explain(draft, {})
    assert (text, source) == ("", "UNAVAILABLE")


def test_explainer_rejects_malformed_or_ungrounded_output():
    draft = evaluate(_collector().collect("MCH-001"))
    snapshot = {"documents": []}
    invalid = RecommendationExplainer(_StubProvider(text="See procedure.pdf for the approved fix."))
    assert invalid.explain(draft, snapshot) == ("", "UNAVAILABLE")
    failing = RecommendationExplainer(_StubProvider(text=None))
    assert failing.explain(draft, snapshot) == ("", "UNAVAILABLE")
    valid = RecommendationExplainer(_StubProvider(text="The anomaly on vibration warrants inspection."))
    text, source = valid.explain(draft, snapshot)
    assert source == "GEMINI"
    assert text.startswith("The anomaly")
