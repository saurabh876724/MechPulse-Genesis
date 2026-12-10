"""Task 12 API integration: recommendation endpoints through the real app."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

MODEL_DIR = Path(__file__).resolve().parents[1] / "backend" / "trained_models"
ARTIFACTS_PRESENT = (MODEL_DIR / "xgboost_model.joblib").is_file() and (
    MODEL_DIR / "isolation_forest_model.joblib"
).is_file()
requires_artifacts = pytest.mark.skipif(
    not ARTIFACTS_PRESENT, reason="Trained model artifacts are required for API tests."
)


@pytest.fixture()
def client(tmp_path):
    from app.database.base import Base
    from app.database.session import DatabaseManager

    url = f"sqlite:///{(tmp_path / 'rec_api.db').as_posix()}"
    manager = DatabaseManager(url)
    Base.metadata.create_all(manager.engine)
    manager.dispose()
    settings = Settings(
        model_dir=MODEL_DIR,
        simulator_seed=42,
        simulator_interval_seconds=0.01,
        database_url=url,
        rag_chroma_dir=tmp_path / "chroma",
        rag_documents_dir=tmp_path / "docs",
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@requires_artifacts
def test_generate_evidence_approve_reject_lifecycle(client):
    generated = client.post("/api/v1/maintenance/recommendations/generate", json={"machine_id": "MCH-001"})
    assert generated.status_code == 200, generated.text
    body = generated.json()
    recommendation = body["recommendation"]
    recommendation_id = recommendation["recommendation_id"]
    # No readings/predictions/anomalies exist yet -> data review, never "healthy".
    assert recommendation["category"] == "DATA_REVIEW_REQUIRED"
    assert recommendation["status"] == "PROPOSED"
    assert recommendation["approval_status"] == "PENDING"
    assert recommendation["explanation_source"] == "UNAVAILABLE"  # no Gemini key configured

    # Idempotent while evidence is unchanged.
    again = client.post("/api/v1/maintenance/recommendations/generate", json={"machine_id": "MCH-001"})
    assert again.json()["created"] is False
    assert again.json()["recommendation"]["recommendation_id"] == recommendation_id

    detail = client.get(f"/api/v1/maintenance/recommendations/{recommendation_id}")
    assert detail.status_code == 200
    snapshot = detail.json()["evidence_snapshot"]
    assert snapshot["machine"]["machine_id"] == "MCH-001"
    assert "no sensor readings recorded" in snapshot["missing"]

    evidence = client.get(f"/api/v1/maintenance/recommendations/{recommendation_id}/evidence")
    assert evidence.status_code == 200
    assert len(evidence.json()["evidence_fingerprint"]) == 64
    assert evidence.json()["evidence_snapshot"] == snapshot

    under_review = client.post(
        f"/api/v1/maintenance/recommendations/{recommendation_id}/review", json={"reviewer": "operator-1"}
    )
    assert under_review.status_code == 200
    assert under_review.json()["status"] == "UNDER_REVIEW"

    approved = client.post(
        f"/api/v1/maintenance/recommendations/{recommendation_id}/approve",
        json={"reviewer": "operator-1", "decision": "ACCEPT", "comment": "verified"},
    )
    assert approved.status_code == 200
    assert approved.json()["approval_status"] == "APPROVED"
    assert approved.json()["reviewer"] == "operator-1"

    # A decided recommendation cannot be re-decided.
    repeated = client.post(
        f"/api/v1/maintenance/recommendations/{recommendation_id}/reject",
        json={"reviewer": "operator-2", "decision": "REJECT"},
    )
    assert repeated.status_code == 409


@requires_artifacts
def test_reject_flow_and_machine_listing(client):
    generated = client.post("/api/v1/maintenance/recommendations/generate", json={"machine_id": "MCH-002"})
    recommendation_id = generated.json()["recommendation"]["recommendation_id"]
    rejected = client.post(
        f"/api/v1/maintenance/recommendations/{recommendation_id}/reject",
        json={"reviewer": "operator-7", "decision": "REJECT", "comment": "benign"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"
    assert rejected.json()["approval_status"] == "REJECTED"

    listing = client.get("/api/v1/machines/MCH-002/recommendations")
    assert listing.status_code == 200
    assert listing.json()["total"] >= 1
    counts = client.get("/api/v1/maintenance/recommendations/counts").json()
    assert counts["rejected"] >= 1

    missing_machine = client.get("/api/v1/machines/MCH-999/recommendations")
    assert missing_machine.status_code == 404
    unknown = client.get("/api/v1/maintenance/recommendations/does-not-exist")
    assert unknown.status_code == 404


@requires_artifacts
def test_invalid_inputs_are_rejected(client):
    assert client.post("/api/v1/maintenance/recommendations/generate", json={}).status_code == 422
    assert (
        client.post(
            "/api/v1/maintenance/recommendations/generate", json={"machine_id": "MCH-001", "extra": 1}
        ).status_code
        == 422
    )
    generated = client.post("/api/v1/maintenance/recommendations/generate", json={"machine_id": "MCH-001"})
    recommendation_id = generated.json()["recommendation"]["recommendation_id"]
    # Reviewer is mandatory - no anonymous approval.
    no_reviewer = client.post(
        f"/api/v1/maintenance/recommendations/{recommendation_id}/approve",
        json={"reviewer": "", "decision": "ACCEPT"},
    )
    assert no_reviewer.status_code == 422
    # Decision must be one of the allowed literals.
    bad_decision = client.post(
        f"/api/v1/maintenance/recommendations/{recommendation_id}/approve",
        json={"reviewer": "op", "decision": "MAYBE"},
    )
    assert bad_decision.status_code == 422
