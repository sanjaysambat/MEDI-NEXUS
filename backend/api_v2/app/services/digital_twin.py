"""MediNexus AI API v2 - Read-Only Patient Digital Twin Service.

Synthesizes patient digital twin summaries and workflow simulations strictly
from existing persisted MediNexus database tables via AnalyticsService and
database-side evidence counts. Performs zero database writes, zero schema
changes, and zero clinical telemetry fabrication.
"""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.diagnostic_order import DiagnosticOrder
from app.models.diagnostic_report import LabResult
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.schemas.digital_twin import (
    DigitalTwinAgentOut,
    DigitalTwinRiskSummaryItemOut,
    DigitalTwinScenarioItemOut,
    DigitalTwinScenarioPayload,
    DigitalTwinStatusType,
    DigitalTwinSummaryPayload,
    DigitalTwinWorldModelOut,
)
from app.services.analytics import AnalyticsService

DIGITAL_TWIN_DISCLAIMER = (
    "This digital twin is a read-only computational summary of existing "
    "healthcare records in MediNexus AI. It is not a medical diagnosis, "
    "treatment recommendation, or automated prescription."
)

SCENARIO_DISCLAIMER = (
    "This scenario simulation is for workflow decision support only. It does "
    "not diagnose disease, predict health outcomes, prescribe therapy, or alter "
    "persisted patient records."
)


class DigitalTwinService:
    """Read-only patient digital twin aggregation and workflow simulation service."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    def _derive_status(
        self,
        risk_summary: list[DigitalTwinRiskSummaryItemOut],
        evidence_sources: dict[str, int],
    ) -> DigitalTwinStatusType:
        """Deterministically derive status strictly from persisted risk scores or evidence."""
        if not risk_summary:
            if any(count > 0 for count in evidence_sources.values()):
                return "MONITORING"
            return "INSUFFICIENT_DATA"

        weights = {"LOW": 1, "MODERATE": 2, "HIGH": 3}
        worst = max(
            (item.risk_category for item in risk_summary),
            key=lambda cat: weights.get(cat, 0),
        )
        if worst == "HIGH":
            return "AT_RISK"
        if worst == "MODERATE":
            return "MONITORING"
        if worst == "LOW":
            return "HEALTHY"
        return "MONITORING" if any(count > 0 for count in evidence_sources.values()) else "INSUFFICIENT_DATA"

    def _build_agents(self, risk_level: str) -> list[DigitalTwinAgentOut]:
        """Return deterministic read-only safety advisor statuses."""
        return [
            DigitalTwinAgentOut(
                name="DATA_INTEGRITY_AGENT",
                status="ACTIVE",
                summary="Read-only evidence aggregation across persisted clinical records, orders, and visits.",
            ),
            DigitalTwinAgentOut(
                name="RISK_SIGNAL_AGENT",
                status="ACTIVE",
                summary=(
                    f"Latest recorded risk signal classification is {risk_level}; requires licensed clinician review."
                    if risk_level != "INSUFFICIENT_DATA"
                    else "No stored statistical risk scores exist yet for this patient."
                ),
            ),
            DigitalTwinAgentOut(
                name="CARE_COORDINATION_AGENT",
                status="ACTIVE",
                summary="Workflow coordination view is read-only and never modifies live clinical records.",
            ),
            DigitalTwinAgentOut(
                name="SAFETY_GUARD_AGENT",
                status="ACTIVE",
                summary="Autonomous diagnosis, prescribing, and clinical intervention remain disabled.",
            ),
            DigitalTwinAgentOut(
                name="HUMAN_REVIEW_AGENT",
                status="PENDING",
                summary="A licensed practitioner must review all findings before any care decision.",
            ),
        ]

    async def _collect_patient_context(
        self, user: User
    ) -> tuple[str, dict[str, int], list[DigitalTwinRiskSummaryItemOut]]:
        """Gather real persisted evidence counts and stored risk signals for the patient user."""
        if user.effective_role != Role.PATIENT:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only patients may access their personal digital twin",
            )

        analytics_summary = await AnalyticsService(self.db).get_summary(user)
        patient = await self.db.scalar(
            select(PatientProfile).where(PatientProfile.user_id == user.id).limit(1)
        )

        patient_id_str = str(patient.id) if patient else str(user.id)

        verified_results_count = 0
        if patient is not None:
            lab_res_q = (
                select(func.count(LabResult.id))
                .join(DiagnosticOrder, DiagnosticOrder.id == LabResult.lab_order_id)
                .where(DiagnosticOrder.patient_id == patient.id)
            )
            verified_results_count = int((await self.db.execute(lab_res_q)).scalar() or 0)

        act = analytics_summary.activity_summary
        evidence_sources = {
            "records": int(act.total_medical_records or 0),
            "labOrders": int(act.total_lab_results or 0),
            "labResults": verified_results_count,
            "appointments": int(act.total_appointments or 0),
            "prescriptions": int(act.total_prescriptions or 0),
        }

        risk_summary = [
            DigitalTwinRiskSummaryItemOut(
                model_name=item.model_name,
                model_status=item.model_status,
                risk_category=item.risk_category,
                confidence=item.confidence,
                prediction_timestamp=item.prediction_timestamp,
            )
            for item in (analytics_summary.latest_risk_scores or [])
        ]

        return patient_id_str, evidence_sources, risk_summary

    async def get_patient_summary(self, user: User) -> DigitalTwinSummaryPayload:
        """Build read-only digital twin summary strictly from persisted database evidence."""
        patient_id_str, evidence_sources, risk_summary = await self._collect_patient_context(user)
        twin_status = self._derive_status(risk_summary, evidence_sources)

        worst_risk = "INSUFFICIENT_DATA"
        if risk_summary:
            weights = {"LOW": 1, "MODERATE": 2, "HIGH": 3}
            cats = [r.risk_category for r in risk_summary if r.risk_category in weights]
            if cats:
                worst_risk = max(cats, key=lambda c: weights[c])

        if twin_status == "INSUFFICIENT_DATA":
            trajectory = "INSUFFICIENT_DATA"
            confidence = "LOW"
        elif twin_status == "HEALTHY":
            trajectory = "STABLE"
            confidence = "MEDIUM"
        else:
            trajectory = "MONITORING"
            confidence = "MEDIUM"

        return DigitalTwinSummaryPayload(
            patientId=patient_id_str,
            userId=str(user.id),
            status=twin_status,
            decisionSupportOnly=True,
            disclaimer=DIGITAL_TWIN_DISCLAIMER,
            evidenceSources=evidence_sources,
            riskSummary=risk_summary,
            agents=self._build_agents(worst_risk),
            worldModel=DigitalTwinWorldModelOut(
                careTrajectory=trajectory,
                confidence=confidence,
                safetyGate="READ_ONLY",
            ),
        )

    async def simulate_scenarios(
        self,
        user: User,
        scenario: str = "FOLLOW_UP",
    ) -> DigitalTwinScenarioPayload:
        """Execute read-only care workflow simulation using persisted risk classification."""
        patient_id_str, _evidence_sources, risk_summary = await self._collect_patient_context(user)

        weights = {"LOW": 1, "MODERATE": 2, "HIGH": 3}
        risk_level = "INSUFFICIENT_DATA"
        if risk_summary:
            cats = [r.risk_category for r in risk_summary if r.risk_category in weights]
            if cats:
                risk_level = max(cats, key=lambda c: weights[c])

        scenario_name = scenario.upper()
        if scenario_name == "ESCALATION":
            description = (
                "Clinician-review escalation workflow simulation only; insufficient clinical risk records to assess escalation urgency."
                if risk_level == "INSUFFICIENT_DATA"
                else "Clinician-review escalation workflow simulation based on stored statistical flags; not a diagnosis and triggers no autonomous order."
            )
        else:
            description = (
                "Routine follow-up workflow simulation only; insufficient clinical evidence exists to estimate follow-up outcomes."
                if risk_level == "INSUFFICIENT_DATA"
                else "Routine follow-up workflow simulation grounded in existing record signals; requires clinician verification."
            )

        return DigitalTwinScenarioPayload(
            simulationOnly=True,
            patientId=patient_id_str,
            scenarios=[
                DigitalTwinScenarioItemOut(
                    name=scenario_name,
                    description=description,
                    alertLevel=risk_level,
                    safetyGuard="READ_ONLY",
                    requiresClinicalReview=True,
                    simulationOnly=True,
                )
            ],
            disclaimer=SCENARIO_DISCLAIMER,
        )
