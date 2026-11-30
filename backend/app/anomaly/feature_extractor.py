"""Strict seven-channel feature extraction for anomaly detection."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

from app.simulator.schemas import SensorReading

from .schemas import ANOMALY_FEATURES

POSITIVE_FEATURES = (
    "air_temperature_k",
    "process_temperature_k",
    "rotational_speed_rpm",
    "torque_nm",
)
NON_NEGATIVE_FEATURES = ("tool_wear_min", "pressure_bar", "vibration_mm_s")


def validate_feature_schema(columns: Iterable[str]) -> tuple[str, ...]:
    names = tuple(columns)
    if names != ANOMALY_FEATURES:
        raise ValueError(f"Anomaly feature schema must be exactly {ANOMALY_FEATURES}.")
    return names


def reading_features(reading: SensorReading) -> dict[str, float]:
    if not isinstance(reading, SensorReading):
        raise TypeError("Expected a validated SensorReading instance.")
    return {name: float(getattr(reading, name)) for name in ANOMALY_FEATURES}


def _validate_frame(frame: pd.DataFrame) -> pd.DataFrame:
    missing = [name for name in ANOMALY_FEATURES if name not in frame.columns]
    if missing:
        raise ValueError(f"Missing required anomaly features: {missing}")
    if frame.empty:
        raise ValueError("Anomaly feature input must not be empty.")

    features = frame.loc[:, list(ANOMALY_FEATURES)].copy()
    for name in ANOMALY_FEATURES:
        if features[name].map(lambda value: isinstance(value, (bool, np.bool_))).any():
            raise ValueError(f"Feature {name!r} must be numeric, not boolean.")
        numeric = pd.to_numeric(features[name], errors="coerce")
        if numeric.isna().any():
            raise ValueError(f"Feature {name!r} contains missing or non-numeric values.")
        if np.iscomplexobj(numeric.to_numpy()):
            raise ValueError(f"Feature {name!r} must contain real numeric values.")
        values = numeric.to_numpy(dtype=float)
        if not np.isfinite(values).all():
            raise ValueError(f"Feature {name!r} must contain finite numeric values.")
        if name in POSITIVE_FEATURES and (values <= 0).any():
            raise ValueError(f"Feature {name!r} must be strictly positive.")
        if name in NON_NEGATIVE_FEATURES and (values < 0).any():
            raise ValueError(f"Feature {name!r} must be non-negative.")
        features[name] = numeric.astype(float)
    return features


def extract_feature_frame(
    readings: SensorReading | Iterable[SensorReading] | pd.DataFrame,
) -> pd.DataFrame:
    if isinstance(readings, pd.DataFrame):
        return _validate_frame(readings)
    if isinstance(readings, SensorReading):
        records = [readings]
    else:
        if isinstance(readings, (str, bytes)):
            raise TypeError("Readings must be SensorReading instances, not text.")
        records = list(readings)
    if not records:
        raise ValueError("At least one sensor reading is required.")
    if not all(isinstance(reading, SensorReading) for reading in records):
        raise TypeError("Every reading must be a validated SensorReading instance.")
    return pd.DataFrame([reading_features(reading) for reading in records], columns=ANOMALY_FEATURES)


def extract_feature_matrix(
    readings: SensorReading | Iterable[SensorReading] | pd.DataFrame,
) -> np.ndarray:
    return extract_feature_frame(readings).to_numpy(dtype=float)
