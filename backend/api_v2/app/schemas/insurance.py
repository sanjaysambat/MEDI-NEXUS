"""MediNexus AI API v2 - Insurance & Claims Schemas.

Strict Pydantic validation schemas with explicit safety boundaries, mass-assignment
protection, and comprehensive claims processing models.
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl

STANDARD_INSURANCE_DISCLAIMER = (
    "MediNexus Insurance & Claims Processing is an administrative tracking and documentation gateway. "
    "Coverage verification is based on local platform-recorded policy documents. Official payer adjudication "
    "and fund disbursements remain subject to final external insurer terms and regulatory guidelines."
)


class CoverageDetails(BaseModel):
    """Categorized coverage provisions in an insurance policy."""

    model_config = ConfigDict(extra="forbid")

    hospitalization: bool | None = None
    diagnostics: bool | None = None
    emergency_care: bool | None = None
    surgery: bool | None = None
    outpatient_care: bool | None = None
    pharmacy: bool | None = None
    room_coverage: str | None = Field(default=None, max_length=240)
    exclusions: list[str] = Field(default_factory=list, max_length=30)
    waiting_periods: list[str] = Field(default_factory=list, max_length=30)


# ---------------------------------------------------------------------------
# 1. Insurance Provider Schemas
# ---------------------------------------------------------------------------


class InsuranceProviderIn(BaseModel):
    """Payload to register a new accredited insurance provider (Admin only)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=200, description="Organization name")
    code: str | None = Field(default=None, max_length=80, description="Unique regulatory code")
    address: str | None = Field(default=None, max_length=2000)
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    website: HttpUrl | None = None
    support_information: str | None = Field(default=None, max_length=4000)
    owner_user_id: uuid.UUID | None = Field(
        default=None, description="Insurance agent user account assigned to manage this provider"
    )


class InsuranceProviderOut(BaseModel):
    """Insurance provider summary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    code: str | None = None
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    website: str | None = None
    support_information: str | None = None
    verification_status: str


class InsuranceProviderStatusUpdate(BaseModel):
    """Admin payload to verify or suspend an insurance provider."""

    model_config = ConfigDict(extra="forbid")

    verification_status: Literal["PENDING", "VERIFIED", "SUSPENDED"]


# ---------------------------------------------------------------------------
# 2. Insurance Policy Schemas
# ---------------------------------------------------------------------------


class InsurancePolicyIn(BaseModel):
    """Payload to register an insurance policy."""

    model_config = ConfigDict(extra="forbid")

    provider_id: uuid.UUID
    patient_id: uuid.UUID | None = Field(default=None, description="Patient UUID (Admins/Agents only; Patients use own)")
    policy_number: str = Field(min_length=4, max_length=120)
    policy_type: str = Field(min_length=2, max_length=80, description="e.g. Comprehensive, HMO, PPO, Critical Illness")
    start_date: date
    end_date: date | None = None
    coverage_summary: str | None = Field(default=None, max_length=4000)
    coverage_details: CoverageDetails | None = None


class InsurancePolicyOut(BaseModel):
    """Insurance policy details."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    provider_id: uuid.UUID
    provider_name: str
    policy_number_reference: str
    policy_type: str
    start_date: date
    end_date: date | None = None
    status: str
    eligibility_status: str
    coverage_summary: str | None = None
    coverage_details: dict[str, Any] | None = None
    created_at: datetime


class InsurancePolicyListResponse(BaseModel):
    """Paginated list of insurance policies."""

    items: list[InsurancePolicyOut]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# 3. Eligibility & Coverage Verification Schemas
# ---------------------------------------------------------------------------


class EligibilityCheckIn(BaseModel):
    """Payload to verify patient coverage and benefit eligibility."""

    model_config = ConfigDict(extra="forbid")

    patient_id: uuid.UUID = Field(description="Target patient profile UUID")
    policy_id: uuid.UUID | None = Field(default=None, description="Specific policy to check (optional)")
    service_type: str = Field(default="general", description="e.g. hospitalization, diagnostics, surgery, pharmacy")
    appointment_id: uuid.UUID | None = Field(default=None, description="Optional consultation appointment reference")
    service_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)


class EligibilityCheckOut(BaseModel):
    """Detailed eligibility verification outcome."""

    patient_id: uuid.UUID
    policy_id: uuid.UUID | None = None
    provider_name: str | None = None
    policy_type: str | None = None
    status: Literal["ELIGIBLE", "INELIGIBLE", "PENDING", "INSUFFICIENT_DATA"]
    service_type: str
    coverage_confirmed: bool
    limitations: list[str] = Field(default_factory=list)
    requires_manual_verification: bool = True
    source: str = "PLATFORM_RECORDED_POLICY"
    notice: str
    disclaimer: str = STANDARD_INSURANCE_DISCLAIMER
    verified_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# 4. Insurance Claims Schemas
# ---------------------------------------------------------------------------


class InsuranceClaimIn(BaseModel):
    """Payload to draft a new insurance claim."""

    model_config = ConfigDict(extra="forbid")

    policy_id: uuid.UUID
    patient_id: uuid.UUID | None = Field(default=None, description="Target patient UUID (Clinicians/Admins)")
    hospital_id: uuid.UUID | None = None
    claim_type: Literal["CASHLESS", "REIMBURSEMENT", "PHARMACY"]
    service_date: date
    amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    description: str | None = Field(default=None, max_length=4000)

    # Clinical Evidence References (Optional)
    appointment_id: uuid.UUID | None = Field(default=None, description="Associated consultation appointment")
    medical_record_id: uuid.UUID | None = Field(default=None, description="Associated clinical medical record")
    diagnostic_report_id: uuid.UUID | None = Field(default=None, description="Associated diagnostic laboratory report")
    prescription_id: uuid.UUID | None = Field(default=None, description="Associated pharmaceutical prescription")


class InsuranceClaimPatch(BaseModel):
    """Payload to update an existing draft claim."""

    model_config = ConfigDict(extra="forbid")

    hospital_id: uuid.UUID | None = None
    service_date: date | None = None
    amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    description: str | None = Field(default=None, max_length=4000)


class InsuranceClaimStatusPatch(BaseModel):
    """Payload to advance claim lifecycle status."""

    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "UNDER_REVIEW",
        "ADDITIONAL_INFORMATION_REQUIRED",
        "APPROVED",
        "REJECTED",
        "SETTLED",
        "CANCELLED",
    ]
    message: str | None = Field(default=None, max_length=240, description="Optional workflow comment")


class InsuranceClaimOut(BaseModel):
    """Formal insurance claim record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_reference: str
    patient_id: uuid.UUID
    policy_id: uuid.UUID
    provider_name: str
    hospital_id: uuid.UUID | None = None
    hospital_name: str | None = None
    claim_type: str
    service_date: date
    amount: Decimal | None = None
    status: str
    description: str | None = None
    submitted_at: datetime | None = None
    clinical_evidence: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class InsuranceClaimListResponse(BaseModel):
    """Paginated list of insurance claims."""

    items: list[InsuranceClaimOut]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# 5. Pre-Authorization Schemas
# ---------------------------------------------------------------------------


class InsurancePreAuthorizationIn(BaseModel):
    """Payload to create a prior authorization request."""

    model_config = ConfigDict(extra="forbid")

    policy_id: uuid.UUID
    hospital_id: uuid.UUID
    doctor_id: uuid.UUID | None = None
    patient_id: uuid.UUID | None = Field(default=None, description="Target patient UUID (Clinicians/Admins)")
    service_date: date
    amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    description: str | None = Field(default=None, max_length=4000)

    # Clinical Evidence References (Optional)
    appointment_id: uuid.UUID | None = Field(default=None, description="Associated consultation appointment")
    medical_record_id: uuid.UUID | None = Field(default=None, description="Associated clinical medical record")


class InsurancePreAuthorizationStatusPatch(BaseModel):
    """Payload to advance prior authorization status."""

    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "UNDER_REVIEW",
        "ADDITIONAL_INFORMATION_REQUIRED",
        "APPROVED",
        "REJECTED",
        "CANCELLED",
    ]
    message: str | None = Field(default=None, max_length=240, description="Optional review comment")


class InsurancePreAuthorizationOut(BaseModel):
    """Prior authorization record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    request_reference: str
    patient_id: uuid.UUID
    policy_id: uuid.UUID
    provider_name: str
    hospital_id: uuid.UUID
    hospital_name: str | None = None
    doctor_id: uuid.UUID | None = None
    doctor_name: str | None = None
    service_date: date
    amount: Decimal | None = None
    status: str
    description: str | None = None
    submitted_at: datetime | None = None
    clinical_evidence: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class InsurancePreAuthorizationListResponse(BaseModel):
    """Paginated list of pre-authorization requests."""

    items: list[InsurancePreAuthorizationOut]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# 6. Workflow Timeline & Summary
# ---------------------------------------------------------------------------


class InsuranceWorkflowEventOut(BaseModel):
    """Lifecycle transition event log for a claim or pre-authorization."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_id: uuid.UUID | None = None
    preauthorization_id: uuid.UUID | None = None
    event_type: str
    status: str
    message: str
    created_at: datetime


class InsuranceSummaryOut(BaseModel):
    """Consolidated metrics summary of patient or platform insurance operations."""

    active_policies: int
    total_claims: int
    pending_claims: int
    pending_preauthorizations: int
    expiring_policies: int
