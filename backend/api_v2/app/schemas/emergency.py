"""MediNexus AI API v2 - Emergency & Critical Care Coordination Schemas.

Pydantic validation schemas with strict safety boundaries, mass-assignment
protection (extra="forbid"), and comprehensive emergency coordination models.
"""

from datetime import datetime, timezone
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

BloodGroup = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
VerificationStatus = Literal["VERIFIED", "NEEDS_REVIEW", "OUTDATED", "UNVERIFIED"]
AvailabilityStatus = Literal["AVAILABLE", "UNAVAILABLE", "UNKNOWN", "STALE"]

STANDARD_EMERGENCY_DISCLAIMER = (
    "MediNexus Emergency Coordination is an administrative registry and discovery gateway. "
    "Availability and distances are based on platform-recorded records. Live CAD dispatch and "
    "telematics are deferred to official regional EMS/911 response services."
)


# ---------------------------------------------------------------------------
# 1. Emergency Contacts & Patient Emergency Profile
# ---------------------------------------------------------------------------


class EmergencyContactIn(BaseModel):
    """Emergency contact payload."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120, description="Contact full name")
    relationship: str | None = Field(default=None, max_length=80, description="e.g. Spouse, Parent, Sibling")
    phone: str = Field(min_length=7, max_length=32, description="Contact telephone number")
    priority: int = Field(ge=1, le=5, description="Contact priority hierarchy from 1 (highest) to 5")

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        digits = sum(c.isdigit() for c in value)
        if digits < 7 or any(not (c.isdigit() or c in "+().- ") for c in value):
            raise ValueError("Enter a valid phone number with at least 7 digits")
        return value.strip()


class EmergencyContactOut(BaseModel):
    """Emergency contact output."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    relationship: str | None = None
    phone: str
    priority: int


class EmergencyProfileUpdate(BaseModel):
    """Payload to create or update patient emergency clinical safety profile."""

    model_config = ConfigDict(extra="forbid")

    blood_group: BloodGroup | None = None
    allergies: str | None = Field(default=None, max_length=2000)
    current_medications: str | None = Field(default=None, max_length=3000)
    major_conditions: str | None = Field(default=None, max_length=3000)
    emergency_notes: str | None = Field(default=None, max_length=2000)
    contacts: list[EmergencyContactIn] = Field(default_factory=list, max_length=5)

    @field_validator("contacts")
    @classmethod
    def validate_unique_priorities(cls, contacts: list[EmergencyContactIn]) -> list[EmergencyContactIn]:
        priorities = [c.priority for c in contacts]
        if len(set(priorities)) != len(priorities):
            raise ValueError("Each emergency contact must have a distinct priority rank (1-5)")
        return contacts


class EmergencyProfileOut(BaseModel):
    """Patient emergency clinical safety profile."""

    model_config = ConfigDict(from_attributes=True)

    patient_id: uuid.UUID
    patient_name: str | None = None
    blood_group: str | None = None
    allergies: str | None = None
    current_medications: str | None = None
    major_conditions: str | None = None
    emergency_notes: str | None = None
    contacts: list[EmergencyContactOut] = Field(default_factory=list)
    source: Literal["PATIENT_PROVIDED"] = "PATIENT_PROVIDED"
    last_updated_at: datetime | None = None


# ---------------------------------------------------------------------------
# 2. Break-Glass Emergency Access
# ---------------------------------------------------------------------------


class BreakGlassRequest(BaseModel):
    """Clinician break-glass emergency profile access request."""

    model_config = ConfigDict(extra="forbid")

    patient_id: uuid.UUID = Field(description="Target patient profile UUID")
    reason: str = Field(min_length=10, max_length=1000, description="Explicit justification for emergency access")

    @field_validator("reason")
    @classmethod
    def non_whitespace_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Provide at least 10 non-whitespace characters explaining the medical emergency")
        return value


class EmergencyAccessGrantOut(BaseModel):
    """Audited break-glass emergency access grant."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    actor_user_id: uuid.UUID
    reason: str
    scope: str
    expires_at: datetime
    revoked_at: datetime | None = None
    active: bool
    created_at: datetime


class EmergencyAccessProfileOut(BaseModel):
    """Emergency profile accessed via audited break-glass grant."""

    grant: EmergencyAccessGrantOut
    profile: EmergencyProfileOut


# ---------------------------------------------------------------------------
# 3. Emergency Hospital Discovery
# ---------------------------------------------------------------------------


class EmergencyHospitalOut(BaseModel):
    """Healthcare facility with emergency services capability."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    distance_km: float | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    phone: str | None = None
    emergency_available: bool = True
    departments: list[str] = Field(default_factory=list)
    verification_status: str = "VERIFIED"
    services: list[str] = Field(default_factory=list)
    availability_source: str = "PLATFORM_RECORDED_AVAILABILITY"


class EmergencyHospitalListResponse(BaseModel):
    """Paginated emergency hospitals response."""

    items: list[EmergencyHospitalOut]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# 4. Ambulance Resource Directory
# ---------------------------------------------------------------------------


class AmbulanceResourceIn(BaseModel):
    """Payload to register an ambulance resource (Admin only)."""

    model_config = ConfigDict(extra="forbid")

    provider_name: str = Field(min_length=2, max_length=200)
    service_type: str = Field(min_length=2, max_length=80, description="e.g. ALS, BLS, Critical Care Transport")
    contact_phone: str | None = Field(default=None, max_length=32)
    official_reference_url: HttpUrl | None = None
    coverage_area: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    availability_status: Literal["AVAILABLE", "UNAVAILABLE", "UNKNOWN"] = "UNKNOWN"
    availability_updated_at: datetime | None = None
    verification_status: VerificationStatus = "UNVERIFIED"
    active_status: bool = True

    @field_validator("contact_phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is not None:
            EmergencyContactIn.validate_phone(value)
        return value

    @model_validator(mode="after")
    def require_availability_source(self):
        if self.verification_status == "VERIFIED" and (
            self.official_reference_url is None or self.availability_updated_at is None
        ):
            raise ValueError("A source URL and availability timestamp are required for verified ambulance data")
        return self


class AmbulanceResourcePatch(BaseModel):
    """Payload to update an ambulance resource (Admin only)."""

    model_config = ConfigDict(extra="forbid")

    provider_name: str | None = Field(default=None, min_length=2, max_length=200)
    service_type: str | None = Field(default=None, min_length=2, max_length=80)
    contact_phone: str | None = Field(default=None, max_length=32)
    official_reference_url: HttpUrl | None = None
    coverage_area: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    availability_status: Literal["AVAILABLE", "UNAVAILABLE", "UNKNOWN"] | None = None
    availability_updated_at: datetime | None = None
    verification_status: VerificationStatus | None = None
    active_status: bool | None = None


class AmbulanceResourceOut(BaseModel):
    """Ambulance resource representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider_name: str
    service_type: str
    contact_phone: str | None = None
    official_reference_url: str | None = None
    coverage_area: str | None = None
    city: str | None = None
    state: str | None = None
    distance_km: float | None = None
    availability_status: str
    availability_updated_at: datetime | None = None
    verification_status: str
    active_status: bool
    dispatch_integration_available: bool = False
    notice: str = "Live CAD dispatch is deferred. Use official contact phone for emergency response."


class AmbulanceResourceListResponse(BaseModel):
    """Paginated ambulance resources response."""

    items: list[AmbulanceResourceOut]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# 5. Blood Bank Directory & Availability
# ---------------------------------------------------------------------------


class BloodBankIn(BaseModel):
    """Payload to create a blood bank facility (Admin only)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=200)
    hospital_id: uuid.UUID | None = None
    address: str | None = Field(default=None, max_length=400)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    official_reference_url: HttpUrl | None = None
    verification_status: VerificationStatus = "UNVERIFIED"
    active_status: bool = True

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is not None:
            EmergencyContactIn.validate_phone(value)
        return value

    @model_validator(mode="after")
    def require_blood_bank_source(self):
        if self.verification_status == "VERIFIED" and self.official_reference_url is None:
            raise ValueError("An official source URL is required for a verified blood bank")
        return self


class BloodBankOut(BaseModel):
    """Blood bank facility output."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    hospital_id: uuid.UUID | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    phone: str | None = None
    official_reference_url: str | None = None
    distance_km: float | None = None
    verification_status: str
    active_status: bool


class BloodAvailabilityIn(BaseModel):
    """Payload to record blood component availability."""

    model_config = ConfigDict(extra="forbid")

    blood_group: BloodGroup
    component_type: str = Field(min_length=2, max_length=80, description="e.g. Whole Blood, Packed RBC, Platelets")
    availability_status: Literal["AVAILABLE", "UNAVAILABLE", "UNKNOWN"]
    availability_updated_at: datetime | None = None
    verification_status: VerificationStatus = "UNVERIFIED"

    @model_validator(mode="after")
    def require_availability_timestamp(self):
        if self.verification_status == "VERIFIED" and self.availability_updated_at is None:
            raise ValueError("An availability update timestamp is required for verified blood data")
        return self


class BloodAvailabilityOut(BaseModel):
    """Blood component inventory availability output."""

    model_config = ConfigDict(from_attributes=True)

    blood_group: str
    component_type: str
    availability_status: str
    availability_updated_at: datetime
    verification_status: str


class BloodBankResult(BaseModel):
    """Blood bank with component availability."""

    bank: BloodBankOut
    availability: list[BloodAvailabilityOut] = Field(default_factory=list)


class BloodBankListResponse(BaseModel):
    """Paginated blood banks response."""

    items: list[BloodBankResult]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# 6. Operational Summary
# ---------------------------------------------------------------------------


class EmergencySummaryOut(BaseModel):
    """Emergency operational metrics summary."""

    emergency_hospitals_count: int
    verified_ambulance_services_count: int
    verified_blood_banks_count: int
    active_emergency_grants_count: int
    has_emergency_profile: bool
    disclaimer: str = STANDARD_EMERGENCY_DISCLAIMER
