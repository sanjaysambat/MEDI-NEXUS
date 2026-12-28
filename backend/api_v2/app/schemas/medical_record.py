"""MediNexus AI API v2 - Medical Record Schemas.

Strict Pydantic v2 schemas for clinician record authoring, updating, and inspection.
"""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field


class MedicalRecordIn(BaseModel):
    """Payload for creating a clinician-authored clinical medical record."""

    model_config = ConfigDict(extra="forbid")

    patient_id: uuid.UUID = Field(description="Target patient profile UUID")
    appointment_id: uuid.UUID | None = Field(default=None, description="Optional associated clinical consultation appointment UUID")
    record_type: str = Field(default="clinical", max_length=40, description="Record category: clinical, diagnosis, discharge, lab_report")
    title: str = Field(min_length=2, max_length=200, description="Primary clinical record title or chief complaint")
    description: str | None = Field(default=None, max_length=2000, description="Summary description of encounter")
    diagnosis_notes: str | None = Field(default=None, max_length=4000, description="Differential or confirmed diagnosis notes")
    clinical_notes: str | None = Field(default=None, max_length=4000, description="Subjective and objective clinical observations")


class MedicalRecordPatch(BaseModel):
    """Payload for updating permitted clinician clinical notes and metadata."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=2, max_length=200)
    record_type: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=2000)
    diagnosis_notes: str | None = Field(default=None, max_length=4000)
    clinical_notes: str | None = Field(default=None, max_length=4000)


class MedicalRecordOut(BaseModel):
    """Output representation of a patient medical record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    doctor_id: uuid.UUID | None = None
    doctor_name: str | None = None
    hospital_id: uuid.UUID | None = None
    appointment_id: uuid.UUID | None = None
    record_type: str = "clinical"
    title: str
    description: str | None = None
    diagnosis_notes: str | None = None
    clinical_notes: str | None = None
    ai_generated: bool = False
    authored_by_clinician: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class MedicalRecordListResponse(BaseModel):
    """Paginated collection of medical records."""

    items: list[MedicalRecordOut]
    total: int
    page: int
    page_size: int
