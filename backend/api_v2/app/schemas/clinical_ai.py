"""MediNexus AI API v2 - Clinical AI & Decision Support Schemas.

Strict Pydantic validation schemas with explicit safety boundaries, mass-assignment
prevention, and clinician-supervised decision support models.
"""

from datetime import datetime, timezone
import enum
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field

STANDARD_CLINICAL_DISCLAIMER = (
    "MediNexus AI Decision Support is a clinical advisory aid intended solely to assist licensed "
    "healthcare providers. It does not provide a definitive medical diagnosis, prescribe pharmaceutical "
    "treatment, or override independent clinical judgment. All alerts and suggestions must be evaluated "
    "and verified by a qualified clinician before patient action."
)


class RuleSeverity(str, enum.Enum):
    """Standardized clinical severity levels."""

    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class RecommendationType(str, enum.Enum):
    """Standardized clinical action recommendation categories."""

    CLINICAL_REVIEW_REQUIRED = "CLINICAL_REVIEW_REQUIRED"
    CONTRAINDICATION_WARNING = "CONTRAINDICATION_WARNING"
    EMERGENCY_ESCALATION = "EMERGENCY_ESCALATION"
    MONITORING_SUGGESTED = "MONITORING_SUGGESTED"
    DUPLICATE_THERAPY = "DUPLICATE_THERAPY"
    NO_ACTION = "NO_ACTION"


class ClinicalRuleResult(BaseModel):
    """Deterministic clinical rule evaluation result."""

    rule_id: str = Field(description="Unique rule identifier")
    rule_name: str = Field(description="Human-readable rule name")
    severity: RuleSeverity = Field(description="Risk severity level")
    status: str = Field(description="TRIGGERED, PASSED, or INSUFFICIENT_DATA")
    message: str = Field(description="Clinical alert message")
    rationale: str = Field(description="Explanation of clinical reasoning")
    source_context: str | None = Field(default=None, description="Context field or record triggering the rule")
    affected_entity: str | None = Field(default=None, description="Specific medication, allergy, or lab test affected")
    recommendation_type: RecommendationType = Field(description="Standardized action recommendation")
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class DrugInteractionItem(BaseModel):
    """Screened pairwise medication interaction details."""

    drug_a: str = Field(description="First medication in interaction pair")
    drug_b: str = Field(description="Second medication in interaction pair")
    severity: RuleSeverity = Field(description="Interaction severity")
    interaction_type: str = Field(description="Interaction mechanism (e.g. PHARMACODYNAMIC, PHARMACOKINETIC)")
    description: str = Field(description="Clinical description of the interaction risk")
    clinical_recommendation: str = Field(description="Clinician guidance (e.g. Avoid combination, monitor INR)")
    evidence_level: str = Field(default="ESTABLISHED", description="ESTABLISHED, THEORETICAL, or INSUFFICIENT_DATA")
    data_source: str = Field(default="MEDINEXUS_REFERENCE_RULES", description="Authoritative reference source")


# ---------------------------------------------------------------------------
# 1. Medication Safety Check
# ---------------------------------------------------------------------------


class MedicationSafetyCheckIn(BaseModel):
    """Request payload for screening proposed or prescribed medications against patient context."""

    model_config = ConfigDict(extra="forbid")

    patient_id: uuid.UUID = Field(description="Target patient profile UUID")
    medications: list[str] = Field(min_length=1, description="List of proposed or prescribed medication names")
    appointment_id: uuid.UUID | None = Field(default=None, description="Optional consultation appointment context")
    clinical_notes: str | None = Field(default=None, description="Optional physician encounter notes for contextual screening")


class MedicationSafetyCheckOut(BaseModel):
    """Response payload with comprehensive medication safety screening outcomes."""

    patient_id: uuid.UUID
    screened_medications: list[str]
    known_allergies: list[str]
    active_prescriptions_count: int
    allergy_alerts: list[ClinicalRuleResult]
    duplicate_therapy_alerts: list[ClinicalRuleResult]
    interactions: list[DrugInteractionItem]
    overall_safety_status: str = Field(description="SAFE, WARNING, CONTRAINDICATED, or REQUIRES_REVIEW")
    clinician_review_required: bool
    disclaimer: str = STANDARD_CLINICAL_DISCLAIMER
    evaluated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# 2. Drug-Drug Interaction Screening
# ---------------------------------------------------------------------------


class DrugInteractionCheckIn(BaseModel):
    """Request payload for screening a list of medications for pairwise interactions."""

    model_config = ConfigDict(extra="forbid")

    medications: list[str] = Field(
        min_length=2, description="List of 2 or more medication names to screen for pairwise interactions"
    )
    patient_id: uuid.UUID | None = Field(
        default=None, description="Optional patient UUID for personalizing against active prescriptions"
    )


class DrugInteractionCheckOut(BaseModel):
    """Response payload for pairwise drug-drug interaction screening."""

    screened_medications: list[str]
    interactions_found: list[DrugInteractionItem]
    has_critical_interaction: bool
    has_insufficient_data: bool
    deferred_data_notice: str | None = None
    disclaimer: str = STANDARD_CLINICAL_DISCLAIMER
    evaluated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# 3. Clinical Risk & Red Flag Checks
# ---------------------------------------------------------------------------


class ClinicalRiskCheckIn(BaseModel):
    """Request payload for evaluating clinical risks, red flags, and guideline alerts."""

    model_config = ConfigDict(extra="forbid")

    patient_id: uuid.UUID = Field(description="Target patient profile UUID")
    recent_symptoms: list[str] | None = Field(default=None, description="List of presenting symptoms")
    clinical_notes: str | None = Field(default=None, description="Clinician notes to screen for red flags")


class ClinicalRiskCheckOut(BaseModel):
    """Response payload for clinical risk assessment."""

    patient_id: uuid.UUID
    risk_category: str = Field(description="LOW, MODERATE, HIGH, CRITICAL, or INSUFFICIENT_DATA")
    active_alerts_count: int
    emergency_red_flags: list[ClinicalRuleResult]
    guideline_alerts: list[ClinicalRuleResult]
    requires_immediate_escalation: bool
    disclaimer: str = STANDARD_CLINICAL_DISCLAIMER
    evaluated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# 4. Comprehensive Decision Support
# ---------------------------------------------------------------------------


class ClinicalDecisionSupportIn(BaseModel):
    """Request payload for comprehensive decision support synthesis."""

    model_config = ConfigDict(extra="forbid")

    patient_id: uuid.UUID = Field(description="Target patient profile UUID")
    proposed_medications: list[str] | None = Field(
        default=None, description="Optional proposed medications to evaluate"
    )
    encounter_notes: str | None = Field(default=None, description="Optional consultation observations")
    appointment_id: uuid.UUID | None = Field(default=None, description="Optional appointment context")


class ClinicalDecisionSupportOut(BaseModel):
    """Response payload for comprehensive decision support."""

    patient_id: uuid.UUID
    patient_summary: dict[str, Any]
    factual_clinical_data: dict[str, Any]
    deterministic_rules: list[ClinicalRuleResult]
    drug_interactions: list[DrugInteractionItem]
    ai_suggestions: list[str]
    deferred_sources: list[str]
    clinician_review_required: bool
    requires_emergency_escalation: bool
    disclaimer: str = STANDARD_CLINICAL_DISCLAIMER
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# 5. Clinical Alerts List Item
# ---------------------------------------------------------------------------


class ClinicalAlertOut(BaseModel):
    """Standardized response schema for persisted clinical intelligence alerts."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID | None = None
    doctor_id: uuid.UUID | None = None
    alert_category: str
    severity: str
    title: str
    detail: str | None = None
    source_model: str | None = None
    status: str
    created_at: datetime
