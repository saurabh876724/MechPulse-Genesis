"""Training-derived sensor baselines and illustrative equipment profiles."""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class SensorBaseline:
    air_temperature_k: float
    process_temperature_k: float
    rotational_speed_rpm: float
    torque_nm: float
    tool_wear_min: float
    pressure_bar: float
    vibration_mm_s: float
    air_temperature_std: float
    process_temperature_std: float
    rotational_speed_std: float
    torque_std: float
    tool_wear_std: float
    pressure_std: float
    vibration_std: float

    def __post_init__(self) -> None:
        for name in (
            "air_temperature_std",
            "process_temperature_std",
            "rotational_speed_std",
            "torque_std",
            "tool_wear_std",
            "pressure_std",
            "vibration_std",
        ):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be non-negative.")


@dataclass(frozen=True)
class SensorBounds:
    air_temperature_k: tuple[float, float] = (250.0, 400.0)
    process_temperature_k: tuple[float, float] = (250.0, 450.0)
    rotational_speed_rpm: tuple[float, float] = (1.0, 4000.0)
    torque_nm: tuple[float, float] = (0.1, 200.0)
    tool_wear_min: tuple[float, float] = (0.0, 1000.0)
    pressure_bar: tuple[float, float] = (0.0, 20.0)
    vibration_mm_s: tuple[float, float] = (0.0, 50.0)

    def __post_init__(self) -> None:
        for name, (lower, upper) in self.__dict__.items():
            if lower < 0 or lower > upper:
                raise ValueError(f"Invalid illustrative bounds for {name}.")


@dataclass(frozen=True)
class ModeDeviation:
    air_temperature_k: float
    process_temperature_k: float
    rotational_speed_factor: float
    torque_factor: float
    pressure_bar: float
    vibration_mm_s: float
    tool_wear_increment: float

    def __post_init__(self) -> None:
        if self.rotational_speed_factor <= 0 or self.torque_factor <= 0:
            raise ValueError("Speed and torque factors must be positive.")
        if self.tool_wear_increment < 0:
            raise ValueError("Tool wear increment must be non-negative.")


@dataclass(frozen=True)
class EquipmentProfile:
    equipment_type: str
    product_type: str
    baseline: SensorBaseline
    bounds: SensorBounds
    warning: ModeDeviation
    critical: ModeDeviation

    def __post_init__(self) -> None:
        if self.product_type not in {"L", "M", "H"}:
            raise ValueError("product_type must be L, M, or H.")
        if not self.equipment_type.strip():
            raise ValueError("equipment_type must not be blank.")


# Means and standard deviations come from the 8,000-row outer-training split.
TRAINING_BASELINES = {
    "L": SensorBaseline(
        air_temperature_k=300.017930,
        process_temperature_k=310.010973,
        rotational_speed_rpm=1539.327950,
        torque_nm=40.064576,
        tool_wear_min=108.464596,
        pressure_bar=0.0,
        vibration_mm_s=0.0,
        air_temperature_std=1.983164,
        process_temperature_std=1.468342,
        rotational_speed_std=180.602127,
        torque_std=10.080100,
        tool_wear_std=64.014361,
        pressure_std=0.0,
        vibration_std=0.0,
    ),
    "M": SensorBaseline(
        air_temperature_k=300.018312,
        process_temperature_k=310.015750,
        rotational_speed_rpm=1539.774885,
        torque_nm=39.911298,
        tool_wear_min=106.564889,
        pressure_bar=0.0,
        vibration_mm_s=0.0,
        air_temperature_std=2.012067,
        process_temperature_std=1.497721,
        rotational_speed_std=183.349954,
        torque_std=10.019721,
        tool_wear_std=63.015028,
        pressure_std=0.0,
        vibration_std=0.0,
    ),
    "H": SensorBaseline(
        air_temperature_k=299.890241,
        process_temperature_k=309.946768,
        rotational_speed_rpm=1538.272497,
        torque_nm=39.906464,
        tool_wear_min=106.292776,
        pressure_bar=0.0,
        vibration_mm_s=0.0,
        air_temperature_std=2.032757,
        process_temperature_std=1.492045,
        rotational_speed_std=176.282251,
        torque_std=9.649808,
        tool_wear_std=62.935865,
        pressure_std=0.0,
        vibration_std=0.0,
    ),
}

WARNING_DEVIATION = ModeDeviation(
    air_temperature_k=5.0,
    process_temperature_k=7.0,
    rotational_speed_factor=0.92,
    torque_factor=1.18,
    pressure_bar=0.4,
    vibration_mm_s=1.5,
    tool_wear_increment=0.8,
)

CRITICAL_DEVIATION = ModeDeviation(
    air_temperature_k=15.0,
    process_temperature_k=20.0,
    rotational_speed_factor=0.75,
    torque_factor=1.45,
    pressure_bar=1.2,
    vibration_mm_s=4.5,
    tool_wear_increment=1.5,
)

NORMAL_TOOL_WEAR_INCREMENT = 0.05


def _profile(
    equipment_type: str,
    product_type: str,
    pressure_mean: float,
    pressure_std: float,
    vibration_mean: float,
    vibration_std: float,
) -> EquipmentProfile:
    baseline = replace(
        TRAINING_BASELINES[product_type],
        pressure_bar=pressure_mean,
        pressure_std=pressure_std,
        vibration_mm_s=vibration_mean,
        vibration_std=vibration_std,
    )
    return EquipmentProfile(
        equipment_type=equipment_type,
        product_type=product_type,
        baseline=baseline,
        bounds=SensorBounds(),
        warning=WARNING_DEVIATION,
        critical=CRITICAL_DEVIATION,
    )


DEFAULT_EQUIPMENT_PROFILES = {
    "MCH-001": _profile("Industrial Motor", "M", 5.0, 0.30, 2.0, 0.30),
    "MCH-002": _profile("Industrial Pump", "L", 4.5, 0.40, 2.2, 0.40),
    "MCH-003": _profile("Industrial Compressor", "H", 7.0, 0.50, 3.0, 0.50),
    "MCH-004": _profile("Industrial Fan", "M", 2.0, 0.20, 1.8, 0.30),
    "MCH-005": _profile("Industrial Conveyor", "L", 3.0, 0.30, 2.5, 0.40),
}
