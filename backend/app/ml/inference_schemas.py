"""Strict inference contracts for the supervised failure-prediction models.

The six AI4I features are validated with ``extra="forbid"`` so that sensor
channels outside the trained schema (pressure, vibration), or any other
unexpected field, are rejected instead of silently ignored. Simulator
provenance is carried separately and never enters the feature vector.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StrictStr, field_validator

from .data_validation import TARGET_COLUMN
from .feature_selection import FEATURE_COLUMNS

POSITIVE_CLASS_LABEL = 1


class FailurePredictionFeatures(BaseModel):
    """Exactly the six raw AI4I features, in pipeline order."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, populate_by_name=True)

    type: Literal["L", "M", "H"] = Field(alias="Type")
    air_temperature_k: StrictFloat = Field(alias="Air temperature [K]", gt=0)
    process_temperature_k: StrictFloat = Field(alias="Process temperature [K]", gt=0)
    rotational_speed_rpm: StrictFloat = Field(alias="Rotational speed [rpm]", gt=0)
    torque_nm: StrictFloat = Field(alias="Torque [Nm]", gt=0)
    tool_wear_min: StrictFloat = Field(alias="Tool wear [min]", ge=0)

    def to_frame_row(self) -> dict[str, float | str]:
        values = self.model_dump(by_alias=True)
        return {column: values[column] for column in FEATURE_COLUMNS}


class PredictionProvenance(BaseModel):
    """Simulator provenance passed through to prediction outputs, never to the model."""

    model_config = ConfigDict(extra="forbid")

    machine_id: StrictStr | None = Field(default=None, min_length=1)
    data_source: Literal["SIMULATED"] | None = None
    is_synthetic: bool | None = None
    recorded_at_utc: datetime | None = None

    @field_validator("recorded_at_utc", mode="before")
    @classmethod
    def normalize_recorded_at(cls, value):
        if value is None:
            return None
        if isinstance(value, str):
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if not isinstance(value, datetime):
            raise ValueError("Expected a datetime or ISO-8601 datetime string.")
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("recorded_at_utc must include a timezone.")
        return value.astimezone(timezone.utc)


class ModelArtifactMetadata(BaseModel):
    """Validated per-model metadata required before an artifact may be loaded."""

    model_config = ConfigDict(extra="ignore")

    model_name: StrictStr = Field(min_length=1)
    model_version: StrictStr = Field(min_length=1)
    feature_names: list[str]
    target: StrictStr
    positive_class_label: StrictInt
    decision_threshold: StrictFloat = Field(gt=0, lt=1)
    artifact_sha256: StrictStr

    @field_validator("feature_names")
    @classmethod
    def exact_feature_contract(cls, value: list[str]) -> list[str]:
        if tuple(value) != FEATURE_COLUMNS:
            raise ValueError(
                f"feature_names must match the exact six AI4I features in order: {list(FEATURE_COLUMNS)}"
            )
        return value

    @field_validator("target")
    @classmethod
    def exact_target(cls, value: str) -> str:
        if value != TARGET_COLUMN:
            raise ValueError(f"target must be {TARGET_COLUMN!r}.")
        return value

    @field_validator("positive_class_label")
    @classmethod
    def positive_label_is_one(cls, value: int) -> int:
        if value != POSITIVE_CLASS_LABEL:
            raise ValueError("positive_class_label must be 1.")
        return value

    @field_validator("artifact_sha256")
    @classmethod
    def lowercase_sha256(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if len(cleaned) != 64 or any(character not in "0123456789abcdef" for character in cleaned):
            raise ValueError("artifact_sha256 must be a 64-character hexadecimal SHA-256 digest.")
        return cleaned
