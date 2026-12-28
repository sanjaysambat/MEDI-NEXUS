"""MediNexus AI API v2 - Electronic Medication Administration Record (eMAR) Schemas."""

from datetime import datetime
from enum import Enum
import uuid

from pydantic import BaseModel, ConfigDict, Field


class EmarStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    ADMINISTERED = "ADMINISTERED"
    WITHHELD = "WITHHELD"
    REFUSED = "REFUSED"
    MISSED = "MISSED"
    DELAYED = "DELAYED"


class MedicationRoute(str, Enum):
    ORAL = "ORAL"
    IV = "IV"
    IM = "IM"
    SC = "SC"
    TOPICAL = "TOPICAL"
    INHALATION = "INHALATION"
    SUBLINGUAL = "SUBLINGUAL"
    OPHTHALMIC = "OPHTHALMIC"
    OTIC = "OTIC"
    RECTAL = "RECTAL"
    TRANSDERMAL = "TRANSDERMAL"
    NASAL = "NASAL"
    OTHER = "OTHER"


class EmarScheduleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: uuid.UUID
    prescription_id: uuid.UUID
    prescription_item_id: uuid.UUID | None = None
    medicine_id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    admission_id: uuid.UUID | None = None
    dose: str = Field(..., min_length=1, max_length=100)
    route: MedicationRoute
    scheduled_for: datetime
    clinical_notes: str | None = Field(default=None, max_length=2000)


class EmarSafetyWarningOut(BaseModel):
    category: str
    severity: str
    title: str
    detail: str
    recommendation: str


class EmarSafetyCheckOut(BaseModel):
    emar_id: uuid.UUID
    patient_id: uuid.UUID
    medicine_id: uuid.UUID
    medicine_name: str
    safe_to_administer: bool
    requires_override_justification: bool
    known_allergies: list[str]
    warnings: list[EmarSafetyWarningOut]
    checked_at: datetime
    disclaimer: str


class EmarAdministrationRecordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: EmarStatus
    administered_at: datetime | None = None
    dose: str | None = Field(default=None, min_length=1, max_length=100)
    route: MedicationRoute | None = None
    hold_or_refusal_reason: str | None = Field(default=None, max_length=1000)
    clinical_notes: str | None = Field(default=None, max_length=2000)
    override_allergy_or_interaction_alert: bool = False
    allergy_override_reason: str | None = Field(default=None, max_length=1000)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)
    expected_version: int | None = Field(default=None, ge=1)


class EmarAdministrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    prescription_id: uuid.UUID
    prescription_item_id: uuid.UUID | None = None
    medicine_id: uuid.UUID
    medicine_name: str | None = None
    admission_id: uuid.UUID | None = None
    medical_record_id: uuid.UUID | None = None
    dose: str
    route: str
    scheduled_for: datetime
    administered_at: datetime | None = None
    status: str
    safety_check_status: str
    safety_warnings: list[dict] | None = None
    allergy_override_reason: str | None = None
    clinical_notes: str | None = None
    hold_or_refusal_reason: str | None = None
    idempotency_key: str | None = None
    scheduled_by_user_id: uuid.UUID | None = None
    administered_by_user_id: uuid.UUID | None = None
    version: int
    created_at: datetime
    updated_at: datetime
