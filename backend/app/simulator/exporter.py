"""CSV and JSON export for simulated sensor readings."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from .schemas import SensorReading


def export_readings(
    readings: Iterable[SensorReading],
    output_path: str | Path,
    export_format: str | None = None,
) -> Path:
    reading_list = list(readings)
    if not all(isinstance(reading, SensorReading) for reading in reading_list):
        raise TypeError("Exported records must be SensorReading instances.")
    path = Path(output_path)
    file_format = (export_format or path.suffix.lstrip(".")).lower()
    if file_format not in {"csv", "json"}:
        raise ValueError("Export format must be CSV or JSON.")
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [reading.model_dump(mode="json") for reading in reading_list]

    if file_format == "csv":
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(SensorReading.model_fields))
            writer.writeheader()
            writer.writerows(payload)
    else:
        path.write_text(
            json.dumps(payload, indent=2, allow_nan=False),
            encoding="utf-8",
        )
    return path
