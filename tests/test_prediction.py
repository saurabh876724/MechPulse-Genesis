import numpy as np
import pandas as pd
import pytest

from app.ml.feature_selection import FEATURE_COLUMNS
from app.ml.prediction import predict_failure, predict_failure_probability


def test_prediction_outputs_have_expected_shape(small_random_forest, small_xgboost, model_split):
    records = model_split[1].head(25)
    for pipeline in (small_random_forest, small_xgboost):
        probability = predict_failure_probability(pipeline, records)
        result = predict_failure(pipeline, records, threshold=0.4)
        assert probability.shape == (25,)
        assert result.shape == (25, 3)
        assert set(result["prediction"].unique()).issubset({0, 1})
        assert ((result["failure_probability"] >= 0) & (result["failure_probability"] <= 1)).all()


def test_prediction_works_on_unseen_records_with_missing_values(small_random_forest):
    unseen = pd.DataFrame(
        [
            ["NEW_TYPE", 299.0, 309.0, 1550.0, 42.0, 15],
            ["M", np.nan, 311.0, 1700.0, 55.0, 200],
        ],
        columns=list(FEATURE_COLUMNS),
    )
    result = predict_failure(small_random_forest, unseen)
    assert len(result) == 2
    assert np.isfinite(result["failure_probability"]).all()


def test_missing_required_columns_raise_clear_error(small_random_forest):
    records = pd.DataFrame({"Type": ["L"]})
    with pytest.raises(ValueError, match="Missing required prediction columns"):
        predict_failure(small_random_forest, records)


def test_unexpected_extra_columns_are_ignored(small_random_forest, model_split):
    records = model_split[1].head(10).copy()
    baseline = predict_failure_probability(small_random_forest, records)
    records["unexpected_sensor"] = 999
    with_extra = predict_failure_probability(small_random_forest, records)
    np.testing.assert_array_equal(baseline, with_extra)


def test_non_dataframe_input_raises_type_error(small_random_forest):
    with pytest.raises(TypeError, match="pandas DataFrame"):
        predict_failure(small_random_forest, [{"Type": "L"}])


def test_invalid_threshold_is_rejected(small_random_forest, model_split):
    with pytest.raises(ValueError, match="Threshold"):
        predict_failure(small_random_forest, model_split[1].head(2), threshold=1.5)


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("Torque [Nm]", -1.0, "strictly positive"),
        ("Tool wear [min]", -1.0, "non-negative"),
        ("Air temperature [K]", np.inf, "finite numeric"),
        ("Rotational speed [rpm]", "not-a-number", "finite numeric"),
    ],
)
def test_invalid_numeric_prediction_values_are_rejected(
    small_random_forest,
    model_split,
    column,
    value,
    message,
):
    records = model_split[1].head(1).copy()
    records[column] = value
    with pytest.raises(ValueError, match=message):
        predict_failure_probability(small_random_forest, records)