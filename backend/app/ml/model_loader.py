"""Loading and validation of serialized end-to-end inference pipelines."""

from __future__ import annotations

from pathlib import Path

import joblib
from sklearn.pipeline import Pipeline
from sklearn.utils.validation import check_is_fitted


def validate_model_pipeline(pipeline) -> Pipeline:
    """Validate that an object is a fitted end-to-end preprocessing/classifier pipeline."""
    if not isinstance(pipeline, Pipeline):
        raise ValueError("Model artifact must be a sklearn Pipeline.")
    required_steps = {"preprocessor", "classifier"}
    if not required_steps.issubset(pipeline.named_steps):
        raise ValueError("Model artifact must contain 'preprocessor' and 'classifier' steps.")
    if pipeline.steps[-1][0] != "classifier":
        raise ValueError("The classifier step must be the final pipeline step.")
    if not hasattr(pipeline.named_steps["preprocessor"], "transform"):
        raise ValueError("Preprocessor step does not expose transform().")
    classifier = pipeline.named_steps["classifier"]
    if not hasattr(classifier, "predict_proba"):
        raise ValueError("Classifier step must expose predict_proba().")
    try:
        check_is_fitted(pipeline.named_steps["preprocessor"])
        pipeline.named_steps["preprocessor"].get_feature_names_out()
    except Exception as error:
        raise ValueError("Preprocessor must be fitted before inference.") from error
    try:
        check_is_fitted(classifier)
    except Exception as error:
        raise ValueError("Classifier must be fitted before inference.") from error
    return pipeline


def load_model_pipeline(path: str | Path) -> Pipeline:
    """Load and validate a serialized end-to-end model pipeline."""
    model_path = Path(path)
    if not model_path.is_file():
        raise FileNotFoundError(f"Model artifact not found: {model_path}")
    return validate_model_pipeline(joblib.load(model_path))