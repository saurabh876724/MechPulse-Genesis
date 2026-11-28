"""Prepare the AI4I 2020 dataset for future tree-based models without training.

Runs schema validation, leakage-safe feature selection, stratified splitting,
training-only preprocessing fit, artifact serialization, and distribution checks.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from importlib.metadata import version
from pathlib import Path

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.ml.data_validation import EXPECTED_COLUMNS, load_dataset
from app.ml.feature_selection import EXCLUDED_COLUMNS, FEATURE_COLUMNS
from app.ml.preprocessing import (
    RANDOM_STATE,
    TEST_SIZE,
    compute_training_class_weights,
    fit_preprocessor,
    save_preprocessor,
    stratified_split,
    transform_features,
)


def class_summary(target) -> dict:
    counts = target.value_counts().sort_index()
    total = int(len(target))
    normal = int(counts.get(0, 0))
    failure = int(counts.get(1, 0))
    return {
        "total": total,
        "normal": normal,
        "failure": failure,
        "normal_percent": round(normal / total * 100, 4),
        "failure_percent": round(failure / total * 100, 4),
        "normal_to_failure_ratio": round(normal / failure, 4) if failure else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-path",
        type=Path,
        default=PROJECT_ROOT / "backend" / "data" / "raw" / "ai4i2020.csv",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "backend" / "data" / "processed",
    )
    parser.add_argument("--test-size", type=float, default=TEST_SIZE)
    parser.add_argument("--random-state", type=int, default=RANDOM_STATE)
    arguments = parser.parse_args()

    frame = load_dataset(arguments.data_path)
    (
        training_features,
        testing_features,
        training_target,
        testing_target,
        train_indices,
        test_indices,
    ) = stratified_split(frame, arguments.test_size, arguments.random_state)

    if set(train_indices).intersection(test_indices):
        raise RuntimeError("Train/test index overlap detected.")
    if len(train_indices) + len(test_indices) != len(frame):
        raise RuntimeError("Train/test indices do not cover the dataset.")

    preprocessor = fit_preprocessor(training_features)
    training_matrix = transform_features(preprocessor, training_features)
    testing_matrix = transform_features(preprocessor, testing_features)

    if not np.isfinite(training_matrix).all() or not np.isfinite(testing_matrix).all():
        raise RuntimeError("Processed matrices contain non-finite values.")

    output_dir = arguments.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    preprocessor_path = save_preprocessor(preprocessor, output_dir / "preprocessor.joblib")
    indices_path = output_dir / "split_indices.npz"
    np.savez(indices_path, train_indices=train_indices, test_indices=test_indices)

    metadata = {
        "dataset_path": str(arguments.data_path),
        "dataset_sha256": hashlib.sha256(arguments.data_path.read_bytes()).hexdigest(),
        "dataset_rows": int(len(frame)),
        "dataset_columns": int(frame.shape[1]),
        "expected_columns": list(EXPECTED_COLUMNS),
        "selected_features": list(FEATURE_COLUMNS),
        "excluded_columns": list(EXCLUDED_COLUMNS),
        "target_column": "Machine failure",
        "random_state": arguments.random_state,
        "test_size": arguments.test_size,
        "train_rows": int(len(training_features)),
        "test_rows": int(len(testing_features)),
        "train_class_distribution": class_summary(training_target),
        "test_class_distribution": class_summary(testing_target),
        "full_class_distribution": class_summary(frame["Machine failure"]),
        "training_class_weights": compute_training_class_weights(training_target),
        "processed_train_shape": list(training_matrix.shape),
        "processed_test_shape": list(testing_matrix.shape),
        "processed_feature_names": preprocessor.get_feature_names_out().tolist(),
        "artifacts": {
            "preprocessor": str(preprocessor_path),
            "split_indices": str(indices_path),
        },
        "versions": {
            "scikit-learn": version("scikit-learn"),
            "joblib": version("joblib"),
            "numpy": version("numpy"),
            "pandas": version("pandas"),
        },
    }
    metadata_path = output_dir / "preprocessing_metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    print(f"Dataset: {arguments.data_path}")
    print(f"Rows: {len(frame):,}; columns: {frame.shape[1]}")
    print(f"Train rows: {len(training_features):,}; test rows: {len(testing_features):,}")
    print(f"Train distribution: {metadata['train_class_distribution']}")
    print(f"Test distribution: {metadata['test_class_distribution']}")
    print(f"Processed train shape: {training_matrix.shape}")
    print(f"Processed test shape: {testing_matrix.shape}")
    print(f"Saved preprocessor: {preprocessor_path}")
    print(f"Saved metadata: {metadata_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())