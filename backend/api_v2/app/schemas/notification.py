"""MediNexus AI API v2 - Notification & Communication Domain Schemas.

Pydantic schemas for notifications, event delivery abstractions, and unread counts.
Strict validation enforced with extra="forbid" to prevent mass-assignment exploits.
"""

from datetime import datetime
import enum
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field


class NotificationType(str, enum.Enum):
    """Standard clinical and operational notification event types."""

    APPOINTMENT_CONFIRMED = "APPOINTMENT_CONFIRMED"
    APPOINTMENT_CANCELLED = "APPOINTMENT_CANCELLED"
    APPOINTMENT_REMINDER = "APPOINTMENT_REMINDER"
    PRESCRIPTION_ISSUED = "PRESCRIPTION_ISSUED"
    PRESCRIPTION_DISPENSED = "PRESCRIPTION_DISPENSED"
    LAB_ORDER_CREATED = "LAB_ORDER_CREATED"
    LAB_REPORT_READY = "LAB_REPORT_READY"
    LAB_REPORT_AVAILABLE = "LAB_REPORT_AVAILABLE"
    MEDICAL_REPORT_READY = "MEDICAL_REPORT_READY"
    CLINICAL_ALERT_CREATED = "CLINICAL_ALERT_CREATED"
    INSURANCE_CLAIM_UPDATED = "INSURANCE_CLAIM_UPDATED"
    INSURANCE_PREAUTH_UPDATED = "INSURANCE_PREAUTH_UPDATED"
    EMERGENCY_ALERT_CREATED = "EMERGENCY_ALERT_CREATED"
    TELEMEDICINE_SESSION_READY = "TELEMEDICINE_SESSION_READY"
    TELEMEDICINE_SESSION_STARTED = "TELEMEDICINE_SESSION_STARTED"
    TELEMEDICINE_SESSION_ENDED = "TELEMEDICINE_SESSION_ENDED"
    NEW_CONSULTATION_MESSAGE = "NEW_CONSULTATION_MESSAGE"
    SYSTEM = "SYSTEM"
    INFO = "INFO"


class NotificationChannel(str, enum.Enum):
    """Notification delivery transport channels."""

    IN_APP = "IN_APP"
    EMAIL = "EMAIL"
    SMS = "SMS"
    PUSH = "PUSH"
    WEB = "WEB"


class DeliveryStatus(str, enum.Enum):
    """Channel delivery disposition."""

    DELIVERED = "DELIVERED"
    STORED = "STORED"
    DEFERRED = "DEFERRED"
    FAILED = "FAILED"


# ---------------------------------------------------------------------------
# Output & Request Schemas
# ---------------------------------------------------------------------------


class NotificationOut(BaseModel):
    """Client-facing representation of a persisted notification."""

    id: uuid.UUID
    user_id: uuid.UUID
    type: str
    title: str
    message: str
    channel: str
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, extra="forbid")


class NotificationListResponse(BaseModel):
    """Paginated notification response payload."""

    items: list[NotificationOut]
    total: int
    page: int
    page_size: int
    unread_count: int

    model_config = ConfigDict(extra="forbid")


class UnreadCountResponse(BaseModel):
    """Unread count for the authenticated identity."""

    unread_count: int
    user_id: uuid.UUID

    model_config = ConfigDict(extra="forbid")


class MarkAllReadResponse(BaseModel):
    """Result of mark-all-as-read batch action."""

    updated_count: int
    success: bool
    timestamp: datetime

    model_config = ConfigDict(extra="forbid")


class NotificationPreferences(BaseModel):
    """Supported communication channel preferences."""

    in_app_enabled: bool = True
    email_enabled: bool = True
    sms_enabled: bool = False
    push_enabled: bool = False
    quiet_hours_enabled: bool = False
    notice: str = (
        "Database-backed preferences table is not present in existing schema. "
        "Channel preferences operate with platform defaults."
    )

    model_config = ConfigDict(extra="forbid")


class NotificationPreferencesUpdate(BaseModel):
    """Client request to update communication preferences."""

    in_app_enabled: bool | None = None
    email_enabled: bool | None = None
    sms_enabled: bool | None = None
    push_enabled: bool | None = None
    quiet_hours_enabled: bool | None = None

    model_config = ConfigDict(extra="forbid")


class NotificationEvent(BaseModel):
    """Domain event payload for event-driven notification dispatch."""

    event_type: str
    recipient_user_id: uuid.UUID
    title: str
    message: str
    channel: str = "IN_APP"
    entity_type: str | None = None
    entity_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(extra="forbid")


class NotificationDeliveryResult(BaseModel):
    """Result of channel dispatch."""

    notification_id: uuid.UUID
    channel: str
    status: str
    recipient_user_id: uuid.UUID
    delivered_at: datetime
    notice: str | None = None

    model_config = ConfigDict(extra="forbid")
