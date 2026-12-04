"""Register non-training manifest fields in the Sentinel metadata file.

This script never retrains or rewrites the Isolation Forest artifact. It only
adds the per-machine severity threshold manifest, the NORMAL-only and
threshold-basis declarations, and the artifact SHA-256 digest to
``backend/trained_models/anomaly_model_metadata.json``.

Run (from the repository root):
    .venv/Scripts/python.exe backend/scripts/register_anomaly_manifest_fields.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.anomaly.model_loader import (
    ANOMALY_METADATA_FILENAME,
    ANOMALY_MODEL_FILENAME,
    compute_anomaly_artifact_sha256,
)
from app.anomaly.schemas import AnomalyModelMetadata, SeverityConfig, SeverityThresholds

MODEL_DIR = BACKEND_DIR / "trained_models"


def register_manifest_fields() -> dict:
    metadata_path = MODEL_DIR / ANOMALY_METADATA_FILENAME
    model_path = MODEL_DIR / ANOMALY_MODEL_FILENAME
    if not metadata_path.is_file():
        raise FileNotFoundError(f"Sentinel metadata not found: {metadata_path}")
    if not model_path.is_file():
        raise FileNotFoundError(f"Sentinel artifact not found: {model_path}")

    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    severity = SeverityConfig.model_validate(payload["severity_configuration"])
    thresholds = SeverityThresholds.from_config(severity).model_dump(mode="json")
    payload["severity_thresholds_by_machine"] = {
        machine_id: thresholds for machine_id in payload["machine_ids"]
    }
    payload["is_normal_only_training"] = True
    payload["threshold_basis"] = "STATISTICAL_DEVIATION_FROM_SIMULATED_NORMAL"
    payload["artifact_sha256"] = compute_anomaly_artifact_sha256(model_path)

    metadata = AnomalyModelMetadata.model_validate(payload)
    metadata_path.write_text(
        json.dumps(metadata.model_dump(mode="json"), indent=2, allow_nan=False),
        encoding="utf-8",
    )
    return {
        "artifact_sha256": metadata.artifact_sha256,
        "machines": list(metadata.machine_ids),
        "severity_thresholds": thresholds,
    }


if __name__ == "__main__":
    print(json.dumps(register_manifest_fields(), indent=2))
