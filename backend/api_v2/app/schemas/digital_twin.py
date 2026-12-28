"""MediNexus AI API v2 - Read-Only Patient Digital Twin Schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


DigitalTwinStatusType = Literal["HEALTHY", "MONITORING", "AT_RISK", "INSUFFICIENT_DATA"]


class DigitalTwinAgentOut(BaseModel):
    """Computational read-only advisor status entry."""

    name: str
    status: str
    summary: str


class DigitalTwinWorldModelOut(BaseModel):
    """High-level read-only care trajectory state."""

    careTrajectory: str
    confidence: str
    safetyGate: str = "READ_ONLY"


class DigitalTwinRiskSummaryItemOut(BaseModel):
    """Serialized persisted statistical risk record for digital twin views."""

    model_name: str
    model_status: str
    risk_category: str
    confidence: float | None = None
    prediction_timestamp: datetime


class DigitalTwinSummaryPayload(BaseModel):
    """Core read-only summary payload derived strictly from persisted clinical tables."""

    patientId: str
    userId: str
    status: DigitalTwinStatusType
    decisionSupportOnly: bool = True
    disclaimer: str
    evidenceSources: dict[str, int]
    riskSummary: list[DigitalTwinRiskSummaryItemOut]
    agents: list[DigitalTwinAgentOut]
    worldModel: DigitalTwinWorldModelOut


class DigitalTwinSummaryEnvelope(BaseModel):
    """Response envelope matching frontend digitalTwinService contract."""

    success: bool = True
    data: DigitalTwinSummaryPayload


class DigitalTwinScenarioRequest(BaseModel):
    """Request body for safe read-only care workflow simulation."""

    scenario: Literal["FOLLOW_UP", "ESCALATION"] = Field(
        default="FOLLOW_UP",
        description="Read-only workflow simulation type: FOLLOW_UP or ESCALATION",
    )


class DigitalTwinScenarioItemOut(BaseModel):
    """Individual read-only scenario descriptor."""

    name: str
    description: str
    alertLevel: str
    safetyGuard: str = "READ_ONLY"
    requiresClinicalReview: bool = True
    simulationOnly: bool = True


class DigitalTwinScenarioPayload(BaseModel):
    """Read-only simulation output envelope payload."""

    simulationOnly: bool = True
    patientId: str
    scenarios: list[DigitalTwinScenarioItemOut]
    disclaimer: str


class DigitalTwinScenarioEnvelope(BaseModel):
    """Response envelope matching frontend digitalTwinService.simulate contract."""

    success: bool = True
    data: DigitalTwinScenarioPayload
