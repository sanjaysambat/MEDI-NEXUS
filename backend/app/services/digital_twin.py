import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import Forbidden, NotFound
from app.models.clinical import LabOrder, LabResult, MedicalRecord
from app.models.digital_twin import DigitalTwinScenarioRun, DigitalTwinSnapshot, DigitalTwinStatus
from app.models.profiles import PatientProfile
from app.models.user import Role, User
from app.services.analytics import AnalyticsService
from app.services.audit import AuditService
from app.services.medical_ai import MedicalAIService


class DigitalTwinService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _authorize_patient(self, user: User, patient_user_id: uuid.UUID) -> None:
        if user.role == Role.PATIENT:
            if patient_user_id != user.id:
                raise Forbidden("You can only view your own digital twin.")
            return
        if user.role == Role.DOCTOR:
            if not await MedicalAIService(self.db)._doctor_can_access(user, patient_user_id):
                raise Forbidden("A verified doctor with an active appointment and patient consent is required.")
            return
        if user.role != Role.SYSTEM_ADMIN:
            raise Forbidden("Your role cannot access patient digital twins.")

    async def _resolve_patient(
        self, user: User, patient_id: uuid.UUID | None = None
    ) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
        if patient_id is not None:
            profile = await self.db.scalar(select(PatientProfile).where(PatientProfile.id == patient_id).limit(1))
            if profile is None:
                raise NotFound("Patient")
            await self._authorize_patient(user, profile.user_id)
            return profile.id, profile.id, profile.user_id

        if user.role != Role.PATIENT:
            raise Forbidden("Only patients can access their own digital twin.")

        profile = await self.db.scalar(select(PatientProfile).where(PatientProfile.user_id == user.id).limit(1))
        if profile is None:
            raise NotFound("Patient profile")
        return profile.id, profile.id, user.id

    def _derive_status(self, analytics_summary: dict) -> str:
        latest_risks = analytics_summary.get("latest_risk_scores") or []
        if not latest_risks:
            activity = analytics_summary.get("activity_summary") or {}
            has_evidence = any(
                activity.get(key, 0)
                for key in (
                    "total_records",
                    "total_appointments",
                    "total_lab_orders",
                    "total_lab_results",
                    "total_prescriptions",
                    "total_telemedicine_sessions",
                )
            )
            if has_evidence:
                return DigitalTwinStatus.MONITORING.value
            return DigitalTwinStatus.INSUFFICIENT_DATA.value
        worst = max((item.get("risk_category") for item in latest_risks), key=lambda v: {"LOW": 1, "MODERATE": 2, "HIGH": 3}.get(v, 0))
        if worst == "HIGH":
            return DigitalTwinStatus.AT_RISK.value
        if worst == "MODERATE":
            return DigitalTwinStatus.MONITORING.value
        return DigitalTwinStatus.HEALTHY.value

    def _build_agent_summary(self, risk_summary: list[dict]) -> list[dict]:
        worst = "LOW"
        if risk_summary:
            categories = [item.get("risk_category") for item in risk_summary if item.get("risk_category")]
            if categories:
                worst = max(categories, key=lambda v: {"LOW": 1, "MODERATE": 2, "HIGH": 3}.get(v, 0))
        return [
            {
                "name": "DATA_INTEGRITY_AGENT",
                "status": "ACTIVE",
                "summary": "Read-only evidence gathering across health records, labs, and follow-up events.",
            },
            {
                "name": "RISK_SIGNAL_AGENT",
                "status": "ACTIVE",
                "summary": f"Current risk posture is {worst}; outputs are statistical and require clinician review.",
            },
            {
                "name": "CARE_COORDINATION_AGENT",
                "status": "ACTIVE",
                "summary": "Care plans are simulated and never written back to live records.",
            },
            {
                "name": "SAFETY_GUARD_AGENT",
                "status": "ACTIVE",
                "summary": "No diagnosis, prescription, or treatment under autonomous control.",
            },
            {
                "name": "HUMAN_REVIEW_AGENT",
                "status": "PENDING",
                "summary": "A clinician must review all recommendations before any care decision.",
            },
        ]

    async def patient_summary(self, user: User, patient_id: uuid.UUID | None = None) -> dict:
        patient_record_id, patient_profile_id, patient_user_id = await self._resolve_patient(user, patient_id)
        analytics_patient_id = patient_profile_id or patient_record_id
        analytics = await AnalyticsService(self.db).get_patient_summary(analytics_patient_id, patient_user_id)

        records = await self.db.scalar(select(func.count()).select_from(MedicalRecord).where(MedicalRecord.patient_id == patient_record_id))
        lab_orders = await self.db.scalar(select(func.count()).select_from(LabOrder).where(LabOrder.patient_id == patient_record_id))
        lab_results = await self.db.scalar(select(func.count()).select_from(LabResult).join(LabOrder, LabResult.lab_order_id == LabOrder.id).where(LabOrder.patient_id == patient_record_id))

        risk_summary = analytics.get("latest_risk_scores") or []
        activity_summary = {
            "total_records": int(records or 0),
            "total_appointments": analytics.get("activity_summary", {}).get("total_appointments", 0),
            "total_lab_orders": int(lab_orders or 0),
            "total_lab_results": int(lab_results or 0),
            "total_prescriptions": analytics.get("activity_summary", {}).get("total_prescriptions", 0),
            "total_telemedicine_sessions": analytics.get("activity_summary", {}).get("total_telemedicine_sessions", 0),
        }
        analytics["activity_summary"] = activity_summary

        has_evidence = any(activity_summary.values())
        if risk_summary:
            status = self._derive_status({"latest_risk_scores": risk_summary, "activity_summary": activity_summary})
        elif has_evidence:
            status = DigitalTwinStatus.MONITORING.value
        else:
            status = DigitalTwinStatus.INSUFFICIENT_DATA.value
        snapshot = {
            "patientId": str(patient_profile_id or patient_record_id),
            "userId": str(patient_user_id),
            "status": status,
            "decisionSupportOnly": True,
            "disclaimer": "This digital twin is a read-only computational representation of available healthcare information. It is not a diagnosis, treatment recommendation, or prescription.",
            "evidenceSources": {
                "records": int(records or 0),
                "labOrders": int(lab_orders or 0),
                "labResults": int(lab_results or 0),
                "appointments": analytics.get("activity_summary", {}).get("total_appointments", 0),
                "prescriptions": analytics.get("activity_summary", {}).get("total_prescriptions", 0),
            },
            "riskSummary": risk_summary,
            "agents": self._build_agent_summary(risk_summary),
            "worldModel": {
                "careTrajectory": "STABLE" if status == DigitalTwinStatus.HEALTHY.value else "MONITORING",
                "confidence": "LOW" if status == DigitalTwinStatus.INSUFFICIENT_DATA.value else "MEDIUM",
                "safetyGate": "READ_ONLY",
            },
        }

        await AuditService(self.db).log(
            user.id,
            "DIGITAL_TWIN_SUMMARY_VIEWED",
            "digital_twin",
            str(patient_profile_id or patient_record_id),
        )
        await self.db.merge(
            DigitalTwinSnapshot(
                user_id=user.id,
                patient_id=patient_profile_id,
                status=status,
                summary_json=snapshot,
                evidence_json=snapshot["evidenceSources"],
                world_model_json=snapshot["worldModel"],
                notes="Patient digital twin snapshot generated from authorized record-derived evidence.",
            )
        )
        await self.db.commit()
        return snapshot

    async def simulate_scenarios(self, user: User, patient_id: uuid.UUID | None = None, scenario: str = "FOLLOW_UP") -> dict:
        patient_record_id, patient_profile_id, patient_user_id = await self._resolve_patient(user, patient_id)
        analytics_patient_id = patient_profile_id or patient_record_id
        analytics = await AnalyticsService(self.db).get_patient_summary(analytics_patient_id, patient_user_id)
        risk_summary = analytics.get("latest_risk_scores") or []
        risk_level = "INSUFFICIENT_DATA"
        if risk_summary:
            categories = [
                item.get("risk_category")
                for item in risk_summary
                if item.get("risk_category") in {"LOW", "MODERATE", "HIGH"}
            ]
            if categories:
                risk_level = max(categories, key=lambda v: {"LOW": 1, "MODERATE": 2, "HIGH": 3}.get(v, 0))

        scenario_name = (scenario or "FOLLOW_UP").upper()
        scenario_entries = [
            {
                "name": scenario_name,
                "description": (
                    "A workflow simulation only; no clinical outcome is estimated."
                    if risk_level == "INSUFFICIENT_DATA"
                    else "A simulated care coordination workflow using recorded risk signals; no clinical outcome is estimated."
                ),
                "alertLevel": risk_level,
                "safetyGuard": "READ_ONLY",
                "requiresClinicalReview": True,
                "simulationOnly": True,
            }
        ]
        if scenario_name == "FOLLOW_UP":
            scenario_entries[0]["description"] = (
                "Routine follow-up workflow simulation; no clinical outcome is estimated."
                if risk_level == "INSUFFICIENT_DATA"
                else "Routine follow-up workflow simulation based on recorded risk signals; no clinical outcome is estimated."
            )
        elif scenario_name == "ESCALATION":
            scenario_entries[0]["description"] = (
                "Clinician-review workflow simulation only; no risk pattern can be assessed from available data."
                if risk_level == "INSUFFICIENT_DATA"
                else "Clinician-review workflow simulation; recorded risk signals are not a diagnosis and do not trigger treatment."
            )

        outcome = {
            "simulationOnly": True,
            "patientId": str(patient_profile_id or patient_record_id),
            "scenarios": scenario_entries,
            "disclaimer": "This scenario simulation is for decision support only. It does not diagnose disease, prescribe therapy, or alter patient records.",
        }

        await AuditService(self.db).log(
            user.id,
            "DIGITAL_TWIN_SCENARIO_SIMULATED",
            "digital_twin",
            str(patient_profile_id or patient_record_id),
            {"scenario": scenario_name},
        )
        await self.db.merge(
            DigitalTwinScenarioRun(
                user_id=user.id,
                patient_id=patient_profile_id,
                scenario_name=scenario_name,
                scenario_input_json={"scenario": scenario_name},
                outcome_json=outcome,
                safety_status="READ_ONLY",
                notes="Scenario model executed in a safe, read-only sandbox.",
            )
        )
        await self.db.commit()
        return outcome
