import numpy as np
import pandas as pd

from app.ml.model_evaluation import (
    curve_data,
    evaluate_binary_classifier,
    feature_importance_table,
    plot_confusion_matrix,
    plot_feature_importance,
    plot_metric_comparison,
    plot_precision_recall_curves,
    plot_roc_curves,
    select_best_model,
    select_decision_threshold,
)


def test_metrics_are_calculated_from_predictions(small_random_forest, model_split):
    testing_features, testing_target = model_split[1], model_split[3]
    probability = small_random_forest.predict_proba(testing_features)[:, 1]
    metrics = evaluate_binary_classifier(testing_target, probability, threshold=0.3)
    assert 0 <= metrics["accuracy"] <= 1
    assert 0 <= metrics["precision"] <= 1
    assert 0 <= metrics["recall"] <= 1
    assert 0 <= metrics["f1_score"] <= 1
    assert 0 <= metrics["roc_auc"] <= 1
    assert 0 <= metrics["pr_auc"] <= 1
    assert np.asarray(metrics["confusion_matrix"]).sum() == len(testing_target)
    assert metrics["false_negatives"] == metrics["confusion_matrix"][1][0]


def test_threshold_selection_can_enforce_high_recall():
    labels = np.array([0, 0, 1, 1])
    probabilities = np.array([0.1, 0.4, 0.3, 0.8])
    threshold = select_decision_threshold(labels, probabilities, min_recall=1.0)
    prediction = (probabilities >= threshold).astype(int)
    assert prediction[labels == 1].sum() == 2
    assert threshold <= 0.3


def test_model_selection_prioritizes_pr_auc_over_accuracy():
    metrics = {
        "high_accuracy_low_pr": {
            "accuracy": 0.99,
            "precision": 0.2,
            "recall": 0.3,
            "f1_score": 0.24,
            "pr_auc": 0.4,
        },
        "lower_accuracy_high_pr": {
            "accuracy": 0.95,
            "precision": 0.5,
            "recall": 0.8,
            "f1_score": 0.62,
            "pr_auc": 0.75,
        },
    }
    assert select_best_model(metrics) == "lower_accuracy_high_pr"


def test_curve_data_is_consistent():
    labels = np.array([0, 0, 1, 1, 0])
    probabilities = np.array([0.1, 0.4, 0.35, 0.8, 0.2])
    curves = curve_data(labels, probabilities)
    assert len(curves["precision"]) == len(curves["recall"]) == len(curves["pr_thresholds"]) + 1
    assert len(curves["false_positive_rate"]) == len(curves["true_positive_rate"])
    assert curves["true_positive_rate"][-1] == 1.0


def test_evaluation_charts_are_generated(small_random_forest, model_split, tmp_path):
    testing_features, testing_target = model_split[1], model_split[3]
    probability = small_random_forest.predict_proba(testing_features)[:, 1]
    metrics = {"random_forest": evaluate_binary_classifier(testing_target, probability, 0.5)}
    curves = {"random_forest": curve_data(testing_target, probability)}
    importance = {"random_forest": feature_importance_table(small_random_forest, "random_forest")}
    outputs = [
        plot_confusion_matrix(metrics["random_forest"], "Random Forest", tmp_path / "confusion.png"),
        plot_metric_comparison({**metrics, "xgboost": metrics["random_forest"]}, tmp_path / "comparison.png"),
        plot_precision_recall_curves({**curves, "xgboost": curves["random_forest"]}, tmp_path / "pr.png"),
        plot_roc_curves({**curves, "xgboost": curves["random_forest"]}, tmp_path / "roc.png"),
        plot_feature_importance({**importance, "xgboost": importance["random_forest"]}, tmp_path / "importance.png"),
    ]
    assert all(path.is_file() and path.stat().st_size > 0 for path in outputs)


def test_feature_importance_contains_processed_features(small_random_forest):
    table = feature_importance_table(small_random_forest, "random_forest")
    assert list(table.columns) == ["feature", "importance", "model"]
    assert len(table) == 8
    assert np.isclose(table["importance"].sum(), 1.0)