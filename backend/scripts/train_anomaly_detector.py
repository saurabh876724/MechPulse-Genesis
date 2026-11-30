"""Train and evaluate MechPulse Sentinel on synthetic NORMAL simulator readings."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.anomaly import (
    AnomalyDetector,
    AnomalyTrainingConfig,
    SeverityConfig,
    evaluate_configurations,
    generate_condition_readings,
    load_anomaly_model,
    save_anomaly_model,
    select_configuration,
    train_anomaly_model,
)


def _flag_rate(detector: AnomalyDetector, readings) -> float:
    results = detector.detect_many(readings)
    return sum(result.anomaly_detected for result in results) / len(results)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cycles", type=int, default=800)
    parser.add_argument("--evaluation-cycles", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--contamination", type=float, default=None)
    parser.add_argument("--n-jobs", type=int, default=-1)
    parser.add_argument("--model-version", default="1.0.0")
    parser.add_argument("--critical-score", type=float, default=-0.15)
    parser.add_argument("--critical-z", type=float, default=5.0)
    parser.add_argument("--affected-z", type=float, default=3.0)
    parser.add_argument(
        "--model-dir",
        type=Path,
        default=PROJECT_ROOT / "backend" / "trained_models",
    )
    arguments = parser.parse_args()

    config = AnomalyTrainingConfig(
        cycles=arguments.cycles,
        evaluation_cycles=arguments.evaluation_cycles,
        seed=arguments.seed,
        contamination=arguments.contamination if arguments.contamination is not None else 0.02,
        n_jobs=arguments.n_jobs,
        model_version=arguments.model_version,
    )
    severity_config = SeverityConfig(
        critical_score=arguments.critical_score,
        critical_z=arguments.critical_z,
        affected_z_threshold=arguments.affected_z,
    )
    training_readings = generate_condition_readings(
        "NORMAL",
        config.cycles,
        config.seed,
        "SENTINEL-TRAINING",
        config.start_time,
        config.simulator_version,
    )
    normal_readings = generate_condition_readings(
        "NORMAL",
        config.evaluation_cycles,
        config.seed + 10_000,
        "SENTINEL-EVAL-NORMAL",
        config.start_time,
        config.simulator_version,
    )
    warning_readings = generate_condition_readings(
        "WARNING",
        config.evaluation_cycles,
        config.seed + 20_000,
        "SENTINEL-EVAL-WARNING",
        config.start_time,
        config.simulator_version,
    )
    critical_readings = generate_condition_readings(
        "CRITICAL",
        config.evaluation_cycles,
        config.seed + 30_000,
        "SENTINEL-EVAL-CRITICAL",
        config.start_time,
        config.simulator_version,
    )
    warmup_cycles = min(10, max(1, config.evaluation_cycles // 5))
    warning_readings = [reading for reading in warning_readings if reading.sequence_number > warmup_cycles]
    critical_readings = [reading for reading in critical_readings if reading.sequence_number > warmup_cycles]

    contamination_values = (
        (arguments.contamination,)
        if arguments.contamination is not None
        else (0.01, 0.02, 0.05, 0.10)
    )
    evaluations = evaluate_configurations(
        training_readings,
        normal_readings,
        warning_readings,
        critical_readings,
        config,
        contamination_values,
    )
    selected_config, rationale = select_configuration(evaluations)
    models, metadata = train_anomaly_model(
        training_readings,
        selected_config,
        severity_config,
        evaluations,
        rationale,
    )
    model_path, metadata_path = save_anomaly_model(models, metadata, arguments.model_dir)
    bundle = load_anomaly_model(model_path, metadata_path)
    detector = AnomalyDetector(bundle)

    summary = {
        "model_version": metadata.model_version,
        "training_samples": metadata.training_sample_count,
        "unique_training_samples": metadata.unique_training_sample_count,
        "duplicates_removed": metadata.duplicate_records_removed,
        "machines": list(metadata.machine_ids),
        "selected_hyperparameters": metadata.hyperparameters.model_dump(mode="json"),
        "evaluated_configurations": len(evaluations),
        "normal_flag_rate": _flag_rate(detector, normal_readings),
        "warning_scenario_flag_rate": _flag_rate(detector, warning_readings),
        "critical_scenario_flag_rate": _flag_rate(detector, critical_readings),
        "model_path": str(model_path),
        "metadata_path": str(metadata_path),
        "selection_rationale": rationale,
    }
    print(json.dumps(summary, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
