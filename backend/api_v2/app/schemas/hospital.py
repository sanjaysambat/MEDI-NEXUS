"""MediNexus AI API v2 - Hospital and Healthcare Facility Schemas.

Strict Pydantic v2 schemas for hospital discovery, patient facility search,
clinician affiliations, facility services, and administrator management.
"""

from datetime import datetime
import enum
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """Base model with camelCase serialization and snake_case population support."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class HospitalType(str, enum.Enum):
    """Categorization of healthcare facilities."""

    GOVERNMENT = "GOVERNMENT"
    PRIVATE = "PRIVATE"


# ---------------------------------------------------------------------------
# Public & Patient Facility Schemas
# ---------------------------------------------------------------------------


class HospitalResponse(CamelModel):
    """Summary representation of a hospital facility."""

    id: uuid.UUID
    name: str
    type: str
    distance_km: float | None = None
    emergency: bool = False
    ambulance_available: bool = False
    departments: list[str] = Field(default_factory=list)
    facilities: list[str] = Field(default_factory=list)
    insurance: list[str] = Field(default_factory=list)
    address: str | None = None
    city: str | None = None
    state: str | None = None
    phone: str | None = None
    verification: str = "PENDING"


class HospitalDetailResponse(CamelModel):
    """Comprehensive representation of a hospital facility and capabilities."""

    id: uuid.UUID
    name: str
    type: str
    description: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    phone: str | None = None
    email: str | None = None
    website: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    distance_km: float | None = None
    emergency: bool = False
    ambulance_available: bool = False
    operating_hours: str | None = None
    verification: str = "PENDING"
    departments: list[str] = Field(default_factory=list)
    facilities: list[str] = Field(default_factory=list)
    insurance_partners: list[str] = Field(default_factory=list)
    department_count: int = 0
    doctor_count: int = 0
    service_count: int = 0


class HospitalDepartmentResponse(CamelModel):
    """Clinical department inside a healthcare facility."""

    id: uuid.UUID
    hospital_id: uuid.UUID
    name: str
    description: str | None = None
    head_doctor_id: uuid.UUID | None = None
    is_active: bool = True


class HospitalServiceResponse(CamelModel):
    """Diagnostic or clinical service offered by a healthcare facility."""

    id: uuid.UUID
    hospital_id: uuid.UUID
    service_type: str
    name: str
    description: str | None = None
    is_active: bool = True


class HospitalDoctorResponse(CamelModel):
    """Safe public representation of a doctor affiliated with a hospital."""

    id: uuid.UUID
    doctor_id: uuid.UUID
    name: str
    specialty: str
    qualification: str | None = None
    experience_years: int = 0
    consultation_fee: float | None = None
    consultation_modes: str = "In-person"
    verification: str = "PENDING"
    is_available: bool = True


# ---------------------------------------------------------------------------
# Administrative & Management Schemas
# ---------------------------------------------------------------------------


class HospitalCreate(CamelModel):
    """Payload for registering a healthcare facility."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )

    name: str = Field(min_length=2, max_length=200, description="Hospital name")
    type: HospitalType = Field(default=HospitalType.PRIVATE, description="Facility type")
    description: str | None = Field(default=None, max_length=2000)
    address: str | None = Field(default=None, max_length=400)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=255)
    website: str | None = Field(default=None, max_length=255)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    emergency: bool = Field(default=False, description="24/7 emergency service availability")
    ambulance_available: bool = Field(default=False, description="Ambulance service availability")
    operating_hours: str | None = Field(default=None, max_length=500)
    departments: list[str] = Field(default_factory=list)
    facilities: list[str] = Field(default_factory=list)
    insurance_partners: list[str] = Field(default_factory=list)


class HospitalUpdate(CamelModel):
    """Payload for updating an existing healthcare facility."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )

    name: str | None = Field(default=None, min_length=2, max_length=200)
    type: HospitalType | None = None
    description: str | None = Field(default=None, max_length=2000)
    address: str | None = Field(default=None, max_length=400)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=255)
    website: str | None = Field(default=None, max_length=255)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    emergency: bool | None = None
    ambulance_available: bool | None = None
    operating_hours: str | None = Field(default=None, max_length=500)
    verification: str | None = Field(default=None, max_length=20)
    departments: list[str] | None = None
    facilities: list[str] | None = None
    insurance_partners: list[str] | None = None


class HospitalDepartmentCreate(CamelModel):
    """Payload for registering a hospital department."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )

    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    head_doctor_id: uuid.UUID | None = None
    is_active: bool = True


class HospitalDepartmentUpdate(CamelModel):
    """Payload for updating a hospital department."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    head_doctor_id: uuid.UUID | None = None
    is_active: bool | None = None


class HospitalServiceCreate(CamelModel):
    """Payload for registering a hospital service."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )

    service_type: str = Field(min_length=2, max_length=60)
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool = True


class HospitalServiceUpdate(CamelModel):
    """Payload for updating a hospital service."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )

    service_type: str | None = Field(default=None, min_length=2, max_length=60)
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None


class HospitalAppointmentResponse(CamelModel):
    """Facility-scoped appointment representation for Hospital Admin."""

    id: uuid.UUID
    patient_user_id: uuid.UUID
    patient_name: str
    doctor_id: uuid.UUID
    doctor_name: str
    specialty: str | None = None
    start_time: datetime
    end_time: datetime
    status: str
    appointment_type: str
    reason: str | None = None


class HospitalStatsResponse(CamelModel):
    """Operational metrics for hospital administrators."""

    department_count: int = 0
    doctor_count: int = 0
    service_count: int = 0
    appointment_count: int = 0


# ---------------------------------------------------------------------------
# Envelopes & Paginated Collections
# ---------------------------------------------------------------------------


class PaginationMeta(CamelModel):
    """Pagination metadata container."""

    page: int
    limit: int
    total: int


class HospitalListResponse(CamelModel):
    """Paginated collection of hospitals supporting direct array and envelope unwrapping."""

    success: bool = True
    message: str = "Hospitals retrieved successfully"
    data: list[HospitalResponse]
    items: list[HospitalResponse]
    meta: PaginationMeta
    page: int
    page_size: int
    total: int


class SingleHospitalResponse(CamelModel):
    """Envelope wrapper for single hospital or nested resource."""

    success: bool = True
    message: str = "Success"
    data: Any = None
