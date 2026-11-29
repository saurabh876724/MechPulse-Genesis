"""Training and validation-only tuning for Random Forest and XGBoost failure models.

The outer test partition is never used for fitting, hyperparameter selection, or
threshold selection. An inner stratified validation split is created from the
outer training partition only. Final pipelines include the approved Task 3
preprocessor so they can be used directly for inference.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from xgboost import XGBClassifier

from .data_validation import TARGET_COLUMN
from .feature_selection import EXCLUDED_COLUMNS, FEATURE_COLUMNS
from .model_evaluation import (
    curve_data,
    evaluate_binary_classifier,
    feature_importance_table,
    model_selection_key,
    select_best_model,
    select_decision_threshold,
)
from .preprocessing import build_preprocessor, stratified_split

RANDOM_STATE = 42
INNER_VALIDATION_SIZE = 0.2
MIN_VALIDATION_RECALL = 0.80
MODEL_VERSION = "1.0.0"
DATASET_SOURCE = "https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset"
DATASET_DOI = "10.24432/C5HS5C"


def _json_safe(value):
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def build_random_forest_pipeline(parameters: dict | None = None) -> Pipeline:
    """Build an unfitted end-to-end Random Forest pipeline."""
    classifier_parameters = {
        "n_estimators": 400,
        "max_depth": None,
        "min_samples_split": 2,
        "min_samples_leaf": 1,
        "class_weight": "balanced",
        "random_state": RANDOM_STATE,
        "n_jobs": -1,
    }
    if parameters:
        classifier_parameters.update(parameters)
    return Pipeline(
        steps=[
            ("preprocessor", build_preprocessor()),
            ("classifier", RandomForestClassifier(**classifier_parameters)),
        ]
    )


def build_xgboost_pipeline(
    scale_pos_weight: float,
    parameters: dict | None = None,
) -> Pipeline:
    """Build an unfitted CPU-compatible end-to-end XGBoost pipeline."""
    classifier_parameters = {
        "n_estimators": 400,
        "max_depth": 5,
        "learning_rate": 0.05,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "scale_pos_weight": float(scale_pos_weight),
        "random_state": RANDOM_STATE,
        "objective": "binary:logistic",
        "eval_metric": "logloss",
        "tree_method": "hist",
        "device": "cpu",
        "n_jobs": -1,
    }
    if parameters:
        classifier_parameters.update(parameters)
    classifier_parameters["scale_pos_weight"] = float(scale_pos_weight)
    classifier_parameters["device"] = "cpu"
    return Pipeline(
        steps=[
            ("preprocessor", build_preprocessor()),
            ("classifier", XGBClassifier(**classifier_parameters)),
        ]
    )


def calculate_scale_pos_weight(training_target: pd.Series) -> float:
    """Calculate normal/failure ratio from the supplied training labels only."""
    counts = training_target.value_counts()
    if set(counts.index) != {0, 1}:
        raise ValueError("Training labels must contain both classes 0 and 1.")
    return float(counts[0] / counts[1])


def create_inner_validation_split(
    training_target: pd.Series,
    validation_size: float = INNER_VALIDATION_SIZE,
    random_state: int = RANDOM_STATE,
) -> tuple[np.ndarray, np.ndarray]:
    """Create a stratified fit/validation split inside the outer training partition."""
    indices = np.arange(len(training_target))
    fit_indices, validation_indices = train_test_split(
        indices,
        test_size=validation_size,
        random_state=random_state,
        stratify=training_target,
    )
    if set(fit_indices).intersection(validation_indices):
        raise RuntimeError("Inner fit/validation split overlap detected.")
    return fit_indices, validation_indices


def random_forest_search_space() -> list[dict]:
    """Return a compact, reproducible Random Forest configuration grid."""
    return [
        {"n_estimators": 200, "max_depth": None, "min_samples_split": 2, "min_samples_leaf": 1, "class_weight": "balanced"},
        {"n_estimators": 200, "max_depth": 12, "min_samples_split": 2, "min_samples_leaf": 1, "class_weight": "balanced"},
        {"n_estimators": 400, "max_depth": None, "min_samples_split": 2, "min_samples_leaf": 1, "class_weight": "balanced"},
        {"n_estimators": 400, "max_depth": 12, "min_samples_split": 2, "min_samples_leaf": 1, "class_weight": "balanced"},
        {"n_estimators": 300, "max_depth": None, "min_samples_split": 5, "min_samples_leaf": 2, "class_weight": "balanced"},
        {"n_estimators": 300, "max_depth": 12, "min_samples_split": 5, "min_samples_leaf": 2, "class_weight": "balanced_subsample"},
        {"n_estimators": 500, "max_depth": None, "min_samples_split": 2, "min_samples_leaf": 2, "class_weight": "balanced"},
        {"n_estimators": 500, "max_depth": 16, "min_samples_split": 5, "min_samples_leaf": 1, "class_weight": "balanced_subsample"},
    ]


def xgboost_search_space() -> list[dict]:
    """Return a compact, reproducible XGBoost configuration grid."""
    return [
        {"n_estimators": 200, "max_depth": 3, "learning_rate": 0.05, "subsample": 0.8, "colsample_bytree": 0.8},
        {"n_estimators": 300, "max_depth": 4, "learning_rate": 0.05, "subsample": 0.8, "colsample_bytree": 1.0},
        {"n_estimators": 400, "max_depth": 5, "learning_rate": 0.05, "subsample": 0.8, "colsample_bytree": 0.8},
        {"n_estimators": 400, "max_depth": 5, "learning_rate": 0.10, "subsample": 1.0, "colsample_bytree": 1.0},
        {"n_estimators": 500, "max_depth": 6, "learning_rate": 0.03, "subsample": 0.8, "colsample_bytree": 0.8},
        {"n_estimators": 500, "max_depth": 6, "learning_rate": 0.05, "subsample": 1.0, "colsample_bytree": 1.0},
        {"n_estimators": 600, "max_depth": 7, "learning_rate": 0.03, "subsample": 0.8, "colsample_bytree": 0.8},
        {"n_estimators": 600, "max_depth": 7, "learning_rate": 0.05, "subsample": 1.0, "colsample_bytree": 0.8},
    ]


def _tune_candidate(
    model_name: str,
    fit_features: pd.DataFrame,
    fit_target: pd.Series,
    validation_features: pd.DataFrame,
    validation_target: pd.Series,
    parameters: dict,
    inner_scale_pos_weight: float,
) -> dict:
    if model_name == "random_forest":
        pipeline = build_random_forest_pipeline(parameters)
    elif model_name == "xgboost":
        pipeline = build_xgboost_pipeline(inner_scale_pos_weight, parameters)
    else:
        raise ValueError(f"Unsupported model: {model_name}")
    pipeline.fit(fit_features, fit_target)
    validation_probability = pipeline.predict_proba(validation_features)[:, 1]
    validation_metrics = evaluate_binary_classifier(validation_target, validation_probability)
    return {
        "pipeline": pipeline,
        "parameters": parameters,
        "validation_metrics": validation_metrics,
        "validation_probability": validation_probability,
    }


def tune_model(
    model_name: str,
    fit_features: pd.DataFrame,
    fit_target: pd.Series,
    validation_features: pd.DataFrame,
    validation_target: pd.Series,
    inner_scale_pos_weight: float,
) -> dict:
    """Evaluate candidate configurations on inner training/validation data only."""
    candidates = random_forest_search_space() if model_name == "random_forest" else xgboost_search_space()
    search_results = []
    best_candidate = None
    best_key = None
    for parameters in candidates:
        result = _tune_candidate(
            model_name,
            fit_features,
            fit_target,
            validation_features,
            validation_target,
            parameters,
            inner_scale_pos_weight,
        )
        key = model_selection_key(result["validation_metrics"])
        search_results.append(
            {
                "parameters": parameters,
                "validation_metrics": result["validation_metrics"],
            }
        )
        if best_key is None or key > best_key:
            best_key = key
            best_candidate = result
    if best_candidate is None:
        raise RuntimeError(f"No {model_name} candidates were evaluated.")

    threshold = select_decision_threshold(
        validation_target,
        best_candidate["validation_probability"],
        min_recall=MIN_VALIDATION_RECALL,
    )
    threshold_metrics = evaluate_binary_classifier(
        validation_target,
        best_candidate["validation_probability"],
        threshold,
    )
    return {
        "pipeline": best_candidate["pipeline"],
        "selected_parameters": best_candidate["parameters"],
        "validation_metrics": threshold_metrics,
        "decision_threshold": threshold,
        "search_results": search_results,
    }


def _class_distribution(target: pd.Series) -> dict:
    normal = int((target == 0).sum())
    failure = int((target == 1).sum())
    total = len(target)
    return {
        "total": int(total),
        "normal": normal,
        "failure": failure,
        "normal_percent": normal / total * 100,
        "failure_percent": failure / total * 100,
        "normal_to_failure_ratio": normal / failure,
    }


def run_training_experiment(
    frame: pd.DataFrame,
    dataset_path: str | Path,
    save_dir: str | Path | None = None,
    figures_dir: str | Path | None = None,
) -> dict:
    """Tune on inner validation, refit on outer training, then evaluate outer test once."""
    (
        training_features,
        testing_features,
        training_target,
        testing_target,
        train_indices,
        test_indices,
    ) = stratified_split(frame)
    fit_indices, validation_indices = create_inner_validation_split(training_target)
    fit_features = training_features.iloc[fit_indices]
    fit_target = training_target.iloc[fit_indices]
    validation_features = training_features.iloc[validation_indices]
    validation_target = training_target.iloc[validation_indices]

    inner_scale_pos_weight = calculate_scale_pos_weight(fit_target)
    final_scale_pos_weight = calculate_scale_pos_weight(training_target)
    tuning_results = {
        "random_forest": tune_model(
            "random_forest",
            fit_features,
            fit_target,
            validation_features,
            validation_target,
            inner_scale_pos_weight,
        ),
        "xgboost": tune_model(
            "xgboost",
            fit_features,
            fit_target,
            validation_features,
            validation_target,
            inner_scale_pos_weight,
        ),
    }
    validation_metrics_by_model = {
        name: result["validation_metrics"] for name, result in tuning_results.items()
    }
    selected_model = select_best_model(validation_metrics_by_model)

    final_pipelines = {}
    test_probabilities = {}
    test_metrics = {}
    curves = {}
    importance_tables = {}
    for name, tuning in tuning_results.items():
        if name == "random_forest":
            pipeline = build_random_forest_pipeline(tuning["selected_parameters"])
        else:
            pipeline = build_xgboost_pipeline(final_scale_pos_weight, tuning["selected_parameters"])
        pipeline.fit(training_features, training_target)
        probability = pipeline.predict_proba(testing_features)[:, 1]
        metrics = evaluate_binary_classifier(
            testing_target,
            probability,
            tuning["decision_threshold"],
        )
        final_pipelines[name] = pipeline
        test_probabilities[name] = probability
        test_metrics[name] = metrics
        curves[name] = curve_data(testing_target, probability)
        importance_tables[name] = feature_importance_table(pipeline, name)

    if save_dir is not None:
        save_path = Path(save_dir)
        save_path.mkdir(parents=True, exist_ok=True)
        joblib.dump(final_pipelines["random_forest"], save_path / "random_forest_model.joblib")
        joblib.dump(final_pipelines["xgboost"], save_path / "xgboost_model.joblib")

    models_metadata = {}
    for name, tuning in tuning_results.items():
        classifier = final_pipelines[name].named_steps["classifier"]
        models_metadata[name] = {
            "model_name": name,
            "model_version": MODEL_VERSION,
            "artifact": f"backend/trained_models/{name}_model.joblib",
            "selected_parameters": tuning["selected_parameters"],
            "classifier_configuration": _json_safe(classifier.get_params(deep=False)),
            "decision_threshold": tuning["decision_threshold"],
            "validation_metrics": tuning["validation_metrics"],
            "validation_search_results": tuning["search_results"],
            "test_metrics": test_metrics[name],
            "feature_importance": importance_tables[name].to_dict(orient="records"),
        }

    metadata = {
        "project": "MechPulse Genesis",
        "application": "MechPulse AI",
        "training_date_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": {
            "name": "AI4I 2020 Predictive Maintenance Dataset",
            "source": DATASET_SOURCE,
            "doi": DATASET_DOI,
            "license": "CC BY 4.0",
            "synthetic": True,
            "path": str(dataset_path),
            "sha256": hashlib.sha256(Path(dataset_path).read_bytes()).hexdigest(),
            "rows": int(len(frame)),
            "columns": int(frame.shape[1]),
        },
        "feature_selection": {
            "target": TARGET_COLUMN,
            "raw_features": list(FEATURE_COLUMNS),
            "processed_features": final_pipelines["random_forest"].named_steps["preprocessor"].get_feature_names_out().tolist(),
            "excluded": list(EXCLUDED_COLUMNS),
        },
        "split": {
            "outer": {
                "training_rows": int(len(training_features)),
                "testing_rows": int(len(testing_features)),
                "test_size": 0.2,
                "stratified": True,
                "random_state": RANDOM_STATE,
                "train_indices": train_indices.tolist(),
                "test_indices": test_indices.tolist(),
            },
            "inner": {
                "fit_rows": int(len(fit_features)),
                "validation_rows": int(len(validation_features)),
                "validation_size": INNER_VALIDATION_SIZE,
                "stratified": True,
                "random_state": RANDOM_STATE,
                "fit_indices": fit_indices.tolist(),
                "validation_indices": validation_indices.tolist(),
            },
        },
        "preprocessing": {
            "type": "sklearn ColumnTransformer inside each model Pipeline",
            "numerical": "Median imputation; no scaling for tree-based models",
            "categorical": "Mode imputation and one-hot encoding; unknown categories ignored",
            "fit_scope": "Training data only; outer test excluded from all fitting and tuning",
            "serialized_with_model": True,
        },
        "class_imbalance": {
            "full": _class_distribution(frame[TARGET_COLUMN]),
            "outer_training": _class_distribution(training_target),
            "inner_fit": _class_distribution(fit_target),
            "inner_validation": _class_distribution(validation_target),
            "outer_test": _class_distribution(testing_target),
            "inner_scale_pos_weight": inner_scale_pos_weight,
            "final_scale_pos_weight": final_scale_pos_weight,
            "random_forest_class_weight": tuning_results["random_forest"]["selected_parameters"]["class_weight"],
            "smote_applied": False,
            "oversampling_applied": False,
        },
        "selection_criteria": {
            "primary": "Inner-validation PR-AUC",
            "secondary": ["Inner-validation recall", "Inner-validation F1-score", "Inner-validation precision"],
            "threshold_rule": f"Maximize validation F1 while preferring recall >= {MIN_VALIDATION_RECALL:.2f}",
            "outer_test_used_for_selection": False,
            "accuracy_used_for_selection": False,
        },
        "models": models_metadata,
        "selected_model": selected_model,
        "versions": {
            "scikit-learn": version("scikit-learn"),
            "xgboost": version("xgboost-cpu"),
            "numpy": version("numpy"),
            "pandas": version("pandas"),
        },
    }

    if save_dir is not None:
        metadata_path = Path(save_dir) / "model_metadata.json"
        metadata_path.write_text(
            json.dumps(metadata, indent=2, allow_nan=False),
            encoding="utf-8",
        )

    figure_paths = {}
    if figures_dir is not None:
        from .model_evaluation import (
            plot_confusion_matrix,
            plot_feature_importance,
            plot_metric_comparison,
            plot_precision_recall_curves,
            plot_roc_curves,
        )

        figure_root = Path(figures_dir)
        figure_paths["random_forest_confusion_matrix"] = plot_confusion_matrix(
            test_metrics["random_forest"],
            "Random Forest Confusion Matrix",
            figure_root / "11_random_forest_confusion_matrix.png",
        )
        figure_paths["xgboost_confusion_matrix"] = plot_confusion_matrix(
            test_metrics["xgboost"],
            "XGBoost Confusion Matrix",
            figure_root / "12_xgboost_confusion_matrix.png",
        )
        figure_paths["metric_comparison"] = plot_metric_comparison(
            test_metrics,
            figure_root / "13_model_metric_comparison.png",
        )
        figure_paths["precision_recall_curves"] = plot_precision_recall_curves(
            curves,
            figure_root / "14_precision_recall_curves.png",
        )
        figure_paths["roc_curves"] = plot_roc_curves(
            curves,
            figure_root / "15_roc_curves.png",
        )
        figure_paths["feature_importance"] = plot_feature_importance(
            importance_tables,
            figure_root / "16_feature_importance_comparison.png",
        )

    return {
        "pipelines": final_pipelines,
        "metadata": metadata,
        "test_probabilities": test_probabilities,
        "test_metrics": test_metrics,
        "validation_metrics": validation_metrics_by_model,
        "curves": curves,
        "feature_importance": importance_tables,
        "figure_paths": figure_paths,
        "selected_model": selected_model,
    }