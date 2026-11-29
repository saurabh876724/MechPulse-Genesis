"""Evaluation metrics, threshold selection, and charts for binary failure models."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)

METRIC_NAMES = ("accuracy", "precision", "recall", "f1_score", "roc_auc", "pr_auc")


def evaluate_binary_classifier(
    y_true,
    y_probability,
    threshold: float = 0.5,
) -> dict:
    """Calculate failure-class metrics from predicted probabilities and a threshold."""
    y_true = np.asarray(y_true)
    y_probability = np.asarray(y_probability, dtype=float)
    if len(y_true) != len(y_probability):
        raise ValueError("Labels and probabilities must have the same length.")
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("Threshold must be between 0 and 1.")
    if not np.isfinite(y_probability).all() or not ((y_probability >= 0) & (y_probability <= 1)).all():
        raise ValueError("Probabilities must be finite values between 0 and 1.")
    if not set(np.unique(y_true)).issubset({0, 1}):
        raise ValueError("Labels must be binary 0/1 values.")

    y_prediction = (y_probability >= threshold).astype(int)
    matrix = confusion_matrix(y_true, y_prediction, labels=[0, 1])
    return {
        "accuracy": float(accuracy_score(y_true, y_prediction)),
        "precision": float(precision_score(y_true, y_prediction, zero_division=0)),
        "recall": float(recall_score(y_true, y_prediction, zero_division=0)),
        "f1_score": float(f1_score(y_true, y_prediction, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, y_probability)),
        "pr_auc": float(average_precision_score(y_true, y_probability)),
        "confusion_matrix": matrix.tolist(),
        "threshold": float(threshold),
        "true_negatives": int(matrix[0, 0]),
        "false_positives": int(matrix[0, 1]),
        "false_negatives": int(matrix[1, 0]),
        "true_positives": int(matrix[1, 1]),
    }


def select_decision_threshold(
    y_true,
    y_probability,
    min_recall: float = 0.80,
) -> float:
    """Select the validation threshold maximizing F1 while preferring recall >= min_recall."""
    precision, recall, thresholds = precision_recall_curve(y_true, y_probability)
    if len(thresholds) == 0:
        return 0.5
    f1_values = np.divide(
        2 * precision[:-1] * recall[:-1],
        precision[:-1] + recall[:-1],
        out=np.zeros_like(thresholds, dtype=float),
        where=(precision[:-1] + recall[:-1]) > 0,
    )
    eligible = recall[:-1] >= min_recall
    candidate_indices = np.flatnonzero(eligible) if eligible.any() else np.arange(len(thresholds))
    best_index = max(
        candidate_indices,
        key=lambda index: (f1_values[index], recall[index], precision[index]),
    )
    return float(thresholds[best_index])


def model_selection_key(metrics: dict) -> tuple[float, float, float, float]:
    """Prioritize PR-AUC, then recall, F1, and precision; accuracy is not a selection criterion."""
    return (
        metrics["pr_auc"],
        metrics["recall"],
        metrics["f1_score"],
        metrics["precision"],
    )


def select_best_model(metrics_by_model: dict[str, dict]) -> str:
    """Select a model using validation metrics and failure-sensitive criteria."""
    return max(metrics_by_model, key=lambda name: model_selection_key(metrics_by_model[name]))


def curve_data(y_true, y_probability) -> dict[str, np.ndarray]:
    """Return ROC and precision-recall curve arrays for plotting."""
    precision, recall, pr_thresholds = precision_recall_curve(y_true, y_probability)
    false_positive_rate, true_positive_rate, roc_thresholds = roc_curve(y_true, y_probability)
    return {
        "precision": precision,
        "recall": recall,
        "pr_thresholds": pr_thresholds,
        "false_positive_rate": false_positive_rate,
        "true_positive_rate": true_positive_rate,
        "roc_thresholds": roc_thresholds,
    }


def plot_confusion_matrix(metrics: dict, title: str, output_path: str | Path) -> Path:
    """Save a labelled confusion matrix chart."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure, axis = plt.subplots(figsize=(6, 5))
    display = ConfusionMatrixDisplay(
        confusion_matrix=np.asarray(metrics["confusion_matrix"]),
        display_labels=["Normal (0)", "Failure (1)"],
    )
    display.plot(ax=axis, cmap="Blues", colorbar=False, values_format="d")
    axis.set_title(f"{title}\nThreshold = {metrics['threshold']:.4f}")
    axis.set_xlabel("Predicted class")
    axis.set_ylabel("Actual class")
    figure.tight_layout()
    figure.savefig(output_path, bbox_inches="tight", facecolor="white")
    plt.close(figure)
    return output_path


def plot_metric_comparison(
    metrics_by_model: dict[str, dict],
    output_path: str | Path,
) -> Path:
    """Save a grouped comparison chart for failure-sensitive metrics."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    names = list(metrics_by_model)
    x = np.arange(len(METRIC_NAMES))
    width = 0.36
    figure, axis = plt.subplots(figsize=(11, 6))
    for offset, name, color in [(-width / 2, names[0], "#457B9D"), (width / 2, names[1], "#E76F51")]:
        values = [metrics_by_model[name][metric] for metric in METRIC_NAMES]
        bars = axis.bar(x + offset, values, width, label=name, color=color)
        axis.bar_label(bars, fmt="%.3f", padding=3, fontsize=8)
    axis.set_xticks(x)
    axis.set_xticklabels(["Accuracy", "Precision", "Recall", "F1-score", "ROC-AUC", "PR-AUC"])
    axis.set_ylim(0, 1.12)
    axis.set_ylabel("Score")
    axis.set_xlabel("Evaluation metric")
    axis.set_title("Random Forest vs XGBoost — Untouched Test Set")
    axis.legend(title="Model")
    axis.grid(axis="y", alpha=0.25)
    figure.tight_layout()
    figure.savefig(output_path, bbox_inches="tight", facecolor="white")
    plt.close(figure)
    return output_path


def plot_precision_recall_curves(
    curves_by_model: dict[str, dict],
    output_path: str | Path,
) -> Path:
    """Save precision-recall curves for both models."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure, axis = plt.subplots(figsize=(8, 6))
    for name, color in zip(curves_by_model, ["#457B9D", "#E76F51"]):
        curves = curves_by_model[name]
        axis.plot(curves["recall"], curves["precision"], label=name, color=color, linewidth=2)
    axis.set_xlabel("Recall — failure class")
    axis.set_ylabel("Precision — failure class")
    axis.set_title("Precision–Recall Curves")
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1.05)
    axis.legend(title="Model")
    axis.grid(alpha=0.25)
    figure.tight_layout()
    figure.savefig(output_path, bbox_inches="tight", facecolor="white")
    plt.close(figure)
    return output_path


def plot_roc_curves(
    curves_by_model: dict[str, dict],
    output_path: str | Path,
) -> Path:
    """Save ROC curves for both models."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure, axis = plt.subplots(figsize=(8, 6))
    for name, color in zip(curves_by_model, ["#457B9D", "#E76F51"]):
        curves = curves_by_model[name]
        axis.plot(
            curves["false_positive_rate"],
            curves["true_positive_rate"],
            label=name,
            color=color,
            linewidth=2,
        )
    axis.plot([0, 1], [0, 1], linestyle="--", color="gray", label="Chance")
    axis.set_xlabel("False positive rate")
    axis.set_ylabel("True positive rate — failure recall")
    axis.set_title("ROC Curves")
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1.05)
    axis.legend(title="Model")
    axis.grid(alpha=0.25)
    figure.tight_layout()
    figure.savefig(output_path, bbox_inches="tight", facecolor="white")
    plt.close(figure)
    return output_path


def feature_importance_table(pipeline, model_name: str) -> pd.DataFrame:
    """Extract processed-feature importance from a fitted sklearn Pipeline."""
    preprocessor = pipeline.named_steps["preprocessor"]
    classifier = pipeline.named_steps["classifier"]
    names = preprocessor.get_feature_names_out()
    importances = np.asarray(classifier.feature_importances_, dtype=float)
    if len(names) != len(importances):
        raise ValueError("Feature names and importances do not align.")
    table = pd.DataFrame({"feature": names, "importance": importances, "model": model_name})
    return table.sort_values("importance", ascending=False).reset_index(drop=True)


def plot_feature_importance(
    tables_by_model: dict[str, pd.DataFrame],
    output_path: str | Path,
) -> Path:
    """Save side-by-side feature-importance charts."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure, axes = plt.subplots(1, 2, figsize=(14, 6))
    for axis, (name, table), color in zip(
        axes,
        tables_by_model.items(),
        ["#457B9D", "#E76F51"],
    ):
        ordered = table.sort_values("importance", ascending=True)
        axis.barh(ordered["feature"], ordered["importance"], color=color)
        axis.set_title(f"{name} feature importance")
        axis.set_xlabel("Model importance")
        axis.set_ylabel("Processed feature")
        axis.grid(axis="x", alpha=0.25)
    figure.suptitle("Feature Importance — Not Evidence of Causation", fontsize=14)
    figure.tight_layout()
    figure.savefig(output_path, bbox_inches="tight", facecolor="white")
    plt.close(figure)
    return output_path