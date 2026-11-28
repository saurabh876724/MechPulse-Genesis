import numpy as np
import pandas as pd
import pytest

from app.ml.data_validation import NUMERICAL_FEATURES
from app.ml.feature_selection import FEATURE_COLUMNS
from app.ml.preprocessing import (
    build_preprocessor,
    compute_training_class_weights,
    fit_preprocessor,
    load_preprocessor,
    oversample_training_data,
    save_preprocessor,
    stratified_split,
    transform_features,
)


@pytest.fixture(scope="module")
def split_data(dataset):
    return stratified_split(dataset)


@pytest.fixture(scope="module")
def fitted_preprocessor(split_data):
    training_features = split_data[0]
    return fit_preprocessor(training_features)


def test_train_test_dimensions(split_data):
    training_features, testing_features, training_target, testing_target, _, _ = split_data
    assert len(training_features) == 8000
    assert len(testing_features) == 2000
    assert len(training_target) == 8000
    assert len(testing_target) == 2000
    assert training_features.shape[1] == len(FEATURE_COLUMNS)
    assert testing_features.shape[1] == len(FEATURE_COLUMNS)


def test_split_is_stratified(split_data, dataset):
    _, _, training_target, testing_target, _, _ = split_data
    train_rate = training_target.mean()
    test_rate = testing_target.mean()
    full_rate = dataset["Machine failure"].mean()
    assert abs(train_rate - test_rate) < 0.005
    assert abs(train_rate - full_rate) < 0.005
    assert int(training_target.sum() + testing_target.sum()) == int(dataset["Machine failure"].sum())


def test_train_and_test_indices_do_not_overlap(split_data, dataset):
    _, _, _, _, train_indices, test_indices = split_data
    assert set(train_indices).isdisjoint(test_indices)
    assert len(train_indices) + len(test_indices) == len(dataset)
    assert set(train_indices).union(test_indices) == set(range(len(dataset)))


def test_preprocessor_fits_training_statistics_only(split_data, fitted_preprocessor):
    training_features = split_data[0]
    numerical_imputer = fitted_preprocessor.named_transformers_["numerical"].named_steps["imputer"]
    expected_medians = training_features[list(NUMERICAL_FEATURES)].median().to_numpy()
    np.testing.assert_allclose(numerical_imputer.statistics_, expected_medians)

    categorical_imputer = fitted_preprocessor.named_transformers_["categorical"].named_steps["imputer"]
    expected_mode = training_features["Type"].mode().iloc[0]
    assert categorical_imputer.statistics_[0] == expected_mode


def test_transform_produces_finite_matrices(split_data, fitted_preprocessor):
    training_features, testing_features = split_data[0], split_data[1]
    training_matrix = transform_features(fitted_preprocessor, training_features)
    testing_matrix = transform_features(fitted_preprocessor, testing_features)
    assert training_matrix.shape == (8000, 8)
    assert testing_matrix.shape == (2000, 8)
    assert np.isfinite(training_matrix).all()
    assert np.isfinite(testing_matrix).all()


def test_preprocessing_works_on_unseen_records(fitted_preprocessor):
    unseen = pd.DataFrame(
        [
            ["L", 298.1, 308.6, 1500, 40.0, 10],
            ["UNKNOWN", 299.0, 309.0, 1600, 45.0, 20],
            ["M", 300.0, 310.0, 1700, np.nan, 30],
        ],
        columns=list(FEATURE_COLUMNS),
    )
    matrix = transform_features(fitted_preprocessor, unseen)
    assert matrix.shape == (3, 8)
    assert np.isfinite(matrix).all()
    np.testing.assert_array_equal(matrix[1, 5:], np.zeros(3))


def test_transforming_test_data_does_not_change_fitted_state(split_data, fitted_preprocessor):
    testing_features = split_data[1]
    numerical_imputer = fitted_preprocessor.named_transformers_["numerical"].named_steps["imputer"]
    before = numerical_imputer.statistics_.copy()
    transform_features(fitted_preprocessor, testing_features)
    np.testing.assert_array_equal(numerical_imputer.statistics_, before)


def test_repeated_execution_is_reproducible(dataset):
    first = stratified_split(dataset)
    second = stratified_split(dataset)
    np.testing.assert_array_equal(first[4], second[4])
    np.testing.assert_array_equal(first[5], second[5])

    first_preprocessor = fit_preprocessor(first[0])
    second_preprocessor = fit_preprocessor(second[0])
    np.testing.assert_array_equal(
        transform_features(first_preprocessor, first[1]),
        transform_features(second_preprocessor, second[1]),
    )


def test_serialized_preprocessor_can_be_loaded_and_used(split_data, fitted_preprocessor, tmp_path):
    testing_features = split_data[1]
    expected = transform_features(fitted_preprocessor, testing_features)
    artifact = save_preprocessor(fitted_preprocessor, tmp_path / "preprocessor.joblib")
    loaded = load_preprocessor(artifact)
    actual = transform_features(loaded, testing_features)
    np.testing.assert_array_equal(actual, expected)


def test_class_weights_are_computed_from_training_target(split_data):
    training_target = split_data[2]
    weights = compute_training_class_weights(training_target)
    assert set(weights) == {0, 1}
    assert weights[1] > weights[0]
    normal_count = int((training_target == 0).sum())
    failure_count = int((training_target == 1).sum())
    assert np.isclose(weights[0] * normal_count, weights[1] * failure_count)


def test_optional_oversampling_applies_only_to_training_data(split_data):
    training_features, _, training_target, _, _, _ = split_data
    original_counts = training_target.value_counts()
    resampled_features, resampled_target = oversample_training_data(training_features, training_target)
    majority_count = int(original_counts.max())
    assert len(resampled_features) == len(resampled_target) == 2 * majority_count
    assert int((resampled_target == 0).sum()) == majority_count
    assert int((resampled_target == 1).sum()) == majority_count
    pd.testing.assert_series_equal(training_target.value_counts().sort_index(), original_counts.sort_index())


def test_unfitted_preprocessor_cannot_transform(split_data):
    preprocessor = build_preprocessor()
    with pytest.raises(Exception):
        transform_features(preprocessor, split_data[1])