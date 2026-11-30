"""Reproducible synthetic sensor generation for virtual machines."""

from __future__ import annotations

import numpy as np

from .profiles import EquipmentProfile, NORMAL_TOOL_WEAR_INCREMENT
from .schemas import OperatingCondition, SensorSettings


class SensorGenerator:
    def __init__(
        self,
        profile: EquipmentProfile,
        seed: int,
        settings: SensorSettings | None = None,
    ) -> None:
        if seed < 0:
            raise ValueError("Sensor seed must be non-negative.")
        self.profile = profile
        self.settings = settings or SensorSettings()
        self._rng = np.random.default_rng(seed)
        self._condition = OperatingCondition.NORMAL
        self._condition_ticks = 0
        self._tool_wear = max(
            0.0,
            float(self._rng.normal(profile.baseline.tool_wear_min, profile.baseline.tool_wear_std * 0.5)),
        )

    def _sample(self, mean: float, std: float) -> float:
        return float(self._rng.normal(mean, std * self.settings.noise_scale))

    def _ramp(self, condition: OperatingCondition) -> float:
        if condition == OperatingCondition.NORMAL:
            return 1.0
        ticks = (
            self.settings.warning_ramp_ticks
            if condition == OperatingCondition.WARNING
            else self.settings.critical_ramp_ticks
        )
        return min(1.0, self._condition_ticks / ticks)

    @staticmethod
    def _clamp(value: float, bounds: tuple[float, float]) -> float:
        return round(max(bounds[0], min(bounds[1], value)), 3)

    def generate(self, condition: OperatingCondition) -> dict[str, float]:
        condition = OperatingCondition(condition)
        if condition != self._condition:
            self._condition = condition
            self._condition_ticks = 0
        self._condition_ticks += 1
        ramp = self._ramp(condition)
        baseline = self.profile.baseline
        bounds = self.profile.bounds

        air = self._sample(baseline.air_temperature_k, baseline.air_temperature_std)
        process = self._sample(baseline.process_temperature_k, baseline.process_temperature_std)
        speed = self._sample(baseline.rotational_speed_rpm, baseline.rotational_speed_std)
        torque = self._sample(baseline.torque_nm, baseline.torque_std)
        pressure = self._sample(baseline.pressure_bar, baseline.pressure_std)
        vibration = self._sample(baseline.vibration_mm_s, baseline.vibration_std)

        wear_increment = NORMAL_TOOL_WEAR_INCREMENT
        if condition == OperatingCondition.WARNING:
            deviation = self.profile.warning
            air += deviation.air_temperature_k * ramp
            process += deviation.process_temperature_k * ramp
            speed *= 1 + (deviation.rotational_speed_factor - 1) * ramp
            torque *= 1 + (deviation.torque_factor - 1) * ramp
            pressure += deviation.pressure_bar * ramp
            vibration += deviation.vibration_mm_s * ramp
            wear_increment = deviation.tool_wear_increment * ramp
        elif condition == OperatingCondition.CRITICAL:
            deviation = self.profile.critical
            air += deviation.air_temperature_k * ramp
            process += deviation.process_temperature_k * ramp
            speed *= 1 + (deviation.rotational_speed_factor - 1) * ramp
            torque *= 1 + (deviation.torque_factor - 1) * ramp
            pressure += deviation.pressure_bar * ramp
            vibration += deviation.vibration_mm_s * ramp
            wear_increment = deviation.tool_wear_increment * ramp

        self._tool_wear += wear_increment
        return {
            "air_temperature_k": self._clamp(air, bounds.air_temperature_k),
            "process_temperature_k": self._clamp(process, bounds.process_temperature_k),
            "rotational_speed_rpm": self._clamp(speed, bounds.rotational_speed_rpm),
            "torque_nm": self._clamp(torque, bounds.torque_nm),
            "tool_wear_min": self._clamp(self._tool_wear, bounds.tool_wear_min),
            "pressure_bar": self._clamp(pressure, bounds.pressure_bar),
            "vibration_mm_s": self._clamp(vibration, bounds.vibration_mm_s),
        }
