"""MediNexus AI API v2 - Doctor Schemas.

Strict Pydantic v2 schemas for doctor profile creation, updates,
self-inspection, and sanitized public directory search.
"""

from datetime import datetime
from typing import Annotated
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.doctor import VerificationStatus


class DoctorProfileBase(BaseModel):
    """Shared attributes for doctor profiles."""

    specialty: str = Field(min_length=2, max_length=100, description="Primary clinical specialty (e.g. Cardiology)")
    sub_specialty: str | None = Field(default=None, max_length=100, description="Sub-specialty focus area")
    qualification: str | None = Field(default=None, max_length=200, description="Medical degree and qualifications")
    registration_number: str | None = Field(default=None, max_length=64, description="Medical council registration number")
    experience_years: int = Field(default=0, ge=0, le=70, description="Years of clinical practice")
    languages: str = Field(default="English", max_length=200, description="Spoken languages (comma-separated)")
    bio: str | None = Field(default=None, description="Doctor professional summary")
    consultation_fee: float | None = Field(default=None, ge=0.0, description="Consultation fee amount")
    consultation_modes: str = Field(default="In-person", max_length=100, description="Modes: In-person, Video, Both")
    work_start_hour: int = Field(default=9, ge=0, le=23, description="Standard workday start hour (0-23)")
    work_end_hour: int = Field(default=17, ge=0, le=23, description="Standard workday end hour (0-23)")
    slot_minutes: int = Field(default=30, ge=5, le=120, description="Standard appointment slot duration in minutes")
    hospital_id: uuid.UUID | None = Field(default=None, description="Affiliated hospital profile UUID")


class DoctorProfileCreate(DoctorProfileBase):
    """Payload for initializing a doctor profile."""

    model_config = ConfigDict(extra="forbid")


class DoctorProfileUpdate(BaseModel):
    """Payload for updating permitted self-editable doctor profile attributes."""

    model_config = ConfigDict(extra="forbid")

    specialty: str | None = Field(default=None, min_length=2, max_length=100)
    sub_specialty: str | None = Field(default=None, max_length=100)
    qualification: str | None = Field(default=None, max_length=200)
    registration_number: str | None = Field(default=None, max_length=64)
    experience_years: int | None = Field(default=None, ge=0, le=70)
    languages: str | None = Field(default=None, max_length=200)
    bio: str | None = None
    consultation_fee: float | None = Field(default=None, ge=0.0)
    consultation_modes: str | None = Field(default=None, max_length=100)
    work_start_hour: int | None = Field(default=None, ge=0, le=23)
    work_end_hour: int | None = Field(default=None, ge=0, le=23)
    slot_minutes: int | None = Field(default=None, ge=5, le=120)


class DoctorProfileResponse(BaseModel):
    """Complete representation of doctor's own profile including verification status."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    email: EmailStr
    phone: str | None = None
    specialty: str
    sub_specialty: str | None = None
    qualification: str | None = None
    registration_number: str | None = None
    experience_years: int
    languages: str
    bio: str | None = None
    consultation_fee: float | None = None
    consultation_modes: str
    work_start_hour: int
    work_end_hour: int
    slot_minutes: int
    hospital_id: uuid.UUID | None = None
    hospital_name: str | None = None
    verification: VerificationStatus
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DoctorDirectoryItem(BaseModel):
    """Sanitized public directory representation for verified doctors."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    specialty: str
    sub_specialty: str | None = None
    qualification: str | None = None
    experience_years: int
    languages: str
    bio: str | None = None
    consultation_fee: float | None = None
    consultation_modes: str
    hospital_name: str | None = None


class DoctorDirectoryResponse(BaseModel):
    """Paginated response containing verified doctors in public directory."""

    items: list[DoctorDirectoryItem]
    total: int
    page: int
    page_size: int
