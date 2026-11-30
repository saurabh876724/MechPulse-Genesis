from datetime import datetime, timezone

import pandas as pd
import pytest

from app.anomaly.feature_extractor import (
    ANOMALY_FEATURES,
    extract_feature_frame,
    extract_feature_matrix,
    reading_features,
    validate_feature_schema,
)
from app.anomaly.schemas import EXCLUDED_ANOMALY_FEATURES
from app.simulator.schemas import MachineConfig, SensorReading


def make_reading(machine_id: str = "MCH-001") -> SensorReading:
    from app.simulator.machine import VirtualMachine
    from app.simulator.profiles import DEFAULT_EQUIPMENT_PROFILES

    profile = DEFAULT_EQUIPMENT_PROFILES[machine_id]
    machine = VirtualMachine(
        MachineConfig(
            machine_id=machine_id,
            equipment_type=profile.equipment_type,
            product_type=profile.product_type,
        ),
        profile,
        42,
    )
    machine.start()
    return machine.generate_reading(
        datetime(2026, 11, 30, tzinfo=timezone.utc),
        "FEATURE-TEST",
        "1.0.0",
    )


def test_simulator_reading_extracts_exact_seven_feature_order():
    reading = make_reading()
    features = extract_feature_frame(reading)

    assert tuple(features.columns) == ANOMALY_FEATURES
    assert features.shape == (1, 7)
    assert reading_features(reading) == {
        name: float(getattr(reading, name)) for name in ANOMALY_FEATURES
    }
    assert set(EXCLUDED_ANOMALY_FEATURES).isdisjoint(features.columns)


def test_dataframe_metadata_is_ignored_and_matrix_is_numeric():
    reading = make_reading()
    frame = pd.DataFrame([reading.model_dump(mode="json")])
    extracted = extract_feature_frame(frame)
    matrix = extract_feature_matrix(frame)

    assert tuple(extracted.columns) == ANOMALY_FEATURES
    assert matrix.shape == (1, 7)
    assert matrix.dtype == float
    assert "machine_id" not in extracted.columns
    assert "session_id" not in extracted.columns


def test_missing_feature_is_rejected():
    frame = pd.DataFrame([make_reading().model_dump(mode="json")]).drop(
        columns=["pressure_bar"]
    )
    with pytest.raises(ValueError, match="pressure_bar"):
        extract_feature_frame(frame)


@pytest.mark.parametrize(
    ("feature", "value"),
    [
        ("air_temperature_k", float("nan")),
        ("process_temperature_k", float("inf")),
        ("rotational_speed_rpm", -1),
        ("torque_nm", 0),
        ("tool_wear_min", -0.1),
        ("pressure_bar", -1),
        ("vibration_mm_s", -1),
        ("torque_nm", True),
        ("torque_nm", "not-a-number"),
    ],
)
def test_invalid_sensor_values_are_rejected(feature, value):
    frame = pd.DataFrame([make_reading().model_dump(mode="json")])
    frame[feature] = value
    with pytest.raises(ValueError):
        extract_feature_frame(frame)


def test_mixed_boolean_and_complex_values_are_rejected():
    frame = pd.DataFrame([make_reading().model_dump(mode="json") for _ in range(2)])
    frame["torque_nm"] = pd.Series([True, 40.0], dtype=object)
    with pytest.raises(ValueError, match="boolean"):
        extract_feature_frame(frame)

    frame["torque_nm"] = pd.Series([1 + 2j, 40 + 0j], dtype=object)
    with pytest.raises(ValueError, match="real numeric"):
        extract_feature_frame(frame)


def test_empty_and_unvalidated_inputs_are_rejected():
    with pytest.raises(ValueError, match="empty"):
        extract_feature_frame(pd.DataFrame(columns=ANOMALY_FEATURES))
    with pytest.raises(TypeError, match="SensorReading"):
        extract_feature_frame([{"torque_nm": 40.0}])
    with pytest.raises(ValueError, match="schema"):
        validate_feature_schema(reversed(ANOMALY_FEATURES))
