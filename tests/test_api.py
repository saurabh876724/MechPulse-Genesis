import json
import time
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

SIX_FEATURES = {
    "Type": "M",
    "Air temperature [K]": 298.0,
    "Process temperature [K]": 308.0,
    "Rotational speed [rpm]": 1500.0,
    "Torque [Nm]": 40.0,
    "Tool wear [min]": 10.0,
}

SEVEN_CHANNELS = {
    "machine_id": "MCH-001",
    "timestamp": "2026-11-30T00:00:10Z",
    "air_temperature_k": 298.0,
    "process_temperature_k": 308.0,
    "rotational_speed_rpm": 1500.0,
    "torque_nm": 40.0,
    "tool_wear_min": 10.0,
    "pressure_bar": 5.0,
    "vibration_mm_s": 2.0,
}


EXTREME_CHANNELS = {
    "machine_id": "MCH-001",
    "timestamp": "2026-11-30T00:00:10Z",
    "air_temperature_k": 350.0,
    "process_temperature_k": 380.0,
    "rotational_speed_rpm": 5000.0,
    "torque_nm": 250.0,
    "tool_wear_min": 400.0,
    "pressure_bar": 50.0,
    "vibration_mm_s": 80.0,
}


@pytest.fixture()
def api_database_url(tmp_path):
    """Fresh migrated SQLite database per test - never the development database."""
    from app.database.base import Base
    from app.database.session import DatabaseManager

    url = f"sqlite:///{(tmp_path / 'api_test.db').as_posix()}"
    manager = DatabaseManager(url)
    Base.metadata.create_all(manager.engine)
    manager.dispose()
    return url


@pytest.fixture()
def client(tmp_path, api_database_url):
    settings = Settings(
        model_dir=MODEL_DIR,
        simulator_seed=42,
        simulator_interval_seconds=0.01,
        telemetry_buffer_size=100,
        database_url=api_database_url,
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@requires_artifacts
def test_health_and_readiness(client):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    ready = client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    payload = ready.json()
    assert payload["models_loaded"] is True
    assert payload["status"] == "ready"


@requires_artifacts
def test_machine_listing_and_missing_machine(client):
    machines = client.get("/api/v1/machines")
    assert machines.status_code == 200
    ids = {machine["machine_id"] for machine in machines.json()}
    assert ids == {f"MCH-{index:03d}" for index in range(1, 6)}

    detail = client.get("/api/v1/machines/MCH-001")
    assert detail.status_code == 200
    assert detail.json()["equipment_type"] == "Industrial Motor"

    missing = client.get("/api/v1/machines/MCH-999")
    assert missing.status_code == 404
    assert missing.json()["request_id"]
    assert "error" in missing.json()


@requires_artifacts
def test_valid_failure_prediction_returns_threshold_and_provenance(client):
    response = client.post(
        "/api/v1/predictions/failure",
        json={
            "features": SIX_FEATURES,
            "provenance": {
                "machine_id": "MCH-001",
                "data_source": "SIMULATED",
                "is_synthetic": True,
                "recorded_at_utc": "2026-11-30T00:00:10Z",
            },
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert 0.0 <= payload["failure_probability"] <= 1.0
    assert 0.0 < payload["decision_threshold"] < 1.0
    assert payload["model_version"]
    assert payload["machine_id"] == "MCH-001"
    assert payload["data_source"] == "SIMULATED"
    assert payload["is_synthetic"] is True
    assert "anomaly_score" not in payload

    history = client.get("/api/v1/machines/MCH-001/predictions")
    assert history.status_code == 200
    assert len(history.json()) == 1


def _post_json(client, url, payload):
    # Raw content so NaN/Infinity reach the server: httpx's json= encoder refuses them.
    return client.post(url, content=json.dumps(payload), headers={"Content-Type": "application/json"})


@pytest.mark.parametrize(
    "features",
    [
        {**SIX_FEATURES, "Pressure [bar]": 3.0},
        {**SIX_FEATURES, "Vibration [mm/s]": 2.0},
        {**SIX_FEATURES, "Air temperature [K]": float("nan")},
        {**SIX_FEATURES, "Type": "X"},
    ],
)
@requires_artifacts
def test_invalid_failure_prediction_is_rejected_with_422(client, features):
    response = _post_json(client, "/api/v1/predictions/failure", {"features": features})
    assert response.status_code == 422
    assert response.json()["error"] == "validation_error"


@requires_artifacts
def test_unknown_provenance_machine_is_404(client):
    response = client.post(
        "/api/v1/predictions/failure",
        json={"features": SIX_FEATURES, "provenance": {"machine_id": "MCH-999"}},
    )
    assert response.status_code == 404


@requires_artifacts
def test_valid_anomaly_detection_returns_separate_score(client):
    response = client.post("/api/v1/anomalies/detect", json=SEVEN_CHANNELS)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["score_type"] == "decision_function"
    assert "failure_probability" not in payload
    assert "anomaly_score" in payload
    assert payload["data_source"] == "SIMULATED"
    assert payload["is_synthetic"] is True
    assert payload["machine_id"] == "MCH-001"

    history = client.get("/api/v1/machines/MCH-001/anomalies")
    assert history.status_code == 200
    assert len(history.json()) == 1


@pytest.mark.parametrize(
    "payload",
    [
        {k: v for k, v in SEVEN_CHANNELS.items() if k != "pressure_bar"},
        {**SEVEN_CHANNELS, "torque_nm": float("nan")},
        {**SEVEN_CHANNELS, "vibration_mm_s": float("inf")},
        {**SEVEN_CHANNELS, "machine_id": "MCH-999"},
        {**SEVEN_CHANNELS, "unexpected": 1.0},
    ],
)
@requires_artifacts
def test_invalid_anomaly_detection_is_rejected(client, payload):
    response = _post_json(client, "/api/v1/anomalies/detect", payload)
    assert response.status_code in {404, 422}


@requires_artifacts
def test_simulator_start_ticks_stop_and_conflicts(client):
    assert client.post("/api/v1/simulator/start", json={}).status_code == 202
    assert client.post("/api/v1/simulator/start", json={}).status_code == 409

    deadline = time.monotonic() + 10
    status = client.get("/api/v1/simulator/status").json()
    while status["cycles"] < 2 and time.monotonic() < deadline:
        time.sleep(0.05)
        status = client.get("/api/v1/simulator/status").json()
    assert status["running"] is True
    assert status["cycles"] >= 2
    assert status["readings"] >= 2

    deadline = time.monotonic() + 10
    readings = client.get("/api/v1/machines/MCH-001/readings").json()
    while not readings and time.monotonic() < deadline:
        time.sleep(0.05)
        readings = client.get("/api/v1/machines/MCH-001/readings").json()
    assert readings
    assert readings[0]["data_source"] == "SIMULATED"
    assert readings[0]["is_synthetic"] is True

    assert client.post("/api/v1/simulator/stop").status_code == 200
    assert client.post("/api/v1/simulator/stop").status_code == 409
    assert client.get("/api/v1/simulator/status").json()["running"] is False


@requires_artifacts
def test_alerts_retrieval_and_patch(client):
    detected = client.post("/api/v1/anomalies/detect", json=EXTREME_CHANNELS)
    assert detected.status_code == 200, detected.text
    assert detected.json()["anomaly_detected"] is True

    alerts = client.get("/api/v1/alerts").json()
    assert len(alerts) == 1
    alert_id = alerts[0]["alert_id"]
    assert alerts[0]["status"] == "OPEN"
    assert alerts[0]["machine_id"] == "MCH-001"
    assert alerts[0]["data_source"] == "SIMULATED"

    single = client.get(f"/api/v1/alerts/{alert_id}")
    assert single.status_code == 200
    patched = client.patch(f"/api/v1/alerts/{alert_id}", json={"status": "ACKNOWLEDGED"})
    assert patched.status_code == 200
    assert patched.json()["status"] == "ACKNOWLEDGED"
    assert client.get("/api/v1/alerts/ALERT-999999").status_code == 404
    assert client.patch("/api/v1/alerts/ALERT-999999", json={"status": "RESOLVED"}).status_code == 404
    assert client.patch(f"/api/v1/alerts/{alert_id}", json={"status": "BOGUS"}).status_code == 422


@requires_artifacts
def test_maintenance_status_keeps_probability_and_anomaly_separate(client):
    client.post("/api/v1/predictions/failure", json={"features": SIX_FEATURES, "provenance": {"machine_id": "MCH-002"}})
    client.post("/api/v1/anomalies/detect", json={**SEVEN_CHANNELS, "machine_id": "MCH-002"})

    status = client.get("/api/v1/machines/MCH-002/maintenance-status")
    assert status.status_code == 200
    payload = status.json()
    assert set(payload) >= {
        "predicted_failure_probability",
        "failure_threshold",
        "latest_anomaly_score",
        "latest_severity",
    }
    assert payload["predicted_failure_probability"] is not None
    assert payload["latest_anomaly_score"] is not None
    assert "probability" in payload["note"]

    overview = client.get("/api/v1/maintenance/overview")
    assert overview.status_code == 200
    assert len(overview.json()["machines"]) == 5


def test_missing_model_artifacts_returns_503(tmp_path, api_database_url):
    settings = Settings(
        model_dir=tmp_path,
        simulator_interval_seconds=0.01,
        telemetry_buffer_size=10,
        database_url=api_database_url,
    )
    with TestClient(create_app(settings)) as client:
        ready = client.get("/api/v1/health/ready").json()
        assert ready["models_loaded"] is False
        assert ready["status"] == "not_ready"
        assert client.post("/api/v1/predictions/failure", json={"features": SIX_FEATURES}).status_code == 503
        assert client.post("/api/v1/anomalies/detect", json=SEVEN_CHANNELS).status_code == 503


def test_corrupt_model_artifact_returns_not_ready_503(tmp_path, api_database_url):
    (tmp_path / "model_metadata.json").write_text("{corrupt", encoding="utf-8")
    settings = Settings(
        model_dir=tmp_path,
        simulator_interval_seconds=0.01,
        telemetry_buffer_size=10,
        database_url=api_database_url,
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/health/ready").json()["models_loaded"] is False
        assert client.post("/api/v1/predictions/failure", json={"features": SIX_FEATURES}).status_code == 503


@requires_artifacts
def test_api_key_auth_enforcement(api_database_url):
    settings = Settings(
        model_dir=MODEL_DIR,
        simulator_interval_seconds=0.01,
        telemetry_buffer_size=10,
        database_url=api_database_url,
        api_key_enabled=True,
        api_key="test-secret-key",
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/machines").status_code == 401
        assert client.get("/api/v1/machines", headers={"X-API-Key": "wrong"}).status_code == 401
        assert client.get("/api/v1/machines", headers={"X-API-Key": "test-secret-key"}).status_code == 200
        assert client.get("/api/v1/health").status_code == 200
