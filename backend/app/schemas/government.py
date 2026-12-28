import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import Field, HttpUrl, model_validator

from app.schemas.common import CamelModel

VerificationStatus = Literal["VERIFIED", "NEEDS_REVIEW", "OUTDATED", "UNVERIFIED"]


class EligibilityCriterion(CamelModel):
    label: str = Field(min_length=1, max_length=120)
    input_type: Literal["number", "text", "boolean"] = "text"
    minimum: float | None = None
    maximum: float | None = None
    allowed_values: list[str | int | float | bool] | None = Field(None, max_length=100)

    @model_validator(mode="after")
    def validate_range(self):
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("minimum must not exceed maximum")
        if self.input_type != "number" and (
            self.minimum is not None or self.maximum is not None
        ):
            raise ValueError("minimum and maximum are only valid for number inputs")
        return self


class SchemeDocumentRequirement(CamelModel):
    name: str = Field(min_length=1, max_length=160)
    officially_required: bool = False
    source_reference: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def require_source_for_official_requirement(self):
        if self.officially_required and not self.source_reference:
            raise ValueError("source_reference is required for an official requirement")
        return self


class GovernmentSchemeCreate(CamelModel):
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(None, max_length=10000)
    eligibility: str | None = Field(None, max_length=6000)
    benefits: str | None = Field(None, max_length=6000)
    category: str | None = Field(None, max_length=80)
    target_group: str | None = Field(None, max_length=500)
    state_or_region: str | None = Field(None, max_length=160)
    official_reference_url: HttpUrl | None = None
    verification_status: VerificationStatus = "UNVERIFIED"
    last_verified_at: datetime | None = None
    effective_date: date | None = None
    eligibility_rules: dict[str, EligibilityCriterion | Any] | None = None
    required_documents: list[SchemeDocumentRequirement] = Field(default_factory=list, max_length=50)
    application_guidance: str | None = Field(None, max_length=10000)
    scheme_status: Literal["ACTIVE", "INACTIVE"] = "ACTIVE"
    scheme_metadata: dict[str, object] | None = None

    @model_validator(mode="after")
    def require_verification_evidence(self):
        if self.verification_status == "VERIFIED" and (
            self.official_reference_url is None or self.last_verified_at is None
        ):
            raise ValueError(
                "A source URL and verification date are required to mark a scheme verified"
            )
        return self


class GovernmentSchemeUpdate(GovernmentSchemeCreate):
    pass


class GovernmentSchemeOut(CamelModel):
    id: uuid.UUID
    name: str
    description: str | None
    eligibility: str | None
    benefits: str | None
    category: str | None
    target_group: str | None
    state_or_region: str | None
    official_reference_url: str | None
    verification_status: VerificationStatus
    last_verified_at: datetime | None
    effective_date: date | None
    eligibility_rules: dict[str, EligibilityCriterion | Any] | None = None
    required_documents: list[SchemeDocumentRequirement]
    application_guidance: str | None
    scheme_status: str
    version: int


class SchemeVerificationUpdate(CamelModel):
    verification_status: VerificationStatus
    last_verified_at: datetime | None = None


class GovernmentSchemeRevisionOut(CamelModel):
    version: int
    effective_date: date | None
    snapshot: dict[str, object]
    created_at: datetime


class EligibilityCheckRequest(CamelModel):
    inputs: dict[str, str | int | float | bool] = Field(default_factory=dict, max_length=40)


class EligibilityCheckOut(CamelModel):
    result: Literal[
        "POTENTIALLY_ELIGIBLE",
        "MORE_INFORMATION_NEEDED",
        "NOT_MATCHED",
        "RULES_NOT_CONFIGURED",
    ]
    explanations: list[str]
    official_verification_required: Literal[True] = True
    inputs_stored: Literal[False] = False


class GovernmentResourceCreate(CamelModel):
    title: str = Field(min_length=2, max_length=200)
    category: str = Field(min_length=2, max_length=80)
    description: str | None = Field(None, max_length=6000)
    official_reference_url: HttpUrl | None = None
    source_name: str | None = Field(None, max_length=200)
    last_verified_at: datetime | None = None
    verification_status: VerificationStatus = "UNVERIFIED"
    active_status: bool = True

    @model_validator(mode="after")
    def require_verification_evidence(self):
        if self.verification_status == "VERIFIED" and (
            self.official_reference_url is None or self.last_verified_at is None
        ):
            raise ValueError(
                "A source URL and verification date are required to mark a resource verified"
            )
        return self


class GovernmentResourceOut(CamelModel):
    id: uuid.UUID
    title: str
    category: str
    description: str | None
    official_reference_url: str | None
    source_name: str | None
    last_verified_at: datetime | None
    verification_status: VerificationStatus
    active_status: bool


class HospitalFinderOut(CamelModel):
    id: uuid.UUID
    name: str
    type: str
    distance_km: float | None = None
    emergency: bool
    departments: list[str]
