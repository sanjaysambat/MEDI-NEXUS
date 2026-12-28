"""MediNexus AI API v2 - Telemedicine & Secure Real-Time Communication Schemas.

Pydantic validation schemas with mass-assignment protection (extra="forbid"),
strict input trimming, lifecycle management, and participant scoping.
"""

from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

STANDARD_TELEMEDICINE_DISCLAIMER = (
    "MediNexus Telemedicine provides authenticated control-plane session management, participant "
    "authorization, and encrypted chat persistence. Client-side audio/video streaming is orchestrated "
    "via peer-to-peer WebRTC signaling. Emergency response is deferred to regional EMS/911 services."
)

DEFAULT_ICE_SERVERS = [
    {"urls": ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"]}
]


# ---------------------------------------------------------------------------
# 1. Provider Status
# ---------------------------------------------------------------------------


class TelemedicineProviderStatus(BaseModel):
    """Operational capability and configuration state of telemedicine media layer."""

    configured: bool = True
    provider: str = "WEBRTC"
    media_available: bool = False
    media_plane_status: str = "DEFERRED_MEDIA_LAYER"
    attachments_available: bool = False
    realtime_transport: str = "WEBSOCKET_SIGNALING"
    signaling_status: str = "OPERATIONAL"
    stun_configured: bool = True
    stun_status: str = "CONFIGURED"
    turn_configured: bool = False
    turn_status: str = "NOT CONNECTED"
    recording_status: str = "NOT CONNECTED"
    transcription_status: str = "NOT CONNECTED"
    post_call_summary_status: str = "NOT CONNECTED"
    external_provider_status: str = "NOT CONNECTED"
    ice_servers: list[dict[str, Any]] = Field(default_factory=lambda: list(DEFAULT_ICE_SERVERS))
    limitations: list[str] = Field(
        default_factory=lambda: [
            "Real-time media streaming is peer-to-peer via WebRTC; REST endpoints provide control-plane session coordination only.",
            "TURN relay server is NOT CONNECTED unless configured and verified in environment settings.",
            "Live 911 CAD dispatch, cloud video recording, live transcription, and post-call AI summaries are NOT CONNECTED in this release.",
        ]
    )
    disclaimer: str = STANDARD_TELEMEDICINE_DISCLAIMER


# ---------------------------------------------------------------------------
# 2. Eligible Appointments
# ---------------------------------------------------------------------------


class TelemedicineAppointmentOut(BaseModel):
    """Appointment eligible for telemedicine consultation."""

    model_config = ConfigDict(from_attributes=True)

    appointment_id: uuid.UUID
    appointment_status: str
    appointment_type: str
    scheduled_start: datetime
    scheduled_end: datetime
    patient_name: str | None = None
    doctor_name: str
    doctor_specialty: str
    hospital_name: str | None = None
    session_id: uuid.UUID | None = None
    session_status: str | None = None


class TelemedicineAppointmentListResponse(BaseModel):
    """Paginated list of telemedicine-eligible appointments."""

    items: list[TelemedicineAppointmentOut]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# 3. Telemedicine Sessions
# ---------------------------------------------------------------------------


class TelemedicineSessionCreate(BaseModel):
    """Payload to initialize a telemedicine consultation session for an appointment."""

    model_config = ConfigDict(extra="forbid")

    appointment_id: uuid.UUID = Field(description="UUID of the confirmed telemedicine appointment")


class TelemedicineSessionOut(BaseModel):
    """Telemedicine consultation session details."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    appointment_id: uuid.UUID
    patient_user_id: uuid.UUID
    patient_name: str | None = None
    doctor_id: uuid.UUID
    doctor_name: str
    doctor_specialty: str
    hospital_name: str | None = None
    status: str
    provider: str
    provider_session_id: str | None = None
    media_available: bool = False
    scheduled_start: datetime
    scheduled_end: datetime
    actual_start: datetime | None = None
    actual_end: datetime | None = None
    duration_seconds: int | None = None
    conversation_id: uuid.UUID | None = None
    clinical_note_available: bool = False


class TelemedicineSessionListResponse(BaseModel):
    """Paginated list of telemedicine sessions."""

    items: list[TelemedicineSessionOut]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# 4. Join Flow & Capabilities
# ---------------------------------------------------------------------------


class TelemedicineJoinResponse(BaseModel):
    """Authorized participant session join credentials and signaling configuration."""

    session_id: uuid.UUID
    room_id: str
    role: str
    authorized: bool = True
    media_provider: str = "WEBRTC"
    media_plane_status: str = "MEDIA_PLANE_DEFERRED"
    ice_servers: list[dict[str, Any]] = Field(default_factory=lambda: list(DEFAULT_ICE_SERVERS))
    stun_configured: bool = True
    stun_status: str = "CONFIGURED"
    turn_configured: bool = False
    turn_status: str = "NOT CONNECTED"
    signaling_transport: str = "WEBSOCKET_OR_HTTP_POLLING"
    signaling_endpoint: str | None = None
    signaling_token: str | None = None
    notice: str = "WebRTC peer media streaming is orchestrated via client signaling. Ensure camera and microphone access are granted."


class TelemedicineIceConfigResponse(BaseModel):
    """Authorized session-scoped WebRTC ICE (STUN/TURN) configuration response."""

    session_id: uuid.UUID
    ice_servers: list[dict[str, Any]]
    ice_transport_policy: Literal["all", "relay"] = "all"
    stun_configured: bool
    stun_status: str
    turn_configured: bool
    turn_status: str
    credential_type: Literal["none", "ephemeral_hmac", "static_env"] = "none"
    ttl_seconds: int | None = None
    expires_at: datetime | None = None
    notice: str


# ---------------------------------------------------------------------------
# 5. Clinical Consultation Notes
# ---------------------------------------------------------------------------


class TelemedicineClinicalNoteIn(BaseModel):
    """Payload for clinician authoring or updating clinical consultation notes."""

    model_config = ConfigDict(extra="forbid")

    chief_complaint: str | None = Field(default=None, max_length=2000)
    symptoms: str | None = Field(default=None, max_length=10000)
    observations: str | None = Field(default=None, max_length=10000)
    assessment: str | None = Field(default=None, max_length=10000)
    plan: str | None = Field(default=None, max_length=10000)
    follow_up: str | None = Field(default=None, max_length=2000)

    @field_validator(
        "chief_complaint", "symptoms", "observations", "assessment", "plan", "follow_up"
    )
    @classmethod
    def trim_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def require_at_least_one_field(self):
        fields = ["chief_complaint", "symptoms", "observations", "assessment", "plan", "follow_up"]
        if not any(getattr(self, f) for f in fields):
            raise ValueError("At least one clinical note field is required")
        return self


class TelemedicineClinicalNoteOut(BaseModel):
    """Clinician-authored clinical consultation note."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    appointment_id: uuid.UUID
    chief_complaint: str | None = None
    symptoms: str | None = None
    observations: str | None = None
    assessment: str | None = None
    plan: str | None = None
    follow_up: str | None = None
    authored_by_user_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# 6. Secure Conversations & Chat Messaging
# ---------------------------------------------------------------------------


class ConversationCreate(BaseModel):
    """Payload to create or retrieve the conversation thread for a telemedicine appointment."""

    model_config = ConfigDict(extra="forbid")

    appointment_id: uuid.UUID


class ConversationOut(BaseModel):
    """Telemedicine consultation conversation thread."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    appointment_id: uuid.UUID
    session_id: uuid.UUID | None = None
    patient_name: str | None = None
    doctor_name: str
    doctor_specialty: str
    last_message: str | None = None
    unread_count: int = 0
    updated_at: datetime


class ConversationListResponse(BaseModel):
    """Paginated list of conversations."""

    items: list[ConversationOut]
    total: int
    page: int
    page_size: int


class MessageCreate(BaseModel):
    """Payload to send a consultation message in a session or conversation."""

    model_config = ConfigDict(extra="forbid")

    client_message_id: uuid.UUID = Field(default_factory=uuid.uuid4, description="Client idempotency UUID")
    body: str = Field(min_length=1, max_length=4000, description="Text message content")

    @field_validator("body")
    @classmethod
    def trim_body(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message body cannot be blank")
        return value


class MessageOut(BaseModel):
    """Encrypted consultation chat message."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    sender_user_id: uuid.UUID
    sender_name: str | None = None
    message_type: str = "TEXT"
    body: str
    created_at: datetime
    read_by_recipient: bool = False


class MessagePage(BaseModel):
    """Paginated messages in a conversation."""

    items: list[MessageOut]
    next_before: datetime | None = None
    has_more: bool = False


# ---------------------------------------------------------------------------
# 7. Emergency Escalation & EHR Evidence Linkage
# ---------------------------------------------------------------------------


class TelemedicineEmergencyEscalationIn(BaseModel):
    """Payload to trigger an in-session emergency escalation during remote consultation."""

    model_config = ConfigDict(extra="forbid")

    severity: Literal["URGENT", "CRITICAL", "LIFE_THREATENING"] = "CRITICAL"
    notes: str = Field(min_length=10, max_length=2000, description="Clinical reason for emergency escalation")

    @field_validator("notes")
    @classmethod
    def validate_notes(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Provide at least 10 non-whitespace characters explaining the medical emergency")
        return value


class TelemedicineEmergencyEscalationOut(BaseModel):
    """Emergency escalation acknowledgment with statutory regional EMS guidance."""

    session_id: uuid.UUID
    patient_id: uuid.UUID
    patient_name: str | None = None
    escalated_by_user_id: uuid.UUID
    severity: str
    status: str = "ESCALATED"
    emergency_instructions: str = (
        "Emergency escalation recorded on the platform. Live CAD dispatch is deferred. "
        "Instruct the patient or family to immediately dial 911 or proceed to the nearest emergency trauma center."
    )
    cad_dispatch_available: bool = False
    timestamp: datetime


class TelemedicineEHRLinkIn(BaseModel):
    """Payload to link a completed telemedicine consultation to EHR medical evidence."""

    model_config = ConfigDict(extra="forbid")

    medical_record_id: uuid.UUID | None = None
    prescription_id: uuid.UUID | None = None
    diagnostic_report_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def require_at_least_one_link(self):
        if not (self.medical_record_id or self.prescription_id or self.diagnostic_report_id):
            raise ValueError("Provide at least one EHR evidence identifier (medical_record_id, prescription_id, or diagnostic_report_id)")
        return self


class TelemedicineEHRLinkOut(BaseModel):
    """Confirmed EHR linkage metadata for consultation audit record."""

    session_id: uuid.UUID
    appointment_id: uuid.UUID
    patient_id: uuid.UUID
    medical_record_id: uuid.UUID | None = None
    prescription_id: uuid.UUID | None = None
    diagnostic_report_id: uuid.UUID | None = None
    linked_at: datetime
