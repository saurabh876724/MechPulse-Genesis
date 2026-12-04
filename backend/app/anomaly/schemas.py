"""Validated contracts for MechPulse Sentinel anomaly detection."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from app.simulator.schemas import SensorReading

ANOMALY_MODEL_VERSION = "1.0.0"
ANOMALY_FEATURES = (
    "air_temperature_k",
    "process_temperature_k",
    "rotational_speed_rpm",
    "torque_nm",
    "tool_wear_min",
    "pressure_bar",
    "vibration_mm_s",
)
EXCLUDED_ANOMALY_FEATURES = (
    "machine_id",
    "equipment_type",
    "product_type",
    "timestamp",
    "operating_condition",
    "data_source",
    "is_synthetic",
    "session_id",
    "sequence_number",
    "simulator_version",
)


class DetectionStatus(str, Enum):
    NORMAL = "NORMAL"
    ANOMALY = "ANOMALY"


class AnomalySeverity(str, Enum):
    NORMAL = "NORMAL"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


def _clean_text(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Value must not be blank.")
    return cleaned


def _utc_datetime(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime):
        raise ValueError("Expected a datetime or ISO-8601 datetime string.")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime values must include a timezone.")
    return value.astimezone(timezone.utc)


class SeverityThresholds(BaseModel):
    """Per-machine monotone severity thresholds.

    A machine's score at or below ``critical_score`` (or a robust z-score at or
    above ``critical_z``) escalates a detected anomaly to CRITICAL; scores at or
    below ``warning_score`` are WARNING. These are statistical deviations from
    simulated NORMAL baselines, not certified industrial safety limits.
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    warning_score: StrictFloat = Field(le=0)
    critical_score: StrictFloat = Field(le=0)
    critical_z: StrictFloat = Field(gt=0)

    @model_validator(mode="after")
    def validate_monotone_ordering(self):
        if not self.critical_score < self.warning_score <= 0:
            raise ValueError(
                "Severity thresholds must satisfy critical_score < warning_score <= 0."
            )
        return self

    @classmethod
    def from_config(cls, config: "SeverityConfig") -> "SeverityThresholds":
        return cls(
            warning_score=config.warning_score,
            critical_score=config.critical_score,
            critical_z=config.critical_z,
        )


class SeverityConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    warning_score: StrictFloat = Field(default=-0.04, le=0)
    critical_score: StrictFloat = Field(default=-0.15, le=0)
    critical_z: StrictFloat = Field(default=5.0, gt=0)
    affected_z_threshold: StrictFloat = Field(default=3.0, gt=0)
    max_affected_parameters: StrictInt = Field(default=3, ge=1, le=len(ANOMALY_FEATURES))

    @model_validator(mode="after")
    def validate_monotone_ordering(self):
        if not self.critical_score < self.warning_score <= 0:
            raise ValueError(
                "Severity thresholds must satisfy critical_score < warning_score <= 0."
            )
        return self


class AlertConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    cooldown_seconds: StrictFloat = Field(default=300.0, ge=0)


class AnomalyTrainingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    n_estimators: StrictInt = Field(default=200, ge=1)
    max_samples: StrictInt = Field(default=256, ge=2)
    contamination: StrictFloat = Field(default=0.02, gt=0, lt=0.5)
    random_state: StrictInt = Field(default=42, ge=0)
    n_jobs: StrictInt = Field(default=-1)
    cycles: StrictInt = Field(default=800, ge=1)
    evaluation_cycles: StrictInt = Field(default=100, ge=1)
    seed: StrictInt = Field(default=42, ge=0)
    model_version: StrictStr = Field(default=ANOMALY_MODEL_VERSION, min_length=1)
    session_id: StrictStr = Field(default="SENTINEL-TRAINING", min_length=1)
    start_time: datetime = Field(default_factory=lambda: datetime(2026, 11, 30, tzinfo=timezone.utc))
    simulator_version: StrictStr = Field(default="1.0.0", min_length=1)

    @field_validator("n_jobs")
    @classmethod
    def validate_n_jobs(cls, value: int) -> int:
        if value == 0 or value < -1:
            raise ValueError("n_jobs must be -1 or a positive integer.")
        return value

    @field_validator("model_version", "session_id", "simulator_version")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        return _clean_text(value)

    @field_validator("start_time", mode="before")
    @classmethod
    def normalize_start_time(cls, value):
        return _utc_datetime(value)


class FeatureBaseline(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    median: StrictFloat
    mad: StrictFloat = Field(ge=0)
    scale: StrictFloat = Field(gt=0)


class IsolationForestParameters(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    n_estimators: StrictInt = Field(ge=1)
    max_samples: StrictInt = Field(ge=2)
    contamination: StrictFloat = Field(gt=0, lt=0.5)
    random_state: StrictInt = Field(ge=0)
    n_jobs: StrictInt

    @field_validator("n_jobs")
    @classmethod
    def validate_n_jobs(cls, value: int) -> int:
        if value == 0 or value < -1:
            raise ValueError("n_jobs must be -1 or a positive integer.")
        return value


class MachineCalibration(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    sample_count: StrictInt = Field(ge=2)
    anomaly_flag_count: StrictInt = Field(ge=0)
    anomaly_flag_rate: StrictFloat = Field(ge=0, le=1)
    score_min: StrictFloat
    score_p01: StrictFloat
    score_p50: StrictFloat
    score_p99: StrictFloat
    score_max: StrictFloat
    decision_threshold: StrictFloat = 0.0

    @model_validator(mode="after")
    def validate_calibration_statistics(self):
        if self.anomaly_flag_count > self.sample_count:
            raise ValueError("Calibration anomaly count cannot exceed the sample count.")
        expected_rate = self.anomaly_flag_count / self.sample_count
        if abs(self.anomaly_flag_rate - expected_rate) > 1e-12:
            raise ValueError("Calibration anomaly flag rate must match its count and sample size.")
        ordered_scores = (self.score_min, self.score_p01, self.score_p50, self.score_p99, self.score_max)
        if ordered_scores != tuple(sorted(ordered_scores)):
            raise ValueError("Calibration score statistics must be in ascending order.")
        if self.decision_threshold != 0.0:
            raise ValueError("Calibration decision threshold must remain at the zero boundary.")
        return self


class AnomalyModelMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    model_name: Literal["IsolationForest"] = "IsolationForest"
    model_version: StrictStr = Field(min_length=1)
    training_timestamp: datetime
    training_data_source: Literal["SYNTHETIC_SIMULATOR_NORMAL"] = "SYNTHETIC_SIMULATOR_NORMAL"
    training_sample_count: StrictInt = Field(ge=1)
    unique_training_sample_count: StrictInt = Field(ge=1)
    duplicate_records_removed: StrictInt = Field(ge=0)
    input_feature_names: tuple[StrictStr, ...]
    excluded_feature_names: tuple[StrictStr, ...]
    model_scope: Literal["PER_MACHINE"] = "PER_MACHINE"
    machine_ids: tuple[StrictStr, ...] = Field(min_length=1)
    training_samples_per_machine: dict[StrictStr, StrictInt]
    hyperparameters: IsolationForestParameters
    training_configuration: dict[str, object]
    contamination: StrictFloat = Field(gt=0, lt=0.5)
    score_convention: Literal["decision_function"] = "decision_function"
    decision_threshold: StrictFloat = 0.0
    severity_configuration: SeverityConfig
    severity_thresholds_by_machine: dict[StrictStr, SeverityThresholds]
    threshold_basis: StrictStr = Field(default="STATISTICAL_DEVIATION_FROM_SIMULATED_NORMAL")
    is_normal_only_training: StrictBool = True
    baseline_statistics: dict[StrictStr, dict[StrictStr, FeatureBaseline]]
    calibration_data_source: Literal["INDEPENDENT_NORMAL_EVALUATION", "NORMAL_TRAINING"]
    calibration_method: StrictStr = Field(min_length=1)
    max_normal_flag_rate: StrictFloat = Field(gt=0, le=1)
    machine_calibration: dict[StrictStr, MachineCalibration]
    artifact_sha256: StrictStr | None = None
    library_versions: dict[StrictStr, StrictStr]
    configuration_evaluation: list[dict[str, object]] = Field(default_factory=list)
    selection_rationale: StrictStr = Field(min_length=1)

    @field_validator("model_version", "selection_rationale")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        return _clean_text(value)

    @field_validator("calibration_method")
    @classmethod
    def reject_blank_calibration_method(cls, value: str) -> str:
        return _clean_text(value)

    @field_validator("artifact_sha256")
    @classmethod
    def validate_artifact_sha256(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if len(cleaned) != 64 or any(character not in "0123456789abcdef" for character in cleaned):
            raise ValueError("artifact_sha256 must be a 64-character hexadecimal SHA-256 digest.")
        return cleaned

    @field_validator("training_timestamp", mode="before")
    @classmethod
    def normalize_training_timestamp(cls, value):
        return _utc_datetime(value)

    @model_validator(mode="after")
    def validate_feature_and_machine_contracts(self):
        if self.input_feature_names != ANOMALY_FEATURES:
            raise ValueError(f"input_feature_names must match {ANOMALY_FEATURES}.")
        if self.excluded_feature_names != EXCLUDED_ANOMALY_FEATURES:
            raise ValueError("excluded_feature_names must match the documented metadata exclusions.")
        machine_ids = set(self.machine_ids)
        if len(machine_ids) != len(self.machine_ids):
            raise ValueError("machine_ids must not contain duplicates.")
        if set(self.training_samples_per_machine) != machine_ids:
            raise ValueError("Training sample counts must cover exactly the modeled machines.")
        if set(self.baseline_statistics) != machine_ids:
            raise ValueError("Baseline statistics must cover exactly the modeled machines.")
        if set(self.machine_calibration) != machine_ids:
            raise ValueError("Machine calibration must cover exactly the modeled machines.")
        if set(self.severity_thresholds_by_machine) != machine_ids:
            raise ValueError("Severity thresholds must cover exactly the modeled machines.")
        if not self.is_normal_only_training:
            raise ValueError("Sentinel metadata must record NORMAL-only training.")
        if self.threshold_basis != "STATISTICAL_DEVIATION_FROM_SIMULATED_NORMAL":
            raise ValueError("Threshold basis must record simulated-normal statistical deviations.")
        expected_thresholds = SeverityThresholds.from_config(self.severity_configuration)
        for machine_id in self.machine_ids:
            thresholds = self.severity_thresholds_by_machine[machine_id]
            if thresholds.warning_score != expected_thresholds.warning_score:
                raise ValueError(f"Warning threshold mismatch for {machine_id}.")
            if thresholds.critical_score != expected_thresholds.critical_score:
                raise ValueError(f"Critical threshold mismatch for {machine_id}.")
            if thresholds.critical_z != expected_thresholds.critical_z:
                raise ValueError(f"Critical z threshold mismatch for {machine_id}.")
        if self.training_sample_count < self.unique_training_sample_count:
            raise ValueError("Training sample count cannot be below the unique sample count.")
        if sum(self.training_samples_per_machine.values()) != self.unique_training_sample_count:
            raise ValueError("Per-machine sample counts must sum to the unique training count.")
        if self.training_sample_count - self.unique_training_sample_count != self.duplicate_records_removed:
            raise ValueError("Duplicate count must match raw minus unique training samples.")
        if any(
            count < self.hyperparameters.max_samples
            for count in self.training_samples_per_machine.values()
        ):
            raise ValueError("Every machine requires at least max_samples training records.")
        for machine_id in self.machine_ids:
            if set(self.baseline_statistics[machine_id]) != set(ANOMALY_FEATURES):
                raise ValueError(f"Baseline feature schema mismatch for {machine_id}.")
            calibration = self.machine_calibration[machine_id]
            if calibration.anomaly_flag_rate > self.max_normal_flag_rate + 1e-12:
                raise ValueError(f"Machine {machine_id} exceeds the maximum normal flag rate.")
        if not self.library_versions:
            raise ValueError("Library versions must not be empty.")
        if self.hyperparameters.contamination != self.contamination:
            raise ValueError("Contamination metadata values must agree.")
        return self


class AnomalyDetectionResult(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    machine_id: StrictStr = Field(min_length=1)
    timestamp: datetime
    anomaly_detected: StrictBool
    anomaly_score: StrictFloat
    status: DetectionStatus
    severity: AnomalySeverity
    affected_parameters: list[StrictStr] = Field(default_factory=list)
    detection_method: Literal["IsolationForest"] = "IsolationForest"
    model_version: StrictStr = Field(min_length=1)
    score_type: Literal["decision_function"] = "decision_function"
    decision_threshold: StrictFloat = 0.0
    max_abs_z_score: StrictFloat = Field(ge=0)

    @field_validator("machine_id", "model_version")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        return _clean_text(value)

    @field_validator("timestamp", mode="before")
    @classmethod
    def normalize_timestamp(cls, value):
        return _utc_datetime(value)

    @model_validator(mode="after")
    def validate_classification(self):
        expected_status = DetectionStatus.ANOMALY if self.anomaly_detected else DetectionStatus.NORMAL
        if self.status != expected_status:
            raise ValueError("status must agree with anomaly_detected.")
        if self.anomaly_detected != (self.anomaly_score < self.decision_threshold):
            raise ValueError("anomaly_detected must agree with the decision-function threshold.")
        if any(name not in ANOMALY_FEATURES for name in self.affected_parameters):
            raise ValueError("affected_parameters must contain only sensor feature names.")
        return self


class AnomalyRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reading: SensorReading
    result: AnomalyDetectionResult

    @model_validator(mode="after")
    def validate_machine_and_timestamp(self):
        if self.reading.machine_id != self.result.machine_id:
            raise ValueError("Reading and result machine IDs must match.")
        if self.reading.timestamp != self.result.timestamp:
            raise ValueError("Reading and result timestamps must match.")
        return self


class SentinelAlert(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    alert_id: StrictStr = Field(min_length=1)
    machine_id: StrictStr = Field(min_length=1)
    timestamp: datetime
    anomaly_score: StrictFloat
    status: DetectionStatus
    severity: AnomalySeverity
    affected_parameters: list[StrictStr]
    detection_method: Literal["IsolationForest"] = "IsolationForest"
    model_version: StrictStr = Field(min_length=1)
    data_source: Literal["SIMULATED"] = "SIMULATED"
    message: StrictStr = Field(min_length=1)

    @field_validator("timestamp", mode="before")
    @classmethod
    def normalize_timestamp(cls, value):
        return _utc_datetime(value)


class SentinelOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    detection: AnomalyDetectionResult
    alert: SentinelAlert | None = None
