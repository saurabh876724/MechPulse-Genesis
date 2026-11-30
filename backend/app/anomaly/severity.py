"""Configurable anomaly severity rules, separate from failure prediction."""

from __future__ import annotations

from .schemas import AnomalySeverity, SeverityConfig


def classify_severity(
    anomaly_detected: bool,
    anomaly_score: float,
    max_abs_z_score: float,
    config: SeverityConfig,
) -> AnomalySeverity:
    if not anomaly_detected:
        return AnomalySeverity.NORMAL
    if anomaly_score <= config.critical_score or max_abs_z_score >= config.critical_z:
        return AnomalySeverity.CRITICAL
    return AnomalySeverity.WARNING
