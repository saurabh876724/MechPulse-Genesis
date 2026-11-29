import json

import numpy as np
import pandas as pd
import pytest
from sklearn.base import clone

from app.ml import model_training
from app.ml.data_validation import NUMERICAL_FEATURES
from app.ml.feature_selection import EXCLUDED_COLUMNS, FEATURE_COLUMNS
from app.ml.model_training import (
    build_random_forest_pipeline,
    build_xgboost_pipeline,
    calculate_scale_pos_weight,
    create_inner_validation_split,
    random_forest_search_space,
    run_training_experiment,
    xgboost_search_space,
)


def test_both_model_pipelines_train_and_predict(small_random_forest, small_xgboost, model_split):
    testing_features = model_split[1]
    for pipeline in (small_random_forest, small_xgboost):
        prediction = pipeline.predict(testing_features.head(20))
        probability = pipeline.predict_proba(testing_features.head(20))
        assert prediction.shape == (20,)
        assert probability.shape == (20, 2)
        assert set(np.unique(prediction)).issubset({0, 1})
        assert ((probability >= 0) & (probability <= 1)).all()


def test_fixed_random_seeds_are_reproducible(small_random_forest, small_xgboost, model_split):
    training_features, testing_features, training_target = model_split[0], model_split[1], model_split[2]
    sample = testing_features.head(50)
    for fitted in (small_random_forest, small_xgboost):
        repeated = clone(fitted).fit(training_features, training_target)
        np.testing.assert_allclose(
            fitted.predict_proba(sample),
            repeated.predict_proba(sample),
            rtol=0,
            atol=0,
        )


def test_scale_pos_weight_uses_training_labels_only(model_split):
    training_target = model_split[2]
    normal = int((training_target == 0).sum())
    failure = int((training_target == 1).sum())
    assert calculate_scale_pos_weight(training_target) == pytest.approx(normal / failure)


def test_inner_validation_split_is_disjoint_and_inside_training(model_split, dataset):
    training_target = model_split[2]
    fit_indices, validation_indices = create_inner_validation_split(training_target)
    assert len(fit_indices) == 6400
    assert len(validation_indices) == 1600
    assert set(fit_indices).isdisjoint(validation_indices)
    assert set(fit_indices).union(validation_indices) == set(range(len(training_target)))
    assert max(validation_indices) < len(training_target) < len(dataset)


def test_model_pipelines_exclude_target_and_leakage_columns(small_random_forest, small_xgboost):
    for pipeline in (small_random_forest, small_xgboost):
        preprocessor = pipeline.named_steps["preprocessor"]
        processed_names = set(preprocessor.get_feature_names_out())
        assert not processed_names.intersection(EXCLUDED_COLUMNS)
        selected_columns = []
        for _, _, columns in preprocessor.transformers_:
            selected_columns.extend(columns)
        assert set(selected_columns) == set(FEATURE_COLUMNS)


def test_random_forest_search_evaluates_required_parameters():
    configurations = random_forest_search_space()
    assert len(configurations) >= 4
    for parameter in ("n_estimators", "max_depth", "min_samples_split", "min_samples_leaf", "class_weight"):
        assert len({configuration[parameter] for configuration in configurations}) > 1
    assert all(configuration["class_weight"] in {"balanced", "balanced_subsample"} for configuration in configurations)


def test_xgboost_search_evaluates_required_parameters():
    configurations = xgboost_search_space()
    assert len(configurations) >= 4
    for parameter in ("n_estimators", "max_depth", "learning_rate", "subsample", "colsample_bytree"):
        assert len({configuration[parameter] for configuration in configurations}) > 1


def test_cpu_xgboost_configuration_does_not_enable_cuda(model_split):
    pipeline = build_xgboost_pipeline(calculate_scale_pos_weight(model_split[2]))
    parameters = pipeline.named_steps["classifier"].get_params()
    assert parameters["device"] == "cpu"
    assert parameters["tree_method"] == "hist"


def test_random_forest_default_uses_class_weighting():
    pipeline = build_random_forest_pipeline()
    assert pipeline.named_steps["classifier"].class_weight == "balanced"


def test_outer_test_mutation_cannot_change_tuning_and_metadata_is_strict_json(
    monkeypatch,
    dataset,
    dataset_path,
    tmp_path,
):
    monkeypatch.setattr(
        model_training,
        "random_forest_search_space",
        lambda: [{"n_estimators": 5, "max_depth": 2, "min_samples_split": 2, "min_samples_leaf": 1, "class_weight": "balanced", "n_jobs": 1}],
    )
    monkeypatch.setattr(
        model_training,
        "xgboost_search_space",
        lambda: [{"n_estimators": 5, "max_depth": 2, "learning_rate": 0.1, "subsample": 0.8, "colsample_bytree": 0.8, "n_jobs": 1}],
    )
    frame = dataset.iloc[:1200].copy()
    baseline = run_training_experiment(frame, dataset_path, save_dir=tmp_path)
    test_positions = baseline["metadata"]["split"]["outer"]["test_indices"]

    mutated = frame.copy()
    mutated[list(NUMERICAL_FEATURES)] = mutated[list(NUMERICAL_FEATURES)].astype(float)
    for column in NUMERICAL_FEATURES:
        column_index = mutated.columns.get_loc(column)
        mutated.iloc[test_positions, column_index] = (
            mutated.iloc[test_positions, column_index] * 1.7 + 25
        )
    changed = run_training_experiment(mutated, dataset_path)

    assert changed["selected_model"] == baseline["selected_model"]
    assert changed["metadata"]["split"]["outer"] == baseline["metadata"]["split"]["outer"]
    for name in ("random_forest", "xgboost"):
        assert changed["metadata"]["models"][name]["selected_parameters"] == baseline["metadata"]["models"][name]["selected_parameters"]
        assert changed["metadata"]["models"][name]["decision_threshold"] == baseline["metadata"]["models"][name]["decision_threshold"]
        assert changed["metadata"]["models"][name]["validation_metrics"] == baseline["metadata"]["models"][name]["validation_metrics"]
        assert not np.array_equal(changed["test_probabilities"][name], baseline["test_probabilities"][name])
        original_imputer = baseline["pipelines"][name].named_steps["preprocessor"].named_transformers_["numerical"].named_steps["imputer"]
        changed_imputer = changed["pipelines"][name].named_steps["preprocessor"].named_transformers_["numerical"].named_steps["imputer"]
        np.testing.assert_array_equal(changed_imputer.statistics_, original_imputer.statistics_)

    def reject_nonstandard_constant(value):
        raise AssertionError(f"Non-standard JSON constant: {value}")

    metadata = json.loads(
        (tmp_path / "model_metadata.json").read_text(encoding="utf-8"),
        parse_constant=reject_nonstandard_constant,
    )
    assert metadata["models"]["xgboost"]["classifier_configuration"]["missing"] is None