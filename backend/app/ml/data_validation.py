"""Schema validation and loading for the AI4I 2020 dataset."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

TARGET_COLUMN = "Machine failure"
CATEGORICAL_FEATURES = ("Type",)
NUMERICAL_FEATURES = (
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
)
FAILURE_MODE_COLUMNS = ("TWF", "HDF", "PWF", "OSF", "RNF")
IDENTIFIER_COLUMNS = ("UDI", "Product ID")
# UCI metadata names the unit identifier UID; the distributed CSV uses UDI.
IDENTIFIER_ALIASES = ("UID",)
EXPECTED_COLUMNS = (
    "UDI",
    "Product ID",
    "Type",
    *NUMERICAL_FEATURES,
    TARGET_COLUMN,
    *FAILURE_MODE_COLUMNS,
)
ALLOWED_TYPES = ("L", "M", "H")


def validate_schema(frame: pd.DataFrame) -> None:
    """Raise ValueError when required columns, domains, or missingness checks fail."""
    if not isinstance(frame, pd.DataFrame):
        raise ValueError("Expected a pandas DataFrame.")

    missing_columns = [column for column in EXPECTED_COLUMNS if column not in frame.columns]
    if missing_columns:
        raise ValueError(f"Missing required columns: {missing_columns}")

    required = list(EXPECTED_COLUMNS)
    if frame[required].isna().any().any():
        raise ValueError("Required columns contain missing values.")

    for column in (TARGET_COLUMN, *FAILURE_MODE_COLUMNS):
        if not frame[column].isin([0, 1]).all():
            raise ValueError(f"Column {column!r} must contain only binary 0/1 values.")

    if not frame["Type"].isin(ALLOWED_TYPES).all():
        raise ValueError(f"Column 'Type' must contain only {ALLOWED_TYPES}.")

    for column in NUMERICAL_FEATURES:
        values = pd.to_numeric(frame[column], errors="coerce").to_numpy(dtype=float)
        if not np.isfinite(values).all():
            raise ValueError(f"Column {column!r} must contain finite numeric values.")

    for column in ("Air temperature [K]", "Process temperature [K]", "Rotational speed [rpm]", "Torque [Nm]"):
        if not (frame[column] > 0).all():
            raise ValueError(f"Column {column!r} must be strictly positive.")

    if not (frame["Tool wear [min]"] >= 0).all():
        raise ValueError("Column 'Tool wear [min]' must be non-negative.")


def load_dataset(path: str | Path) -> pd.DataFrame:
    """Load the original CSV and validate its schema without modifying records."""
    dataset_path = Path(path)
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Dataset not found: {dataset_path}")
    frame = pd.read_csv(dataset_path)
    validate_schema(frame)
    return frame