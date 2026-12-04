"""Isolation Forest inference, explanations, history, and alert orchestration."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np

from app.simulator.schemas import SensorReading

from .alert_manager import AlertManager
from .exceptions import UnknownMachineError
from .feature_extractor import extract_feature_frame, reading_features
from .history import AnomalyHistory
from .model_loader import AnomalyModelBundle
from .schemas import (
    ANOMALY_FEATURES,
    AlertConfig,
    AnomalyDetectionResult,
    AnomalyRecord,
    DetectionStatus,
    SentinelOutcome,
    SeverityConfig,
    SeverityThresholds,
)
from .severity import classify_severity


class AnomalyDetector:
    def __init__(
        self,
        bundle: AnomalyModelBundle,
        severity_config: SeverityConfig | None = None,
    ) -> None:
        self.bundle = bundle
        self.severity_config = severity_config or bundle.metadata.severity_configuration
        if severity_config is not None:
            override = SeverityThresholds.from_config(severity_config)
            self.severity_thresholds = {
                machine_id: override for machine_id in bundle.metadata.machine_ids
            }
        else:
            self.severity_thresholds = bundle.metadata.severity_thresholds_by_machine

    def detect(self, reading: SensorReading) -> AnomalyDetectionResult:
        if not isinstance(reading, SensorReading):
            raise TypeError("Expected a validated SensorReading instance.")
        if reading.machine_id not in self.bundle.models:
            raise UnknownMachineError(
                f"No anomaly model is registered for machine {reading.machine_id}."
            )

        features = extract_feature_frame(reading)
        pipeline = self.bundle.models[reading.machine_id]
        anomaly_score = float(pipeline.decision_function(features)[0])
        if not np.isfinite(anomaly_score):
            raise ValueError("Isolation Forest returned a non-finite anomaly score.")
        prediction = int(pipeline.predict(features)[0])
        anomaly_detected = prediction == -1
        if anomaly_detected != (anomaly_score < 0.0):
            raise RuntimeError("Isolation Forest prediction and decision score disagree.")
        thresholds = self.severity_thresholds[reading.machine_id]

        values = reading_features(reading)
        baseline = self.bundle.metadata.baseline_statistics[reading.machine_id]
        z_scores = {
            feature: abs((values[feature] - baseline[feature].median) / baseline[feature].scale)
            for feature in ANOMALY_FEATURES
        }
        max_abs_z = float(max(z_scores.values()))
        affected = [
            feature
            for feature in sorted(
                ANOMALY_FEATURES,
                key=lambda name: z_scores[name],
                reverse=True,
            )
            if z_scores[feature] >= self.severity_config.affected_z_threshold
        ][: self.severity_config.max_affected_parameters]
        if anomaly_detected and not affected:
            affected = [max(ANOMALY_FEATURES, key=lambda name: z_scores[name])]

        return AnomalyDetectionResult(
            machine_id=reading.machine_id,
            timestamp=reading.timestamp,
            anomaly_detected=anomaly_detected,
            anomaly_score=anomaly_score,
            status=DetectionStatus.ANOMALY if anomaly_detected else DetectionStatus.NORMAL,
            severity=classify_severity(
                anomaly_detected,
                anomaly_score,
                max_abs_z,
                thresholds,
            ),
            affected_parameters=affected,
            model_version=self.bundle.metadata.model_version,
            max_abs_z_score=max_abs_z,
        )

    def detect_many(self, readings: Iterable[SensorReading]) -> list[AnomalyDetectionResult]:
        return [self.detect(reading) for reading in readings]


class SentinelService:
    def __init__(
        self,
        detector: AnomalyDetector,
        history: AnomalyHistory | None = None,
        alert_manager: AlertManager | None = None,
        alert_config: AlertConfig | None = None,
    ) -> None:
        self.detector = detector
        self.history = history if history is not None else AnomalyHistory()
        self.alerts = alert_manager if alert_manager is not None else AlertManager(alert_config)

    def process(self, reading: SensorReading) -> SentinelOutcome:
        detection = self.detector.detect(reading)
        self.history.record(AnomalyRecord(reading=reading, result=detection))
        alert = self.alerts.record_detection(detection)
        return SentinelOutcome(detection=detection, alert=alert)

    def process_many(self, readings: Iterable[SensorReading]) -> list[SentinelOutcome]:
        return [self.process(reading) for reading in readings]
