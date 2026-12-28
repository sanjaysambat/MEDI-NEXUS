"""MediNexus AI API v2 - Phase 21 Enterprise Integration, Background Jobs, HL7, PACS & Telemetry Models."""

from datetime import datetime
import uuid

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin, utcnow


class BackgroundJob(Base, IdMixin, TimestampMixin):
    """Persistent background job entry supporting retries, exponential backoff, DLQ & idempotency."""

    __tablename__ = "background_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'RUNNING', 'RETRY_WAIT', 'COMPLETED', 'DEAD_LETTER')",
            name="ck_bg_job_status",
        ),
        CheckConstraint("attempts >= 0", name="ck_bg_job_attempts_nonneg"),
        CheckConstraint("max_attempts >= 1", name="ck_bg_job_max_attempts_pos"),
        Index("ix_bg_job_queue_status_next", "queue_name", "status", "next_run_at"),
    )

    job_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    queue_name: Mapped[str] = mapped_column(String(48), default="default", nullable=False, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True, index=True)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    next_run_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )


class NotificationDeliveryLog(Base, IdMixin, TimestampMixin):
    """Auditable per-channel notification dispatch record without PHI or credentials."""

    __tablename__ = "notification_delivery_logs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DELIVERED', 'RETRYING', 'FAILED', 'DEFERRED')",
            name="ck_notif_delivery_status",
        ),
        Index("ix_notif_delivery_notif_channel", "notification_id", "channel"),
    )

    notification_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("notifications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(String(300), nullable=True)
    last_attempt_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class TelemedicineWsEvent(Base, IdMixin, TimestampMixin):
    """Ordered persistent WebSocket event & delivery ACK log for telemedicine reconnect replay."""

    __tablename__ = "telemedicine_ws_events"
    __table_args__ = (
        UniqueConstraint("session_id", "sequence_no", name="uq_tm_ws_event_seq"),
        UniqueConstraint(
            "session_id",
            "sender_user_id",
            "client_event_id",
            name="uq_tm_ws_event_dedup",
        ),
        CheckConstraint(
            "delivery_status IN ('PENDING', 'DELIVERED', 'ACKED', 'FAILED')",
            name="ck_tm_ws_delivery_status",
        ),
        Index("ix_tm_ws_session_seq", "session_id", "sequence_no"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("telemedicine_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("telemedicine_messages.id", ondelete="SET NULL"), nullable=True, index=True
    )
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    sender_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recipient_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    client_event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False, index=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    acked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Hl7MessageReceipt(Base, IdMixin, TimestampMixin):
    """Validated & deduplicated HL7 v2 ingestion receipt with ACK/NACK record."""

    __tablename__ = "hl7_message_receipts"
    __table_args__ = (
        UniqueConstraint("hospital_id", "message_control_id", name="uq_hl7_hospital_control_id"),
        UniqueConstraint("hospital_id", "payload_sha256", name="uq_hl7_hospital_payload_hash"),
        CheckConstraint("ack_code IN ('AA', 'AE', 'AR')", name="ck_hl7_ack_code"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("hospital_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("patient_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    message_control_id: Mapped[str] = mapped_column(String(80), nullable=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    message_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    trigger_event: Mapped[str] = mapped_column(String(24), nullable=False)
    sending_application: Mapped[str | None] = mapped_column(String(80), nullable=True)
    sending_facility: Mapped[str | None] = mapped_column(String(80), nullable=True)
    validation_status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    ack_code: Mapped[str] = mapped_column(String(4), nullable=False)
    ack_payload: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_summary_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    errors_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    ingested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )


class DicomStudyLink(Base, IdMixin, TimestampMixin):
    """DICOMweb (QIDO-RS / WADO-RS / STOW-RS) study link paired to encrypted MedicalDocument."""

    __tablename__ = "dicom_study_links"
    __table_args__ = (
        UniqueConstraint("study_instance_uid", "sop_instance_uid", name="uq_dicom_study_sop"),
        CheckConstraint(
            "sync_status IN ('LOCAL_VAULT_ONLY', 'QUEUED', 'SYNCED', 'PACS_UNCONFIGURED', 'FAILED')",
            name="ck_dicom_sync_status",
        ),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("medical_documents.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("patient_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    study_instance_uid: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    series_instance_uid: Mapped[str | None] = mapped_column(String(128), nullable=True)
    sop_instance_uid: Mapped[str | None] = mapped_column(String(128), nullable=True)
    modality: Mapped[str] = mapped_column(String(32), default="OT", nullable=False)
    pacs_endpoint_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sync_status: Mapped[str] = mapped_column(String(32), default="LOCAL_VAULT_ONLY", nullable=False, index=True)
    study_metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )


class ExternalIntegrationTelemetry(Base, IdMixin, TimestampMixin):
    """Real connection, failure, retry & latency telemetry per integration (never fabricated)."""

    __tablename__ = "external_integration_telemetry"
    __table_args__ = (
        CheckConstraint(
            "status IN ('UNCONFIGURED', 'SANDBOX_READY', 'HEALTHY', 'DEGRADED', 'UNAVAILABLE')",
            name="ck_ext_telemetry_status",
        ),
    )

    integration_key: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), default="UNCONFIGURED", nullable=False, index=True)
    total_requests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_requests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    avg_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_error_summary: Mapped[str | None] = mapped_column(String(300), nullable=True)
    config_requirements: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
