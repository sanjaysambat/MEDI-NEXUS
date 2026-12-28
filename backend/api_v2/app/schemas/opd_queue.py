"""MediNexus AI API v2 - OPD Queue Management Schemas."""

from datetime import date, datetime
from enum import Enum
import uuid

from pydantic import BaseModel, ConfigDict, Field


class QueuePriorityLevel(str, Enum):
    ROUTINE = "ROUTINE"
    PRIORITY = "PRIORITY"
    URGENT = "URGENT"


class QueueEntryStatus(str, Enum):
    WAITING = "WAITING"
    CALLED = "CALLED"
    IN_CONSULTATION = "IN_CONSULTATION"
    COMPLETED = "COMPLETED"
    SKIPPED = "SKIPPED"
    CANCELLED = "CANCELLED"


class OpdCheckInIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    appointment_id: uuid.UUID
    department_id: uuid.UUID | None = None
    priority_level: QueuePriorityLevel = QueuePriorityLevel.ROUTINE
    priority_justification: str | None = Field(default=None, max_length=1000)


class OpdPriorityUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    priority_level: QueuePriorityLevel
    priority_justification: str = Field(..., min_length=8, max_length=1000)
    expected_version: int | None = Field(default=None, ge=1)


class OpdCallNextIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doctor_id: uuid.UUID | None = None
    queue_date: date | None = None


class OpdQueueEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID
    department_id: uuid.UUID | None = None
    doctor_id: uuid.UUID
    patient_id: uuid.UUID
    appointment_id: uuid.UUID
    queue_date: date
    token_number: int
    token_display: str
    priority_level: str
    priority_justification: str | None = None
    status: str
    estimated_wait_minutes: int
    checked_in_at: datetime
    called_at: datetime | None = None
    consultation_started_at: datetime | None = None
    completed_at: datetime | None = None
    version: int
    created_at: datetime
    updated_at: datetime
