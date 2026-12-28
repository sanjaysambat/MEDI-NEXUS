"""MediNexus AI API v2 - Interoperability & FHIR-Compatible Data Exchange Schemas.

Pydantic schemas defining FHIR R4-compatible healthcare representations,
bundle collection formats, structural validation payloads, and ABDM integration models.
Strict validation enforced with extra="forbid" on request payloads to prevent mass-assignment exploits.
"""

from datetime import datetime
import enum
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field


STANDARD_INTEROPERABILITY_DISCLAIMER = (
    "FHIR R4-compatible representation generated from MediNexus internal records. "
    "Official HL7 FHIR or government certification is neither claimed nor implied."
)

ABDM_GATEWAY_DISCLAIMER = (
    "ABDM-ready architecture. Direct Ayushman Bharat Digital Mission (ABDM) sandbox "
    "and production gateway connectivity is deferred until external client credentials "
    "and mTLS digital certificates are provisioned."
)


class FHIRResourceType(str, enum.Enum):
    """Supported FHIR R4 resource types."""

    PATIENT = "Patient"
    PRACTITIONER = "Practitioner"
    ORGANIZATION = "Organization"
    APPOINTMENT = "Appointment"
    OBSERVATION = "Observation"
    DIAGNOSTIC_REPORT = "DiagnosticReport"
    MEDICATION_REQUEST = "MedicationRequest"
    CARE_PLAN = "CarePlan"
    ENCOUNTER = "Encounter"
    CONSENT = "Consent"
    BUNDLE = "Bundle"


# ---------------------------------------------------------------------------
# FHIR Core Structural Types
# ---------------------------------------------------------------------------


class FHIRIdentifier(BaseModel):
    """FHIR Identifier structure."""

    system: str | None = None
    value: str

    model_config = ConfigDict(extra="forbid")


class FHIRCoding(BaseModel):
    """FHIR Coding structure."""

    system: str | None = None
    code: str | None = None
    display: str | None = None

    model_config = ConfigDict(extra="forbid")


class FHIRCodeableConcept(BaseModel):
    """FHIR CodeableConcept structure."""

    coding: list[FHIRCoding] = Field(default_factory=list)
    text: str | None = None

    model_config = ConfigDict(extra="forbid")


class FHIRReference(BaseModel):
    """FHIR Reference structure."""

    reference: str
    display: str | None = None

    model_config = ConfigDict(extra="forbid")


class FHIRHumanName(BaseModel):
    """FHIR HumanName structure."""

    use: str = "official"
    text: str
    family: str | None = None
    given: list[str] = Field(default_factory=list)
    prefix: list[str] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid")


class FHIRContactPoint(BaseModel):
    """FHIR ContactPoint structure."""

    system: str  # phone | email
    value: str
    use: str = "mobile"

    model_config = ConfigDict(extra="forbid")


class FHIRAddress(BaseModel):
    """FHIR Address structure."""

    use: str = "home"
    line: list[str] = Field(default_factory=list)
    city: str | None = None
    state: str | None = None
    postalCode: str | None = None
    country: str | None = None

    model_config = ConfigDict(extra="forbid")


class FHIRPeriod(BaseModel):
    """FHIR Period structure."""

    start: str | None = None
    end: str | None = None

    model_config = ConfigDict(extra="forbid")


class FHIRQuantity(BaseModel):
    """FHIR Quantity structure."""

    value: float | None = None
    unit: str | None = None
    system: str | None = None
    code: str | None = None

    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Specific FHIR Resource Schemas
# ---------------------------------------------------------------------------


class FHIRPatientResource(BaseModel):
    """FHIR Patient resource representation."""

    resourceType: Literal["Patient"] = "Patient"
    id: str
    identifier: list[FHIRIdentifier] = Field(default_factory=list)
    active: bool = True
    name: list[FHIRHumanName] = Field(default_factory=list)
    telecom: list[FHIRContactPoint] = Field(default_factory=list)
    gender: str | None = None
    birthDate: str | None = None
    address: list[FHIRAddress] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid")


class FHIRPractitionerResource(BaseModel):
    """FHIR Practitioner resource representation."""

    resourceType: Literal["Practitioner"] = "Practitioner"
    id: str
    identifier: list[FHIRIdentifier] = Field(default_factory=list)
    active: bool = True
    name: list[FHIRHumanName] = Field(default_factory=list)
    qualification: list[dict[str, Any]] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid")


class FHIROrganizationResource(BaseModel):
    """FHIR Organization resource representation."""

    resourceType: Literal["Organization"] = "Organization"
    id: str
    identifier: list[FHIRIdentifier] = Field(default_factory=list)
    active: bool = True
    name: str
    telecom: list[FHIRContactPoint] = Field(default_factory=list)
    address: list[FHIRAddress] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid")


class FHIRAppointmentParticipant(BaseModel):
    """FHIR Appointment participant structure."""

    actor: FHIRReference
    status: str = "accepted"

    model_config = ConfigDict(extra="forbid")


class FHIRAppointmentResource(BaseModel):
    """FHIR Appointment resource representation."""

    resourceType: Literal["Appointment"] = "Appointment"
    id: str
    status: str
    serviceType: list[FHIRCodeableConcept] = Field(default_factory=list)
    start: str
    end: str
    participant: list[FHIRAppointmentParticipant] = Field(default_factory=list)
    description: str | None = None

    model_config = ConfigDict(extra="forbid")


class FHIRObservationResource(BaseModel):
    """FHIR Observation resource representation."""

    resourceType: Literal["Observation"] = "Observation"
    id: str
    status: str = "final"
    category: list[FHIRCodeableConcept] = Field(default_factory=list)
    code: FHIRCodeableConcept
    subject: FHIRReference
    valueString: str | None = None
    valueQuantity: FHIRQuantity | None = None
    referenceRange: list[dict[str, Any]] = Field(default_factory=list)
    effectiveDateTime: str | None = None

    model_config = ConfigDict(extra="forbid")


class FHIRDiagnosticReportResource(BaseModel):
    """FHIR DiagnosticReport resource representation."""

    resourceType: Literal["DiagnosticReport"] = "DiagnosticReport"
    id: str
    status: str = "final"
    category: list[FHIRCodeableConcept] = Field(default_factory=list)
    code: FHIRCodeableConcept
    subject: FHIRReference
    performer: list[FHIRReference] = Field(default_factory=list)
    conclusion: str | None = None
    issued: str | None = None

    model_config = ConfigDict(extra="forbid")


class FHIRMedicationRequestResource(BaseModel):
    """FHIR MedicationRequest resource representation."""

    resourceType: Literal["MedicationRequest"] = "MedicationRequest"
    id: str
    status: str = "active"
    intent: str = "order"
    medicationCodeableConcept: FHIRCodeableConcept
    subject: FHIRReference
    requester: FHIRReference | None = None
    dosageInstruction: list[dict[str, Any]] = Field(default_factory=list)
    authoredOn: str | None = None

    model_config = ConfigDict(extra="forbid")


class FHIREncounterResource(BaseModel):
    """FHIR Encounter resource representation."""

    resourceType: Literal["Encounter"] = "Encounter"
    id: str
    status: str = "finished"
    class_: FHIRCoding = Field(
        default_factory=lambda: FHIRCoding(
            system="http://terminology.hl7.org/CodeSystem/v3-ActCode",
            code="AMB",
            display="ambulatory",
        ),
        serialization_alias="class",
    )
    subject: FHIRReference
    participant: list[dict[str, Any]] = Field(default_factory=list)
    period: FHIRPeriod | None = None
    reasonCode: list[FHIRCodeableConcept] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class FHIRConsentResource(BaseModel):
    """FHIR Consent resource representation."""

    resourceType: Literal["Consent"] = "Consent"
    id: str
    status: str = "active"
    scope: FHIRCodeableConcept
    category: list[FHIRCodeableConcept] = Field(default_factory=list)
    patient: FHIRReference
    dateTime: str | None = None
    provision: dict[str, Any] | None = None

    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# FHIR Bundle Collection
# ---------------------------------------------------------------------------


class FHIRBundleEntry(BaseModel):
    """FHIR Bundle entry wrapper."""

    fullUrl: str
    resource: dict[str, Any]

    model_config = ConfigDict(extra="forbid")


class FHIRBundleResource(BaseModel):
    """FHIR Bundle collection resource representation."""

    resourceType: Literal["Bundle"] = "Bundle"
    id: str
    type: str = "collection"
    total: int
    entry: list[FHIRBundleEntry] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# FHIR Structural Validation Request & Response
# ---------------------------------------------------------------------------


class FHIRValidationIssue(BaseModel):
    """Individual diagnostic issue found during FHIR structural validation."""

    severity: str  # error | warning | information
    code: str
    diagnostics: str
    location: list[str] = Field(default_factory=list)

    model_config = ConfigDict(extra="forbid")


class FHIRValidationRequest(BaseModel):
    """Payload to validate an external or caller-supplied FHIR resource."""

    resource: dict[str, Any] = Field(description="The FHIR resource object to validate structurally.")

    model_config = ConfigDict(extra="forbid")


class FHIRValidationResponse(BaseModel):
    """Outcome of FHIR structural validation."""

    valid: bool
    resource_type: str
    resource_id: str | None = None
    status: str  # ACCEPTED | REJECTED
    issues: list[FHIRValidationIssue] = Field(default_factory=list)
    disclaimer: str = STANDARD_INTEROPERABILITY_DISCLAIMER

    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# ABDM Gateway Integration Status
# ---------------------------------------------------------------------------


class ABDMGatewayStatusResponse(BaseModel):
    """Current readiness and integration status for Ayushman Bharat Digital Mission (ABDM)."""

    gateway_status: str = "DEFERRED"
    integration_mode: str = "INTERNAL_ABDM_READY"
    supported_profiles: list[str] = Field(
        default_factory=lambda: [
            "ABHA Address Verification (Deferred)",
            "Health Information Provider (HIP) Adapter (Ready)",
            "Health Information User (HIU) Adapter (Ready)",
            "FHIR R4 Diagnostic and Prescription Mapping (Active)",
            "Consent Manager Callback Listener (Deferred)",
        ]
    )
    prerequisites: list[str] = Field(
        default_factory=lambda: [
            "National Health Authority (NHA) Sandbox Client ID and Client Secret",
            "mTLS Gateway Signing Public/Private Keypair (.pem)",
            "ABDM Health Facility Registry (HFR) ID",
            "ABDM Healthcare Professionals Registry (HPR) ID",
        ]
    )
    disclaimer: str = ABDM_GATEWAY_DISCLAIMER

    model_config = ConfigDict(extra="forbid")
