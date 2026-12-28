"""MediNexus AI API v2 - Appointment Schemas.

Strict Pydantic v2 schemas for booking, inspecting, listing, and cancelling appointments,
as well as inspecting practitioner availability slots.
"""

from datetime import date, datetime
from typing import Annotated, Any
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

from app.models.appointment import AppointmentStatus, AppointmentType


class AppointmentCreate(BaseModel):
    """Payload for booking a practitioner appointment by a patient."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )

    doctor_id: uuid.UUID = Field(description="UUID of the practitioner profile")
    start_time: datetime = Field(description="Requested appointment start date and time (ISO 8601)")
    end_time: datetime | None = Field(
        default=None,
        description="Optional appointment end date and time. Defaults to start_time + doctor.slot_minutes",
    )
    appointment_type: str = Field(
        default=AppointmentType.CONSULTATION.value,
        description="Type of appointment: CONSULTATION, FOLLOW_UP, TELEMEDICINE",
    )
    reason: str | None = Field(
        default=None,
        max_length=500,
        description="Primary reason for booking appointment",
    )
    patient_notes: str | None = Field(
        default=None,
        description="Additional clinical or context notes provided by patient",
    )


class AppointmentCancelRequest(BaseModel):
    """Payload for cancelling an appointment."""

    model_config = ConfigDict(extra="forbid")

    cancellation_reason: str | None = Field(
        default=None,
        max_length=500,
        description="Optional reason for appointment cancellation",
    )


class AppointmentResponse(BaseModel):
    """Full representation of an appointment booking."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_user_id: uuid.UUID
    patient_name: str | None = None
    doctor_id: uuid.UUID
    doctor_name: str | None = None
    doctor_specialty: str | None = None
    start_time: datetime
    end_time: datetime
    status: AppointmentStatus
    appointment_type: str
    reason: str | None = None
    patient_notes: str | None = None
    doctor_notes: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AppointmentListResponse(BaseModel):
    """Paginated collection of appointments."""

    items: list[AppointmentResponse]
    total: int
    page: int
    page_size: int


class TimeSlotItem(BaseModel):
    """Single clinical appointment slot and availability state."""

    start_time: str = Field(description="Slot start time (HH:MM)")
    end_time: str = Field(description="Slot end time (HH:MM)")
    available: bool = Field(description="True if slot is free to book, False if already occupied or off")


class DoctorAvailabilityResponse(BaseModel):
    """Practitioner schedule availability breakdown for a specific date."""

    doctor_id: uuid.UUID
    doctor_name: str
    date: str
    available_slots: list[TimeSlotItem]


class AppointmentRescheduleRequest(BaseModel):
    """Payload for rescheduling an active appointment."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="ignore",
    )

    new_start_time: datetime = Field(description="Requested appointment start date and time")
    new_end_time: datetime | None = Field(default=None, description="Optional appointment end date and time")
    reason: str | None = Field(default=None, max_length=500, description="Reason for rescheduling")

    @model_validator(mode="before")
    @classmethod
    def normalize_aliases(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # Accept start_time / startTime as alias for new_start_time
            if "new_start_time" not in data and "newStartTime" not in data:
                if "start_time" in data:
                    data["new_start_time"] = data["start_time"]
                elif "startTime" in data:
                    data["new_start_time"] = data["startTime"]
            if "new_end_time" not in data and "newEndTime" not in data:
                if "end_time" in data:
                    data["new_end_time"] = data["end_time"]
                elif "endTime" in data:
                    data["new_end_time"] = data["endTime"]
        return data


class DoctorScheduleExceptionCreate(BaseModel):
    """Payload for submitting practitioner leave or schedule exception."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="ignore",
    )

    doctor_id: uuid.UUID | None = Field(default=None, description="Doctor profile UUID")
    exception_date: date = Field(description="Date of leave or absence (YYYY-MM-DD)")
    reason: str = Field(..., max_length=255, description="Reason for schedule exception/leave")
    exception_type: str = Field(default="leave", description="Type of exception: leave, holiday, emergency")
    start_time: str | None = Field(default=None, description="Optional start time window (HH:MM)")
    end_time: str | None = Field(default=None, description="Optional end time window (HH:MM)")
    is_available: bool = Field(default=False, description="Whether doctor is available during this exception")


class DoctorScheduleExceptionResponse(BaseModel):
    """Practitioner schedule exception record."""

    model_config = ConfigDict(
        from_attributes=True,
        alias_generator=to_camel,
        populate_by_name=True,
    )

    id: uuid.UUID
    doctor_id: uuid.UUID
    exception_date: date
    reason: str
    exception_type: str
    start_time: str | None = None
    end_time: str | None = None
    is_available: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class HospitalCalendarExceptionCreate(BaseModel):
    """Payload for creating facility calendar exception (e.g. holiday or closure)."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="ignore",
    )

    hospital_id: uuid.UUID | None = Field(default=None, description="Hospital profile UUID")
    exception_date: date = Field(description="Date of hospital exception (YYYY-MM-DD)")
    reason: str = Field(..., max_length=255, description="Reason for hospital calendar exception")
    exception_type: str = Field(default="HOLIDAY", description="Exception category: HOLIDAY, MAINTENANCE, EMERGENCY_CLOSURE")
    is_closed: bool = Field(default=True, description="Whether hospital is closed for outpatient appointments")


class HospitalCalendarExceptionResponse(BaseModel):
    """Hospital facility calendar exception record."""

    model_config = ConfigDict(
        from_attributes=True,
        alias_generator=to_camel,
        populate_by_name=True,
    )

    id: uuid.UUID
    hospital_id: uuid.UUID
    exception_date: date
    reason: str
    exception_type: str
    is_closed: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AppointmentStatusUpdateRequest(BaseModel):
    """Payload for updating appointment lifecycle status."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="ignore",
    )

    status: AppointmentStatus = Field(description="Target appointment lifecycle status")
    doctor_notes: str | None = Field(default=None, max_length=4000, description="Optional clinical consultation notes")
    cancellation_reason: str | None = Field(default=None, max_length=500, description="Optional reason if cancelling")


class AppointmentCompleteRequest(BaseModel):
    """Optional payload when marking an appointment consultation complete."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="ignore",
    )

    doctor_notes: str | None = Field(default=None, max_length=4000, description="Optional practitioner consultation summary notes")
