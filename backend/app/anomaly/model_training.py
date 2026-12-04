"""Normal-only synthetic training and configuration evaluation for Sentinel."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline

from app.simulator.registry import create_default_registry
from app.simulator.schemas import OperatingCondition, SensorReading, SimulationConfig
from app.simulator.simulator import SimulationEngine

from .feature_extractor import reading_features
from .schemas import (
    ANOMALY_FEATURES,
    EXCLUDED_ANOMALY_FEATURES,
    AnomalyModelMetadata,
    AnomalyTrainingConfig,
    FeatureBaseline,
    IsolationForestParameters,
    MachineCalibration,
    SeverityConfig,
    SeverityThresholds,
)


@dataclass(frozen=True)
class ConfigurationEvaluation:
    config: AnomalyTrainingConfig
    normal_flag_rate: float
    warning_flag_rate: float
    critical_flag_rate: float
    normal_flag_rate_by_machine: dict[str, float]
    utility_score: float
    fit_seconds: float

    def as_dict(self) -> dict[str, object]:
        return {
            "n_estimators": self.config.n_estimators,
            "max_samples": self.config.max_samples,
            "contamination": self.config.contamination,
            "random_state": self.config.random_state,
            "n_jobs": self.config.n_jobs,
            "normal_flag_rate": self.normal_flag_rate,
            "warning_scenario_flag_rate": self.warning_flag_rate,
            "critical_scenario_flag_rate": self.critical_flag_rate,
            "normal_flag_rate_by_machine": self.normal_flag_rate_by_machine,
            "utility_score": self.utility_score,
            "fit_seconds": self.fit_seconds,
        }


def generate_condition_readings(
    condition: OperatingCondition | str,
    cycles: int,
    seed: int,
    session_id: str,
    start_time: datetime,
    simulator_version: str = "1.0.0",
) -> list[SensorReading]:
    condition = OperatingCondition(condition)
    if cycles < 1:
        raise ValueError("cycles must be at least 1.")
    registry = create_default_registry(seed=seed)
    config = SimulationConfig(
        interval_seconds=1.0,
        duration_seconds=None,
        max_cycles=cycles,
        seed=seed,
        session_id=session_id,
        start_time=start_time,
        simulator_version=simulator_version,
    )
    engine = SimulationEngine(registry, config)
    if condition != OperatingCondition.NORMAL:
        for machine in registry.list_machines():
            engine.set_condition(machine.machine_id, condition)
    engine.start()
    try:
        for _ in range(cycles):
            engine.generate_cycle()
    finally:
        engine.stop()
    return engine.all_readings()


def _readings_frame(readings: list[SensorReading]) -> pd.DataFrame:
    if not readings:
        raise ValueError("At least one sensor reading is required.")
    if not all(isinstance(reading, SensorReading) for reading in readings):
        raise TypeError("Training and evaluation inputs must contain SensorReading instances.")
    rows = []
    for reading in readings:
        rows.append({"machine_id": reading.machine_id, **reading_features(reading)})
    return pd.DataFrame(rows, columns=["machine_id", *ANOMALY_FEATURES])


def prepare_normal_training_frame(readings: list[SensorReading]) -> tuple[pd.DataFrame, int]:
    frame = _readings_frame(readings)
    if any(reading.operating_condition != OperatingCondition.NORMAL for reading in readings):
        raise ValueError("Isolation Forest training accepts NORMAL simulator readings only.")
    duplicate_mask = frame.duplicated(subset=["machine_id", *ANOMALY_FEATURES], keep="first")
    duplicates_removed = int(duplicate_mask.sum())
    clean = frame.loc[~duplicate_mask].reset_index(drop=True)
    counts = clean.groupby("machine_id").size()
    if len(counts) < 1 or (counts < 2).any():
        raise ValueError("Each modeled machine requires at least two unique normal readings.")
    return clean, duplicates_removed


def compute_baseline_statistics(frame: pd.DataFrame) -> dict[str, dict[str, FeatureBaseline]]:
    statistics: dict[str, dict[str, FeatureBaseline]] = {}
    for machine_id, group in frame.groupby("machine_id", sort=True):
        machine_statistics: dict[str, FeatureBaseline] = {}
        for feature in ANOMALY_FEATURES:
            values = group[feature].to_numpy(dtype=float)
            median = float(np.median(values))
            mad = float(np.median(np.abs(values - median)))
            scale = float(1.4826 * mad)
            if scale <= np.finfo(float).eps:
                scale = float(np.std(values))
            if scale <= np.finfo(float).eps:
                scale = 1.0
            machine_statistics[feature] = FeatureBaseline(median=median, mad=mad, scale=scale)
        statistics[str(machine_id)] = machine_statistics
    return statistics


def build_isolation_forest_pipeline(config: AnomalyTrainingConfig) -> Pipeline:
    model = IsolationForest(
        n_estimators=config.n_estimators,
        max_samples=config.max_samples,
        contamination=config.contamination,
        random_state=config.random_state,
        n_jobs=config.n_jobs,
    )
    return Pipeline([("isolation_forest", model)])


def fit_machine_models(
    training_frame: pd.DataFrame,
    config: AnomalyTrainingConfig,
) -> dict[str, Pipeline]:
    models: dict[str, Pipeline] = {}
    for machine_id, group in training_frame.groupby("machine_id", sort=True):
        if len(group) < config.max_samples:
            raise ValueError(
                f"Machine {machine_id} has {len(group)} samples, fewer than max_samples="
                f"{config.max_samples}."
            )
        pipeline = build_isolation_forest_pipeline(config)
        pipeline.fit(group.loc[:, list(ANOMALY_FEATURES)])
        models[str(machine_id)] = pipeline
    return models


def _flag_rate(models: dict[str, Pipeline], readings: list[SensorReading]) -> tuple[float, dict[str, float]]:
    frame = _readings_frame(readings)
    rates: dict[str, float] = {}
    for machine_id, group in frame.groupby("machine_id", sort=True):
        if machine_id not in models:
            raise ValueError(f"No anomaly model is available for machine {machine_id}.")
        features = group.loc[:, list(ANOMALY_FEATURES)]
        predictions = models[machine_id].predict(features)
        rates[str(machine_id)] = float(np.mean(predictions == -1))
    return float(np.mean([rate for rate in rates.values()])), rates


def evaluate_configurations(
    training_readings: list[SensorReading],
    normal_readings: list[SensorReading],
    warning_readings: list[SensorReading],
    critical_readings: list[SensorReading],
    base_config: AnomalyTrainingConfig,
    contamination_values: tuple[float, ...] = (0.01, 0.02, 0.05, 0.10),
) -> list[ConfigurationEvaluation]:
    training_frame, _ = prepare_normal_training_frame(training_readings)
    evaluations: list[ConfigurationEvaluation] = []
    for n_estimators in (200, 300):
        for max_samples in (128, 256, 512):
            if max_samples > int(training_frame.groupby("machine_id").size().min()):
                continue
            for contamination in contamination_values:
                config = AnomalyTrainingConfig(
                    **{
                        **base_config.model_dump(),
                        "n_estimators": n_estimators,
                        "max_samples": max_samples,
                        "contamination": contamination,
                    }
                )
                started_at = time.perf_counter()
                models = fit_machine_models(training_frame, config)
                normal_rate, by_machine = _flag_rate(models, normal_readings)
                warning_rate, _ = _flag_rate(models, warning_readings)
                critical_rate, _ = _flag_rate(models, critical_readings)
                utility = critical_rate + 0.5 * warning_rate - 1.5 * normal_rate
                evaluations.append(
                    ConfigurationEvaluation(
                        config=config,
                        normal_flag_rate=normal_rate,
                        warning_flag_rate=warning_rate,
                        critical_flag_rate=critical_rate,
                        normal_flag_rate_by_machine=by_machine,
                        utility_score=float(utility),
                        fit_seconds=float(time.perf_counter() - started_at),
                    )
                )
    if not evaluations:
        raise ValueError("No valid Isolation Forest configurations could be evaluated.")
    return evaluations


def compute_machine_calibration(
    models: dict[str, Pipeline],
    normal_readings: list[SensorReading],
    max_normal_flag_rate: float,
) -> dict[str, MachineCalibration]:
    frame = _readings_frame(normal_readings)
    calibration: dict[str, MachineCalibration] = {}
    for machine_id, group in frame.groupby("machine_id", sort=True):
        if machine_id not in models:
            raise ValueError(f"No anomaly model is available for machine {machine_id}.")
        features = group.loc[:, list(ANOMALY_FEATURES)]
        scores = np.asarray(models[machine_id].decision_function(features), dtype=float)
        flags = int(np.sum(models[machine_id].predict(features) == -1))
        flag_rate = flags / len(scores)
        if flag_rate > max_normal_flag_rate:
            raise ValueError(
                f"Machine {machine_id} NORMAL flag rate {flag_rate:.4f} exceeds "
                f"the maximum {max_normal_flag_rate:.4f}."
            )
        score_min, score_p01, score_p50, score_p99, score_max = np.quantile(
            scores,
            [0.0, 0.01, 0.5, 0.99, 1.0],
        )
        calibration[str(machine_id)] = MachineCalibration(
            sample_count=len(scores),
            anomaly_flag_count=flags,
            anomaly_flag_rate=flag_rate,
            score_min=float(score_min),
            score_p01=float(score_p01),
            score_p50=float(score_p50),
            score_p99=float(score_p99),
            score_max=float(score_max),
        )
    if set(calibration) != set(models):
        raise ValueError("Calibration data must cover every modeled machine.")
    return calibration


def select_configuration(
    evaluations: list[ConfigurationEvaluation],
    max_normal_flag_rate: float = 0.05,
) -> tuple[AnomalyTrainingConfig, str]:
    eligible = [
        evaluation
        for evaluation in evaluations
        if evaluation.normal_flag_rate <= max_normal_flag_rate
        and max(evaluation.normal_flag_rate_by_machine.values()) <= max_normal_flag_rate
    ]
    candidates = eligible or evaluations
    selected = max(
        candidates,
        key=lambda evaluation: (
            evaluation.utility_score,
            evaluation.critical_flag_rate,
            -evaluation.normal_flag_rate,
            -evaluation.config.contamination,
            -evaluation.config.n_estimators,
            -evaluation.config.max_samples,
        ),
    )
    rationale = (
        "Selected from normal-only synthetic training and independent simulator scenarios. "
        f"Eligible configurations required an aggregate and per-machine normal flag rate "
        f"<= {max_normal_flag_rate:.2f}; "
        f"selected normal={selected.normal_flag_rate:.4f}, "
        f"warning-scenario={selected.warning_flag_rate:.4f}, "
        f"critical-scenario={selected.critical_flag_rate:.4f}. "
        "The utility was critical-scenario flag rate + 0.5 * warning-scenario flag rate "
        "- 1.5 * normal flag rate; ties prefer lower contamination and smaller models. "
        "Scenario flag rates are sensitivity checks, not industrial accuracy labels."
    )
    return selected.config, rationale


def train_anomaly_model(
    readings: list[SensorReading],
    config: AnomalyTrainingConfig,
    severity_config: SeverityConfig | None = None,
    configuration_evaluation: list[ConfigurationEvaluation] | None = None,
    selection_rationale: str = "Configuration supplied explicitly for normal-only synthetic training.",
    calibration_readings: list[SensorReading] | None = None,
    calibration_data_source: str = "NORMAL_TRAINING",
    max_normal_flag_rate: float = 0.05,
) -> tuple[dict[str, Pipeline], AnomalyModelMetadata]:
    training_frame, duplicates_removed = prepare_normal_training_frame(readings)
    models = fit_machine_models(training_frame, config)
    baseline_statistics = compute_baseline_statistics(training_frame)
    if calibration_readings is None:
        calibration_readings = readings
        calibration_data_source = "NORMAL_TRAINING"
    elif any(
        reading.operating_condition != OperatingCondition.NORMAL
        for reading in calibration_readings
    ):
        raise ValueError("Isolation Forest calibration accepts NORMAL simulator readings only.")
    machine_calibration = compute_machine_calibration(
        models,
        calibration_readings,
        max_normal_flag_rate,
    )
    samples_per_machine = {
        str(machine_id): int(count)
        for machine_id, count in training_frame.groupby("machine_id").size().items()
    }
    resolved_severity = severity_config or SeverityConfig()
    metadata = AnomalyModelMetadata(
        model_version=config.model_version,
        training_timestamp=datetime.now(timezone.utc),
        training_sample_count=len(readings),
        unique_training_sample_count=len(training_frame),
        duplicate_records_removed=duplicates_removed,
        input_feature_names=tuple(ANOMALY_FEATURES),
        excluded_feature_names=tuple(EXCLUDED_ANOMALY_FEATURES),
        machine_ids=tuple(sorted(samples_per_machine)),
        training_samples_per_machine=samples_per_machine,
        hyperparameters=IsolationForestParameters(
            n_estimators=config.n_estimators,
            max_samples=config.max_samples,
            contamination=config.contamination,
            random_state=config.random_state,
            n_jobs=config.n_jobs,
        ),
        training_configuration={
            **config.model_dump(mode="json"),
            "data_generation": "Existing virtual simulator; all five machines; NORMAL condition only.",
            "deduplication": "Exact duplicate seven-channel rows removed within each machine.",
        },
        contamination=config.contamination,
        severity_configuration=resolved_severity,
        severity_thresholds_by_machine={
            machine_id: SeverityThresholds.from_config(resolved_severity)
            for machine_id in sorted(samples_per_machine)
        },
        is_normal_only_training=True,
        baseline_statistics=baseline_statistics,
        calibration_data_source=calibration_data_source,
        calibration_method=(
            "Per-machine decision_function quantiles (min/p01/p50/p99/max) and binary "
            "Isolation Forest flag counts on NORMAL-only calibration readings."
        ),
        max_normal_flag_rate=max_normal_flag_rate,
        machine_calibration=machine_calibration,
        library_versions={
            "scikit-learn": sklearn.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "joblib": joblib.__version__,
        },
        configuration_evaluation=[evaluation.as_dict() for evaluation in configuration_evaluation or []],
        selection_rationale=selection_rationale,
    )
    return models, metadata


def save_anomaly_model(
    models: dict[str, Pipeline],
    metadata: AnomalyModelMetadata,
    model_dir: str | Path,
) -> tuple[Path, Path]:
    directory = Path(model_dir)
    directory.mkdir(parents=True, exist_ok=True)
    model_path = directory / "isolation_forest_model.joblib"
    metadata_path = directory / "anomaly_model_metadata.json"
    joblib.dump(models, model_path)
    digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
    metadata = metadata.model_copy(update={"artifact_sha256": digest})
    metadata_path.write_text(
        json.dumps(metadata.model_dump(mode="json"), indent=2, allow_nan=False),
        encoding="utf-8",
    )
    return model_path, metadata_path
