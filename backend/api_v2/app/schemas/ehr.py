"""MediNexus AI API v2 - EHR and Clinical Timeline Schemas.

Strict Pydantic v2 schemas for patient EHR overview and unified clinical event timeline.
"""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.diagnostic_order import DiagnosticOrderOut
from app.schemas.diagnostic_report import DiagnosticReportOut
from app.schemas.medical_record import MedicalRecordOut
from app.schemas.prescription import PrescriptionOut


class TimelineEvent(BaseModel):
    """Normalized clinical timeline event entry."""

    model_config = ConfigDict(from_attributes=True)

    event_id: str = Field(description="Unique stringified event identifier")
    event_type: str = Field(description="Category: CLINICAL_RECORD, LAB_REPORT, PRESCRIPTION, APPOINTMENT, DIAGNOSTIC_ORDER")
    title: str = Field(description="Concise event summary title")
    description: str | None = Field(default=None, description="Detailed clinical description or notes")
    event_date: datetime = Field(description="Clinical event timestamp")
    source_table: str = Field(description="Provenance source table in database")
    source_id: str = Field(description="Source row identifier in database")
    doctor_id: uuid.UUID | None = Field(default=None, description="Associated clinician profile UUID")
    doctor_name: str | None = Field(default=None, description="Associated clinician full name")
    status: str | None = Field(default=None, description="Current lifecycle state of the underlying entity")
    metadata: dict[str, Any] | None = Field(default=None, description="Additional structured domain metadata")


class TimelineResponse(BaseModel):
    """Chronologically sorted clinical timeline events collection."""

    items: list[TimelineEvent]
    total: int
    page: int
    page_size: int


class EHROverviewResponse(BaseModel):
    """Holistic summary of a patient's electronic health record."""

    patient: dict[str, Any] = Field(description="Sanitized patient demographic and profile summary")
    summary: dict[str, int] = Field(description="Total counts across clinical domains")
    latest_records: list[MedicalRecordOut] = Field(default=[], description="Most recent clinical medical records")
    latest_reports: list[DiagnosticReportOut] = Field(default=[], description="Most recent verified diagnostic reports")
    recent_prescriptions: list[PrescriptionOut] = Field(default=[], description="Active and recent prescriptions")
    recent_diagnostics: list[DiagnosticOrderOut] = Field(default=[], description="Recent diagnostic laboratory orders")
