"""MediNexus AI API v2 - Patient Schemas.

Strict Pydantic v2 schemas for patient profile creation, update, and inspection.
Prevents privilege escalation and unintended ownership overrides.
"""

from datetime import date, datetime
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

VALID_BLOOD_GROUPS = {"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"}


class PatientProfileBase(BaseModel):
    """Shared demographic and patient health attributes."""

    date_of_birth: date | None = Field(default=None, description="Patient birth date (YYYY-MM-DD)")
    gender: str | None = Field(default=None, max_length=20, description="Patient gender")
    blood_group: str | None = Field(default=None, max_length=5, description="Blood group (e.g. A+, O-, AB+)")
    address: str | None = Field(default=None, description="Residential street address")
    city: str | None = Field(default=None, max_length=120, description="City")
    state: str | None = Field(default=None, max_length=120, description="State or province")
    country: str | None = Field(default=None, max_length=120, description="Country")
    emergency_notes: str | None = Field(default=None, description="Critical emergency notes or allergy hints")

    @field_validator("blood_group")
    @classmethod
    def validate_blood_group(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_clean = v.strip().upper()
        if not v_clean:
            return None
        if v_clean not in VALID_BLOOD_GROUPS:
            raise ValueError(f"Invalid blood group '{v}'. Must be one of: {sorted(VALID_BLOOD_GROUPS)}")
        return v_clean


class PatientProfileCreate(PatientProfileBase):
    """Payload for initializing a patient profile."""

    model_config = ConfigDict(extra="forbid")


class PatientProfileUpdate(PatientProfileBase):
    """Payload for updating permitted self-editable patient profile attributes."""

    model_config = ConfigDict(extra="forbid")


class PatientProfileResponse(BaseModel):
    """Complete safe patient profile representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: EmailStr
    phone: str | None = None
    date_of_birth: date | None = None
    gender: str | None = None
    blood_group: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    emergency_notes: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PatientListResponse(BaseModel):
    """Paginated list of patient profiles for authorized clinical/administrative directories."""

    items: list[PatientProfileResponse]
    total: int
    page: int
    limit: int
