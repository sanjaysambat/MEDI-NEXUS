from __future__ import annotations

from datetime import date, time
from typing import Generic, Optional, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .enums import MedicineStatus, PharmacyType, PrescriptionStatus

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PharmacyOut(ORM):
    id: int
    name: str
    pharmacy_type: str
    address: str
    city: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    operating_hours: Optional[dict] = None
    services: Optional[list] = None
    hospital_id: Optional[int] = None
    is_verified: bool
    supports_delivery: bool
    supports_pickup: bool
    is_open_now: Optional[bool] = None     # computed, None if hours unknown
    distance_km: Optional[float] = None    # computed when lat/lng supplied


class PharmacyUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    address: Optional[str] = Field(None, max_length=400)
    city: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    operating_hours: Optional[dict] = None
    services: Optional[list] = None
    supports_delivery: Optional[bool] = None
    supports_pickup: Optional[bool] = None
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)


class MedicineIn(BaseModel):
    name: str = Field(max_length=200)
    generic_name: Optional[str] = None
    brand_name: Optional[str] = None
    dosage_form: Optional[str] = None
    strength: Optional[str] = None
    route: Optional[str] = None
    category: Optional[str] = None
    manufacturer: Optional[str] = None
    description: Optional[str] = None
    status: MedicineStatus = MedicineStatus.AVAILABLE


class MedicineOut(ORM, MedicineIn):
    id: int
    status: str


class AutocompleteItem(ORM):
    id: int
    name: str
    strength: Optional[str] = None
    dosage_form: Optional[str] = None


class InventoryPublic(BaseModel):
    medicine: MedicineOut
    availability: str  # "Available" | "Limited Availability" | "Currently Unavailable"
    status: str


class InventoryOwner(InventoryPublic):
    quantity: int
    low_stock_threshold: int
    batch_reference: Optional[str] = None
    expiry_date: Optional[date] = None


class InventoryUpsert(BaseModel):
    quantity: int = Field(ge=0)
    availability_status: Optional[MedicineStatus] = None  # derived from quantity if omitted
    low_stock_threshold: int = Field(10, ge=0)
    batch_reference: Optional[str] = None
    expiry_date: Optional[date] = None


class PrescriptionCreate(BaseModel):
    patient_id: int
    medicine_id: int
    dosage: str = Field(max_length=120)
    frequency: str = Field(max_length=120)
    times_per_day: Optional[int] = Field(None, ge=1, le=12)
    duration_days: Optional[int] = Field(None, ge=1, le=730)
    instructions: Optional[str] = None
    pharmacy_id: Optional[int] = None
    medical_record_id: Optional[int] = None
    document_id: Optional[int] = None
    start_date: Optional[date] = None


class PrescriptionStatusUpdate(BaseModel):
    status: PrescriptionStatus  # only COMPLETED / CANCELLED accepted from a clinician


class PrescriptionOut(ORM):
    id: int
    doctor_id: int
    patient_id: int
    pharmacy_id: Optional[int] = None
    medicine: MedicineOut
    dosage: str
    frequency: str
    times_per_day: Optional[int] = None
    duration_days: Optional[int] = None
    instructions: Optional[str] = None
    issued_date: date
    start_date: date
    end_date: Optional[date] = None
    status: str
    is_archived: bool
    document_id: Optional[int] = None


class ReminderIn(BaseModel):
    prescription_id: int
    remind_time: time
    days_of_week: Optional[list[int]] = None

    @field_validator("days_of_week")
    @classmethod
    def _days(cls, v):
        if v is not None and (not v or any(d < 0 or d > 6 for d in v)):
            raise ValueError("days_of_week must be 0-6 (Mon=0)")
        return v


class ReminderPatch(BaseModel):
    remind_time: Optional[time] = None
    days_of_week: Optional[list[int]] = None
    is_active: Optional[bool] = None


class ReminderOut(ORM):
    id: int
    prescription_id: int
    remind_time: time
    days_of_week: Optional[list[int]] = None
    is_active: bool


class MedicationSummary(BaseModel):
    active_count: int
    next_reminder: Optional[time] = None
