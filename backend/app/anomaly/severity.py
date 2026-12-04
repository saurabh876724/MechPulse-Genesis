"""Configurable anomaly severity rules, separate from failure prediction.

Thresholds are statistical deviations from simulated NORMAL baselines. They
are not certified industrial safety limits, and severity is not a failure
probability.
"""

from __future__ import annotations

from .schemas import AnomalySeverity, SeverityConfig, SeverityThresholds


def classify_severity(
    anomaly_detected: bool,
    anomaly_score: float,
    max_abs_z_score: float,
    config: SeverityConfig | SeverityThresholds,
) -> AnomalySeverity:
    if not isinstance(config, (SeverityConfig, SeverityThresholds)):
        raise TypeError("Severity configuration must be SeverityConfig or SeverityThresholds.")
    if not anomaly_detected:
        return AnomalySeverity.NORMAL
    if anomaly_score <= config.critical_score or max_abs_z_score >= config.critical_z:
        return AnomalySeverity.CRITICAL
    return AnomalySeverity.WARNING
