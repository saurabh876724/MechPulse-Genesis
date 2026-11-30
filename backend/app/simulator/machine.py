"""Independent state and reading history for one virtual machine."""

from __future__ import annotations

from datetime import datetime

from .profiles import EquipmentProfile
from .schemas import MachineConfig, OperatingCondition, SensorReading, SensorSettings, SimulationStatus
from .sensors import SensorGenerator


class VirtualMachine:
    def __init__(
        self,
        config: MachineConfig,
        profile: EquipmentProfile,
        seed: int,
        sensor_settings: SensorSettings | None = None,
    ) -> None:
        if config.equipment_type != profile.equipment_type:
            raise ValueError("Machine equipment_type does not match its profile.")
        if config.product_type != profile.product_type:
            raise ValueError("Machine product_type does not match its profile.")
        self.config = config
        self.profile = profile
        self.sensor_settings = sensor_settings or SensorSettings()
        self._sensors = SensorGenerator(profile, seed, self.sensor_settings)
        self.operating_condition = config.initial_condition
        self.status = SimulationStatus.STOPPED
        self.current_reading: SensorReading | None = None
        self.last_error: str | None = None
        self._sequence_number = 0
        self._history: list[SensorReading] = []

    @property
    def machine_id(self) -> str:
        return self.config.machine_id

    @property
    def equipment_type(self) -> str:
        return self.config.equipment_type

    @property
    def product_type(self) -> str:
        return self.config.product_type

    def start(self) -> None:
        self.status = SimulationStatus.RUNNING
        self.last_error = None

    def stop(self) -> None:
        self.status = SimulationStatus.STOPPED

    def set_condition(self, condition: OperatingCondition | str) -> None:
        self.operating_condition = OperatingCondition(condition)

    def mark_error(self, message: str) -> None:
        self.status = SimulationStatus.ERROR
        self.last_error = message

    def generate_reading(
        self,
        timestamp: datetime,
        session_id: str,
        simulator_version: str,
    ) -> SensorReading:
        if self.status != SimulationStatus.RUNNING:
            raise RuntimeError(f"Machine {self.machine_id} is not running.")
        values = self._sensors.generate(self.operating_condition)
        reading = SensorReading(
            machine_id=self.machine_id,
            equipment_type=self.equipment_type,
            product_type=self.product_type,
            timestamp=timestamp,
            **values,
            operating_condition=self.operating_condition,
            session_id=session_id,
            sequence_number=self._sequence_number + 1,
            simulator_version=simulator_version,
        )
        self._sequence_number = reading.sequence_number
        self.current_reading = reading
        self._history.append(reading)
        return reading

    def get_history(self) -> list[SensorReading]:
        return list(self._history)
