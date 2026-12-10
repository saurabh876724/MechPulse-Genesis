"""SQLAlchemy 2.0 ORM models for the seven MechPulse AI persistence tables.

Invariants enforced at the database level:

- ``data_source`` is ``'SIMULATED'`` and ``is_synthetic`` is true wherever a
  row derives from simulator readings (contradictory provenance is rejected by
  CHECK constraints, and predictions/detections must match their reading's
  provenance via triggers).
- Probabilities are in [0, 1]; decision thresholds in (0, 1); sensor values
  are finite and non-negative where physically required.
- Time-series tables carry composite descending indexes keyed on
  ``(machine_id, recorded_at DESC)``.
- Model binaries are never stored here - only names, versions, checksums and
  thresholds.

The schema targets SQLite for development but stays PostgreSQL-compatible:
boolean defaults use ``true``/``false`` and timestamps use TIMESTAMPTZ there.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    DDL,
    JSON,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    event,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin, UTCDateTime

SIMULATED_ONLY = "data_source IN ('SIMULATED', 'REAL') AND ((data_source = 'SIMULATED' AND is_synthetic = 1) OR (data_source = 'REAL' AND is_synthetic = 0))"

SEVERITY_VALUES = "severity IN ('NORMAL', 'WARNING', 'CRITICAL')"


class Machine(TimestampMixin, Base):
    __tablename__ = "machines"

    machine_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    equipment_type: Mapped[str] = mapped_column(String(64), nullable=False)
    product_type: Mapped[str] = mapped_column(String(1), nullable=False)
    operating_condition: Mapped[str] = mapped_column(String(16), nullable=False, default="NORMAL")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="STOPPED")

    __table_args__ = (
        CheckConstraint("product_type IN ('L', 'M', 'H')", name="product_type_values"),
        CheckConstraint(
            "operating_condition IN ('NORMAL', 'WARNING', 'CRITICAL')",
            name="operating_condition_values",
        ),
        CheckConstraint("status IN ('STOPPED', 'RUNNING', 'ERROR')", name="machine_status_values"),
    )

    simulator_sessions: Mapped[list[SimulatorSession]] = relationship(back_populates="machine")
    sensor_readings: Mapped[list[SensorReadingRow]] = relationship(back_populates="machine")


class SimulatorSession(TimestampMixin, Base):
    __tablename__ = "simulator_sessions"

    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    simulator_version: Mapped[str] = mapped_column(String(32), nullable=False)
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    interval_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    stopped_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="RUNNING")
    first_machine_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("machines.machine_id", ondelete="SET NULL"), nullable=True
    )
    cycles_recorded: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))

    __table_args__ = (
        CheckConstraint("status IN ('RUNNING', 'STOPPED', 'ERROR')", name="session_status_values"),
        CheckConstraint("cycles_recorded >= 0", name="cycles_non_negative"),
        CheckConstraint("stopped_at IS NULL OR stopped_at >= started_at", name="stop_after_start"),
    )

    machine: Mapped[Machine | None] = relationship(back_populates="simulator_sessions")


class ModelMetadata(TimestampMixin, Base):
    """Metadata, checksums, and thresholds only - never model binaries."""

    __tablename__ = "model_metadata"

    model_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    model_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    target: Mapped[str | None] = mapped_column(String(32), nullable=True)
    feature_names: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    positive_class_label: Mapped[int | None] = mapped_column(Integer, nullable=True)
    decision_threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    artifact_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        CheckConstraint("model_kind IN ('FAILURE_PREDICTION', 'ANOMALY_DETECTION')", name="model_kind_values"),
        CheckConstraint(
            "decision_threshold IS NULL OR (decision_threshold > 0 AND decision_threshold < 1)",
            name="metadata_threshold_range",
        ),
        CheckConstraint(
            "positive_class_label IS NULL OR positive_class_label = 1",
            name="metadata_positive_label",
        ),
        CheckConstraint(
            "artifact_sha256 IS NULL OR length(artifact_sha256) = 64",
            name="metadata_sha256_length",
        ),
        Index("ix_model_metadata_active_kind", "is_active", "model_kind"),
    )


class SensorReadingRow(TimestampMixin, Base):
    __tablename__ = "sensor_readings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    machine_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("machines.machine_id", ondelete="RESTRICT"), nullable=False
    )
    session_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("simulator_sessions.session_id", ondelete="SET NULL"), nullable=True
    )
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    operating_condition: Mapped[str] = mapped_column(String(16), nullable=False)
    air_temperature_k: Mapped[float] = mapped_column(Float, nullable=False)
    process_temperature_k: Mapped[float] = mapped_column(Float, nullable=False)
    rotational_speed_rpm: Mapped[float] = mapped_column(Float, nullable=False)
    torque_nm: Mapped[float] = mapped_column(Float, nullable=False)
    tool_wear_min: Mapped[float] = mapped_column(Float, nullable=False)
    pressure_bar: Mapped[float] = mapped_column(Float, nullable=False)
    vibration_mm_s: Mapped[float] = mapped_column(Float, nullable=False)
    data_source: Mapped[str] = mapped_column(String(16), nullable=False, default="SIMULATED")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    simulator_version: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        CheckConstraint(SIMULATED_ONLY, name="simulated_provenance"),
        CheckConstraint("data_source IN ('SIMULATED', 'REAL')", name="data_source_values"),
        CheckConstraint("sequence_number >= 1", name="sequence_positive"),
        CheckConstraint(
            "operating_condition IN ('NORMAL', 'WARNING', 'CRITICAL')",
            name="reading_condition_values",
        ),
        CheckConstraint(
            "air_temperature_k > 0 AND process_temperature_k > 0 AND rotational_speed_rpm > 0 "
            "AND torque_nm > 0 AND tool_wear_min >= 0 AND pressure_bar >= 0 AND vibration_mm_s >= 0",
            name="sensor_value_ranges",
        ),
        CheckConstraint(
            "air_temperature_k < 1e9 AND process_temperature_k < 1e9 AND rotational_speed_rpm < 1e9 "
            "AND torque_nm < 1e9 AND tool_wear_min < 1e9 AND pressure_bar < 1e9 AND vibration_mm_s < 1e9",
            name="sensor_values_bounded",
        ),
        Index("ix_sensor_readings_machine_recorded", "machine_id", "recorded_at"),
        Index(
            "ix_sensor_readings_machine_recorded_desc",
            "machine_id",
            text("recorded_at DESC"),
        ),
    )

    machine: Mapped[Machine] = relationship(back_populates="sensor_readings")


class FailurePredictionRow(TimestampMixin, Base):
    __tablename__ = "failure_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    machine_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("machines.machine_id", ondelete="RESTRICT"), nullable=False
    )
    sensor_reading_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sensor_readings.id", ondelete="SET NULL"), nullable=True
    )
    model_name: Mapped[str] = mapped_column(
        String(64), ForeignKey("model_metadata.model_name", ondelete="RESTRICT"), nullable=False
    )
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    failure_probability: Mapped[float] = mapped_column(Float, nullable=False)
    prediction: Mapped[int] = mapped_column(Integer, nullable=False)
    decision_threshold: Mapped[float] = mapped_column(Float, nullable=False)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    data_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_synthetic: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    __table_args__ = (
        CheckConstraint(
            "failure_probability >= 0 AND failure_probability <= 1",
            name="failure_probability_range",
        ),
        CheckConstraint(
            "failure_probability = failure_probability", name="probability_not_nan"
        ),
        CheckConstraint("decision_threshold > 0 AND decision_threshold < 1", name="decision_threshold_range"),
        CheckConstraint("prediction IN (0, 1)", name="prediction_label"),
        CheckConstraint(
            "data_source IS NULL OR data_source IN ('SIMULATED', 'REAL')",
            name="prediction_source_values",
        ),
        CheckConstraint(
            "data_source IS NULL OR ((data_source = 'SIMULATED' AND is_synthetic = 1) "
            "OR (data_source = 'REAL' AND is_synthetic = 0))",
            name="prediction_provenance_consistent",
        ),
        Index("ix_failure_predictions_machine_recorded", "machine_id", "recorded_at"),
        Index(
            "ix_failure_predictions_machine_recorded_desc",
            "machine_id",
            text("recorded_at DESC"),
        ),
    )


class AnomalyDetectionRow(TimestampMixin, Base):
    __tablename__ = "anomaly_detections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    machine_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("machines.machine_id", ondelete="RESTRICT"), nullable=False
    )
    sensor_reading_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sensor_readings.id", ondelete="SET NULL"), nullable=True
    )
    model_name: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("model_metadata.model_name", ondelete="RESTRICT"), nullable=True
    )
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    anomaly_score: Mapped[float] = mapped_column(Float, nullable=False)
    anomaly_detected: Mapped[bool] = mapped_column(Boolean, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    affected_parameters: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    decision_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_abs_z_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    data_source: Mapped[str] = mapped_column(String(16), nullable=False, default="SIMULATED")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        CheckConstraint(SIMULATED_ONLY, name="simulated_provenance"),
        CheckConstraint(SEVERITY_VALUES, name="severity_values"),
        CheckConstraint(
            "(anomaly_detected = 1 AND status = 'ANOMALY') OR (anomaly_detected = 0 AND status = 'NORMAL')",
            name="anomaly_status_consistent",
        ),
        CheckConstraint("status IN ('ANOMALY', 'NORMAL')", name="detection_status_values"),
        CheckConstraint("max_abs_z_score >= 0", name="z_score_non_negative"),
        CheckConstraint("anomaly_score = anomaly_score", name="anomaly_score_not_nan"),
        Index("ix_anomaly_detections_machine_recorded", "machine_id", "recorded_at"),
        Index(
            "ix_anomaly_detections_machine_recorded_desc",
            "machine_id",
            text("recorded_at DESC"),
        ),
    )


class MaintenanceAlertRow(TimestampMixin, Base):
    __tablename__ = "maintenance_alerts"

    alert_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    machine_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("machines.machine_id", ondelete="RESTRICT"), nullable=False
    )
    anomaly_detection_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("anomaly_detections.id", ondelete="SET NULL"), nullable=True
    )
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    anomaly_score: Mapped[float] = mapped_column(Float, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    status_updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    affected_parameters: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    data_source: Mapped[str] = mapped_column(String(16), nullable=False, default="SIMULATED")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        CheckConstraint(SIMULATED_ONLY, name="simulated_provenance"),
        CheckConstraint(SEVERITY_VALUES, name="severity_values"),
        CheckConstraint("status IN ('OPEN', 'ACKNOWLEDGED', 'RESOLVED')", name="alert_status_values"),
        CheckConstraint("anomaly_score = anomaly_score", name="alert_score_not_nan"),
        Index("ix_maintenance_alerts_machine_recorded", "machine_id", "recorded_at"),
        Index(
            "ix_maintenance_alerts_machine_recorded_desc",
            "machine_id",
            text("recorded_at DESC"),
        ),
        Index("ix_maintenance_alerts_status", "status"),
    )


class AssistantDocument(TimestampMixin, Base):
    """Registry of uploaded maintenance documents (source of truth for status)."""

    __tablename__ = "assistant_documents"

    document_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(8), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    stored_filename: Mapped[str] = mapped_column(String(80), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="UPLOADED")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    indexed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "status IN ('UPLOADED', 'PROCESSING', 'READY', 'FAILED', 'DELETED')",
            name="document_status_values",
        ),
        CheckConstraint("file_type IN ('pdf', 'docx', 'txt')", name="document_file_type_values"),
        CheckConstraint("file_size_bytes > 0", name="document_size_positive"),
        CheckConstraint("chunk_count >= 0", name="document_chunk_count_non_negative"),
        Index("ix_assistant_documents_status", "status"),
    )


class AssistantChunk(TimestampMixin, Base):
    """Persisted chunk metadata mirrored into ChromaDB (stable ids)."""

    __tablename__ = "assistant_chunks"

    chunk_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("assistant_documents.document_id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section: Mapped[str | None] = mapped_column(String(512), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (
        CheckConstraint("chunk_index >= 0", name="chunk_index_non_negative"),
        Index("ix_assistant_chunks_document", "document_id", "chunk_index"),
    )


class AssistantConversation(TimestampMixin, Base):
    __tablename__ = "assistant_conversations"

    conversation_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)

    messages: Mapped[list["AssistantMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )


class AssistantMessage(TimestampMixin, Base):
    __tablename__ = "assistant_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("assistant_conversations.conversation_id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)

    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant', 'system')", name="message_role_values"),
        Index("ix_assistant_messages_conversation", "conversation_id", "id"),
    )

    conversation: Mapped[AssistantConversation] = relationship(back_populates="messages")


class MaintenanceRecommendationRow(TimestampMixin, Base):
    """Human-reviewed recommendation snapshot; evidence is immutable after creation."""

    __tablename__ = "maintenance_recommendations"

    recommendation_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    machine_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("machines.machine_id", ondelete="RESTRICT"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_action: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    rule_id: Mapped[str] = mapped_column(String(40), nullable=False)
    rule_version: Mapped[str] = mapped_column(String(16), nullable=False)
    evidence_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    evidence_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    model_versions: Mapped[dict] = mapped_column(JSON, nullable=False)
    explanation_source: Mapped[str] = mapped_column(String(24), nullable=False, default="DETERMINISTIC")
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PROPOSED")
    approval_status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    reviewer: Mapped[str | None] = mapped_column(String(120), nullable=True)
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    superseded_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "status IN ('PROPOSED', 'UNDER_REVIEW', 'ACCEPTED', 'REJECTED', 'EXPIRED', 'SUPERSEDED')",
            name="recommendation_status_values",
        ),
        CheckConstraint(
            "approval_status IN ('PENDING', 'APPROVED', 'REJECTED')",
            name="recommendation_approval_values",
        ),
        CheckConstraint("priority IN ('LOW', 'MEDIUM', 'HIGH')", name="recommendation_priority_values"),
        CheckConstraint(
            "explanation_source IN ('DETERMINISTIC', 'GEMINI', 'UNAVAILABLE')",
            name="recommendation_explanation_source_values",
        ),
        CheckConstraint(
            "(approval_status = 'PENDING' AND status NOT IN ('ACCEPTED', 'REJECTED')) "
            "OR (approval_status = 'APPROVED' AND status = 'ACCEPTED') "
            "OR (approval_status = 'REJECTED' AND status = 'REJECTED')",
            name="recommendation_approval_consistency",
        ),
        CheckConstraint(
            "approval_status = 'PENDING' OR (reviewer IS NOT NULL AND reviewed_at IS NOT NULL)",
            name="recommendation_review_required_for_decision",
        ),
        Index(
            "ix_maintenance_recommendations_machine_generated",
            "machine_id",
            text("generated_at DESC"),
        ),
        Index("ix_maintenance_recommendations_status", "status", "approval_status"),
        Index(
            "ix_maintenance_recommendations_fingerprint",
            "machine_id",
            "evidence_fingerprint",
        ),
    )


class GeneratedReportRow(TimestampMixin, Base):
    """Metadata + reproducible snapshot for one generated PDF report."""

    __tablename__ = "generated_reports"

    report_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    report_type: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_machine_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    period_start: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    period_end: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="GENERATING")
    storage_identifier: Mapped[str | None] = mapped_column(String(120), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    model_versions: Mapped[dict] = mapped_column(JSON, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint(
            "report_type IN ('MACHINE', 'FLEET', 'RECOMMENDATIONS', 'ALERTS', 'PREDICTIONS')",
            name="report_type_values",
        ),
        CheckConstraint("status IN ('GENERATING', 'COMPLETED', 'FAILED', 'EXPIRED')", name="report_status_values"),
        CheckConstraint("period_end >= period_start", name="report_period_order"),
        CheckConstraint(
            "status != 'COMPLETED' OR (storage_identifier IS NOT NULL AND file_size_bytes > 0)",
            name="completed_reports_have_files",
        ),
        Index("ix_generated_reports_generated_at", text("generated_at DESC")),
        Index("ix_generated_reports_type_status", "report_type", "status"),
    )


_SQLITE_TRIGGERS = (
    """
    CREATE TRIGGER IF NOT EXISTS trg_failure_predictions_provenance
    BEFORE INSERT ON failure_predictions
    FOR EACH ROW WHEN NEW.sensor_reading_id IS NOT NULL
    BEGIN
        SELECT CASE WHEN (
            SELECT data_source FROM sensor_readings WHERE id = NEW.sensor_reading_id
        ) IS NOT 'SIMULATED' OR (
            SELECT is_synthetic FROM sensor_readings WHERE id = NEW.sensor_reading_id
        ) IS NOT 1
        THEN RAISE(ABORT, 'prediction provenance contradicts its sensor reading')
        END;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_anomaly_detections_provenance
    BEFORE INSERT ON anomaly_detections
    FOR EACH ROW WHEN NEW.sensor_reading_id IS NOT NULL
    BEGIN
        SELECT CASE WHEN (
            SELECT data_source FROM sensor_readings WHERE id = NEW.sensor_reading_id
        ) IS NOT 'SIMULATED' OR (
            SELECT is_synthetic FROM sensor_readings WHERE id = NEW.sensor_reading_id
        ) IS NOT 1
        THEN RAISE(ABORT, 'detection provenance contradicts its sensor reading')
        END;
    END
    """,
)

for statement in _SQLITE_TRIGGERS:
    event.listen(
        Base.metadata,
        "after_create",
        DDL(statement).execute_if(dialect="sqlite"),
    )


__all__: list[Any] = [
    "AnomalyDetectionRow",
    "AssistantChunk",
    "AssistantConversation",
    "AssistantDocument",
    "AssistantMessage",
    "FailurePredictionRow",
    "GeneratedReportRow",
    "Machine",
    "MaintenanceAlertRow",
    "MaintenanceRecommendationRow",
    "ModelMetadata",
    "SensorReadingRow",
    "SimulatorSession",
]
