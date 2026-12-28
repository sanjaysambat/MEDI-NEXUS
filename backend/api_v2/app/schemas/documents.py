"""MediNexus AI API v2 - Encrypted Medical Document Vault Schemas."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field


class VaultDocumentOut(BaseModel):
    """Public metadata representation of a stored encrypted medical document."""

    id: uuid.UUID
    patient_id: uuid.UUID | None = None
    medical_record_id: uuid.UUID | None = None
    document_type: str
    file_name: str
    mime_type: str | None = None
    file_size: int | None = None
    checksum: str | None = None
    uploaded_by: uuid.UUID | None = None
    uploaded_at: datetime | None = None
    status: str = "ACTIVE"
    report_id: uuid.UUID | None = None
    report_type: str | None = None
    signature_scheme: str | None = None
    pki_digital_signature_available: bool = False
    integrity_seal_present: bool = False
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class DocumentIntegrityOut(BaseModel):
    """Cryptographic integrity & provenance verification result for a vault document."""

    document_id: uuid.UUID
    report_id: uuid.UUID | None = None
    order_id: uuid.UUID | None = None
    prescription_id: uuid.UUID | None = None
    status: str
    verified: bool
    integrity_status: str
    encryption_algorithm: str = "AES-256-GCM"
    signature_scheme: str
    pki_digital_signature_available: bool = False
    scheme_notice: str
    recorded_sha256: str | None = None
    actual_sha256: str | None = None
    recorded_data_sha256: str | None = None
    actual_data_sha256: str | None = None
    hmac_seal_valid: bool | None = None
    pdf_checksum_valid: bool = False
    supplied_file_match: bool | None = None
    reviewed_by: uuid.UUID | None = None
    verified_by_name: str | None = None
    reviewed_at: datetime | None = None
    failure_reasons: list[str] = Field(default_factory=list)
    verified_checked_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentLinkIn(BaseModel):
    """Request payload linking a vault document to an existing MedicalRecord."""

    medical_record_id: uuid.UUID

    model_config = ConfigDict(extra="forbid")
