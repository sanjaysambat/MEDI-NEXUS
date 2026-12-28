import uuid
from datetime import date, datetime
from typing import Optional

from pydantic import Field

from app.schemas.common import CamelModel


# ============================================================================
# Laboratory Schemas
# ============================================================================

class LabTestOut(CamelModel):
    id: uuid.UUID
    laboratory_id: uuid.UUID | None = None
    name: str
    code: str | None = None
    description: str | None = None
    price: float | None = None
    created_at: datetime | None = None


class LabTestIn(CamelModel):
    name: str = Field(min_length=2, max_length=200)
    code: str | None = Field(None, max_length=40)
    description: str | None = None
    price: float | None = Field(None, ge=0)


class LaboratoryOut(CamelModel):
    id: uuid.UUID
    name: str
    registration_number: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    phone: str | None = None
    email: str | None = None
    verification_status: str = "PENDING"
    created_at: datetime | None = None


class LaboratoryDetailOut(LaboratoryOut):
    tests: list[LabTestOut] = []


class LaboratoryIn(CamelModel):
    name: str = Field(min_length=2, max_length=200)
    registration_number: str | None = Field(None, max_length=100)
    address: str | None = None
    city: str | None = Field(None, max_length=120)
    state: str | None = Field(None, max_length=120)
    phone: str | None = Field(None, max_length=32)
    email: str | None = Field(None, max_length=255)


class LabResultOut(CamelModel):
    id: uuid.UUID
    lab_order_id: uuid.UUID
    lab_test_id: uuid.UUID
    test_name: str | None = None
    result_value: str | None = None
    unit: str | None = None
    reference_range: str | None = None
    status: str = "pending"
    created_at: datetime | None = None


class LabOrderOut(CamelModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    doctor_id: uuid.UUID | None = None
    laboratory_id: uuid.UUID | None = None
    laboratory_name: str | None = None
    status: str = "ordered"
    order_notes: str | None = None
    created_at: datetime | None = None
    results: list[LabResultOut] = []


class LabOrderIn(CamelModel):
    laboratory_id: uuid.UUID
    patient_id: uuid.UUID | None = None  # Inferred if patient, required if doctor/admin
    test_ids: list[uuid.UUID] = Field(min_length=1)
    order_notes: str | None = Field(None, max_length=1000)


# ============================================================================
# Pharmacy Schemas
# ============================================================================

class PharmacyOut(CamelModel):
    id: uuid.UUID
    name: str
    registration_number: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    phone: str | None = None
    email: str | None = None
    verification_status: str = "PENDING"
    created_at: datetime | None = None


class PharmacyIn(CamelModel):
    name: str = Field(min_length=2, max_length=200)
    registration_number: str | None = Field(None, max_length=100)
    address: str | None = None
    city: str | None = Field(None, max_length=120)
    state: str | None = Field(None, max_length=120)
    phone: str | None = Field(None, max_length=32)
    email: str | None = Field(None, max_length=255)


class MedicineOut(CamelModel):
    id: uuid.UUID
    name: str
    generic_name: str | None = None
    brand_name: str | None = None
    manufacturer: str | None = None
    strength: str | None = None
    dosage_form: str | None = None
    description: str | None = None
    prescription_required: bool = True
    created_at: datetime | None = None


class MedicineIn(CamelModel):
    name: str = Field(min_length=2, max_length=200)
    generic_name: str | None = Field(None, max_length=200)
    brand_name: str | None = Field(None, max_length=200)
    manufacturer: str | None = Field(None, max_length=200)
    strength: str | None = Field(None, max_length=80)
    dosage_form: str | None = Field(None, max_length=80)
    description: str | None = None
    prescription_required: bool = True


class PharmacyInventoryOut(CamelModel):
    id: uuid.UUID
    pharmacy_id: uuid.UUID
    medicine_id: uuid.UUID
    medicine_name: str | None = None
    medicine_generic_name: str | None = None
    stock_quantity: int = 0
    price: float | None = None
    batch_number: str | None = None
    expiry_date: date | None = None


class PrescriptionItemOut(CamelModel):
    id: uuid.UUID
    medicine_id: uuid.UUID
    medicine_name: str | None = None
    dosage: str | None = None
    frequency: str | None = None
    duration: str | None = None
    route: str | None = None
    instructions: str | None = None


class PrescriptionItemIn(CamelModel):
    medicine_id: uuid.UUID
    dosage: str | None = Field(None, max_length=80)
    frequency: str | None = Field(None, max_length=80)
    duration: str | None = Field(None, max_length=80)
    route: str | None = Field(None, max_length=40)
    instructions: str | None = Field(None, max_length=500)


class PrescriptionOut(CamelModel):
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


class PrescriptionTokenVerifyIn(CamelModel):
    token: str = Field(min_length=10, description="Tamper-proof signed prescription verification token")


class PrescriptionIn(CamelModel):
    patient_id: uuid.UUID
    appointment_id: uuid.UUID | None = None
    notes: str | None = Field(None, max_length=1000)
    expires_at: datetime | None = None
    items: list[PrescriptionItemIn] = Field(min_length=1)


# ============================================================================
# Medical Record Schemas
# ============================================================================

class MedicalRecordOut(CamelModel):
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


class MedicalRecordIn(CamelModel):
    patient_id: uuid.UUID
    appointment_id: uuid.UUID | None = None
    record_type: str = Field(default="clinical", max_length=40)
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(None, max_length=2000)
    diagnosis_notes: str | None = Field(None, max_length=4000)
    clinical_notes: str | None = Field(None, max_length=4000)


class MedicalRecordPatch(CamelModel):
    title: str | None = Field(None, min_length=2, max_length=200)
    record_type: str | None = Field(None, max_length=40)
    description: str | None = Field(None, max_length=2000)
    diagnosis_notes: str | None = Field(None, max_length=4000)
    clinical_notes: str | None = Field(None, max_length=4000)


# ============================================================================
# Phase 4 Workflow Schemas (Lab Results & Pharmacy Dispensing)
# ============================================================================

class LabOrderStatusUpdate(CamelModel):
    status: str = Field(pattern="^(ordered|in_progress|completed|cancelled)$")


class LabResultUpdateItem(CamelModel):
    result_id: uuid.UUID
    result_value: str | None = Field(None, max_length=2000)
    unit: str | None = Field(None, max_length=40)
    reference_range: str | None = Field(None, max_length=120)
    status: str = Field(default="completed", pattern="^(pending|completed|reviewed)$")


class LabResultsBatchUpdate(CamelModel):
    results: list[LabResultUpdateItem] = Field(min_length=1)


class PrescriptionDispensePayload(CamelModel):
    pharmacy_id: uuid.UUID | None = None


class PrescriptionStatusUpdate(CamelModel):
    status: str = Field(pattern="^(active|dispensed|cancelled)$")


# ============================================================================
# Phase 6 Step 3: Patient Digital Consent Schemas
# ============================================================================

class ConsentIn(CamelModel):
    recipient_doctor_id: uuid.UUID
    patient_id: uuid.UUID | None = None
    consent_type: str = Field(default="ALL", pattern="^(ALL|LAB_REPORT|PRESCRIPTION|MEDICAL_RECORD|CLINICAL|DIAGNOSIS)$")
    purpose: str | None = Field(default="External clinical consultation", max_length=100)
    duration_days: int = Field(default=30, ge=1, le=365)


class ConsentOut(CamelModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    recipient_id: uuid.UUID | None = None
    recipient_name: str | None = None
    recipient_specialty: str | None = None
    consent_type: str
    granted: bool
    purpose: str | None = None
    granted_at: datetime | None = None
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    is_active: bool
    verification_token: str | None = None
    created_at: datetime | None = None


class ConsentVerifyTokenIn(CamelModel):
    token: str = Field(min_length=10, description="Signed time-bound consent verification token")


# ============================================================================
# Phase 6 Step 4: Encrypted Medical Document Vault & Signed PDF Schemas
# ============================================================================

class VaultDocumentOut(CamelModel):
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


class DocumentIntegrityOut(CamelModel):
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
    failure_reasons: list[str] = []
    verified_checked_at: datetime


class DocumentLinkIn(CamelModel):
    medical_record_id: uuid.UUID


