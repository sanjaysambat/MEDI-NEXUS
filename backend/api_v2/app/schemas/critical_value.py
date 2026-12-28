"""MediNexus AI API v2 - Laboratory Critical Value Escalation Schemas."""

from datetime import datetime
from enum import Enum
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CriticalAlertStatus(str, Enum):
    OPEN = "OPEN"
    NOTIFIED = "NOTIFIED"
    ESCALATED = "ESCALATED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"


class CriticalThresholdCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lab_test_id: uuid.UUID | None = None
    test_code: str | None = Field(default=None, max_length=64)
    parameter_name: str = Field(..., min_length=2, max_length=150)
    unit: str = Field(..., min_length=1, max_length=40)
    critical_low: float | None = None
    critical_high: float | None = None
    critical_qualitative_values: list[str] | None = None
    reference_standard: str = Field(..., min_length=4, max_length=200)
    escalation_sla_minutes: int = Field(default=15, ge=1, le=240)

    @model_validator(mode="after")
    def _validate_bounds(self) -> "CriticalThresholdCreate":
        if (
            self.critical_low is None
            and self.critical_high is None
            and not (self.critical_qualitative_values and len(self.critical_qualitative_values) > 0)
        ):
            raise ValueError(
                "At least one of critical_low, critical_high, or critical_qualitative_values must be configured"
            )
        if (
            self.critical_low is not None
            and self.critical_high is not None
            and self.critical_low >= self.critical_high
        ):
            raise ValueError("critical_low must be strictly less than critical_high")
        return self


class CriticalThresholdOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lab_test_id: uuid.UUID | None = None
    test_code: str | None = None
    parameter_name: str
    unit: str
    critical_low: float | None = None
    critical_high: float | None = None
    critical_qualitative_values: list[str] | None = None
    reference_standard: str
    escalation_sla_minutes: int
    is_active: bool
    validated_by_user_id: uuid.UUID | None = None
    validated_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class CriticalAlertAcknowledgeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    acknowledgement_notes: str = Field(..., min_length=5, max_length=2000)


class CriticalAlertResolveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resolution_evidence: str = Field(..., min_length=10, max_length=4000)


class CriticalAlertEscalateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    escalation_reason: str = Field(..., min_length=5, max_length=1000)


class LabCriticalAlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lab_order_id: uuid.UUID
    lab_result_id: uuid.UUID
    threshold_id: uuid.UUID | None = None
    patient_id: uuid.UUID
    responsible_doctor_id: uuid.UUID | None = None
    hospital_id: uuid.UUID | None = None
    clinical_alert_id: uuid.UUID | None = None
    parameter_name: str
    observed_value: str
    unit: str | None = None
    trigger_direction: str
    severity: str
    status: str
    escalation_level: int
    notification_attempts: int
    notification_delivery_status: str
    last_notification_error: str | None = None
    next_retry_at: datetime | None = None
    detected_at: datetime
    notified_at: datetime | None = None
    escalated_at: datetime | None = None
    acknowledged_by_user_id: uuid.UUID | None = None
    acknowledged_at: datetime | None = None
    acknowledgement_notes: str | None = None
    resolved_by_user_id: uuid.UUID | None = None
    resolved_at: datetime | None = None
    resolution_evidence: str | None = None
    escalation_history: list[dict] | None = None
    created_at: datetime
    updated_at: datetime
