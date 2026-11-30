"""Validated data contracts for the virtual industrial machine simulator."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StrictStr, field_validator

from app.ml.feature_selection import FEATURE_COLUMNS

SIMULATOR_VERSION = "1.0.0"


class OperatingCondition(str, Enum):
    NORMAL = "NORMAL"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class SimulationStatus(str, Enum):
    STOPPED = "STOPPED"
    RUNNING = "RUNNING"
    ERROR = "ERROR"


def _clean_text(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Value must not be blank.")
    return cleaned


def _utc_datetime(value):
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime):
        raise ValueError("Expected a datetime or ISO-8601 datetime string.")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime values must include a timezone.")
    return value.astimezone(timezone.utc)


class MachineConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    machine_id: StrictStr = Field(min_length=1)
    equipment_type: StrictStr = Field(min_length=1)
    product_type: Literal["L", "M", "H"]
    initial_condition: OperatingCondition = OperatingCondition.NORMAL

    @field_validator("machine_id", "equipment_type")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        return _clean_text(value)


class SensorSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    noise_scale: StrictFloat = Field(default=1.0, gt=0)
    warning_ramp_ticks: StrictInt = Field(default=5, ge=1)
    critical_ramp_ticks: StrictInt = Field(default=3, ge=1)


class SensorReading(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    machine_id: StrictStr = Field(min_length=1)
    equipment_type: StrictStr = Field(min_length=1)
    product_type: Literal["L", "M", "H"]
    timestamp: datetime
    air_temperature_k: StrictFloat = Field(gt=0)
    process_temperature_k: StrictFloat = Field(gt=0)
    rotational_speed_rpm: StrictFloat = Field(gt=0)
    torque_nm: StrictFloat = Field(gt=0)
    tool_wear_min: StrictFloat = Field(ge=0)
    pressure_bar: StrictFloat = Field(ge=0)
    vibration_mm_s: StrictFloat = Field(ge=0)
    operating_condition: OperatingCondition
    data_source: Literal["SIMULATED"] = "SIMULATED"
    is_synthetic: Literal[True] = True
    session_id: StrictStr = Field(min_length=1)
    sequence_number: StrictInt = Field(ge=1)
    simulator_version: StrictStr = Field(min_length=1)

    @field_validator("machine_id", "equipment_type", "session_id", "simulator_version")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        return _clean_text(value)

    @field_validator("timestamp", mode="before")
    @classmethod
    def normalize_timestamp(cls, value):
        return _utc_datetime(value)

    def to_model_features(self) -> dict[str, float | str]:
        """Return only the exact six features expected by the AI4I models."""
        values: dict[str, float | str] = {
            "Type": self.product_type,
            "Air temperature [K]": self.air_temperature_k,
            "Process temperature [K]": self.process_temperature_k,
            "Rotational speed [rpm]": self.rotational_speed_rpm,
            "Torque [Nm]": self.torque_nm,
            "Tool wear [min]": self.tool_wear_min,
        }
        return {column: values[column] for column in FEATURE_COLUMNS}


class SimulationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    interval_seconds: StrictFloat = Field(default=1.0, gt=0)
    duration_seconds: StrictFloat | None = Field(default=5.0, gt=0)
    max_cycles: StrictInt | None = Field(default=None, ge=1)
    seed: StrictInt = Field(default=42, ge=0)
    session_id: StrictStr | None = Field(default=None, min_length=1)
    start_time: datetime | None = None
    simulator_version: StrictStr = Field(default=SIMULATOR_VERSION, min_length=1)

    @field_validator("session_id", "simulator_version")
    @classmethod
    def reject_blank_text(cls, value: str | None) -> str | None:
        return None if value is None else _clean_text(value)

    @field_validator("start_time", mode="before")
    @classmethod
    def normalize_start_time(cls, value):
        return _utc_datetime(value)


class SimulationCycle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: StrictStr
    cycle_number: StrictInt = Field(ge=1)
    timestamp: datetime
    readings: list[SensorReading]
    errors: dict[str, str]

    @field_validator("session_id")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        return _clean_text(value)

    @field_validator("timestamp", mode="before")
    @classmethod
    def normalize_timestamp(cls, value):
        return _utc_datetime(value)
