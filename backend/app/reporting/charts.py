"""Matplotlib chart images embedded in PDF reports.

Charts are drawn only from the snapshot's persisted values. When a series has
too few points or is missing, no decorative empty chart is produced - the
renderer prints an explanatory message instead.
"""

from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MIN_POINTS = 2

CHANNELS = [
    ("air_temperature_k", "Air temperature (K)", "#0ea5e9"),
    ("process_temperature_k", "Process temperature (K)", "#d97706"),
    ("rotational_speed_rpm", "Rotational speed (rpm)", "#7c3aed"),
    ("torque_nm", "Torque (Nm)", "#059669"),
    ("tool_wear_min", "Tool wear (min)", "#e11d48"),
    ("pressure_bar", "Pressure (bar)", "#0891b2"),
    ("vibration_mm_s", "Vibration (mm/s)", "#be185d"),
]


def _time_axis(readings: list[dict]) -> list[str]:
    return [row["timestamp"][11:19] for row in readings]


def sensor_chart(readings: list[dict], channel: str, label: str, color: str) -> bytes | None:
    """One channel over time; None when fewer than MIN_POINTS readings exist."""
    if len(readings) < MIN_POINTS:
        return None
    values = [row[channel] for row in readings]
    figure, axis = plt.subplots(figsize=(7.2, 1.9), dpi=140)
    axis.plot(_time_axis(readings), values, color=color, linewidth=1.2)
    axis.set_title(label, fontsize=8, loc="left")
    axis.tick_params(labelsize=6)
    axis.grid(alpha=0.25, linewidth=0.5)
    for spine in ("top", "right"):
        axis.spines[spine].set_visible(False)
    figure.tight_layout()
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png")
    plt.close(figure)
    return buffer.getvalue()


def status_distribution(machines: list[dict]) -> bytes | None:
    """Bar chart of machine status counts (always meaningful with >= 1 machine)."""
    if not machines:
        return None
    counts: dict[str, int] = {}
    for machine in machines:
        counts[machine["status"]] = counts.get(machine["status"], 0) + 1
    figure, axis = plt.subplots(figsize=(4.0, 1.8), dpi=140)
    names = list(counts)
    axis.bar(names, [counts[name] for name in names], color="#475569", width=0.5)
    axis.set_title("Machine status distribution", fontsize=8, loc="left")
    axis.tick_params(labelsize=6)
    for spine in ("top", "right"):
        axis.spines[spine].set_visible(False)
    figure.tight_layout()
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png")
    plt.close(figure)
    return buffer.getvalue()
