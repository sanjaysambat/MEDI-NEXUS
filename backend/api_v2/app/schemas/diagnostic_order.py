"""MediNexus AI API v2 - Diagnostic and Laboratory Order Schemas.

Strict Pydantic v2 schemas for placing diagnostic orders, tracking specimen intake,
and updating order fulfillment status.
"""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.diagnostic_report import LabResultOut


class DiagnosticOrderIn(BaseModel):
    """Payload for placing a diagnostic laboratory order."""

    model_config = ConfigDict(extra="forbid")

    laboratory_id: uuid.UUID = Field(description="Target licensed diagnostic laboratory UUID")
    patient_id: uuid.UUID | None = Field(
        default=None, description="Patient profile UUID (required for clinicians/admins, inferred for patients)"
    )
    appointment_id: uuid.UUID | None = Field(
        default=None, description="Optional associated clinical consultation appointment UUID"
    )
    test_ids: list[uuid.UUID] = Field(min_length=1, description="List of requested diagnostic test UUIDs")
    order_notes: str | None = Field(default=None, max_length=1000, description="Clinical reason, instructions, or notes")


class DiagnosticOrderOut(BaseModel):
    """Output representation of a diagnostic laboratory order with associated test results."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    doctor_id: uuid.UUID | None = None
    laboratory_id: uuid.UUID | None = None
    laboratory_name: str | None = None
    status: str = "ordered"
    order_notes: str | None = None
    created_at: datetime | None = None
    results: list[LabResultOut] = []


class DiagnosticOrderStatusUpdate(BaseModel):
    """Payload for updating lab order lifecycle status by authorized laboratory personnel."""

    model_config = ConfigDict(extra="forbid")

    status: str = Field(pattern="^(ordered|in_progress|completed|cancelled)$")


class SpecimenCollectionIn(BaseModel):
    """Payload for recording biological specimen collection for a diagnostic order."""

    model_config = ConfigDict(extra="forbid")

    specimen_type: str = Field(min_length=2, max_length=100, description="Specimen type (e.g. Blood, Urine, Saliva, Swab, Tissue)")
    collection_notes: str | None = Field(default=None, max_length=500, description="Collection notes, barcode, or tube ID")


class SpecimenCollectionOut(BaseModel):
    """Output confirmation of specimen collection event."""

    order_id: uuid.UUID
    specimen_type: str
    status: str = "in_progress"
    collected_at: datetime
    notes: str | None = None


class DiagnosticOrderListResponse(BaseModel):
    """Paginated collection of diagnostic orders."""

    items: list[DiagnosticOrderOut]
    total: int
    page: int
    page_size: int


# Domain aliases
LabOrderIn = DiagnosticOrderIn
LabOrderOut = DiagnosticOrderOut
LabOrderStatusUpdate = DiagnosticOrderStatusUpdate
