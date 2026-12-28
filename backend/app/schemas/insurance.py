import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import EmailStr, Field, HttpUrl

from app.schemas.common import CamelModel


class CoverageDetails(CamelModel):
    hospitalization: bool | None = None
    diagnostics: bool | None = None
    emergency_care: bool | None = None
    surgery: bool | None = None
    outpatient_care: bool | None = None
    pharmacy: bool | None = None
    room_coverage: str | None = Field(None, max_length=240)
    exclusions: list[str] = Field(default_factory=list, max_length=30)
    waiting_periods: list[str] = Field(default_factory=list, max_length=30)


class InsuranceProviderCreate(CamelModel):
    name: str = Field(min_length=2, max_length=200)
    code: str | None = Field(None, max_length=80)
    address: str | None = Field(None, max_length=2000)
    phone: str | None = Field(None, max_length=32)
    email: EmailStr | None = None
    website: HttpUrl | None = None
    support_information: str | None = Field(None, max_length=4000)
    owner_user_id: uuid.UUID | None = None


class InsuranceProviderOut(CamelModel):
    id: uuid.UUID
    name: str
    code: str | None
    address: str | None
    phone: str | None
    email: str | None
    website: str | None
    support_information: str | None
    verification_status: str


class InsuranceProviderStatusUpdate(CamelModel):
    verification_status: Literal["PENDING", "VERIFIED", "SUSPENDED"]


class InsurancePolicyCreate(CamelModel):
    provider_id: uuid.UUID
    policy_number: str = Field(min_length=4, max_length=120)
    policy_type: str = Field(min_length=2, max_length=80)
    start_date: date
    end_date: date | None = None
    coverage_summary: str | None = Field(None, max_length=4000)
    coverage_details: CoverageDetails | None = None


class InsurancePolicyOut(CamelModel):
    id: uuid.UUID
    provider_id: uuid.UUID
    provider_name: str
    policy_number_reference: str
    policy_type: str
    start_date: date
    end_date: date | None
    status: str
    eligibility_status: Literal[
        "ACTIVE", "INACTIVE", "EXPIRED", "PENDING_VERIFICATION", "UNKNOWN"
    ]
    eligibility_source: Literal["PLATFORM_DATES_AND_RECORDED_PROVIDER_STATUS"]
    coverage_summary: str | None
    coverage_details: CoverageDetails | None


class InsuranceClaimCreate(CamelModel):
    policy_id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    claim_type: Literal["CASHLESS", "REIMBURSEMENT", "PHARMACY"]
    service_date: date
    amount: Decimal | None = Field(None, ge=0, max_digits=12, decimal_places=2)
    description: str | None = Field(None, max_length=4000)


class InsuranceClaimUpdate(CamelModel):
    hospital_id: uuid.UUID | None = None
    service_date: date | None = None
    amount: Decimal | None = Field(None, ge=0, max_digits=12, decimal_places=2)
    description: str | None = Field(None, max_length=4000)


class InsuranceClaimStatusUpdate(CamelModel):
    status: Literal[
        "UNDER_REVIEW",
        "ADDITIONAL_INFORMATION_REQUIRED",
        "APPROVED",
        "REJECTED",
        "SETTLED",
        "CANCELLED",
    ]


class InsuranceDocumentChecklistItem(CamelModel):
    document_type: str
    label: str
    platform_suggested: bool = True
    attached: Literal[False] = False


class InsuranceClaimOut(CamelModel):
    id: uuid.UUID
    claim_reference: str
    policy_id: uuid.UUID
    provider_name: str
    hospital_id: uuid.UUID | None
    claim_type: str
    service_date: date
    amount: Decimal | None
    status: str
    description: str | None
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime
    decision_source: Literal["PLATFORM_RECORDED"]
    document_attachment_available: Literal[False]
    document_checklist: list["InsuranceDocumentChecklistItem"]


class InsurancePreAuthorizationCreate(CamelModel):
    policy_id: uuid.UUID
    hospital_id: uuid.UUID
    doctor_id: uuid.UUID | None = None
    service_date: date
    amount: Decimal | None = Field(None, ge=0, max_digits=12, decimal_places=2)
    description: str | None = Field(None, max_length=4000)


class InsurancePreAuthorizationStatusUpdate(CamelModel):
    status: Literal[
        "UNDER_REVIEW",
        "ADDITIONAL_INFORMATION_REQUIRED",
        "APPROVED",
        "REJECTED",
        "CANCELLED",
    ]


class InsurancePreAuthorizationOut(CamelModel):
    id: uuid.UUID
    request_reference: str
    policy_id: uuid.UUID
    provider_name: str
    hospital_id: uuid.UUID
    hospital_name: str
    doctor_id: uuid.UUID | None
    service_date: date
    amount: Decimal | None
    status: str
    description: str | None
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime
    decision_source: Literal["PLATFORM_RECORDED"]
    document_attachment_available: Literal[False]


class InsuranceTimelineEventOut(CamelModel):
    id: uuid.UUID
    event_type: str
    status: str
    message: str
    created_at: datetime


class InsuranceSummaryOut(CamelModel):
    active_policies: int
    total_claims: int
    pending_claims: int
    pending_preauthorizations: int
    expiring_policies: int
