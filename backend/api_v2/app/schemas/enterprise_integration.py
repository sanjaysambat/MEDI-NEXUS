"""MediNexus AI API v2 - Phase 21 Enterprise Integration, Interoperability & Observability Schemas."""

from datetime import datetime
from enum import Enum
import uuid

from pydantic import BaseModel, ConfigDict, Field


class JobStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    RETRY_WAIT = "RETRY_WAIT"
    COMPLETED = "COMPLETED"
    DEAD_LETTER = "DEAD_LETTER"


class BackgroundJobCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_type: str = Field(..., min_length=3, max_length=80)
    queue_name: str = Field(default="default", min_length=2, max_length=48)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=160)
    payload: dict = Field(default_factory=dict)
    max_attempts: int = Field(default=5, ge=1, le=20)
    hospital_id: uuid.UUID | None = None


class BackgroundJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_type: str
    queue_name: str
    idempotency_key: str | None = None
    payload_json: dict
    status: str
    attempts: int
    max_attempts: int
    next_run_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    last_error: str | None = None
    result_json: dict | None = None
    hospital_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class JobProcessBatchOut(BaseModel):
    processed: int
    completed: int
    retried: int
    dead_lettered: int


class Hl7IngestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_id: uuid.UUID | None = None
    raw_message: str = Field(..., min_length=12, max_length=65535)
    allowed_message_types: list[str] | None = None


class Hl7ReceiptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID
    patient_id: uuid.UUID | None = None
    message_control_id: str
    payload_sha256: str
    message_type: str
    trigger_event: str
    sending_application: str | None = None
    sending_facility: str | None = None
    validation_status: str
    ack_code: str
    ack_payload: str
    parsed_summary_json: dict | None = None
    errors_json: list[str] | None = None
    created_at: datetime


class DicomStudyRegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: uuid.UUID
    study_instance_uid: str = Field(..., min_length=3, max_length=128)
    series_instance_uid: str | None = Field(default=None, max_length=128)
    sop_instance_uid: str | None = Field(default=None, max_length=128)
    modality: str = Field(default="OT", min_length=2, max_length=32)
    study_metadata: dict | None = None


class DicomStudyLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    patient_id: uuid.UUID | None = None
    hospital_id: uuid.UUID | None = None
    study_instance_uid: str
    series_instance_uid: str | None = None
    sop_instance_uid: str | None = None
    modality: str
    pacs_endpoint_label: str | None = None
    sync_status: str
    study_metadata_json: dict | None = None
    created_at: datetime
    updated_at: datetime


class DicomPacsStatusOut(BaseModel):
    configured: bool
    status: str
    supported_protocols: list[str]
    qido_url: str | None = None
    wado_url: str | None = None
    stow_url: str | None = None
    requirements: list[str]
    notice: str


class NotificationDispatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notification_id: uuid.UUID
    channel: str = Field(..., min_length=2, max_length=24)
    enqueue_retry_on_failure: bool = True


class NotificationDeliveryLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    notification_id: uuid.UUID
    channel: str
    provider_name: str
    status: str
    attempt_count: int
    latency_ms: float | None = None
    provider_message_id: str | None = None
    error_code: str | None = None
    error_summary: str | None = None
    last_attempt_at: datetime


class TelemedicineWsEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    message_id: uuid.UUID | None = None
    sequence_no: int
    event_type: str
    sender_user_id: uuid.UUID
    client_event_id: str
    payload_json: dict
    delivery_status: str
    delivered_at: datetime | None = None
    acked_at: datetime | None = None
    created_at: datetime


class IntegrationHealthItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    integration_key: str
    status: str
    total_requests: int
    failed_requests: int
    retry_count: int
    avg_latency_ms: float | None = None
    last_latency_ms: float | None = None
    last_error_summary: str | None = None
    config_requirements: str | None = None
    last_checked_at: datetime | None = None


class IntegrationObservabilityOut(BaseModel):
    checked_at: datetime
    redis_pool: dict
    job_queue: dict
    integrations: list[IntegrationHealthItemOut]
    notice: str
