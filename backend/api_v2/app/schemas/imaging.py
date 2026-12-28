"""MediNexus AI API v2 - Medical Imaging & Document AI Schemas.

Strict Pydantic v2 schemas for medical image studies, X-ray evaluations,
clinician verification reviews, and frontend compatibility envelopes.
"""

from datetime import datetime
from typing import Any, Literal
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


# Standard Clinical Decision Support Disclaimer
CLINICAL_IMAGING_DISCLAIMER = (
    "AI-assisted screening is an assistive decision-support tool, NOT an autonomous diagnostic device. "
    "All findings, impressions, and recommendations must be verified by a qualified clinician or radiologist."
)


# ---------------------------------------------------------------------------
# Medical AI Processing Readiness & Job Schemas
# ---------------------------------------------------------------------------


class MedicalAIStatusResponse(CamelModel):
    """Current processing capabilities and clinical hardware/model readiness."""

    encrypted_storage_ready: bool
    ocr_engine_configured: bool
    imaging_model_configured: bool
    limitations: list[str] = Field(default_factory=list)


class MedicalAIJobResponse(CamelModel):
    """Asynchronous processing or image evaluation queue job representation."""

    id: uuid.UUID
    document_id: uuid.UUID
    job_type: str
    status: Literal["QUEUED", "PROCESSING", "COMPLETED", "FAILED"]
    stage: str
    attempts: int = 0
    error_code: str | None = None
    created_at: datetime
    updated_at: datetime


class MedicalDocumentResponse(CamelModel):
    """Uploaded medical document or imaging scan metadata representation."""

    id: uuid.UUID
    file_name: str
    document_type: str
    mime_type: str | None = None
    file_size: int | None = None
    uploaded_at: datetime | None = None
    status: str = "ACTIVE"
    is_image: bool = False
    latest_job: MedicalAIJobResponse | None = None


# ---------------------------------------------------------------------------
# Clinical Review & Result Schemas
# ---------------------------------------------------------------------------


class MedicalAIReviewInput(CamelModel):
    """Clinician acceptance, rejection, or amendment of assistive findings."""

    decision: Literal["ACCEPTED", "REJECTED", "MODIFIED"]
    notes: str | None = Field(default=None, max_length=5000)
    modifications: dict[str, Any] | None = None


ImagingReviewInput = MedicalAIReviewInput


class PendingMedicalReviewResponse(CamelModel):
    """Study or document awaiting clinician sign-off."""

    id: uuid.UUID
    document_id: uuid.UUID
    file_name: str
    classification: str
    summary: str | None = None
    created_at: datetime
    status: str = "PENDING_REVIEW"


class MedicalAIResultResponse(CamelModel):
    """Clinical decision support result, impression, or screening status."""

    id: uuid.UUID
    document_id: uuid.UUID
    result_type: str
    classification: str
    summary: str | None = None
    status: str
    model_name: str | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    clinical_disclaimer: str = CLINICAL_IMAGING_DISCLAIMER


# ---------------------------------------------------------------------------
# Dedicated Imaging Study Schemas (/api/v1/imaging/*)
# ---------------------------------------------------------------------------


class ImagingStudyCreate(CamelModel):
    """Payload for registering a medical imaging study."""

    modality: str = Field(default="X_RAY", max_length=40)
    body_site: str | None = Field(default=None, max_length=100)
    medical_record_id: uuid.UUID | None = None


class ImagingStudyResponse(CamelModel):
    """Full representation of a diagnostic medical image study."""

    id: uuid.UUID
    document_id: uuid.UUID
    modality: str
    body_site: str | None = None
    status: str
    image_metadata: dict[str, Any] = Field(default_factory=dict)
    file_name: str
    file_size: int | None = None
    mime_type: str | None = None
    uploaded_at: datetime | None = None
    patient_id: uuid.UUID | None = None
    medical_record_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class ImagingStudyResultResponse(CamelModel):
    """Structured decision support screening status for an imaging study."""

    study_id: uuid.UUID
    status: Literal["NOT_ANALYZED", "ANALYSIS_UNAVAILABLE", "PENDING_REVIEW", "CLINICIAN_REVIEWED", "COMPLETED"]
    model_status: str
    classification: str
    clinical_disclaimer: str = CLINICAL_IMAGING_DISCLAIMER
    review_status: str | None = None
    reviewed_by: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    clinician_notes: str | None = None


class ImagingStudyReportResponse(CamelModel):
    """Diagnostic imaging study report suitable for clinical records and EHR linkage."""

    study_id: uuid.UUID
    report_type: str = "IMAGING_STUDY_REPORT"
    modality: str
    body_site: str | None = None
    findings: list[str] = Field(default_factory=list)
    impression: str
    status: str
    verification_status: str
    clinician_notes: str | None = None
    disclaimer: str = CLINICAL_IMAGING_DISCLAIMER
    created_at: datetime
    patient_id: uuid.UUID | None = None
    file_name: str | None = None
    quality_screening: dict[str, Any] | None = None
    reviewed_by: uuid.UUID | None = None
    reviewed_at: datetime | None = None


class PaginationMeta(CamelModel):
    """Pagination metadata container."""

    page: int
    limit: int
    total: int


class ImagingStudyListResponse(CamelModel):
    """Paginated collection of imaging studies supporting both direct and envelope access."""

    success: bool = True
    message: str = "Imaging studies retrieved successfully"
    data: list[ImagingStudyResponse]
    items: list[ImagingStudyResponse]
    meta: PaginationMeta
    page: int
    page_size: int
    total: int


# ---------------------------------------------------------------------------
# Additional Medical AI Frontend Schemas & Envelopes
# ---------------------------------------------------------------------------


class ChatQuestionRequest(CamelModel):
    """Payload for asking a question about a medical report."""

    question: str = Field(min_length=1, max_length=1000)


class MedicalOCRDataResponse(CamelModel):
    """OCR extraction structure."""

    extracted_text: str = ""
    pages: list[dict[str, Any]] = Field(default_factory=list)
    language: str = "en"
    engine: str = "none"
    overall_confidence: float | None = None
    warnings: list[str] = Field(default_factory=list)
    entities: list[dict[str, Any]] = Field(default_factory=list)


class MedicalReportInsightResponse(CamelModel):
    """Non-diagnostic insight summary."""

    document_id: uuid.UUID
    summary: str
    risk_level: Literal["LOW", "MODERATE", "HIGH"] = "LOW"
    confidence: float = 0.0
    signals: list[dict[str, Any]] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    disclaimer: str = CLINICAL_IMAGING_DISCLAIMER


class MedicalReportChatAnswerResponse(CamelModel):
    """Assistant chat response regarding a document."""

    answer: str
    risk_level: str = "LOW"
    relevant_signals: list[str] = Field(default_factory=list)
    disclaimer: str = CLINICAL_IMAGING_DISCLAIMER


class ApiEnvelope(CamelModel):
    """Standard generic envelope compatible with frontend ApiResult<T>."""

    success: bool = True
    message: str = "Success"
    data: Any = None

