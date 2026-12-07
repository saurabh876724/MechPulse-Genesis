"""Strict request/response schemas for the /api/v1 routers."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, StrictStr, field_validator, model_validator

from app.ml.inference_schemas import FailurePredictionFeatures, PredictionProvenance

ANOMALY_FEATURE_FIELDS = (
    "air_temperature_k",
    "process_temperature_k",
    "rotational_speed_rpm",
    "torque_nm",
    "tool_wear_min",
    "pressure_bar",
    "vibration_mm_s",
)


class FailurePredictionRequest(BaseModel):
    """Exactly six AI4I features plus optional provenance (extra fields forbidden)."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    features: FailurePredictionFeatures
    provenance: PredictionProvenance | None = None


class AnomalyDetectionRequest(BaseModel):
    """Exactly seven Sentinel channels for one machine reading (extra fields forbidden)."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    machine_id: StrictStr = Field(min_length=1)
    timestamp: datetime
    air_temperature_k: StrictFloat = Field(gt=0)
    process_temperature_k: StrictFloat = Field(gt=0)
    rotational_speed_rpm: StrictFloat = Field(gt=0)
    torque_nm: StrictFloat = Field(gt=0)
    tool_wear_min: StrictFloat = Field(ge=0)
    pressure_bar: StrictFloat = Field(ge=0)
    vibration_mm_s: StrictFloat = Field(ge=0)

    @field_validator("timestamp", mode="before")
    @classmethod
    def normalize_timestamp(cls, value):
        if isinstance(value, str):
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if not isinstance(value, datetime) or value.tzinfo is None:
            raise ValueError("timestamp must be a timezone-aware datetime.")
        return value


class FailurePredictionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    failure_probability: StrictFloat = Field(ge=0, le=1)
    prediction: StrictInt
    decision_threshold: StrictFloat = Field(gt=0, lt=1)
    model_version: StrictStr
    model_name: StrictStr
    machine_id: StrictStr | None = None
    data_source: Literal["SIMULATED"] | None = None
    is_synthetic: StrictBool | None = None
    recorded_at_utc: datetime | None = None


class AnomalyDetectionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    machine_id: StrictStr
    timestamp: datetime
    anomaly_detected: StrictBool
    anomaly_score: StrictFloat
    score_type: Literal["decision_function"] = "decision_function"
    status: StrictStr
    severity: StrictStr
    affected_parameters: list[StrictStr]
    decision_threshold: StrictFloat = 0.0
    max_abs_z_score: StrictFloat = Field(ge=0)
    model_version: StrictStr
    data_source: Literal["SIMULATED"] = "SIMULATED"
    is_synthetic: Literal[True] = True


class MachineInfo(BaseModel):
    machine_id: StrictStr
    equipment_type: StrictStr
    product_type: Literal["L", "M", "H"]
    operating_condition: StrictStr
    status: StrictStr


class ReadingRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    machine_id: StrictStr
    timestamp: datetime
    operating_condition: StrictStr
    sequence_number: StrictInt
    data_source: Literal["SIMULATED"]
    is_synthetic: Literal[True]
    sensors: dict[StrictStr, StrictFloat]


class SimulatorStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interval_seconds: StrictFloat | None = Field(default=None, gt=0)
    seed: StrictInt | None = Field(default=None, ge=0)
    mixed: StrictBool = False


class SimulatorStatusResponse(BaseModel):
    running: StrictBool
    cycles: StrictInt
    readings: StrictInt
    started_at: StrictStr | None
    interval_seconds: StrictFloat
    last_error: StrictStr | None


class AlertStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ACKNOWLEDGED", "RESOLVED"]

    @model_validator(mode="after")
    def validate_status(self):
        return self


class AlertView(BaseModel):
    alert_id: StrictStr
    machine_id: StrictStr
    timestamp: datetime
    anomaly_score: StrictFloat
    severity: StrictStr
    status: StrictStr
    affected_parameters: list[StrictStr]
    model_version: StrictStr
    data_source: Literal["SIMULATED"]
    message: StrictStr


class MaintenanceStatus(BaseModel):
    machine_id: StrictStr
    predicted_failure_probability: StrictFloat | None
    failure_threshold: StrictFloat | None
    failure_prediction: StrictInt | None
    latest_anomaly_score: StrictFloat | None
    latest_severity: StrictStr | None
    latest_anomaly_detected: StrictBool | None
    open_alerts: StrictInt
    note: str = "Failure probability and anomaly score are separate signals and are not interchangeable."


class MaintenanceOverview(BaseModel):
    machines: list[MaintenanceStatus]
    total_open_alerts: StrictInt


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: StrictStr


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    models_loaded: StrictBool
    simulator_running: StrictBool
    database_connected: StrictBool = False


class ErrorResponse(BaseModel):
    error: StrictStr
    message: StrictStr
    request_id: StrictStr
