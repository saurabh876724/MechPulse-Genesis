"""Task 13 API integration: report endpoints through the real app."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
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

    url = f"sqlite:///{(tmp_path / 'report_api.db').as_posix()}"
    manager = DatabaseManager(url)
    Base.metadata.create_all(manager.engine)
    manager.dispose()
    settings = Settings(
        model_dir=MODEL_DIR,
        simulator_interval_seconds=0.01,
        database_url=url,
        rag_chroma_dir=tmp_path / "chroma",
        rag_documents_dir=tmp_path / "docs",
        reports_dir=tmp_path / "reports",
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def _period() -> dict:
    now = datetime.now(timezone.utc)
    return {"period_start": (now - timedelta(days=1)).isoformat(), "period_end": now.isoformat()}


@requires_artifacts
def test_generate_list_download_delete_cycle(client):
    generated = client.post(
        "/api/v1/reports/generate",
        json={"report_type": "FLEET", **_period(), "title": "Fleet check"},
    )
    assert generated.status_code == 201, generated.text
    body = generated.json()
    report_id = body["report_id"]
    assert body["status"] == "COMPLETED"
    assert body["page_count"] > 0
    assert body["title"] == "Fleet check"

    listing = client.get("/api/v1/reports?report_type=FLEET")
    assert listing.status_code == 200
    assert any(item["report_id"] == report_id for item in listing.json()["items"])
    counts = client.get("/api/v1/reports/counts").json()
    assert counts["completed"] >= 1

    download = client.get(f"/api/v1/reports/{report_id}/download")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/pdf"
    assert "attachment" in download.headers["content-disposition"]
    assert download.content.startswith(b"%PDF-")

    deleted = client.delete(f"/api/v1/reports/{report_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/reports/{report_id}").status_code == 404
    assert client.get(f"/api/v1/reports/{report_id}/download").status_code == 404


@requires_artifacts
def test_invalid_requests_return_400_or_422(client):
    bad_machine = client.post(
        "/api/v1/reports/generate",
        json={"report_type": "MACHINE", "machine_ids": ["MCH-999"], **_period()},
    )
    assert bad_machine.status_code == 400
    bad_range = client.post(
        "/api/v1/reports/generate",
        json={
            "report_type": "FLEET",
            "period_start": datetime.now(timezone.utc).isoformat(),
            "period_end": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
        },
    )
    assert bad_range.status_code == 400
    bad_type = client.post("/api/v1/reports/generate", json={"report_type": "NOPE", **_period()})
    assert bad_type.status_code == 422
    assert client.get("/api/v1/reports/unknown-id/download").status_code == 404
