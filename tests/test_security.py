"""Task 14: focused security tests for the hardening changes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.logging import scrub_credentials
from app.main import create_app

MODEL_DIR = Path(__file__).resolve().parents[1] / "backend" / "trained_models"
ARTIFACTS_PRESENT = (MODEL_DIR / "xgboost_model.joblib").is_file()
requires_artifacts = pytest.mark.skipif(not ARTIFACTS_PRESENT, reason="Model artifacts required.")


def _client(tmp_path, **overrides) -> TestClient:
    from app.database.base import Base
    from app.database.session import DatabaseManager

    url = f"sqlite:///{(tmp_path / 'security.db').as_posix()}"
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
        **overrides,
    )
    return TestClient(create_app(settings))


def test_settings_repr_redacts_secret_values():
    settings = Settings(api_key="super-secret-value", gemini_api_key="another-secret")
    assert "super-secret-value" not in repr(settings)
    assert "another-secret" not in repr(settings)
    assert settings.api_key.get_secret_value() == "super-secret-value"


def test_credential_scrubbing_removes_key_fragments():
    scrubbed = scrub_credentials("api_key=abc123 token: xyz password = hunter2 Bearer eyJhbGci")
    assert "abc123" not in scrubbed
    assert "xyz" not in scrubbed
    assert "hunter2" not in scrubbed
    assert "eyJhbGci" not in scrubbed


def test_security_headers_and_request_id(tmp_path):
    with _client(tmp_path) as client:
        response = client.get("/api/v1/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["X-Request-ID"]


def test_malformed_json_body_returns_422_with_clear_error(tmp_path):
    with _client(tmp_path) as client:
        response = client.post(
            "/api/v1/maintenance/recommendations/generate",
            content=b'{"machine_id": ',
            headers={"Content-Type": "application/json"},
        )
    assert response.status_code == 422
    assert response.json()["error"] == "validation_error"
    assert "JSON decode error" in response.json()["message"]


def test_oversized_upload_is_rejected_with_configured_limit(tmp_path):
    with _client(tmp_path, max_upload_size_mb=1) as client:
        too_big = b"x" * (1024 * 1024 + 10)
        response = client.post(
            "/api/v1/assistant/documents",
            files={"file": ("big.txt", too_big, "text/plain")},
        )
    assert response.status_code == 400
    assert response.json()["error"] == "upload_too_large"
    # Opaque public message by design; the configured limit lives in .env.example.
    assert response.json()["message"] == "The uploaded file exceeds the configured size limit."


def test_cors_allows_only_configured_origins(tmp_path):
    with _client(tmp_path, cors_allow_origins=["http://localhost:5173"]) as client:
        allowed = client.options(
            "/api/v1/health",
            headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
        )
        denied = client.options(
            "/api/v1/health",
            headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"},
        )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in denied.headers


def test_api_key_never_echoed_in_errors(tmp_path):
    key = "top-secret-api-key"
    with _client(tmp_path, api_key_enabled=True, api_key=key) as client:
        response = client.get("/api/v1/machines", headers={"X-API-Key": "wrong"})
        allowed = client.get("/api/v1/machines", headers={"X-API-Key": key})
    assert response.status_code == 401
    assert key not in response.text
    assert "wrong" not in response.text
    assert allowed.status_code == 200


def test_upload_path_traversal_filename_is_neutralised(tmp_path):
    with _client(tmp_path) as client:
        response = client.post(
            "/api/v1/assistant/documents",
            files={"file": ("../../evil.txt", b"harmless maintenance note", "text/plain")},
        )
    if response.status_code == 201:
        stored = list((tmp_path / "docs").iterdir())
        assert stored, "uploaded file should be stored under the docs directory"
        assert all(path.parent == tmp_path / "docs" for path in stored)
        assert not (tmp_path.parent / "evil.txt").exists()
    else:
        assert response.status_code == 400


@requires_artifacts
def test_model_artifacts_load_only_from_trusted_directory(tmp_path):
    from app.ml.exceptions import ArtifactMetadataMismatchError
    from app.ml.model_loader import load_model_bundle

    outside = tmp_path / "metadata.json"
    outside.write_text(
        json.dumps(
            {
                "models": {
                    "xgboost": {
                        "model_name": "xgboost",
                        "model_version": "1.0.0",
                        "artifact": str(tmp_path / "evil.joblib"),
                        "decision_threshold": 0.3,
                        "artifact_sha256": "a" * 64,
                    }
                },
                "feature_selection": {"raw_features": [], "target": "Machine failure"},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(Exception) as error:
        load_model_bundle("xgboost", model_dir=MODEL_DIR, metadata_path=outside)
    assert isinstance(error.value, (ArtifactMetadataMismatchError, ValueError))


def test_error_responses_are_opaque_for_500s():
    from app.api.errors import register_exception_handlers
    from fastapi import FastAPI

    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/boom")
    def boom():
        raise RuntimeError("internal secret detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/boom")
    assert response.status_code == 500
    assert "internal secret detail" not in response.text
    assert response.json()["message"] == "An unexpected error occurred."
