"""Failure prediction through saved end-to-end preprocessing/model pipelines.

Two entry points are provided:

- ``predict_failure`` works on a bare pipeline with an explicit threshold.
- ``predict_failure_from_bundle`` uses a validated ``ModelBundle`` so the
  decision threshold and model version always come from verified metadata,
  the positive class column is resolved from ``classes_``, and simulator
  provenance is passed through to the output.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data_validation import NUMERICAL_FEATURES
from .feature_selection import FEATURE_COLUMNS
from .model_loader import ModelBundle, positive_class_index, validate_model_pipeline
from .inference_schemas import FailurePredictionFeatures, PredictionProvenance


def prepare_prediction_input(records: pd.DataFrame) -> pd.DataFrame:
    """Validate required raw feature columns and ignore unrelated extra columns."""
    if not isinstance(records, pd.DataFrame):
        raise TypeError("Prediction input must be a pandas DataFrame.")
    duplicate_columns = records.columns[records.columns.duplicated()].unique().tolist()
    if duplicate_columns:
        raise ValueError(f"Prediction input contains duplicate columns: {duplicate_columns}")
    missing = [column for column in FEATURE_COLUMNS if column not in records.columns]
    if missing:
        raise ValueError(f"Missing required prediction columns: {missing}")
    features = records[list(FEATURE_COLUMNS)].copy()
    for column in NUMERICAL_FEATURES:
        original_missing = features[column].isna()
        numeric = pd.to_numeric(features[column], errors="coerce")
        if (numeric.isna() & ~original_missing).any():
            raise ValueError(f"Column {column!r} must contain finite numeric values.")
        present = numeric.dropna()
        if not np.isfinite(present.to_numpy(dtype=float)).all():
            raise ValueError(f"Column {column!r} must contain finite numeric values.")
        if column == "Tool wear [min]":
            if (present < 0).any():
                raise ValueError("Column 'Tool wear [min]' must be non-negative.")
        elif (present <= 0).any():
            raise ValueError(f"Column {column!r} must be strictly positive.")
        features[column] = numeric
    return features


def validate_feature_records(records) -> pd.DataFrame:
    """Validate records against the strict six-feature contract with extra fields forbidden."""
    if isinstance(records, pd.DataFrame):
        extra = [column for column in records.columns if column not in FEATURE_COLUMNS]
        if extra:
            raise ValueError(f"Unexpected prediction columns are not allowed: {extra}")
        prepared = prepare_prediction_input(records)
        for row in prepared.to_dict(orient="records"):
            FailurePredictionFeatures.model_validate(row)
        return prepared
    if isinstance(records, dict):
        records = [records]
    if not isinstance(records, list):
        raise TypeError("Prediction input must be a DataFrame, dict, or list of dicts.")
    validated = [FailurePredictionFeatures.model_validate(record) for record in records]
    return pd.DataFrame([item.to_frame_row() for item in validated], columns=list(FEATURE_COLUMNS))


def _validate_probabilities(probabilities: np.ndarray, expected_rows: int) -> np.ndarray:
    if probabilities.shape != (expected_rows,):
        raise ValueError("Prediction output shape does not match input records.")
    if not np.isfinite(probabilities).all() or ((probabilities < 0) | (probabilities > 1)).any():
        raise ValueError("Classifier returned invalid failure probabilities.")
    return probabilities


def _failure_probabilities(pipeline, features: pd.DataFrame) -> np.ndarray:
    index = positive_class_index(pipeline)
    raw = np.asarray(pipeline.predict_proba(features), dtype=float)
    if raw.ndim != 2 or index >= raw.shape[1]:
        raise ValueError("Classifier probability output does not expose the positive class column.")
    return _validate_probabilities(raw[:, index], len(features))


def predict_failure_probability(pipeline, records: pd.DataFrame) -> np.ndarray:
    """Return the probability of Machine failure for each input record."""
    pipeline = validate_model_pipeline(pipeline)
    features = prepare_prediction_input(records)
    return _failure_probabilities(pipeline, features)


def predict_failure(
    pipeline,
    records: pd.DataFrame,
    threshold: float = 0.5,
) -> pd.DataFrame:
    """Return probabilities and binary failure predictions at the supplied threshold."""
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("Threshold must be between 0 and 1.")
    probabilities = predict_failure_probability(pipeline, records)
    return pd.DataFrame(
        {
            "failure_probability": probabilities,
            "prediction": (probabilities >= threshold).astype(int),
            "threshold": float(threshold),
        }
    )


def predict_failure_from_bundle(
    bundle: ModelBundle,
    records,
    provenance: PredictionProvenance | dict | None = None,
) -> pd.DataFrame:
    """Predict using the bundle's validated metadata threshold, version, and class mapping."""
    if not isinstance(bundle, ModelBundle):
        raise TypeError("bundle must be a ModelBundle loaded through load_model_bundle.")
    features = validate_feature_records(records)
    probabilities = _failure_probabilities(bundle.pipeline, features)
    threshold = bundle.decision_threshold
    output = pd.DataFrame(
        {
            "failure_probability": probabilities,
            "prediction": (probabilities >= threshold).astype(int),
            "decision_threshold": float(threshold),
            "model_version": bundle.model_version,
        }
    )
    if provenance is not None:
        if isinstance(provenance, dict):
            provenance = PredictionProvenance.model_validate(provenance)
        elif not isinstance(provenance, PredictionProvenance):
            raise TypeError("provenance must be a PredictionProvenance or dict.")
        if len(output) != 1:
            raise ValueError("Provenance passthrough requires exactly one prediction record.")
        output["machine_id"] = provenance.machine_id
        output["data_source"] = provenance.data_source
        output["is_synthetic"] = provenance.is_synthetic
        output["recorded_at_utc"] = provenance.recorded_at_utc
    return output
