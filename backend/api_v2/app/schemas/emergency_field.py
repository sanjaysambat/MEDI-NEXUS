"""MediNexus AI API v2 - Paramedic Field Triage, Emergency Assessment & Handover Schemas.

Pydantic schemas enforcing clinical field validation (ESI 1-5, ABCDE, AVPU, GCS 3-15, Pain 0-10),
mass-assignment protection (extra="forbid"), traceable SBAR handover lifecycle statuses, and
truthful external integration boundary notices.
"""

from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

AirwayStatus = Literal["PATENT", "MAINTAINABLE", "OBSTRUCTED"]
BreathingStatus = Literal["NORMAL", "LABORED", "APNEIC", "WHEEZING"]
CirculationStatus = Literal["NORMAL_PULSE", "WEAK_RAPID", "ABSENT_RADIAL"]
ConsciousnessAvpu = Literal["ALERT", "VOICE", "PAIN", "UNRESPONSIVE"]
BleedingTrauma = Literal["NONE", "CONTROLLED", "SEVERE_HEMORRHAGE", "POLYTRAUMA"]
AssessmentStatus = Literal["DRAFT", "SUBMITTED"]
HandoverStatus = Literal["DRAFT", "SUBMITTED", "ACKNOWLEDGED", "REJECTED"]

EXTERNAL_INTEGRATION_BOUNDARY = {
    "cad_108_dispatch": "NOT_CONNECTED",
    "ambulance_gps_telemetry": "NOT_CONNECTED",
    "external_ems_network": "NOT_CONNECTED",
    "hardware_medical_devices": "NOT_CONNECTED",
    "internal_hospital_queue": "CONNECTED",
}


class ExternalBoundaryNoticesOut(BaseModel):
    """Truthful disclosure of external integration connection status."""

    cad_108_dispatch: str = "NOT CONNECTED"
    ambulance_gps_telemetry: str = "NOT CONNECTED"
    external_ems_network: str = "NOT CONNECTED"
    hardware_medical_devices: str = "NOT CONNECTED"
    delivery_channel: str = "INTERNAL_HOSPITAL_QUEUE"


# ---------------------------------------------------------------------------
# 1. Field Triage & Reassessment Schemas
# ---------------------------------------------------------------------------


class FieldTriageRecordOut(BaseModel):
    """Immutable triage & reassessment snapshot."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    field_assessment_id: uuid.UUID
    revision_number: int
    esi_level: int
    airway_status: str
    breathing_status: str
    circulation_status: str
    consciousness_avpu: str
    bleeding_trauma: str
    gcs_score: int | None = None
    pain_score: int | None = None
    triage_rationale: str
    is_reassessment: bool
    vital_observation_id: uuid.UUID | None = None
    assessed_by_user_id: uuid.UUID
    assessed_by_name: str | None = None
    assessed_at: datetime


class FieldTriageReassessIn(BaseModel):
    """Payload to record a structured triage reassessment preserving prior history."""

    model_config = ConfigDict(extra="forbid")

    esi_level: int = Field(ge=1, le=5)
    airway_status: AirwayStatus
    breathing_status: BreathingStatus
    circulation_status: CirculationStatus
    consciousness_avpu: ConsciousnessAvpu
    bleeding_trauma: BleedingTrauma
    gcs_score: int | None = Field(default=None, ge=3, le=15)
    pain_score: int | None = Field(default=None, ge=0, le=10)
    triage_rationale: str = Field(min_length=5, max_length=2000)
    vital_observation_id: uuid.UUID | None = None


# ---------------------------------------------------------------------------
# 2. Field Assessment Schemas
# ---------------------------------------------------------------------------


class FieldAssessmentCreateIn(BaseModel):
    """Payload to initiate a persisted field emergency assessment (DRAFT)."""

    model_config = ConfigDict(extra="forbid")

    incident_reference: str | None = Field(default=None, min_length=3, max_length=64)
    patient_id: uuid.UUID | None = None
    unidentified_patient_label: str | None = Field(default=None, min_length=2, max_length=120)
    break_glass_grant_id: uuid.UUID | None = None
    destination_hospital_id: uuid.UUID | None = None
    ambulance_service_id: uuid.UUID | None = None
    incident_location: str | None = Field(default=None, max_length=300)
    presenting_complaint: str | None = Field(default=None, max_length=500)

    airway_status: AirwayStatus = "PATENT"
    breathing_status: BreathingStatus = "NORMAL"
    circulation_status: CirculationStatus = "NORMAL_PULSE"
    consciousness_avpu: ConsciousnessAvpu = "ALERT"
    bleeding_trauma: BleedingTrauma = "NONE"
    gcs_score: int | None = Field(default=None, ge=3, le=15)
    pain_score: int | None = Field(default=None, ge=0, le=10)
    esi_level: int = Field(default=3, ge=1, le=5)
    triage_rationale: str | None = Field(default=None, max_length=2000)

    allergies_summary: str | None = Field(default=None, max_length=2000)
    relevant_history_summary: str | None = Field(default=None, max_length=3000)
    interventions_summary: str | None = Field(default=None, max_length=3000)
    clinical_notes: str | None = Field(default=None, max_length=3000)

    @model_validator(mode="after")
    def validate_patient_or_label(self) -> "FieldAssessmentCreateIn":
        if self.patient_id is None and not (self.unidentified_patient_label and self.unidentified_patient_label.strip()):
            raise ValueError("Either patient_id or unidentified_patient_label must be provided")
        return self


class FieldAssessmentUpdateIn(BaseModel):
    """Payload to update a DRAFT field emergency assessment."""

    model_config = ConfigDict(extra="forbid")

    patient_id: uuid.UUID | None = None
    unidentified_patient_label: str | None = Field(default=None, min_length=2, max_length=120)
    break_glass_grant_id: uuid.UUID | None = None
    destination_hospital_id: uuid.UUID | None = None
    ambulance_service_id: uuid.UUID | None = None
    incident_location: str | None = Field(default=None, max_length=300)
    presenting_complaint: str | None = Field(default=None, max_length=500)

    airway_status: AirwayStatus | None = None
    breathing_status: BreathingStatus | None = None
    circulation_status: CirculationStatus | None = None
    consciousness_avpu: ConsciousnessAvpu | None = None
    bleeding_trauma: BleedingTrauma | None = None
    gcs_score: int | None = Field(default=None, ge=3, le=15)
    pain_score: int | None = Field(default=None, ge=0, le=10)
    esi_level: int | None = Field(default=None, ge=1, le=5)
    triage_rationale: str | None = Field(default=None, max_length=2000)

    allergies_summary: str | None = Field(default=None, max_length=2000)
    relevant_history_summary: str | None = Field(default=None, max_length=3000)
    interventions_summary: str | None = Field(default=None, max_length=3000)
    clinical_notes: str | None = Field(default=None, max_length=3000)


class FieldVitalsRecordIn(BaseModel):
    """Payload to record field physiological vitals linked to a field assessment (reuses PatientVital)."""

    model_config = ConfigDict(extra="forbid")

    recorded_at: datetime | None = None
    source: Literal["MANUAL", "DEVICE", "IMPORT"] = "MANUAL"
    temperature_c: float | None = None
    heart_rate_bpm: int | None = None
    respiratory_rate_bpm: int | None = None
    systolic_bp_mmhg: int | None = None
    diastolic_bp_mmhg: int | None = None
    spo2_percent: float | None = None
    blood_glucose_mg_dl: float | None = None
    notes: str | None = Field(default=None, max_length=2000)


class FieldVitalsEntryOut(BaseModel):
    """Serialized PatientVital entry enriched with deterministic threshold alerts."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    recorded_at: datetime
    recorded_by_user_id: uuid.UUID | None = None
    hospital_id: uuid.UUID | None = None
    encounter_id: uuid.UUID | None = None
    source: str
    temperature: float | None = None
    heart_rate: int | None = None
    respiratory_rate: int | None = None
    systolic_bp: int | None = None
    diastolic_bp: int | None = None
    spo2: float | None = None
    blood_glucose: float | None = None
    notes: str | None = None
    is_critical: bool = False
    critical_flags: list[str] = Field(default_factory=list)


class FieldVitalsWithAlertsOut(BaseModel):
    """Response for field vitals recording & history backed by Task 21 patient_vitals."""

    assessment_id: uuid.UUID
    patient_id: uuid.UUID
    total_records: int
    device_integration_status: str = "Not Connected"
    latest: FieldVitalsEntryOut | None = None
    items: list[FieldVitalsEntryOut] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 3. Hospital SBAR Handover Schemas
# ---------------------------------------------------------------------------


class HandoverEventOut(BaseModel):
    """Immutable handover timeline transition event."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    handover_id: uuid.UUID
    event_type: str
    from_status: str | None = None
    to_status: str
    actor_user_id: uuid.UUID
    actor_name: str | None = None
    notes: str | None = None
    occurred_at: datetime


class HandoverCreateIn(BaseModel):
    """Payload to create an SBAR hospital handover draft."""

    model_config = ConfigDict(extra="forbid")

    field_assessment_id: uuid.UUID
    receiving_hospital_id: uuid.UUID
    situation: str = Field(min_length=5, max_length=3000)
    background: str = Field(min_length=5, max_length=3000)
    assessment: str = Field(min_length=5, max_length=3000)
    recommendation: str = Field(min_length=5, max_length=3000)
    receiving_clinician_name: str | None = Field(default=None, max_length=150)


class HandoverUpdateIn(BaseModel):
    """Payload to update a DRAFT SBAR hospital handover."""

    model_config = ConfigDict(extra="forbid")

    receiving_hospital_id: uuid.UUID | None = None
    situation: str | None = Field(default=None, min_length=5, max_length=3000)
    background: str | None = Field(default=None, min_length=5, max_length=3000)
    assessment: str | None = Field(default=None, min_length=5, max_length=3000)
    recommendation: str | None = Field(default=None, min_length=5, max_length=3000)
    receiving_clinician_name: str | None = Field(default=None, max_length=150)


class HandoverAcknowledgeIn(BaseModel):
    """Payload for authorized receiving hospital staff to acknowledge an ED handover."""

    model_config = ConfigDict(extra="forbid")

    receiving_clinician_name: str | None = Field(default=None, max_length=150)
    acknowledgement_notes: str | None = Field(default=None, max_length=2000)


class HandoverRejectIn(BaseModel):
    """Payload for authorized receiving hospital staff to reject / request clarification."""

    model_config = ConfigDict(extra="forbid")

    rejection_reason: str = Field(min_length=5, max_length=2000)


class HospitalHandoverOut(BaseModel):
    """Serialized SBAR handover record with status history and integration notices."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    handover_reference: str
    field_assessment_id: uuid.UUID
    incident_reference: str | None = None
    patient_id: uuid.UUID | None = None
    patient_name: str | None = None
    unidentified_patient_label: str | None = None
    receiving_hospital_id: uuid.UUID
    receiving_hospital_name: str | None = None
    created_by_user_id: uuid.UUID
    created_by_name: str | None = None
    status: HandoverStatus
    esi_level_at_handover: int
    situation: str
    background: str
    assessment: str
    recommendation: str
    receiving_clinician_name: str | None = None
    submitted_at: datetime | None = None
    submitted_by_user_id: uuid.UUID | None = None
    acknowledged_at: datetime | None = None
    acknowledged_by_user_id: uuid.UUID | None = None
    acknowledged_by_name: str | None = None
    acknowledgement_notes: str | None = None
    rejected_at: datetime | None = None
    rejected_by_user_id: uuid.UUID | None = None
    rejected_by_name: str | None = None
    rejection_reason: str | None = None
    medical_record_id: uuid.UUID | None = None
    delivery_channel: str = "INTERNAL_HOSPITAL_QUEUE"
    external_dispatch_status: str = "NOT CONNECTED"
    events: list[HandoverEventOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class FieldAssessmentOut(BaseModel):
    """Full persisted field assessment with triage history, vitals summary, and handovers."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_reference: str
    patient_id: uuid.UUID | None = None
    patient_name: str | None = None
    unidentified_patient_label: str | None = None
    break_glass_grant_id: uuid.UUID | None = None
    destination_hospital_id: uuid.UUID | None = None
    destination_hospital_name: str | None = None
    ambulance_service_id: uuid.UUID | None = None
    created_by_user_id: uuid.UUID
    created_by_name: str | None = None
    updated_by_user_id: uuid.UUID | None = None
    submitted_by_user_id: uuid.UUID | None = None
    status: AssessmentStatus
    submitted_at: datetime | None = None
    incident_location: str | None = None
    presenting_complaint: str | None = None
    airway_status: str
    breathing_status: str
    circulation_status: str
    consciousness_avpu: str
    bleeding_trauma: str
    gcs_score: int | None = None
    pain_score: int | None = None
    esi_level: int
    triage_rationale: str | None = None
    allergies_summary: str | None = None
    relevant_history_summary: str | None = None
    interventions_summary: str | None = None
    clinical_notes: str | None = None
    latest_triage_at: datetime | None = None
    latest_triage_by_user_id: uuid.UUID | None = None
    latest_triage_by_name: str | None = None
    medical_record_id: uuid.UUID | None = None
    triage_records: list[FieldTriageRecordOut] = Field(default_factory=list)
    vitals: list[FieldVitalsEntryOut] = Field(default_factory=list)
    handovers: list[HospitalHandoverOut] = Field(default_factory=list)
    boundaries: ExternalBoundaryNoticesOut = Field(default_factory=ExternalBoundaryNoticesOut)
    created_at: datetime
    updated_at: datetime


class PatientEmergencyFieldSummaryOut(BaseModel):
    """Authorized view of submitted emergency field assessments and handovers for a patient."""

    patient_id: uuid.UUID
    assessments: list[FieldAssessmentOut] = Field(default_factory=list)
    handovers: list[HospitalHandoverOut] = Field(default_factory=list)
    boundaries: ExternalBoundaryNoticesOut = Field(default_factory=ExternalBoundaryNoticesOut)
