"""MediNexus AI API v2 - Patient Consent, Governance & Regulatory Compliance Schemas.

Pydantic schemas for patient-controlled consent granting, revocation, listing,
granular domain scope verification, and regulatory compliance attestations.
Strict validation enforced with extra="forbid" to prevent mass-assignment exploits.
"""

from datetime import datetime
import enum
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator


STANDARD_CONSENT_DISCLAIMER = (
    "Consent evaluation is an authorization signal and does not override RBAC, "
    "legal statutory prohibitions, or audited emergency break-glass protocols."
)

REGULATORY_ATTESTATION_DISCLAIMER = (
    "Regulatory attestation is an immutable audit record and does not substitute "
    "for independent third-party statutory compliance certification."
)


class ConsentScope(str, enum.Enum):
    """Supported granular clinical consent and governance scopes."""

    ALL = "ALL"
    MEDICAL_DATA_USE = "MEDICAL_DATA_USE"
    EHR_ACCESS = "EHR_ACCESS"
    PRESCRIPTION_ACCESS = "PRESCRIPTION_ACCESS"
    DIAGNOSTIC_ACCESS = "DIAGNOSTIC_ACCESS"
    CLINICAL_AI_ACCESS = "CLINICAL_AI_ACCESS"
    INSURANCE_CLAIMS_ACCESS = "INSURANCE_CLAIMS_ACCESS"
    TELEMEDICINE_ACCESS = "TELEMEDICINE_ACCESS"
    EMERGENCY_OVERRIDE_NOTIFICATION = "EMERGENCY_OVERRIDE_NOTIFICATION"


class ConsentCreate(BaseModel):
    """Payload to grant a new patient-controlled consent."""

    recipient_doctor_id: uuid.UUID | None = Field(
        default=None,
        description="Target clinician profile ID (None indicates facility-wide or all clinicians).",
    )
    consent_type: str = Field(
        default=ConsentScope.MEDICAL_DATA_USE.value,
        description="Scope of data access granted (e.g. EHR_ACCESS, PRESCRIPTION_ACCESS, ALL).",
    )
    purpose: str | None = Field(
        default="Clinical consultation and care coordination",
        max_length=150,
        description="Purpose or clinical intent for granting access.",
    )
    validity_days: int = Field(
        default=30,
        ge=1,
        le=365,
        description="Number of days until consent expires (1-365).",
    )
    duration_days: int | None = Field(
        default=None,
        ge=1,
        le=365,
        description="Backward-compatible alias for validity_days (1-365).",
    )
    source: str | None = Field(
        default=None,
        max_length=80,
        description="Optional source or channel identifier (e.g. PATIENT_PORTAL).",
    )

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _normalize_validity_days(self) -> "ConsentCreate":
        if self.duration_days is not None and "validity_days" not in self.model_fields_set:
            self.validity_days = self.duration_days
        return self


class ConsentRevokeRequest(BaseModel):
    """Optional payload when revoking an active consent."""

    reason: str | None = Field(
        default=None,
        max_length=255,
        description="Optional justification for consent revocation.",
    )

    model_config = ConfigDict(extra="forbid")


class ConsentOut(BaseModel):
    """Public representation of a patient consent record."""

    id: uuid.UUID
    user_id: uuid.UUID
    patient_id: uuid.UUID | None
    consent_type: str
    granted: bool
    version: str | None = None
    purpose: str | None = None
    granted_at: datetime | None = None
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    is_active: bool
    source: str | None = None
    recipient_doctor_id: uuid.UUID | None = None
    recipient_doctor_name: str | None = None
    recipient_specialty: str | None = None
    verification_token: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, extra="forbid")


class ConsentListResponse(BaseModel):
    """Paginated list of consent records."""

    items: list[ConsentOut]
    total: int
    page: int
    limit: int
    active_count: int

    model_config = ConfigDict(extra="forbid")


class ConsentCheckRequest(BaseModel):
    """Request payload to verify authorization and consent status before data access."""

    patient_id: uuid.UUID = Field(description="Patient profile ID whose data is being accessed.")
    scope: str = Field(
        default=ConsentScope.MEDICAL_DATA_USE.value,
        description="Required domain scope (e.g. EHR_ACCESS, PRESCRIPTION_ACCESS, ALL).",
    )
    doctor_id: uuid.UUID | None = Field(
        default=None,
        description="Doctor profile ID requesting access. If omitted, evaluates general access.",
    )

    model_config = ConfigDict(extra="forbid")


class ConsentCheckResponse(BaseModel):
    """Result of consent and authorization evaluation."""

    authorized: bool
    basis: str  # "PATIENT_SELF", "DIRECT_RELATIONSHIP", "CONSENT_GRANTED", "NO_RELATIONSHIP_OR_CONSENT", "ADMIN_GOVERNANCE", "EMERGENCY_OVERRIDE"
    scope: str
    patient_id: uuid.UUID
    doctor_id: uuid.UUID | None = None
    checked_at: datetime
    disclaimer: str = STANDARD_CONSENT_DISCLAIMER

    model_config = ConfigDict(extra="forbid")


class ConsentVerifyTokenIn(BaseModel):
    """Input payload to verify a signed time-bound consent verification token."""

    token: str = Field(min_length=10, description="Signed JWT consent verification token.")

    model_config = ConfigDict(extra="forbid")


class RegulatoryAttestationIn(BaseModel):
    """Input payload to record a regulatory compliance attestation."""

    framework: str = Field(
        min_length=2,
        max_length=50,
        description="Regulatory framework (e.g., HIPAA, GDPR, ABDM, DISHA, ISO27001).",
    )
    attestation_statement: str = Field(
        min_length=5,
        max_length=1000,
        description="Text of the attestation statement or policy agreement.",
    )
    version: str = Field(
        default="1.0",
        max_length=20,
        description="Framework version or policy document version.",
    )

    model_config = ConfigDict(extra="forbid")


class RegulatoryAttestationOut(BaseModel):
    """Output confirmation of recorded regulatory attestation."""

    attestation_id: uuid.UUID
    framework: str
    user_id: uuid.UUID
    attestation_statement: str
    version: str
    recorded_at: datetime
    disclaimer: str = REGULATORY_ATTESTATION_DISCLAIMER

    model_config = ConfigDict(extra="forbid")
