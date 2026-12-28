"""MediNexus AI API v2 - Inpatient Care, Wards, Beds & Admissions Schemas.

Strict Pydantic v2 schemas for hospital wards, bed allocation, inpatient admissions,
transfers, discharges, and bed occupancy analytics with camelCase serialization.
"""

from datetime import datetime, timezone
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


class WardTypeEnum(str, enum.Enum):
    """Clinical ward categorization."""

    GENERAL = "GENERAL"
    ICU = "ICU"
    HDU = "HDU"
    MATERNITY = "MATERNITY"
    PEDIATRIC = "PEDIATRIC"
    SURGICAL = "SURGICAL"
    ISOLATION = "ISOLATION"
    EMERGENCY = "EMERGENCY"
    OTHER = "OTHER"


class BedTypeEnum(str, enum.Enum):
    """Hospital bed classification."""

    STANDARD = "STANDARD"
    ICU = "ICU"
    BARIATRIC = "BARIATRIC"
    PEDIATRIC = "PEDIATRIC"
    ISOLATION = "ISOLATION"
    CRADLE = "CRADLE"
    OTHER = "OTHER"


class BedStatusEnum(str, enum.Enum):
    """Operational availability status of a hospital bed."""

    AVAILABLE = "AVAILABLE"
    RESERVED = "RESERVED"
    OCCUPIED = "OCCUPIED"
    CLEANING = "CLEANING"
    MAINTENANCE = "MAINTENANCE"
    OUT_OF_SERVICE = "OUT_OF_SERVICE"


class AdmissionTypeEnum(str, enum.Enum):
    """Inpatient admission intake pathway."""

    EMERGENCY = "EMERGENCY"
    ELECTIVE = "ELECTIVE"
    TRANSFER = "TRANSFER"
    OBSERVATION = "OBSERVATION"
    OTHER = "OTHER"


class AdmissionPriorityEnum(str, enum.Enum):
    """Clinical urgency triage of the admission."""

    ROUTINE = "ROUTINE"
    URGENT = "URGENT"
    STAT = "STAT"


class AdmissionStatusEnum(str, enum.Enum):
    """Lifecycle status of the inpatient admission."""

    ADMITTED = "ADMITTED"
    TRANSFERRED = "TRANSFERRED"
    DISCHARGED = "DISCHARGED"
    CANCELLED = "CANCELLED"


# ---------------------------------------------------------------------------
# Ward Schemas
# ---------------------------------------------------------------------------


class WardCreate(CamelModel):
    """Payload to create a new hospital ward."""

    hospital_id: uuid.UUID
    name: str = Field(min_length=2, max_length=120)
    ward_type: WardTypeEnum = WardTypeEnum.GENERAL
    department_id: uuid.UUID | None = None
    floor_location: str | None = Field(default=None, max_length=100)
    capacity: int = Field(default=10, ge=1, le=500)
    is_active: bool = True


class WardUpdate(CamelModel):
    """Payload to update an existing hospital ward."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    ward_type: WardTypeEnum | None = None
    department_id: uuid.UUID | None = None
    floor_location: str | None = Field(default=None, max_length=100)
    capacity: int | None = Field(default=None, ge=1, le=500)
    is_active: bool | None = None


class WardResponse(CamelModel):
    """Detailed response representation of a hospital ward."""

    id: uuid.UUID
    hospital_id: uuid.UUID
    name: str
    ward_type: str
    department_id: uuid.UUID | None = None
    department_name: str | None = None
    floor_location: str | None = None
    capacity: int
    is_active: bool
    total_beds: int = 0
    available_beds: int = 0
    occupied_beds: int = 0
    maintenance_beds: int = 0
    occupancy_percentage: float = 0.0
    created_at: datetime
    updated_at: datetime


class WardListResponse(CamelModel):
    """Paginated collection of hospital wards."""

    items: list[WardResponse]
    total: int
    hospital_id: uuid.UUID | None = None


# ---------------------------------------------------------------------------
# Bed Schemas
# ---------------------------------------------------------------------------


class BedCreate(CamelModel):
    """Payload to add a new bed to a ward."""

    ward_id: uuid.UUID
    bed_number: str = Field(min_length=1, max_length=40)
    bed_type: BedTypeEnum = BedTypeEnum.STANDARD
    status: BedStatusEnum = BedStatusEnum.AVAILABLE
    is_active: bool = True


class BedUpdate(CamelModel):
    """Payload to update a bed's status or configuration."""

    bed_number: str | None = Field(default=None, min_length=1, max_length=40)
    bed_type: BedTypeEnum | None = None
    status: BedStatusEnum | None = None
    is_active: bool | None = None


class BedResponse(CamelModel):
    """Detailed response representation of a bed."""

    id: uuid.UUID
    ward_id: uuid.UUID
    ward_name: str | None = None
    ward_type: str | None = None
    hospital_id: uuid.UUID
    bed_number: str
    bed_type: str
    status: str
    is_active: bool
    current_admission_id: uuid.UUID | None = None
    current_patient_id: uuid.UUID | None = None
    current_patient_name: str | None = None
    allocated_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class BedListResponse(CamelModel):
    """List of hospital beds."""

    items: list[BedResponse]
    total: int
    ward_id: uuid.UUID | None = None


# ---------------------------------------------------------------------------
# Inpatient Admission Schemas
# ---------------------------------------------------------------------------


class AdmissionCreate(CamelModel):
    """Payload to create an inpatient admission record."""

    patient_id: uuid.UUID
    hospital_id: uuid.UUID
    admitting_doctor_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    admission_reason: str = Field(min_length=3)
    clinical_indication: str | None = None
    admission_type: AdmissionTypeEnum = AdmissionTypeEnum.EMERGENCY
    priority: AdmissionPriorityEnum = AdmissionPriorityEnum.ROUTINE
    bed_id: uuid.UUID | None = None  # Optional initial bed allocation in same atomic operation


class BedAllocateRequest(CamelModel):
    """Payload to allocate an admission to a bed."""

    bed_id: uuid.UUID
    allocation_reason: str | None = Field(default=None, max_length=255)


class InpatientTransferRequest(CamelModel):
    """Payload to transfer a patient from one bed/ward to another."""

    destination_bed_id: uuid.UUID
    transfer_reason: str = Field(min_length=3)


class InpatientDischargeRequest(CamelModel):
    """Payload to formally discharge an inpatient and free their allocated bed."""

    discharge_reason: str = Field(min_length=3)
    discharge_notes: str | None = None


class BedAllocationResponse(CamelModel):
    """Record of a bed allocation event."""

    id: uuid.UUID
    admission_id: uuid.UUID
    bed_id: uuid.UUID
    bed_number: str | None = None
    ward_id: uuid.UUID
    ward_name: str | None = None
    patient_id: uuid.UUID
    hospital_id: uuid.UUID
    allocated_at: datetime
    released_at: datetime | None = None
    is_active: bool
    allocation_reason: str | None = None


class InpatientTransferResponse(CamelModel):
    """Record of an inter-ward or inter-bed patient transfer."""

    id: uuid.UUID
    admission_id: uuid.UUID
    source_ward_id: uuid.UUID
    source_ward_name: str | None = None
    source_bed_id: uuid.UUID
    source_bed_number: str | None = None
    destination_ward_id: uuid.UUID
    destination_ward_name: str | None = None
    destination_bed_id: uuid.UUID
    destination_bed_number: str | None = None
    transfer_reason: str
    requested_by_user_id: uuid.UUID | None = None
    transferred_at: datetime
    status: str


class InpatientAdmissionResponse(CamelModel):
    """Comprehensive representation of an inpatient encounter."""

    id: uuid.UUID
    admission_number: str
    patient_id: uuid.UUID
    patient_name: str | None = None
    patient_gender: str | None = None
    patient_blood_group: str | None = None
    hospital_id: uuid.UUID
    hospital_name: str | None = None
    admitting_doctor_id: uuid.UUID | None = None
    admitting_doctor_name: str | None = None
    department_id: uuid.UUID | None = None
    department_name: str | None = None
    admission_date: datetime
    admission_reason: str
    clinical_indication: str | None = None
    admission_type: str
    priority: str
    status: str
    discharged_at: datetime | None = None
    discharge_reason: str | None = None
    discharge_notes: str | None = None
    current_bed_id: uuid.UUID | None = None
    current_bed_number: str | None = None
    current_ward_id: uuid.UUID | None = None
    current_ward_name: str | None = None
    discharge_summary_record_id: uuid.UUID | None = None
    draft_invoice_id: uuid.UUID | None = None
    draft_invoice_number: str | None = None
    allocations: list[BedAllocationResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class InpatientAdmissionListResponse(CamelModel):
    """Paginated collection of inpatient admissions."""

    items: list[InpatientAdmissionResponse]
    total: int


# ---------------------------------------------------------------------------
# Occupancy & Hospital Capacity Analytics Schemas
# ---------------------------------------------------------------------------


class WardOccupancyStats(CamelModel):
    """Per-ward bed occupancy breakdown."""

    ward_id: uuid.UUID
    ward_name: str
    ward_type: str
    total_beds: int
    available_beds: int
    occupied_beds: int
    reserved_beds: int
    maintenance_beds: int
    occupancy_percentage: float


class HospitalOccupancyResponse(CamelModel):
    """Hospital-wide real-time inpatient bed occupancy and capacity analytics."""

    hospital_id: uuid.UUID
    hospital_name: str | None = None
    total_wards: int
    active_wards: int
    total_beds: int
    available_beds: int
    occupied_beds: int
    reserved_beds: int
    maintenance_beds: int
    overall_occupancy_percentage: float
    icu_total_beds: int = 0
    icu_available_beds: int = 0
    icu_occupied_beds: int = 0
    icu_occupancy_percentage: float = 0.0
    wards: list[WardOccupancyStats] = Field(default_factory=list)
    calculated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
