"""Recommendation lifecycle: generate, persist, dedupe, supersede, and review.

Invariants:
- Evidence snapshots are immutable; materially changed evidence produces a new
  recommendation and marks the old one SUPERSEDED.
- Approval requires an explicit human-supplied reviewer and only moves
  PENDING -> APPROVED/REJECTED; nothing in the system can self-approve.
- The deterministic engine remains the only decision maker.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import ConflictError, ResourceNotFoundError
from app.database.models import MaintenanceRecommendationRow

from .evidence import EvidenceCollector, MachineEvidence
from .explanation import RecommendationExplainer
from .rules import RULE_VERSION, evaluate

UNRESOLVED = ("PROPOSED", "UNDER_REVIEW")


def _fingerprint(evidence: MachineEvidence, rule_ids: list[str]) -> str:
    """Stable hash of the decision-relevant evidence (not raw timestamps)."""
    prediction = evidence.latest_prediction
    anomaly = evidence.latest_anomaly
    payload = {
        "rules": rule_ids,
        "prediction": [prediction.prediction, round(prediction.failure_probability, 6)] if prediction else None,
        "anomaly": [anomaly.anomaly_detected, round(anomaly.anomaly_score, 6), anomaly.severity] if anomaly else None,
        "readings": len(evidence.readings),
        "documents": sorted(document["chunk_id"] for document in evidence.documents),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


class RecommendationService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        collector: EvidenceCollector,
        explainer: RecommendationExplainer | None = None,
    ) -> None:
        self.SessionLocal = session_factory
        self.collector = collector
        self.explainer = explainer

    # -- generation -----------------------------------------------------------
    def generate(self, machine_id: str, *, query_text: str | None = None) -> tuple[MaintenanceRecommendationRow, bool]:
        """Create (or return the existing unchanged) recommendation. Returns (row, created)."""
        if machine_id not in self.collector.machine_ids():
            raise ResourceNotFoundError(f"Unknown machine: {machine_id}")
        evidence = self.collector.collect(machine_id, query_text=query_text)
        draft = evaluate(evidence)
        fingerprint = _fingerprint(evidence, draft.rule_ids)

        with self.SessionLocal() as session:
            existing = session.scalars(
                select(MaintenanceRecommendationRow)
                .where(
                    MaintenanceRecommendationRow.machine_id == machine_id,
                    MaintenanceRecommendationRow.status.in_(UNRESOLVED),
                )
                .order_by(MaintenanceRecommendationRow.generated_at.desc())
            ).all()
            for row in existing:
                if row.evidence_fingerprint == fingerprint:
                    return row, False

            snapshot = evidence.to_snapshot()
            explanation, source = "", "UNAVAILABLE"
            if self.explainer is not None:
                explanation, source = self.explainer.explain(draft, snapshot)

            model_versions = {
                "failure_model": evidence.latest_prediction.model_version if evidence.latest_prediction else None,
                "anomaly_model": evidence.latest_anomaly.model_version if evidence.latest_anomaly else None,
                "embedding_model": getattr(evidence, "embedding_model", None),
                "rule_version": RULE_VERSION,
            }
            now = datetime.now(timezone.utc)
            row = MaintenanceRecommendationRow(
                recommendation_id=str(uuid.uuid4()),
                machine_id=machine_id,
                category=draft.category,
                title=draft.title,
                description=draft.description,
                proposed_action=draft.proposed_action,
                priority=draft.priority,
                rule_id=draft.rule_ids[0],
                rule_version=RULE_VERSION,
                evidence_snapshot=snapshot,
                evidence_fingerprint=fingerprint,
                model_versions=model_versions,
                explanation_source=source,
                explanation=explanation or None,
                status="PROPOSED",
                approval_status="PENDING",
                generated_at=now,
            )
            session.add(row)
            session.flush()
            for previous in existing:
                previous.status = "SUPERSEDED"
                previous.superseded_by = row.recommendation_id
            session.commit()
            session.refresh(row)
            return row, True

    # -- queries --------------------------------------------------------------
    def get(self, recommendation_id: str) -> MaintenanceRecommendationRow:
        with self.SessionLocal() as session:
            row = session.get(MaintenanceRecommendationRow, recommendation_id)
            if row is None:
                raise ResourceNotFoundError(f"Unknown recommendation: {recommendation_id}")
            return row

    def list(
        self,
        *,
        machine_id: str | None = None,
        status: str | None = None,
        approval_status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[MaintenanceRecommendationRow], int]:
        with self.SessionLocal() as session:
            filters = []
            if machine_id:
                filters.append(MaintenanceRecommendationRow.machine_id == machine_id)
            if status:
                filters.append(MaintenanceRecommendationRow.status == status)
            if approval_status:
                filters.append(MaintenanceRecommendationRow.approval_status == approval_status)
            total = session.scalar(select(func.count()).select_from(MaintenanceRecommendationRow).where(*filters)) or 0
            rows = session.scalars(
                select(MaintenanceRecommendationRow)
                .where(*filters)
                .order_by(MaintenanceRecommendationRow.generated_at.desc())
                .limit(limit)
                .offset(offset)
            ).all()
            return list(rows), total

    def counts(self) -> dict[str, int]:
        with self.SessionLocal() as session:
            rows = session.execute(
                select(MaintenanceRecommendationRow.status, MaintenanceRecommendationRow.approval_status, func.count())
                .group_by(MaintenanceRecommendationRow.status, MaintenanceRecommendationRow.approval_status)
            ).all()
        total = sum(count for _, _, count in rows)
        pending = sum(count for status, approval, count in rows if approval == "PENDING" and status in UNRESOLVED)
        approved = sum(count for _, approval, count in rows if approval == "APPROVED")
        rejected = sum(count for _, approval, count in rows if approval == "REJECTED")
        closed = sum(count for status, _, count in rows if status in ("EXPIRED", "SUPERSEDED"))
        return {"total": total, "pending_review": pending, "approved": approved, "rejected": rejected, "expired_or_superseded": closed}

    # -- human review workflow ---------------------------------------------------
    def review(
        self,
        recommendation_id: str,
        *,
        reviewer: str,
        decision: str,
        comment: str | None = None,
    ) -> MaintenanceRecommendationRow:
        """Record an explicit human decision; validates the lifecycle transition."""
        reviewer = (reviewer or "").strip()
        if not reviewer:
            raise ConflictError("A reviewer identifier is required to review a recommendation.")
        if decision not in ("ACCEPT", "REJECT"):
            raise ConflictError("decision must be ACCEPT or REJECT.")
        with self.SessionLocal() as session:
            row = session.get(MaintenanceRecommendationRow, recommendation_id)
            if row is None:
                raise ResourceNotFoundError(f"Unknown recommendation: {recommendation_id}")
            if row.approval_status != "PENDING" or row.status not in UNRESOLVED:
                raise ConflictError(
                    f"Recommendation {recommendation_id} is {row.status}/{row.approval_status}; "
                    "only PROPOSED or UNDER_REVIEW with PENDING approval can be decided."
                )
            row.reviewer = reviewer[:120]
            row.review_comment = (comment or "")[:4000] or None
            row.reviewed_at = datetime.now(timezone.utc)
            if decision == "ACCEPT":
                row.status = "ACCEPTED"
                row.approval_status = "APPROVED"
            else:
                row.status = "REJECTED"
                row.approval_status = "REJECTED"
            session.commit()
            session.refresh(row)
            return row

    def mark_under_review(self, recommendation_id: str, reviewer: str) -> MaintenanceRecommendationRow:
        with self.SessionLocal() as session:
            row = session.get(MaintenanceRecommendationRow, recommendation_id)
            if row is None:
                raise ResourceNotFoundError(f"Unknown recommendation: {recommendation_id}")
            if row.status != "PROPOSED":
                raise ConflictError(f"Only PROPOSED recommendations can move to UNDER_REVIEW (is {row.status}).")
            row.status = "UNDER_REVIEW"
            row.reviewer = reviewer.strip()[:120] or None
            session.commit()
            session.refresh(row)
            return row
