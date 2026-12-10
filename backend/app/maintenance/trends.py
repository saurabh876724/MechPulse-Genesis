"""Descriptive sensor-trend analysis over stored readings.

Trends require a minimum number of readings; with fewer, nothing is reported
(missing data is never treated as normal or as a trend).
"""

from __future__ import annotations

from dataclasses import dataclass

MIN_READINGS_FOR_TREND = 5

CHANNELS = {
    "air_temperature_k": "air temperature",
    "process_temperature_k": "process temperature",
    "rotational_speed_rpm": "rotational speed",
    "torque_nm": "torque",
    "tool_wear_min": "tool wear",
    "pressure_bar": "pressure",
    "vibration_mm_s": "vibration",
}


@dataclass(frozen=True)
class ChannelTrend:
    channel: str
    label: str
    first: float
    last: float
    delta: float
    percent_change: float
    samples: int
    direction: str


def _direction(delta: float, percent: float) -> str:
    if abs(percent) < 1.0:
        return "FLAT"
    return "RISING" if delta > 0 else "FALLING"


def analyse_trends(values_by_channel: dict[str, list[float]], *, min_readings: int = MIN_READINGS_FOR_TREND) -> dict[str, dict]:
    """Return per-channel descriptive trends; channels with too few samples are omitted."""
    trends: dict[str, dict] = {}
    for channel, label in CHANNELS.items():
        values = [value for value in values_by_channel.get(channel, []) if value is not None]
        if len(values) < min_readings:
            continue
        first, last = values[0], values[-1]
        delta = last - first
        percent = (delta / first * 100.0) if first else 0.0
        trends[channel] = ChannelTrend(
            channel=channel,
            label=label,
            first=round(first, 4),
            last=round(last, 4),
            delta=round(delta, 4),
            percent_change=round(percent, 2),
            samples=len(values),
            direction=_direction(delta, percent),
        ).__dict__
    return trends
