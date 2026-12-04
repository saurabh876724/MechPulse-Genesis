"""Register non-training manifest fields (artifact SHA-256) in model metadata.

This script never retrains or rewrites model artifacts. It only hashes the
existing joblib files and records ``artifact_sha256`` (and the explicit
``positive_class_label``) in ``backend/trained_models/model_metadata.json``.

Run (from the repository root):
    .venv/Scripts/python.exe backend/scripts/register_artifact_checksums.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.inference_schemas import POSITIVE_CLASS_LABEL
from app.ml.model_loader import MODEL_METADATA_FILENAME, TRUSTED_MODEL_DIR, compute_file_sha256

REPOSITORY_ROOT = BACKEND_DIR.parent


def register_manifest_fields() -> dict:
    metadata_path = TRUSTED_MODEL_DIR / MODEL_METADATA_FILENAME
    if not metadata_path.is_file():
        raise FileNotFoundError(f"Model metadata not found: {metadata_path}")
    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    for model_name, entry in payload["models"].items():
        artifact_path = REPOSITORY_ROOT / entry["artifact"]
        if not artifact_path.is_file():
            raise FileNotFoundError(f"Model artifact not found: {artifact_path}")
        entry["artifact_sha256"] = compute_file_sha256(artifact_path)
        entry["positive_class_label"] = POSITIVE_CLASS_LABEL
    metadata_path.write_text(json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8")
    return {name: entry["artifact_sha256"] for name, entry in payload["models"].items()}


if __name__ == "__main__":
    for model_name, digest in register_manifest_fields().items():
        print(f"{model_name}: {digest}")
