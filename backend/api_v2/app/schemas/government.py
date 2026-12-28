"""MediNexus AI API v2 - Government Healthcare Schemas.

Strict Pydantic models for government schemes catalog, structured eligibility rules,
document verification requirements, public hospital discovery, and revision history.
Full camelCase and snake_case compatibility for Next.js frontend services.
"""

from datetime import date, datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator
from pydantic.alias_generators import to_camel

VerificationStatus = Literal["VERIFIED", "NEEDS_REVIEW", "OUTDATED", "UNVERIFIED"]


class CamelModel(BaseModel):
    """Base model with camelCase serialization and snake_case population support."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class EligibilityCriterion(CamelModel):
    """Single structured eligibility condition (e.g. income ceiling, age threshold)."""

    label: str = Field(min_length=1, max_length=120)
    input_type: Literal["number", "text", "boolean"] = "text"
    minimum: float | None = None
    maximum: float | None = None
    allowed_values: list[str | int | float | bool] | None = Field(None, max_length=100)

    @model_validator(mode="after")
    def validate_range(self) -> "EligibilityCriterion":
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("minimum must not exceed maximum")
        if self.input_type != "number" and (
            self.minimum is not None or self.maximum is not None
        ):
            raise ValueError("minimum and maximum are only valid for number inputs")
        return self


class SchemeDocumentRequirement(CamelModel):
    """Document requirement for scheme application with official source attribution."""

    name: str = Field(min_length=1, max_length=160)
    officially_required: bool = False
    source_reference: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def require_source_for_official_requirement(self) -> "SchemeDocumentRequirement":
        if self.officially_required and not self.source_reference:
            raise ValueError("source_reference is required for an official requirement")
        return self


class GovernmentSchemeCreate(CamelModel):
    """Payload for creating a government health assistance scheme."""

    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(None, max_length=10000)
    eligibility: str | None = Field(None, max_length=6000)
    benefits: str | None = Field(None, max_length=6000)
    category: str | None = Field(None, max_length=80)
    target_group: str | None = Field(None, max_length=500)
    state_or_region: str | None = Field(None, max_length=160)
    official_reference_url: HttpUrl | str | None = None
    verification_status: VerificationStatus = "UNVERIFIED"
    last_verified_at: datetime | None = None
    effective_date: date | None = None
    eligibility_rules: dict[str, EligibilityCriterion | Any] | None = None
    required_documents: list[SchemeDocumentRequirement] = Field(default_factory=list, max_length=50)
    application_guidance: str | None = Field(None, max_length=10000)
    scheme_status: Literal["ACTIVE", "INACTIVE"] = "ACTIVE"
    scheme_metadata: dict[str, Any] | None = None

    @model_validator(mode="after")
    def require_verification_evidence(self) -> "GovernmentSchemeCreate":
        if self.verification_status == "VERIFIED" and (
            self.official_reference_url is None or self.last_verified_at is None
        ):
            raise ValueError(
                "A source URL and verification date are required to mark a scheme verified"
            )
        return self


class GovernmentSchemeUpdate(CamelModel):
    """Payload for updating an existing government health assistance scheme.

    All fields are optional so partial updates preserve omitted values.
    """

    name: str | None = Field(None, min_length=2, max_length=200)
    description: str | None = Field(None, max_length=10000)
    eligibility: str | None = Field(None, max_length=6000)
    benefits: str | None = Field(None, max_length=6000)
    category: str | None = Field(None, max_length=80)
    target_group: str | None = Field(None, max_length=500)
    state_or_region: str | None = Field(None, max_length=160)
    official_reference_url: HttpUrl | str | None = None
    verification_status: VerificationStatus | None = None
    last_verified_at: datetime | None = None
    effective_date: date | None = None
    eligibility_rules: dict[str, EligibilityCriterion | Any] | None = None
    required_documents: list[SchemeDocumentRequirement] | None = Field(default=None, max_length=50)
    application_guidance: str | None = Field(None, max_length=10000)
    scheme_status: Literal["ACTIVE", "INACTIVE"] | None = None
    scheme_metadata: dict[str, Any] | None = None
    expected_version: int | None = Field(default=None, ge=1)


class SchemeVerificationUpdate(CamelModel):
    """Payload for updating scheme verification status and timestamp."""

    verification_status: VerificationStatus
    last_verified_at: datetime | None = None


class GovernmentSchemeResponse(CamelModel):
    """Public representation of a government healthcare scheme."""

    id: uuid.UUID
    name: str
    description: str | None = None
    eligibility: str | None = None
    benefits: str | None = None
    category: str | None = None
    target_group: str | None = None
    state_or_region: str | None = None
    official_reference_url: str | None = None
    verification_status: VerificationStatus = "UNVERIFIED"
    last_verified_at: datetime | None = None
    effective_date: date | None = None
    eligibility_rules: dict[str, Any] | None = None
    required_documents: list[SchemeDocumentRequirement] = Field(default_factory=list)
    application_guidance: str | None = None
    scheme_status: str = "ACTIVE"
    version: int = 1


class GovernmentSchemeRevisionResponse(CamelModel):
    """Versioned historical revision snapshot of a government scheme."""

    version: int
    effective_date: date | None = None
    snapshot: dict[str, Any]
    created_at: datetime


class EligibilityCheckRequest(CamelModel):
    """User questionnaire answers for client-side informational eligibility evaluation."""

    inputs: dict[str, str | int | float | bool] = Field(default_factory=dict, max_length=50)


class EligibilityCheckResponse(CamelModel):
    """Result of non-binding eligibility rule evaluation."""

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
    """Payload for creating a public health resource, helpline, or advisory."""

    title: str = Field(min_length=2, max_length=200)
    category: str = Field(min_length=2, max_length=80)
    description: str | None = Field(None, max_length=6000)
    official_reference_url: HttpUrl | str | None = None
    source_name: str | None = Field(None, max_length=200)
    last_verified_at: datetime | None = None
    verification_status: VerificationStatus = "UNVERIFIED"
    active_status: bool = True

    @model_validator(mode="after")
    def require_verification_evidence(self) -> "GovernmentResourceCreate":
        if self.verification_status == "VERIFIED" and (
            self.official_reference_url is None or self.last_verified_at is None
        ):
            raise ValueError(
                "A source URL and verification date are required to mark a resource verified"
            )
        return self


class GovernmentResourceResponse(CamelModel):
    """Public representation of a government healthcare resource."""

    id: uuid.UUID
    title: str
    category: str
    description: str | None = None
    official_reference_url: str | None = None
    source_name: str | None = None
    last_verified_at: datetime | None = None
    verification_status: VerificationStatus = "UNVERIFIED"
    active_status: bool = True


class GovernmentHospitalResponse(CamelModel):
    """Public representation of a verified government hospital facility."""

    id: uuid.UUID
    name: str
    type: str
    distance_km: float | None = None
    emergency: bool = False
    departments: list[str] = Field(default_factory=list)


class PaginationMeta(CamelModel):
    """Pagination metadata container."""

    page: int
    limit: int
    total: int


class GovernmentSchemeListResponse(CamelModel):
    """Paginated response containing government schemes supporting both direct and envelope access."""

    success: bool = True
    message: str = "Request completed successfully"
    data: list[GovernmentSchemeResponse]
    items: list[GovernmentSchemeResponse]
    meta: PaginationMeta
    page: int
    page_size: int
    total: int


class GovernmentResourceListResponse(CamelModel):
    """Paginated response containing government resources supporting both direct and envelope access."""

    success: bool = True
    message: str = "Request completed successfully"
    data: list[GovernmentResourceResponse]
    items: list[GovernmentResourceResponse]
    meta: PaginationMeta
    page: int
    page_size: int
    total: int


class GovernmentHospitalListResponse(CamelModel):
    """Paginated response containing government hospitals supporting both direct and envelope access."""

    success: bool = True
    message: str = "Request completed successfully"
    data: list[GovernmentHospitalResponse]
    items: list[GovernmentHospitalResponse]
    meta: PaginationMeta
    page: int
    page_size: int
    total: int
