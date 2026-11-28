"""Leakage-safe feature selection for the AI4I 2020 primary failure target."""

from __future__ import annotations

import pandas as pd

from .data_validation import (
    CATEGORICAL_FEATURES,
    FAILURE_MODE_COLUMNS,
    IDENTIFIER_ALIASES,
    IDENTIFIER_COLUMNS,
    NUMERICAL_FEATURES,
    TARGET_COLUMN,
)

FEATURE_COLUMNS = (*CATEGORICAL_FEATURES, *NUMERICAL_FEATURES)
EXCLUDED_COLUMNS = (
    *IDENTIFIER_COLUMNS,
    *IDENTIFIER_ALIASES,
    *FAILURE_MODE_COLUMNS,
    TARGET_COLUMN,
)


def get_feature_columns(frame: pd.DataFrame) -> list[str]:
    """Return predictive feature columns present in the frame, in pipeline order."""
    return [column for column in FEATURE_COLUMNS if column in frame.columns]


def split_features_target(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Separate predictive features from the primary target.

    Identifiers and failure-mode labels are never returned as predictive features.
    Failure-mode labels remain available through get_failure_mode_frame for
    exploratory analysis only.
    """
    missing = [column for column in (*FEATURE_COLUMNS, TARGET_COLUMN) if column not in frame.columns]
    if missing:
        raise ValueError(f"Missing feature/target columns: {missing}")
    features = frame[list(FEATURE_COLUMNS)].copy()
    target = frame[TARGET_COLUMN].copy()
    return features, target


def get_failure_mode_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Return failure-mode labels for exploratory analysis, not model features."""
    missing = [column for column in FAILURE_MODE_COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError(f"Missing failure-mode columns: {missing}")
    return frame[list(FAILURE_MODE_COLUMNS)].copy()