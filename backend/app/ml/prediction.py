"""Failure prediction through saved end-to-end preprocessing/model pipelines."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data_validation import NUMERICAL_FEATURES
from .feature_selection import FEATURE_COLUMNS
from .model_loader import validate_model_pipeline


def prepare_prediction_input(records: pd.DataFrame) -> pd.DataFrame:
    """Validate required raw feature columns and ignore unrelated extra columns."""
    if not isinstance(records, pd.DataFrame):
        raise TypeError("Prediction input must be a pandas DataFrame.")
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


def predict_failure_probability(pipeline, records: pd.DataFrame) -> np.ndarray:
    """Return the probability of Machine failure for each input record."""
    pipeline = validate_model_pipeline(pipeline)
    features = prepare_prediction_input(records)
    probabilities = np.asarray(pipeline.predict_proba(features)[:, 1], dtype=float)
    if probabilities.shape != (len(records),):
        raise ValueError("Prediction output shape does not match input records.")
    return probabilities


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