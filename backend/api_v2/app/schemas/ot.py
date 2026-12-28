"""MediNexus AI API v2 - Operation Theatre (OT) Management Schemas."""

from datetime import datetime
from enum import Enum
import uuid

from pydantic import BaseModel, ConfigDict, Field


class TheatreStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    IN_USE = "IN_USE"
    CLEANING = "CLEANING"
    MAINTENANCE = "MAINTENANCE"


class SurgeryStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    PRE_OP = "PRE_OP"
    IN_THEATRE = "IN_THEATRE"
    POST_OP = "POST_OP"
    COMPLETED = "COMPLETED"
    RESCHEDULED = "RESCHEDULED"
    CANCELLED = "CANCELLED"


class OperationTheatreCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_id: uuid.UUID | None = None
    name: str = Field(..., min_length=2, max_length=120)
    theatre_code: str = Field(..., min_length=2, max_length=40)
    theatre_type: str = Field(default="GENERAL", max_length=40)
    equipment_inventory: list[dict] = Field(default_factory=list)


class OperationTheatreUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    theatre_type: str | None = Field(default=None, max_length=40)
    equipment_inventory: list[dict] | None = None
    status: TheatreStatus | None = None
    is_active: bool | None = None


class OperationTheatreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID
    name: str
    theatre_code: str
    theatre_type: str
    equipment_inventory: list[dict] | None = None
    status: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SurgeryScheduleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_id: uuid.UUID | None = None
    operation_theatre_id: uuid.UUID
    patient_id: uuid.UUID
    lead_surgeon_id: uuid.UUID
    surgical_team_user_ids: list[uuid.UUID] = Field(default_factory=list)
    procedure_name: str = Field(..., min_length=3, max_length=240)
    procedure_code: str | None = Field(default=None, max_length=64)
    priority: str = Field(default="ELECTIVE", max_length=24)
    scheduled_start: datetime
    scheduled_end: datetime
    consent_id: uuid.UUID | None = None
    pre_op_checklist: dict | None = None


class SurgeryTransitionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: SurgeryStatus
    pre_op_checklist: dict | None = None
    post_op_notes: str | None = Field(default=None, max_length=4000)
    consent_id: uuid.UUID | None = None
    emergency_override_reason: str | None = Field(default=None, max_length=1000)
    expected_version: int | None = Field(default=None, ge=1)


class SurgeryRescheduleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation_theatre_id: uuid.UUID | None = None
    scheduled_start: datetime
    scheduled_end: datetime
    reason: str = Field(..., min_length=5, max_length=1000)
    expected_version: int | None = Field(default=None, ge=1)


class SurgeryCancelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=5, max_length=1000)
    expected_version: int | None = Field(default=None, ge=1)


class SurgeryScheduleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID
    operation_theatre_id: uuid.UUID
    patient_id: uuid.UUID
    lead_surgeon_id: uuid.UUID
    surgical_team_user_ids: list[str] | None = None
    procedure_name: str
    procedure_code: str | None = None
    priority: str
    scheduled_start: datetime
    scheduled_end: datetime
    actual_start: datetime | None = None
    actual_end: datetime | None = None
    status: str
    consent_id: uuid.UUID | None = None
    medical_record_id: uuid.UUID | None = None
    pre_op_checklist: dict | None = None
    post_op_notes: str | None = None
    cancellation_or_reschedule_reason: str | None = None
    version: int
    created_at: datetime
    updated_at: datetime
