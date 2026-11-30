from dataclasses import replace

import pytest
from pydantic import ValidationError

from app.simulator.profiles import DEFAULT_EQUIPMENT_PROFILES, SensorBounds
from app.simulator.schemas import OperatingCondition, SensorSettings
from app.simulator.sensors import SensorGenerator

SENSOR_KEYS = {
    "air_temperature_k",
    "process_temperature_k",
    "rotational_speed_rpm",
    "torque_nm",
    "tool_wear_min",
    "pressure_bar",
    "vibration_mm_s",
}


def test_fixed_seed_reproduces_sensor_values():
    profile = DEFAULT_EQUIPMENT_PROFILES["MCH-001"]
    first = SensorGenerator(profile, seed=123, settings=SensorSettings(warning_ramp_ticks=2))
    second = SensorGenerator(profile, seed=123, settings=SensorSettings(warning_ramp_ticks=2))
    for condition in (OperatingCondition.NORMAL, OperatingCondition.WARNING, OperatingCondition.CRITICAL):
        assert first.generate(condition) == second.generate(condition)


@pytest.mark.parametrize("condition", list(OperatingCondition))
def test_every_mode_generates_all_seven_sensor_channels(condition):
    generator = SensorGenerator(DEFAULT_EQUIPMENT_PROFILES["MCH-002"], seed=7)
    for _ in range(6):
        values = generator.generate(condition)
    assert set(values) == SENSOR_KEYS
    assert all(isinstance(value, float) for value in values.values())
    assert all(value >= 0 for value in values.values())
    assert values["air_temperature_k"] > 0
    assert values["process_temperature_k"] > 0
    assert values["rotational_speed_rpm"] > 0
    assert values["torque_nm"] > 0


def test_warning_and_critical_deviations_increase_in_severity():
    profile = DEFAULT_EQUIPMENT_PROFILES["MCH-003"]
    outputs = {}
    for condition in (OperatingCondition.NORMAL, OperatingCondition.WARNING, OperatingCondition.CRITICAL):
        generator = SensorGenerator(profile, seed=99)
        for _ in range(6):
            outputs[condition] = generator.generate(condition)

    normal = outputs[OperatingCondition.NORMAL]
    warning = outputs[OperatingCondition.WARNING]
    critical = outputs[OperatingCondition.CRITICAL]
    assert warning["air_temperature_k"] > normal["air_temperature_k"]
    assert warning["vibration_mm_s"] > normal["vibration_mm_s"]
    assert warning["torque_nm"] > normal["torque_nm"]
    assert warning["rotational_speed_rpm"] < normal["rotational_speed_rpm"]
    assert critical["air_temperature_k"] > warning["air_temperature_k"]
    assert critical["vibration_mm_s"] > warning["vibration_mm_s"]
    assert critical["torque_nm"] > warning["torque_nm"]
    assert critical["tool_wear_min"] > warning["tool_wear_min"] > normal["tool_wear_min"]


def test_configurable_bounds_and_noise_are_respected():
    profile = replace(
        DEFAULT_EQUIPMENT_PROFILES["MCH-001"],
        bounds=SensorBounds(air_temperature_k=(299.0, 301.0), vibration_mm_s=(0.0, 1.0)),
    )
    generator = SensorGenerator(profile, seed=5, settings=SensorSettings(noise_scale=20))
    for _ in range(5):
        values = generator.generate(OperatingCondition.CRITICAL)
        assert 299.0 <= values["air_temperature_k"] <= 301.0
        assert 0.0 <= values["vibration_mm_s"] <= 1.0


@pytest.mark.parametrize(
    "values",
    [
        {"noise_scale": 0},
        {"warning_ramp_ticks": 0},
        {"critical_ramp_ticks": -1},
        {"noise_scale": float("inf")},
        {"noise_scale": float("nan")},
        {"noise_scale": True},
        {"warning_ramp_ticks": 1.0},
    ],
)
def test_invalid_sensor_settings_are_rejected(values):
    with pytest.raises(ValidationError):
        SensorSettings(**values)
