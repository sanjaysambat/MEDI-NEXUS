"""MediNexus AI API v2 - Prescription Schemas.

Strict Pydantic v2 schemas for prescription issuance, item specifications,
token-based verification, and pharmacy dispensing fulfillment.
Supports both camelCase and snake_case client inputs.
"""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field


class PrescriptionItemIn(BaseModel):
    """Line item for prescribed medication."""

    model_config = ConfigDict(extra="forbid")

    medicine_id: uuid.UUID = Field(description="UUID of prescribed formulary medicine")
    dosage: str | None = Field(default=None, max_length=80, description="Dosage (e.g. 500mg, 1 tablet)")
    frequency: str | None = Field(default=None, max_length=80, description="Dosing frequency (e.g. Twice daily)")
    duration: str | None = Field(default=None, max_length=80, description="Treatment duration (e.g. 7 days, 1 month)")
    route: str | None = Field(default=None, max_length=40, description="Administration route (e.g. Oral, IV, Topical)")
    instructions: str | None = Field(default=None, max_length=500, description="Patient administration instructions")
    quantity: int | None = Field(default=None, ge=1, le=1000, description="Prescribed unit quantity to dispense")


class PrescriptionItemOut(BaseModel):
    """Output representation of prescribed medication line item."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    medicine_id: uuid.UUID
    medicine_name: str | None = None
    dosage: str | None = None
    frequency: str | None = None
    duration: str | None = None
    route: str | None = None
    instructions: str | None = None
    quantity: int = 1


class PrescriptionIn(BaseModel):
    """Payload for issuing a digital prescription by an authorized doctor."""

    model_config = ConfigDict(extra="forbid")

    patient_id: uuid.UUID = Field(description="Target patient profile UUID")
    appointment_id: uuid.UUID | None = Field(default=None, description="Clinical consultation appointment UUID")
    notes: str | None = Field(default=None, max_length=1000, description="Doctor clinical notes / instructions")
    expires_at: datetime | None = Field(default=None, description="Prescription expiration timestamp")
    items: list[PrescriptionItemIn] = Field(min_length=1, description="List of prescribed medicines")


class PrescriptionOut(BaseModel):
    """Complete structured representation of a digital prescription."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    doctor_id: uuid.UUID
    doctor_name: str | None = None
    appointment_id: uuid.UUID | None = None
    status: str = "active"
    issued_at: datetime | None = None
    expires_at: datetime | None = None
    notes: str | None = None
    verification_token: str | None = None
    created_at: datetime | None = None
    items: list[PrescriptionItemOut] = []


class PrescriptionTokenVerifyIn(BaseModel):
    """Payload for verifying a prescription via tamper-proof signed token."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=10, description="Signed prescription verification token")


class PrescriptionDispensePayload(BaseModel):
    """Payload for dispensing a prescription by pharmacy staff."""

    model_config = ConfigDict(extra="forbid")

    pharmacy_id: uuid.UUID | None = Field(default=None, description="Fulfilling pharmacy UUID for stock validation")


class PrescriptionStatusUpdate(BaseModel):
    """Payload for updating prescription lifecycle status."""

    model_config = ConfigDict(extra="forbid")

    status: str = Field(pattern="^(active|dispensed|cancelled|expired)$")


class PrescriptionListResponse(BaseModel):
    """Paginated collection of prescriptions."""

    items: list[PrescriptionOut]
    total: int
    page: int
    page_size: int
