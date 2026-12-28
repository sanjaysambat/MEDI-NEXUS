"""MediNexus AI API v2 - Analytics, Audit & Operational Intelligence Schemas.

Pydantic schemas for read-oriented operational intelligence, role-scoped metrics,
aggregate domain insights, audit activity, and system health status.
Strict validation enforced with extra="forbid" to prevent parameter injection.
"""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator


# ---------------------------------------------------------------------------
# Filter Models
# ---------------------------------------------------------------------------

class AnalyticsDateRangeFilter(BaseModel):
    """Safe date range filter parameters."""

    model_config = ConfigDict(extra="forbid")

    date_from: datetime | None = Field(default=None, description="Start date/time for metric aggregation")
    date_to: datetime | None = Field(default=None, description="End date/time for metric aggregation")

    @model_validator(mode="after")
    def validate_range(self) -> "AnalyticsDateRangeFilter":
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must be less than or equal to date_to")
        return self


# ---------------------------------------------------------------------------
# Sub-models & Summary Schemas
# ---------------------------------------------------------------------------

class ActivitySummary(BaseModel):
    """Activity counts for an authenticated patient or clinician."""

    model_config = ConfigDict(extra="forbid")

    total_appointments: int = Field(default=0, ge=0)
    total_prescriptions: int = Field(default=0, ge=0)
    total_lab_results: int = Field(default=0, ge=0)
    total_telemedicine_sessions: int = Field(default=0, ge=0)
    total_medical_records: int = Field(default=0, ge=0)
    total_notifications: int = Field(default=0, ge=0)
    unread_notifications: int = Field(default=0, ge=0)


class PatientRiskScoreSummary(BaseModel):
    """Statistical risk score summary."""

    model_config = ConfigDict(extra="forbid")

    model_name: str
    model_status: str
    risk_category: str
    confidence: float | None = None
    prediction_timestamp: datetime


class DataQualitySummary(BaseModel):
    """Data quality overview."""

    model_config = ConfigDict(extra="forbid")

    overall_score: float | None = None
    assessed_at: datetime | None = None


class AnalyticsSummaryResponse(BaseModel):
    """Role-scoped overview summary response."""

    model_config = ConfigDict(extra="forbid")

    role: str
    user_id: uuid.UUID
    patient_id: uuid.UUID | None = None
    activity_summary: ActivitySummary | None = None
    data_quality: DataQualitySummary | None = None
    latest_risk_scores: list[PatientRiskScoreSummary] = Field(default_factory=list)
    doctor_summary: dict[str, Any] | None = None
    hospital_summary: dict[str, Any] | None = None
    system_summary: dict[str, Any] | None = None
    disclaimer: str = Field(
        default="Decision support only. Not a clinical diagnosis.",
        description="Mandatory regulatory disclaimer",
    )


class DoctorAnalyticsOverview(BaseModel):
    """Doctor clinical overview matching frontend expectations."""

    model_config = ConfigDict(extra="forbid")

    total_patients: int = Field(default=0, ge=0)
    total_appointments: int = Field(default=0, ge=0)
    risk_summary: dict[str, int] = Field(default_factory=dict)
    active_alert_count: int = Field(default=0, ge=0)
    pending_reviews: int = Field(default=0, ge=0)
    total_prescriptions: int = Field(default=0, ge=0)
    total_telemedicine_sessions: int = Field(default=0, ge=0)
    disclaimer: str = Field(
        default="Aggregate statistics for decision support only.",
        description="Mandatory regulatory disclaimer",
    )


# ---------------------------------------------------------------------------
# Domain Aggregation Response Schemas
# ---------------------------------------------------------------------------

class AppointmentAnalyticsOut(BaseModel):
    """Appointment workflow aggregations."""

    model_config = ConfigDict(extra="forbid")

    total: int = Field(default=0, ge=0)
    pending: int = Field(default=0, ge=0)
    confirmed: int = Field(default=0, ge=0)
    completed: int = Field(default=0, ge=0)
    cancelled: int = Field(default=0, ge=0)
    telemedicine: int = Field(default=0, ge=0)
    in_person: int = Field(default=0, ge=0)
    by_status: dict[str, int] = Field(default_factory=dict)
    by_type: dict[str, int] = Field(default_factory=dict)
    date_from: datetime | None = None
    date_to: datetime | None = None


class TelemedicineAnalyticsOut(BaseModel):
    """Telemedicine consultation workflow aggregations."""

    model_config = ConfigDict(extra="forbid")

    total_sessions: int = Field(default=0, ge=0)
    completed_sessions: int = Field(default=0, ge=0)
    cancelled_sessions: int = Field(default=0, ge=0)
    in_progress_sessions: int = Field(default=0, ge=0)
    scheduled_sessions: int = Field(default=0, ge=0)
    average_duration_minutes: float = Field(default=0.0, ge=0.0)
    total_consultation_minutes: float = Field(default=0.0, ge=0.0)
    by_status: dict[str, int] = Field(default_factory=dict)
    date_from: datetime | None = None
    date_to: datetime | None = None


class PrescriptionAnalyticsOut(BaseModel):
    """Prescription workflow aggregations."""

    model_config = ConfigDict(extra="forbid")

    total_prescriptions: int = Field(default=0, ge=0)
    active: int = Field(default=0, ge=0)
    dispensed: int = Field(default=0, ge=0)
    cancelled: int = Field(default=0, ge=0)
    expired: int = Field(default=0, ge=0)
    by_status: dict[str, int] = Field(default_factory=dict)
    date_from: datetime | None = None
    date_to: datetime | None = None


class LaboratoryAnalyticsOut(BaseModel):
    """Laboratory & diagnostic order/report aggregations."""

    model_config = ConfigDict(extra="forbid")

    orders_total: int = Field(default=0, ge=0)
    orders_by_status: dict[str, int] = Field(default_factory=dict)
    reports_total: int = Field(default=0, ge=0)
    reports_by_status: dict[str, int] = Field(default_factory=dict)
    date_from: datetime | None = None
    date_to: datetime | None = None


class EHRAnalyticsOut(BaseModel):
    """EHR record and report aggregations."""

    model_config = ConfigDict(extra="forbid")

    total_records: int = Field(default=0, ge=0)
    records_by_type: dict[str, int] = Field(default_factory=dict)
    total_reports: int = Field(default=0, ge=0)
    reports_by_status: dict[str, int] = Field(default_factory=dict)
    date_from: datetime | None = None
    date_to: datetime | None = None


class ClinicalAIAnalyticsOut(BaseModel):
    """Clinical AI and decision support alerts aggregations."""

    model_config = ConfigDict(extra="forbid")

    total_alerts: int = Field(default=0, ge=0)
    active_alerts: int = Field(default=0, ge=0)
    acknowledged_alerts: int = Field(default=0, ge=0)
    resolved_alerts: int = Field(default=0, ge=0)
    alerts_by_category: dict[str, int] = Field(default_factory=dict)
    alerts_by_severity: dict[str, int] = Field(default_factory=dict)
    high_priority_alerts: int = Field(default=0, ge=0)
    disclaimer: str = Field(
        default="Clinical AI metrics are descriptive decision support indicators only — not diagnoses.",
        description="Mandatory regulatory disclaimer",
    )
    date_from: datetime | None = None
    date_to: datetime | None = None


class InsuranceAnalyticsOut(BaseModel):
    """Insurance claims and prior-authorization aggregations."""

    model_config = ConfigDict(extra="forbid")

    total_claims: int = Field(default=0, ge=0)
    claims_by_status: dict[str, int] = Field(default_factory=dict)
    total_claimed_amount: float = Field(default=0.0, ge=0.0)
    pre_authorizations_total: int = Field(default=0, ge=0)
    pre_authorizations_by_status: dict[str, int] = Field(default_factory=dict)
    date_from: datetime | None = None
    date_to: datetime | None = None


class EmergencyAnalyticsOut(BaseModel):
    """Emergency resources and critical care coordination aggregations."""

    model_config = ConfigDict(extra="forbid")

    emergency_info_records: int = Field(default=0, ge=0)
    active_access_grants: int = Field(default=0, ge=0)
    expired_access_grants: int = Field(default=0, ge=0)
    total_ambulances: int = Field(default=0, ge=0)
    available_ambulances: int = Field(default=0, ge=0)
    total_blood_banks: int = Field(default=0, ge=0)
    blood_units_available: int = Field(default=0, ge=0)
    disclaimer: str = Field(
        default="Emergency statistics reflect recorded registry counts; real-time CAD and GPS telemetry are deferred.",
        description="Mandatory disclaimer distinguishing persisted registry data from real-time dispatch",
    )
    date_from: datetime | None = None
    date_to: datetime | None = None


class NotificationAnalyticsOut(BaseModel):
    """Notification and communication channel delivery aggregations."""

    model_config = ConfigDict(extra="forbid")

    total_notifications: int = Field(default=0, ge=0)
    unread_notifications: int = Field(default=0, ge=0)
    read_notifications: int = Field(default=0, ge=0)
    notifications_by_type: dict[str, int] = Field(default_factory=dict)
    notifications_by_channel: dict[str, int] = Field(default_factory=dict)
    delivery_disposition: dict[str, str] = Field(
        default_factory=lambda: {
            "IN_APP": "DELIVERED",
            "EMAIL": "DEFERRED",
            "SMS": "DEFERRED",
            "PUSH": "DEFERRED",
        },
        description="Truth in delivery status: in-app notifications are stored; external transports are deferred",
    )
    date_from: datetime | None = None
    date_to: datetime | None = None


# ---------------------------------------------------------------------------
# Audit Analytics Schemas
# ---------------------------------------------------------------------------

class AuditLogItemOut(BaseModel):
    """Non-PHI safe audit log entry."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    action: str
    entity_type: str
    entity_id: str | None = None
    user_id: uuid.UUID | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    created_at: datetime


class AuditAnalyticsResponse(BaseModel):
    """Paginated audit trail response."""

    model_config = ConfigDict(extra="forbid")

    items: list[AuditLogItemOut]
    total: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


# ---------------------------------------------------------------------------
# System Health & Timeline Schemas
# ---------------------------------------------------------------------------

class SystemHealthOut(BaseModel):
    """Operational health status without credential or connection string leakage."""

    model_config = ConfigDict(extra="forbid")

    status: str = Field(default="HEALTHY")
    api_version: str = Field(default="v2")
    database_connected: bool = True
    migration_baseline: str = Field(default="0011_reference_catalogs_and_provenance")
    subsystems: dict[str, str] = Field(default_factory=dict)
    checked_at: datetime


class TimelineEventOut(BaseModel):
    """Chronological health timeline event."""

    model_config = ConfigDict(extra="forbid")

    id: str
    event_type: str
    event_date: datetime
    title: str
    description: str | None = None
    source_table: str
    source_id: str


class TimelineResponse(BaseModel):
    """Paginated timeline response."""

    model_config = ConfigDict(extra="forbid")

    events: list[TimelineEventOut]
    total: int = Field(default=0, ge=0)
    page: int = Field(default=1, ge=1)
    limit: int = Field(default=20, ge=1, le=100)
