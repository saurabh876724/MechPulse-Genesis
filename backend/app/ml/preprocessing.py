"""Reusable, leakage-safe preprocessing for future tree-based failure models.

Design decisions:
- Identifiers and failure-mode labels are excluded before modelling.
- Type is one-hot encoded; unknown future categories are ignored safely.
- Numerical features are passed through without scaling because Random Forest
  and XGBoost are scale-insensitive.
- Median/mode imputers are fitted only on training data so future missing values
  can be handled without leaking test statistics.
- Stratified splitting preserves the rare failure class in both partitions.
- Optional oversampling helpers operate only on training data.
"""

from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.utils import resample
from sklearn.utils.class_weight import compute_class_weight

from .data_validation import NUMERICAL_FEATURES, TARGET_COLUMN, validate_schema
from .feature_selection import FEATURE_COLUMNS, split_features_target

RANDOM_STATE = 42
TEST_SIZE = 0.2


def build_preprocessor() -> ColumnTransformer:
    """Build an unfitted ColumnTransformer for the selected AI4I features."""
    numerical_pipeline = Pipeline(
        steps=[("imputer", SimpleImputer(strategy="median"))]
    )
    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            (
                "onehot",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
            ),
        ]
    )
    return ColumnTransformer(
        transformers=[
            ("numerical", numerical_pipeline, list(NUMERICAL_FEATURES)),
            ("categorical", categorical_pipeline, ["Type"]),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
    )


def stratified_split(
    frame: pd.DataFrame,
    test_size: float = TEST_SIZE,
    random_state: int = RANDOM_STATE,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series, np.ndarray, np.ndarray]:
    """Split features/target stratified by the primary target and return indices."""
    validate_schema(frame)
    features, target = split_features_target(frame)
    indices = np.arange(len(frame))
    train_indices, test_indices = train_test_split(
        indices,
        test_size=test_size,
        random_state=random_state,
        stratify=target,
    )
    return (
        features.iloc[train_indices].copy(),
        features.iloc[test_indices].copy(),
        target.iloc[train_indices].copy(),
        target.iloc[test_indices].copy(),
        train_indices,
        test_indices,
    )


def fit_preprocessor(training_features: pd.DataFrame) -> ColumnTransformer:
    """Fit preprocessing transformations on training features only."""
    preprocessor = build_preprocessor()
    preprocessor.fit(training_features)
    return preprocessor


def transform_features(preprocessor: ColumnTransformer, features: pd.DataFrame) -> np.ndarray:
    """Transform features with an already fitted preprocessor."""
    return preprocessor.transform(features)


def compute_training_class_weights(training_target: pd.Series) -> dict[int, float]:
    """Compute balanced class weights from training labels only."""
    classes = np.array([0, 1])
    weights = compute_class_weight(
        class_weight="balanced",
        classes=classes,
        y=training_target.to_numpy(),
    )
    return {int(label): float(weight) for label, weight in zip(classes, weights)}


def oversample_training_data(
    training_features: pd.DataFrame,
    training_target: pd.Series,
    random_state: int = RANDOM_STATE,
) -> tuple[pd.DataFrame, pd.Series]:
    """Randomly oversample the minority class inside the training partition only.

    This helper is optional and is not applied by default. It must never be used
    on the full dataset or on the test partition.
    """
    if len(training_features) != len(training_target):
        raise ValueError("Features and target must have the same length.")
    counts = training_target.value_counts()
    if set(counts.index) != {0, 1}:
        raise ValueError("Training target must contain both classes 0 and 1.")
    majority_class = int(counts.idxmax())
    minority_class = int(counts.idxmin())
    majority_count = int(counts.max())
    minority_count = int(counts.min())
    if minority_count == majority_count:
        return training_features.copy(), training_target.copy()

    minority_features = training_features.loc[training_target == minority_class]
    minority_target = training_target.loc[training_target == minority_class]
    extra_features, extra_target = resample(
        minority_features,
        minority_target,
        replace=True,
        n_samples=majority_count - minority_count,
        random_state=random_state,
    )
    resampled_features = pd.concat([training_features, extra_features], ignore_index=True)
    resampled_target = pd.concat([training_target, extra_target], ignore_index=True)
    return resampled_features, resampled_target


def save_preprocessor(preprocessor: ColumnTransformer, path: str | Path) -> Path:
    """Serialize a fitted preprocessor with joblib."""
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(preprocessor, output_path)
    return output_path


def load_preprocessor(path: str | Path) -> ColumnTransformer:
    """Load a serialized preprocessor."""
    return joblib.load(Path(path))