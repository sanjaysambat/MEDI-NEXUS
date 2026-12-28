"""MediNexus AI API v2 - Phase 20 Insurance Denial Management & Disease Surveillance Schemas."""

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DenialCategory(str, Enum):
    CODING_ERROR = "CODING_ERROR"
    MISSING_PREAUTH = "MISSING_PREAUTH"
    ELIGIBILITY_EXPIRED = "ELIGIBILITY_EXPIRED"
    MEDICAL_NECESSITY = "MEDICAL_NECESSITY"
    DUPLICATE_CLAIM = "DUPLICATE_CLAIM"
    DOCUMENTATION_INCOMPLETE = "DOCUMENTATION_INCOMPLETE"
    OTHER = "OTHER"


class DenialStatus(str, Enum):
    OPEN = "OPEN"
    APPEAL_SUBMITTED = "APPEAL_SUBMITTED"
    RESUBMITTED = "RESUBMITTED"
    OVERTURNED = "OVERTURNED"
    WRITTEN_OFF = "WRITTEN_OFF"


class DenialCreateIn(BaseModel):
    claim_id: uuid.UUID
    denial_category: DenialCategory
    denial_code: str | None = Field(default=None, max_length=40)
    denial_reason: str = Field(..., min_length=5, max_length=2000)
    denied_amount: Decimal = Field(..., ge=Decimal("0"))
    follow_up_deadline: date | None = None
    responsible_user_id: uuid.UUID | None = None


class DenialAppealIn(BaseModel):
    appeal_justification: str = Field(..., min_length=5, max_length=3000)
    supporting_document_ids: list[uuid.UUID] = Field(default_factory=list)
    resubmit_claim: bool = False
    follow_up_deadline: date | None = None
    expected_version: int | None = Field(default=None, ge=1)


class DenialResolveIn(BaseModel):
    resolution: DenialStatus
    notes: str | None = Field(default=None, max_length=1000)
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("resolution")
    @classmethod
    def _validate_resolution(cls, v: DenialStatus) -> DenialStatus:
        if v not in (DenialStatus.OVERTURNED, DenialStatus.WRITTEN_OFF):
            raise ValueError("Resolution must be OVERTURNED or WRITTEN_OFF")
        return v


class InsuranceDenialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_id: uuid.UUID
    patient_id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    provider_id: uuid.UUID
    denial_category: str
    denial_code: str | None = None
    denial_reason: str
    denied_amount: Decimal
    status: str
    follow_up_deadline: date | None = None
    responsible_user_id: uuid.UUID | None = None
    appeal_justification: str | None = None
    supporting_document_ids: list[str] | None = None
    resubmission_count: int
    created_by_user_id: uuid.UUID | None = None
    version: int
    created_at: datetime
    updated_at: datetime


class DenialAnalyticsOut(BaseModel):
    total_denials: int
    open_count: int
    appealed_or_resubmitted_count: int
    overturned_count: int
    written_off_count: int
    total_denied_amount: Decimal
    recovered_amount: Decimal
    by_category: dict[str, int]
    overdue_followups: int


class SurveillanceSeverityTier(str, Enum):
    ROUTINE = "ROUTINE"
    NOTIFIABLE = "NOTIFIABLE"
    IMMEDIATE_ALERT = "IMMEDIATE_ALERT"


class CaseDefinitionCreateIn(BaseModel):
    code: str = Field(..., min_length=2, max_length=48)
    title: str = Field(..., min_length=3, max_length=200)
    clinical_criteria: str = Field(..., min_length=5, max_length=3000)
    icd10_or_loinc_codes: list[str] = Field(default_factory=list)
    severity_tier: SurveillanceSeverityTier = SurveillanceSeverityTier.ROUTINE


class CaseDefinitionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    title: str
    clinical_criteria: str
    icd10_or_loinc_codes: list[str] | None = None
    severity_tier: str
    is_active: bool
    created_by_user_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class SurveillanceAggregateSubmitIn(BaseModel):
    hospital_id: uuid.UUID | None = None
    case_definition_id: uuid.UUID
    reporting_period_start: date
    reporting_period_end: date
    confirmed_case_count: int = Field(default=0, ge=0)
    suspected_case_count: int = Field(default=0, ge=0)
    hospitalized_count: int = Field(default=0, ge=0)
    age_group_breakdown: dict[str, int] | None = None

    @field_validator("reporting_period_end")
    @classmethod
    def _validate_period_order(cls, end_d: date, info) -> date:
        start_d = info.data.get("reporting_period_start")
        if start_d and end_d < start_d:
            raise ValueError("reporting_period_end must be on or after reporting_period_start")
        return end_d

    @field_validator("age_group_breakdown")
    @classmethod
    def _validate_no_pii_keys(cls, v: dict[str, int] | None) -> dict[str, int] | None:
        if v is None:
            return None
        forbidden_tokens = ("name", "email", "phone", "aadhaar", "ssn", "dob", "address", "patient_id")
        for key, count in v.items():
            low = key.lower()
            if any(tok in low for tok in forbidden_tokens):
                raise ValueError("Surveillance aggregates must remain strictly de-identified (no PII keys)")
            if count < 0:
                raise ValueError("Age group aggregate counts cannot be negative")
        return v


class SurveillanceAggregateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID
    case_definition_id: uuid.UUID
    reporting_period_start: date
    reporting_period_end: date
    confirmed_case_count: int
    suspected_case_count: int
    hospitalized_count: int
    age_group_breakdown: dict | None = None
    deidentification_status: str
    export_notice: str
    submitted_by_user_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class SurveillanceSummaryExportOut(BaseModel):
    generated_at: datetime
    deidentification_status: str
    external_gateway_connected: bool
    external_gateway_notice: str
    total_reports: int
    total_confirmed_cases: int
    total_suspected_cases: int
    total_hospitalized_cases: int
    items: list[SurveillanceAggregateOut]
