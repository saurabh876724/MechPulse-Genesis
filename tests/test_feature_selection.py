import pandas as pd

from app.ml.data_validation import FAILURE_MODE_COLUMNS, IDENTIFIER_COLUMNS, NUMERICAL_FEATURES, TARGET_COLUMN
from app.ml.feature_selection import (
    EXCLUDED_COLUMNS,
    FEATURE_COLUMNS,
    get_failure_mode_frame,
    get_feature_columns,
    split_features_target,
)


def test_identifier_columns_are_excluded(dataset):
    features, _ = split_features_target(dataset)
    for column in IDENTIFIER_COLUMNS:
        assert column not in features.columns
        assert column in EXCLUDED_COLUMNS


def test_failure_mode_columns_are_excluded(dataset):
    features, _ = split_features_target(dataset)
    for column in FAILURE_MODE_COLUMNS:
        assert column not in features.columns
        assert column in EXCLUDED_COLUMNS


def test_expected_predictive_features_are_present(dataset):
    features, target = split_features_target(dataset)
    assert list(features.columns) == list(FEATURE_COLUMNS)
    assert "Type" in features.columns
    for column in NUMERICAL_FEATURES:
        assert column in features.columns
    assert target.name == TARGET_COLUMN
    assert len(features) == len(target) == len(dataset)


def test_get_feature_columns_matches_selection(dataset):
    assert get_feature_columns(dataset) == list(FEATURE_COLUMNS)


def test_failure_modes_remain_available_for_exploratory_analysis(dataset):
    modes = get_failure_mode_frame(dataset)
    assert list(modes.columns) == list(FAILURE_MODE_COLUMNS)
    assert len(modes) == len(dataset)


def test_uid_alias_is_excluded_when_present():
    frame = pd.DataFrame(
        {
            "UID": [1, 2],
            "Product ID": ["L1", "M1"],
            "Type": ["L", "M"],
            "Air temperature [K]": [298.0, 299.0],
            "Process temperature [K]": [308.0, 309.0],
            "Rotational speed [rpm]": [1500, 1600],
            "Torque [Nm]": [40.0, 42.0],
            "Tool wear [min]": [10, 20],
            TARGET_COLUMN: [0, 1],
            "TWF": [0, 0],
            "HDF": [0, 1],
            "PWF": [0, 0],
            "OSF": [0, 0],
            "RNF": [0, 0],
        }
    )
    features, _ = split_features_target(frame)
    assert "UID" not in features.columns
    assert "Product ID" not in features.columns
    assert "HDF" not in features.columns