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


def test_duplicate_prediction_columns_are_rejected(small_random_forest, model_split):
    records = model_split[1].head(2).copy()
    records.columns = ["Type", "Type", *FEATURE_COLUMNS[2:]]
    with pytest.raises(ValueError, match="duplicate columns"):
        predict_failure(small_random_forest, records)


def test_invalid_classifier_probabilities_are_rejected(small_random_forest, model_split, monkeypatch):
    classifier = small_random_forest.named_steps["classifier"]

    def invalid_probabilities(features):
        return np.tile([0.5, 1.5], (len(features), 1))

    monkeypatch.setattr(classifier, "predict_proba", invalid_probabilities)
    with pytest.raises(ValueError, match="invalid failure probabilities"):
        predict_failure_probability(small_random_forest, model_split[1].head(3))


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

def _bundle(small_random_forest, tmp_path, threshold=0.3):
    import json

    import joblib

    from app.ml.model_loader import compute_file_sha256, load_model_bundle

    artifact = tmp_path / "random_forest.joblib"
    joblib.dump(small_random_forest, artifact)
    metadata = {
        "feature_selection": {"target": "Machine failure", "raw_features": list(FEATURE_COLUMNS)},
        "models": {
            "random_forest": {
                "model_name": "random_forest",
                "model_version": "1.0.0",
                "artifact": str(artifact),
                "decision_threshold": threshold,
                "artifact_sha256": compute_file_sha256(artifact),
                "positive_class_label": 1,
            }
        },
    }
    path = tmp_path / "model_metadata.json"
    path.write_text(json.dumps(metadata), encoding="utf-8")
    return load_model_bundle("random_forest", model_dir=tmp_path, metadata_path=path)


def test_bundle_prediction_uses_metadata_threshold_not_default(small_random_forest, model_split, tmp_path, monkeypatch):
    from app.ml.prediction import predict_failure_from_bundle

    bundle = _bundle(small_random_forest, tmp_path, threshold=0.3)
    classifier = bundle.pipeline.named_steps["classifier"]

    def fixed_probabilities(features):
        return np.tile([0.6, 0.4], (len(features), 1))

    monkeypatch.setattr(classifier, "predict_proba", fixed_probabilities)
    result = predict_failure_from_bundle(bundle, model_split[1].head(4))

    assert (result["decision_threshold"] == 0.3).all()
    assert (result["model_version"] == "1.0.0").all()
    assert "threshold" not in result.columns
    np.testing.assert_allclose(result["failure_probability"], 0.4)
    assert (result["prediction"] == 1).all()
    default = predict_failure(bundle.pipeline, model_split[1].head(4), threshold=0.5)
    assert (default["prediction"] == 0).all()


@pytest.mark.parametrize(
    ("record", "message"),
    [
        ({"Type": "L", "Air temperature [K]": 298.0, "Process temperature [K]": 308.0, "Rotational speed [rpm]": 1500.0, "Torque [Nm]": 40.0, "Tool wear [min]": 10.0, "Pressure [bar]": 3.0}, "Pressure"),
        ({"Type": "L", "Air temperature [K]": 298.0, "Process temperature [K]": 308.0, "Rotational speed [rpm]": 1500.0, "Torque [Nm]": 40.0, "Tool wear [min]": 10.0, "Vibration [mm/s]": 2.0}, "Vibration"),
        ({"Type": "X", "Air temperature [K]": 298.0, "Process temperature [K]": 308.0, "Rotational speed [rpm]": 1500.0, "Torque [Nm]": 40.0, "Tool wear [min]": 10.0}, "Type"),
        ({"Type": "L", "Air temperature [K]": float("nan"), "Process temperature [K]": 308.0, "Rotational speed [rpm]": 1500.0, "Torque [Nm]": 40.0, "Tool wear [min]": 10.0}, "nan"),
        ({"Type": "L", "Air temperature [K]": float("inf"), "Process temperature [K]": 308.0, "Rotational speed [rpm]": 1500.0, "Torque [Nm]": 40.0, "Tool wear [min]": 10.0}, "inf"),
        ({"Type": "L", "Air temperature [K]": -5.0, "Process temperature [K]": 308.0, "Rotational speed [rpm]": 1500.0, "Torque [Nm]": 40.0, "Tool wear [min]": 10.0}, "greater than 0"),
        ({"Type": "L", "Air temperature [K]": 298.0, "Process temperature [K]": 308.0, "Rotational speed [rpm]": 1500.0, "Torque [Nm]": 40.0, "Tool wear [min]": -1.0}, "greater than or equal to 0"),
    ],
)
def test_strict_feature_contract_rejects_invalid_records(small_random_forest, tmp_path, record, message):
    from app.ml.prediction import predict_failure_from_bundle

    bundle = _bundle(small_random_forest, tmp_path)
    with pytest.raises(ValueError, match=message):
        predict_failure_from_bundle(bundle, record)


def test_extra_dataframe_columns_are_rejected_by_strict_contract(small_random_forest, model_split, tmp_path):
    from app.ml.prediction import predict_failure_from_bundle

    bundle = _bundle(small_random_forest, tmp_path)
    records = model_split[1].head(5).copy()
    records["Pressure [bar]"] = 3.0
    with pytest.raises(ValueError, match="Unexpected prediction columns"):
        predict_failure_from_bundle(bundle, records)


def test_provenance_is_passed_through_not_into_features(small_random_forest, model_split, tmp_path):
    from app.ml.inference_schemas import PredictionProvenance
    from app.ml.prediction import predict_failure_from_bundle

    bundle = _bundle(small_random_forest, tmp_path)
    record = model_split[1].head(1).iloc[0].to_dict()
    baseline = predict_failure_from_bundle(bundle, [record])
    provenance = PredictionProvenance(
        machine_id="MCH-002",
        data_source="SIMULATED",
        is_synthetic=True,
        recorded_at_utc="2026-11-30T00:00:10Z",
    )
    with_provenance = predict_failure_from_bundle(bundle, [record], provenance)

    assert with_provenance.loc[0, "machine_id"] == "MCH-002"
    assert with_provenance.loc[0, "data_source"] == "SIMULATED"
    assert bool(with_provenance.loc[0, "is_synthetic"]) is True
    assert with_provenance.loc[0, "recorded_at_utc"].isoformat() == "2026-11-30T00:00:10+00:00"
    assert with_provenance.loc[0, "failure_probability"] == baseline.loc[0, "failure_probability"]


def test_provenance_requires_timezone(small_random_forest, model_split, tmp_path):
    from app.ml.prediction import predict_failure_from_bundle

    bundle = _bundle(small_random_forest, tmp_path)
    record = model_split[1].head(1).iloc[0].to_dict()
    with pytest.raises(ValueError, match="timezone"):
        predict_failure_from_bundle(bundle, [record], {"recorded_at_utc": "2026-11-30T00:00:10"})
