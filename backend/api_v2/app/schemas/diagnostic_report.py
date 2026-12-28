"""MediNexus AI API v2 - Diagnostic Results and Reports Schemas.

Strict Pydantic v2 schemas for recording test findings, updating result states,
and retrieving verified diagnostic reports.
"""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field


class LabResultOut(BaseModel):
    """Output representation of an individual laboratory test result."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lab_order_id: uuid.UUID
    lab_test_id: uuid.UUID
    test_name: str | None = None
    result_value: str | None = None
    unit: str | None = None
    reference_range: str | None = None
    status: str = "pending"
    created_at: datetime | None = None


class LabResultUpdateItem(BaseModel):
    """Line item for entering or updating diagnostic test results."""

    model_config = ConfigDict(extra="forbid")

    result_id: uuid.UUID = Field(description="UUID of target pending LabResult entry")
    result_value: str | None = Field(default=None, max_length=2000, description="Measured clinical value or finding")
    unit: str | None = Field(default=None, max_length=40, description="Measurement unit (e.g. mg/dL, mmol/L)")
    reference_range: str | None = Field(default=None, max_length=120, description="Standard demographic normal reference range")
    status: str = Field(default="completed", pattern="^(pending|preliminary|completed|verified)$")


class LabResultsBatchUpdate(BaseModel):
    """Payload for submitting batch test findings by laboratory personnel."""

    model_config = ConfigDict(extra="forbid")

    results: list[LabResultUpdateItem] = Field(min_length=1, description="List of recorded test findings")


class DiagnosticReportOut(BaseModel):
    """Formal verified clinical diagnostic report."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    doctor_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    order_id: uuid.UUID | None = None
    report_type: str = "diagnostic_report"
    report_text: str | None = None
    status: str = "draft"
    reviewed_by: uuid.UUID | None = None
    verified_by_name: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime | None = None
    pdf_available: bool = False
    pdf_sha256: str | None = None
    signature_scheme: str | None = None
    integrity_status: str | None = None
    laboratory_name: str | None = None
    appointment_id: uuid.UUID | None = None


class LabReportResultItemOut(BaseModel):
    """Individual diagnostic finding included in a finalized laboratory report."""

    id: uuid.UUID
    lab_test_id: uuid.UUID
    test_name: str
    test_code: str | None = None
    result_value: str | None = None
    unit: str | None = None
    reference_range: str | None = None
    abnormal_indicator: str = "N/A"
    status: str


class LabReportMetadataOut(BaseModel):
    """Comprehensive finalized laboratory report metadata and verification details."""

    report_id: uuid.UUID
    order_id: uuid.UUID
    patient_id: uuid.UUID
    patient_name: str | None = None
    doctor_id: uuid.UUID | None = None
    ordering_doctor_name: str | None = None
    appointment_id: uuid.UUID | None = None
    laboratory_id: uuid.UUID | None = None
    laboratory_name: str | None = None
    hospital_id: uuid.UUID | None = None
    hospital_name: str | None = None
    document_id: uuid.UUID | None = None
    status: str
    reviewed_by: uuid.UUID | None = None
    verified_by_name: str | None = None
    verified_by_role: str | None = None
    reviewed_at: datetime | None = None
    generated_at: datetime | None = None
    pdf_available: bool = False
    pdf_filename: str | None = None
    pdf_size_bytes: int | None = None
    pdf_sha256: str | None = None
    data_sha256: str | None = None
    integrity_seal_present: bool = False
    signature_scheme: str
    pki_digital_signature_available: bool = False
    scheme_notice: str
    integrity_status: str
    specimen_recorded: bool = False
    specimen_reference: str | None = None
    specimen_type: str | None = None
    result_count: int = 0
    abnormal_count: int = 0
    results: list[LabReportResultItemOut] = []
    download_url: str | None = None


class LabReportVerificationOut(BaseModel):
    """Cryptographic integrity and authenticity verification outcome for a laboratory report."""

    report_id: uuid.UUID
    order_id: uuid.UUID | None = None
    status: str
    verified: bool
    integrity_status: str  # VALID | TAMPERED | UNVERIFIED | MISSING_DOCUMENT
    signature_scheme: str
    pki_digital_signature_available: bool = False
    scheme_notice: str
    reviewed_by: uuid.UUID | None = None
    verified_by_name: str | None = None
    reviewed_at: datetime | None = None
    recorded_pdf_sha256: str | None = None
    actual_pdf_sha256: str | None = None
    recorded_data_sha256: str | None = None
    actual_data_sha256: str | None = None
    hmac_seal_valid: bool = False
    data_digest_valid: bool = False
    pdf_checksum_valid: bool = False
    supplied_file_match: bool | None = None
    failure_reasons: list[str] = []
    verified_checked_at: datetime


class LabReportVerifyIn(BaseModel):
    """Optional verification input allowing caller to check a client-held SHA-256 digest."""

    model_config = ConfigDict(extra="forbid")

    pdf_sha256: str | None = Field(
        default=None,
        min_length=64,
        max_length=64,
        description="Optional SHA-256 hex digest of a downloaded PDF file to compare against sealed record",
    )


# Domain aliases
DiagnosticResultOut = LabResultOut
MedicalReportOut = DiagnosticReportOut
