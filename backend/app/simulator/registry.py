"""Machine registry with unique identities and failure-isolated generation."""

from __future__ import annotations

from datetime import datetime

from .machine import VirtualMachine
from .profiles import DEFAULT_EQUIPMENT_PROFILES, EquipmentProfile
from .schemas import MachineConfig, OperatingCondition, SensorReading, SensorSettings


class MachineRegistry:
    def __init__(self) -> None:
        self._machines: dict[str, VirtualMachine] = {}

    def register(self, machine: VirtualMachine) -> VirtualMachine:
        if machine.machine_id in self._machines:
            raise ValueError(f"Machine ID already registered: {machine.machine_id}")
        self._machines[machine.machine_id] = machine
        return machine

    def create_machine(
        self,
        config: MachineConfig,
        profile: EquipmentProfile,
        seed: int,
        sensor_settings: SensorSettings | None = None,
    ) -> VirtualMachine:
        return self.register(VirtualMachine(config, profile, seed, sensor_settings))

    def get(self, machine_id: str) -> VirtualMachine:
        try:
            return self._machines[machine_id]
        except KeyError as error:
            raise KeyError(f"Unknown machine ID: {machine_id}") from error

    def list_machines(self) -> list[VirtualMachine]:
        return list(self._machines.values())

    def start(self, machine_id: str) -> None:
        self.get(machine_id).start()

    def stop(self, machine_id: str) -> None:
        self.get(machine_id).stop()

    def set_condition(self, machine_id: str, condition: OperatingCondition | str) -> None:
        self.get(machine_id).set_condition(condition)

    def start_all(self) -> None:
        for machine in self.list_machines():
            machine.start()

    def stop_all(self) -> None:
        for machine in self.list_machines():
            machine.stop()

    def generate_all(
        self,
        timestamp: datetime,
        session_id: str,
        simulator_version: str,
    ) -> tuple[list[SensorReading], dict[str, str]]:
        readings: list[SensorReading] = []
        errors: dict[str, str] = {}
        for machine in self.list_machines():
            try:
                readings.append(
                    machine.generate_reading(timestamp, session_id, simulator_version)
                )
            except Exception as error:
                machine.mark_error(str(error))
                errors[machine.machine_id] = str(error)
        return readings, errors


def create_default_registry(
    seed: int = 42,
    sensor_settings: SensorSettings | None = None,
) -> MachineRegistry:
    registry = MachineRegistry()
    for index, (machine_id, profile) in enumerate(DEFAULT_EQUIPMENT_PROFILES.items()):
        config = MachineConfig(
            machine_id=machine_id,
            equipment_type=profile.equipment_type,
            product_type=profile.product_type,
        )
        registry.create_machine(config, profile, seed + index * 1009, sensor_settings)
    return registry
