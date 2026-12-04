"""Machine listing, detail, and recorded-reading endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.api.schemas import MachineInfo, ReadingRecord
from app.core.errors import ResourceNotFoundError
from app.core.security import require_api_key

router = APIRouter(prefix="/machines", tags=["machines"], dependencies=[Depends(require_api_key)])


def _machine_infos(request: Request) -> list[MachineInfo]:
    registry = request.app.state.simulator_engine.registry
    return [
        MachineInfo(
            machine_id=machine.machine_id,
            equipment_type=machine.equipment_type,
            product_type=machine.product_type,
            operating_condition=machine.operating_condition.value,
            status=machine.status.value,
        )
        for machine in registry.list_machines()
    ]


def _require_machine(request: Request, machine_id: str) -> MachineInfo:
    for info in _machine_infos(request):
        if info.machine_id == machine_id:
            return info
    raise ResourceNotFoundError(f"Unknown machine: {machine_id}")


@router.get("", response_model=list[MachineInfo])
async def list_machines(request: Request) -> list[MachineInfo]:
    return _machine_infos(request)


@router.get("/{machine_id}", response_model=MachineInfo)
async def get_machine(request: Request, machine_id: str) -> MachineInfo:
    return _require_machine(request, machine_id)


@router.get("/{machine_id}/readings", response_model=list[ReadingRecord])
async def machine_readings(
    request: Request,
    machine_id: str,
    limit: int = Query(default=100, ge=1, le=1000),
) -> list[ReadingRecord]:
    _require_machine(request, machine_id)
    records = request.app.state.telemetry.readings(machine_id=machine_id, limit=limit)
    return [
        ReadingRecord(
            machine_id=record.reading.machine_id,
            timestamp=record.reading.timestamp,
            operating_condition=record.reading.operating_condition.value,
            sequence_number=record.reading.sequence_number,
            data_source=record.reading.data_source,
            is_synthetic=record.reading.is_synthetic,
            sensors={
                "air_temperature_k": record.reading.air_temperature_k,
                "process_temperature_k": record.reading.process_temperature_k,
                "rotational_speed_rpm": record.reading.rotational_speed_rpm,
                "torque_nm": record.reading.torque_nm,
                "tool_wear_min": record.reading.tool_wear_min,
                "pressure_bar": record.reading.pressure_bar,
                "vibration_mm_s": record.reading.vibration_mm_s,
            },
        )
        for record in records
    ]
