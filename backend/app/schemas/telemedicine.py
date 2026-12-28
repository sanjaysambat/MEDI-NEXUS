import uuid
from datetime import datetime

from pydantic import Field, field_validator, model_validator

from app.schemas.common import CamelModel


class TelemedicineSessionCreate(CamelModel):
    appointment_id: uuid.UUID


class TelemedicineAppointmentOut(CamelModel):
    appointment_id: uuid.UUID
    appointment_status: str
    appointment_type: str
    scheduled_start: datetime
    scheduled_end: datetime
    patient_name: str | None
    doctor_name: str
    doctor_specialty: str
    hospital_name: str | None
    session_id: uuid.UUID | None
    session_status: str | None


class TelemedicineSessionOut(CamelModel):
    id: uuid.UUID
    appointment_id: uuid.UUID
    patient_name: str | None
    doctor_name: str
    doctor_specialty: str
    hospital_name: str | None
    status: str
    provider: str
    media_available: bool
    scheduled_start: datetime
    scheduled_end: datetime
    actual_start: datetime | None
    actual_end: datetime | None
    duration_seconds: int | None
    conversation_id: uuid.UUID | None
    clinical_note_available: bool


class TelemedicineClinicalNoteIn(CamelModel):
    chief_complaint: str | None = Field(None, max_length=2000)
    symptoms: str | None = Field(None, max_length=10000)
    observations: str | None = Field(None, max_length=10000)
    assessment: str | None = Field(None, max_length=10000)
    plan: str | None = Field(None, max_length=10000)
    follow_up: str | None = Field(None, max_length=2000)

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
    def require_note_content(self):
        if not any(getattr(self, field) for field in type(self).model_fields):
            raise ValueError("At least one clinical note field is required")
        return self


class TelemedicineClinicalNoteOut(CamelModel):
    id: uuid.UUID
    session_id: uuid.UUID
    appointment_id: uuid.UUID
    chief_complaint: str | None
    symptoms: str | None
    observations: str | None
    assessment: str | None
    plan: str | None
    follow_up: str | None
    authored_by_user_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class ConversationCreate(CamelModel):
    appointment_id: uuid.UUID


class ConversationOut(CamelModel):
    id: uuid.UUID
    appointment_id: uuid.UUID
    session_id: uuid.UUID | None
    patient_name: str | None
    doctor_name: str
    doctor_specialty: str
    last_message: str | None
    unread_count: int
    updated_at: datetime


class MessageCreate(CamelModel):
    client_message_id: uuid.UUID
    body: str = Field(min_length=1, max_length=4000)

    @field_validator("body")
    @classmethod
    def trim_body(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be blank")
        return value


class MessageOut(CamelModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    sender_user_id: uuid.UUID
    message_type: str
    body: str
    created_at: datetime
    read_by_recipient: bool


class MessagePage(CamelModel):
    items: list[MessageOut]
    next_before: datetime | None
    has_more: bool


class TelemedicineProviderStatus(CamelModel):
    configured: bool
    provider: str
    media_available: bool
    attachments_available: bool
    realtime_transport: str
    limitations: list[str]
