"""Run a finite virtual-machine simulation and export its readings."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.simulator.exporter import export_readings
from app.simulator.registry import create_default_registry
from app.simulator.schemas import OperatingCondition, SimulationConfig
from app.simulator.simulator import SimulationEngine


def _safe_stem(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._") or "simulation"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval", type=float, default=1.0, help="Seconds between cycles.")
    parser.add_argument("--duration", type=float, default=5.0, help="Maximum runtime in seconds.")
    parser.add_argument("--cycles", type=int, default=None, help="Optional maximum cycle count.")
    parser.add_argument("--seed", type=int, default=42, help="Reproducible random seed.")
    parser.add_argument("--session-id", default=None, help="Optional simulation session ID.")
    parser.add_argument("--start-time", default=None, help="Optional ISO-8601 UTC start time.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "backend" / "data" / "simulated",
        help="Directory for generated CSV/JSON files.",
    )
    parser.add_argument("--format", choices=("csv", "json", "both"), default="both")
    parser.add_argument("--mixed", action="store_true", help="Start machines in mixed conditions.")
    arguments = parser.parse_args()

    config = SimulationConfig(
        interval_seconds=arguments.interval,
        duration_seconds=arguments.duration,
        max_cycles=arguments.cycles,
        seed=arguments.seed,
        session_id=arguments.session_id,
        start_time=arguments.start_time,
    )
    registry = create_default_registry(seed=config.seed)
    engine = SimulationEngine(registry, config)
    if arguments.mixed:
        engine.set_condition("MCH-002", OperatingCondition.WARNING)
        engine.set_condition("MCH-003", OperatingCondition.CRITICAL)
        engine.set_condition("MCH-004", OperatingCondition.WARNING)

    cycles = engine.run()
    readings = engine.all_readings()
    stem = _safe_stem(engine.session_id)
    exported = []
    if arguments.format in {"csv", "both"}:
        exported.append(export_readings(readings, arguments.output_dir / f"{stem}_readings.csv"))
    if arguments.format in {"json", "both"}:
        exported.append(export_readings(readings, arguments.output_dir / f"{stem}_readings.json"))

    print(f"Session: {engine.session_id}")
    print(f"Machines: {len(registry.list_machines())}")
    print(f"Cycles: {len(cycles)}")
    print(f"Readings: {len(readings)}")
    for path in exported:
        print(f"Exported: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
