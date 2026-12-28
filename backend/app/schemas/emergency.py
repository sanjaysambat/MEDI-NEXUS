import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, HttpUrl, field_validator, model_validator

from app.schemas.common import CamelModel

BloodGroup = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
VerificationStatus = Literal["VERIFIED", "NEEDS_REVIEW", "OUTDATED", "UNVERIFIED"]


class EmergencyContactIn(CamelModel):
    name: str = Field(min_length=2, max_length=120)
    relationship: str | None = Field(None, max_length=80)
    phone: str = Field(min_length=7, max_length=32)
    priority: int = Field(ge=1, le=5)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        digits = sum(character.isdigit() for character in value)
        if digits < 7 or any(not (character.isdigit() or character in "+().- ") for character in value):
            raise ValueError("Enter a valid phone number")
        return value.strip()


class EmergencyProfileUpdate(CamelModel):
    blood_group: BloodGroup | None = None
    allergies: str | None = Field(None, max_length=2000)
    current_medications: str | None = Field(None, max_length=3000)
    major_conditions: str | None = Field(None, max_length=3000)
    emergency_notes: str | None = Field(None, max_length=2000)
    contacts: list[EmergencyContactIn] = Field(default_factory=list, max_length=5)


class EmergencyContactOut(EmergencyContactIn):
    id: uuid.UUID


class EmergencyProfileOut(CamelModel):
    patient_name: str | None
    blood_group: BloodGroup | None
    allergies: str | None
    current_medications: str | None
    major_conditions: str | None
    emergency_notes: str | None
    contacts: list[EmergencyContactOut]
    source: Literal["PATIENT_PROVIDED"]
    last_updated_at: datetime | None


class EmergencyHospitalOut(CamelModel):
    id: uuid.UUID
    name: str
    distance_km: float | None
    address: str | None
    city: str | None
    state: str | None
    phone: str | None
    emergency_available: Literal[True]
    departments: list[str]
    verification_status: Literal["VERIFIED"]
    services: list[str]


class AmbulanceResourceCreate(CamelModel):
    provider_name: str = Field(min_length=2, max_length=200)
    service_type: str = Field(min_length=2, max_length=80)
    contact_phone: str | None = Field(None, max_length=32)
    official_reference_url: HttpUrl | None = None
    coverage_area: str | None = Field(None, max_length=300)
    city: str | None = Field(None, max_length=120)
    state: str | None = Field(None, max_length=120)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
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
            self.official_reference_url is None
            or self.availability_updated_at is None
        ):
            raise ValueError(
                "A source URL and availability timestamp are required for verified ambulance data"
            )
        return self


class AmbulanceResourceOut(CamelModel):
    id: uuid.UUID
    provider_name: str
    service_type: str
    contact_phone: str | None
    official_reference_url: str | None
    coverage_area: str | None
    city: str | None
    state: str | None
    distance_km: float | None
    availability_status: Literal["AVAILABLE", "UNAVAILABLE", "UNKNOWN", "STALE"]
    availability_updated_at: datetime | None
    verification_status: str
    active_status: bool
    dispatch_integration_available: Literal[False] = False


class BloodBankCreate(CamelModel):
    name: str = Field(min_length=2, max_length=200)
    hospital_id: uuid.UUID | None = None
    address: str | None = Field(None, max_length=400)
    city: str | None = Field(None, max_length=120)
    state: str | None = Field(None, max_length=120)
    phone: str | None = Field(None, max_length=32)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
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
            raise ValueError(
                "An official source URL is required for a verified blood bank"
            )
        return self


class BloodAvailabilityCreate(CamelModel):
    blood_group: BloodGroup
    component_type: str = Field(min_length=2, max_length=80)
    availability_status: Literal["AVAILABLE", "UNAVAILABLE", "UNKNOWN"]
    availability_updated_at: datetime | None = None
    verification_status: VerificationStatus = "UNVERIFIED"

    @model_validator(mode="after")
    def require_availability_timestamp(self):
        if self.verification_status == "VERIFIED" and self.availability_updated_at is None:
            raise ValueError(
                "An availability update timestamp is required for verified blood data"
            )
        return self


class BloodBankOut(CamelModel):
    id: uuid.UUID
    name: str
    hospital_id: uuid.UUID | None
    address: str | None
    city: str | None
    state: str | None
    phone: str | None
    official_reference_url: str | None
    distance_km: float | None
    verification_status: str
    active_status: bool


class BloodAvailabilityOut(CamelModel):
    blood_group: BloodGroup
    component_type: str
    availability_status: Literal["AVAILABLE", "UNAVAILABLE", "UNKNOWN", "STALE"]
    availability_updated_at: datetime
    verification_status: VerificationStatus


class BloodBankResult(CamelModel):
    bank: BloodBankOut
    availability: list[BloodAvailabilityOut]


class BreakGlassRequest(CamelModel):
    patient_id: uuid.UUID
    reason: str = Field(min_length=10, max_length=1000)

    @field_validator("reason")
    @classmethod
    def non_whitespace_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Provide at least 10 characters explaining the emergency")
        return value


class EmergencyAccessGrantOut(CamelModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    scope: str
    expires_at: datetime
    active: bool


class EmergencyAccessProfileOut(CamelModel):
    grant: EmergencyAccessGrantOut
    profile: EmergencyProfileOut
