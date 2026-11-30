"""MechPulse Sentinel public interface for synthetic anomaly detection."""

from .alert_manager import AlertManager
from .detector import AnomalyDetector, SentinelService
from .feature_extractor import (
    ANOMALY_FEATURES,
    extract_feature_frame,
    extract_feature_matrix,
    reading_features,
    validate_feature_schema,
)
from .history import AnomalyHistory
from .model_loader import AnomalyModelBundle, load_anomaly_model, validate_anomaly_model
from .model_training import (
    ConfigurationEvaluation,
    build_isolation_forest_pipeline,
    compute_baseline_statistics,
    evaluate_configurations,
    fit_machine_models,
    generate_condition_readings,
    prepare_normal_training_frame,
    save_anomaly_model,
    select_configuration,
    train_anomaly_model,
)
from .schemas import (
    AlertConfig,
    AnomalyDetectionResult,
    AnomalyModelMetadata,
    AnomalyRecord,
    AnomalySeverity,
    AnomalyTrainingConfig,
    DetectionStatus,
    SentinelAlert,
    SentinelOutcome,
    SeverityConfig,
)
from .severity import classify_severity

__all__ = [
    "ANOMALY_FEATURES",
    "AlertConfig",
    "AlertManager",
    "AnomalyDetector",
    "AnomalyDetectionResult",
    "AnomalyHistory",
    "AnomalyModelBundle",
    "AnomalyModelMetadata",
    "AnomalyRecord",
    "AnomalySeverity",
    "AnomalyTrainingConfig",
    "ConfigurationEvaluation",
    "DetectionStatus",
    "SentinelAlert",
    "SentinelOutcome",
    "SentinelService",
    "SeverityConfig",
    "build_isolation_forest_pipeline",
    "classify_severity",
    "compute_baseline_statistics",
    "evaluate_configurations",
    "extract_feature_frame",
    "extract_feature_matrix",
    "fit_machine_models",
    "generate_condition_readings",
    "load_anomaly_model",
    "prepare_normal_training_frame",
    "reading_features",
    "save_anomaly_model",
    "select_configuration",
    "train_anomaly_model",
    "validate_anomaly_model",
    "validate_feature_schema",
]
