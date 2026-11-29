"""Train, validate, evaluate, and serialize Random Forest and XGBoost models.

Hyperparameter selection and decision thresholds use only an inner validation
partition created from the outer training data. The outer test partition is
used once for final evaluation.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.ml.data_validation import load_dataset
from app.ml.model_loader import load_model_pipeline
from app.ml.model_training import run_training_experiment


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-path",
        type=Path,
        default=PROJECT_ROOT / "backend" / "data" / "raw" / "ai4i2020.csv",
    )
    parser.add_argument(
        "--model-dir",
        type=Path,
        default=PROJECT_ROOT / "backend" / "trained_models",
    )
    parser.add_argument(
        "--figures-dir",
        type=Path,
        default=PROJECT_ROOT / "reports" / "figures",
    )
    arguments = parser.parse_args()

    frame = load_dataset(arguments.data_path)
    result = run_training_experiment(
        frame,
        dataset_path=arguments.data_path,
        save_dir=arguments.model_dir,
        figures_dir=arguments.figures_dir,
    )

    for name in ("random_forest", "xgboost"):
        validation = result["validation_metrics"][name]
        test = result["test_metrics"][name]
        print(f"\n{name.upper()}")
        print(f"  Validation PR-AUC: {validation['pr_auc']:.4f}")
        print(f"  Validation recall: {validation['recall']:.4f}")
        print(f"  Validation F1: {validation['f1_score']:.4f}")
        print(f"  Decision threshold: {test['threshold']:.4f}")
        print(f"  Test accuracy: {test['accuracy']:.4f}")
        print(f"  Test precision: {test['precision']:.4f}")
        print(f"  Test recall: {test['recall']:.4f}")
        print(f"  Test F1: {test['f1_score']:.4f}")
        print(f"  Test ROC-AUC: {test['roc_auc']:.4f}")
        print(f"  Test PR-AUC: {test['pr_auc']:.4f}")
        print(f"  Test confusion matrix: {test['confusion_matrix']}")

    for name in ("random_forest", "xgboost"):
        artifact = arguments.model_dir / f"{name}_model.joblib"
        load_model_pipeline(artifact)
        print(f"Reloaded and validated {artifact}")

    print(f"\nSelected model from inner validation: {result['selected_model']}")
    print(f"Model metadata: {arguments.model_dir / 'model_metadata.json'}")
    print(f"Figures generated: {len(result['figure_paths'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())