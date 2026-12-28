"""MediNexus AI API v2 - Interoperability & External Data Exchange Service.

Provides consent-aware, FHIR R4-compatible healthcare data exchange,
patient bundle compilation, structural resource validation, and ABDM-ready abstraction layers.
Reuses existing PostgreSQL models read-only with zero schema changes.
"""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.appointment import Appointment, AppointmentStatus
from app.models.audit import AuditLog
from app.models.consent import Consent
from app.models.core_clinical import ClinicalCarePlan
from app.models.diagnostic_report import LabResult, MedicalReport
from app.models.doctor import DoctorProfile
from app.models.hospital import Hospital
from app.models.inpatient import InpatientAdmission
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.prescription import Prescription
from app.models.user import Role, User
from app.schemas.interoperability import (
    ABDM_GATEWAY_DISCLAIMER,
    ABDMGatewayStatusResponse,
    FHIRValidationResponse,
    STANDARD_INTEROPERABILITY_DISCLAIMER,
)
from app.services.consent import ConsentService
from app.services.fhir_mapper import FHIRResourceMapper


# ---------------------------------------------------------------------------
# ABDM & Health Data Exchange Extensibility Contracts (Interfaces)
# ---------------------------------------------------------------------------


class HealthDataExchangeProvider(ABC):
    """Abstract provider contract for standards-based health information exchange."""

    @abstractmethod
    async def export_patient_record(self, patient_id: uuid.UUID) -> dict[str, Any]:
        """Export standardized FHIR patient bundle."""
        pass

    @abstractmethod
    async def validate_resource_payload(self, resource: dict[str, Any]) -> FHIRValidationResponse:
        """Validate candidate FHIR payload structurally."""
        pass


class ExternalHealthGateway(ABC):
    """Abstract interface defining external gateway connectivity (e.g. ABDM / NDHM)."""

    @abstractmethod
    async def get_gateway_status(self) -> dict[str, Any]:
        """Query connectivity status of external gateway."""
        pass


class ABDMGatewayAdapter(ExternalHealthGateway):
    """Ayushman Bharat Digital Mission (ABDM) Gateway Adapter.

    Separates UNCONFIGURED, SANDBOX, and PRODUCTION modes cleanly with explicit consent
    verification. External gateway connectivity stays disabled unless external client
    credentials and gateway endpoints are provisioned.
    """

    async def get_gateway_status(self) -> dict[str, Any]:
        """Return truthful ABDM gateway readiness status."""
        settings = get_settings()
        mode = (settings.ABDM_MODE or "UNCONFIGURED").upper()
        has_creds = bool((settings.ABDM_BASE_URL or "").strip() and (settings.ABDM_CLIENT_ID or "").strip())
        if mode == "SANDBOX" and has_creds:
            return {
                "gateway_status": "SANDBOX_READY",
                "integration_mode": "ABDM_SANDBOX_ADAPTER",
                "live_network_verified": False,
                "disclaimer": ABDM_GATEWAY_DISCLAIMER,
            }
        if mode == "PRODUCTION" and has_creds and (settings.ABDM_CLIENT_SECRET or "").strip():
            return {
                "gateway_status": "CONFIGURED_PENDING_MTLS",
                "integration_mode": "ABDM_PRODUCTION_ADAPTER",
                "live_network_verified": False,
                "disclaimer": ABDM_GATEWAY_DISCLAIMER,
            }
        return {
            "gateway_status": "DEFERRED",
            "integration_mode": "INTERNAL_ABDM_READY",
            "live_network_verified": False,
            "disclaimer": ABDM_GATEWAY_DISCLAIMER,
        }

    async def verify_hip_consent_boundary(
        self,
        *,
        patient_consent_active: bool,
        target_mode: str | None = None,
    ) -> dict[str, Any]:
        """Enforce patient consent boundary before any HIP/HIU data preparation."""
        if not patient_consent_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="ABDM HIP/HIU exchange blocked: active patient consent artefact is required",
            )
        state = await self.get_gateway_status()
        if target_mode and target_mode.upper() == "PRODUCTION" and state["integration_mode"] != "ABDM_PRODUCTION_ADAPTER":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="ABDM production exchange is blocked until mTLS production credentials are configured",
            )
        return state


# ---------------------------------------------------------------------------
# Interoperability Service Implementation
# ---------------------------------------------------------------------------


class InteroperabilityService:
    """Service governing consent-aware FHIR data exchange and structural validation."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.consent_service = ConsentService(db)

    # -------------------------------------------------------------------------
    # Internal Helpers & Audit Logging
    # -------------------------------------------------------------------------

    async def _log_audit(
        self,
        user_id: uuid.UUID | None,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Write an immutable entry to audit_logs storing only safe metadata."""
        try:
            entry = AuditLog(
                id=uuid.uuid4(),
                user_id=user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                log_metadata=details,
            )
            self.db.add(entry)
            await self.db.commit()
        except Exception:
            await self.db.rollback()

    async def _get_patient_profile(self, user_id: uuid.UUID) -> PatientProfile | None:
        q = select(PatientProfile).where(PatientProfile.user_id == user_id)
        return (await self.db.execute(q)).scalar_one_or_none()

    async def _get_patient_profile_by_id(self, patient_id: uuid.UUID) -> PatientProfile | None:
        return await self.db.get(PatientProfile, patient_id)

    async def _get_doctor_profile(self, user_id: uuid.UUID) -> DoctorProfile | None:
        q = select(DoctorProfile).where(DoctorProfile.user_id == user_id)
        return (await self.db.execute(q)).scalar_one_or_none()

    async def _get_patient_user(self, patient_profile: PatientProfile) -> User | None:
        return await self.db.get(User, patient_profile.user_id)

    # -------------------------------------------------------------------------
    # Consent & Relationship Authorization Boundary
    # -------------------------------------------------------------------------

    async def authorize_patient_access(
        self,
        user: User,
        patient_profile_id: uuid.UUID,
        required_scope: str = "EHR_ACCESS",
    ) -> tuple[bool, str]:
        """Verify whether caller is authorized to access patient's data under scope.
        
        Evaluates hierarchy:
        1. Patient self-access
        2. Administrator governance
        3. Doctor direct clinical relationship (past or active appointment)
        4. Doctor active, unexpired, unrevoked consent for required scope
        """
        # 1. Patient self-access
        if user.role == Role.PATIENT:
            pat = await self._get_patient_profile(user.id)
            if pat and pat.id == patient_profile_id:
                return True, "PATIENT_SELF"
            # Anti-IDOR anti-enumeration: return 404
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient record not found.",
            )

        # 2. System Admin
        if user.role == Role.SYSTEM_ADMIN:
            return True, "ADMIN_GOVERNANCE"

        # 3. Hospital Admin (strictly hospital-scoped)
        if user.role == Role.HOSPITAL_ADMIN:
            managed_hids = list(
                (
                    await self.db.execute(
                        select(Hospital.id).where(Hospital.admin_user_id == user.id)
                    )
                ).scalars().all()
            )
            if not managed_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: Hospital Administrator has no assigned hospital facility.",
                )
            in_adm = await self.db.scalar(
                select(func.count(InpatientAdmission.id)).where(
                    InpatientAdmission.patient_id == patient_profile_id,
                    InpatientAdmission.hospital_id.in_(managed_hids),
                )
            )
            in_rec = await self.db.scalar(
                select(func.count(MedicalRecord.id)).where(
                    MedicalRecord.patient_id == patient_profile_id,
                    MedicalRecord.hospital_id.in_(managed_hids),
                )
            )
            if (in_adm or 0) > 0 or (in_rec or 0) > 0:
                return True, "HOSPITAL_ADMIN_GOVERNANCE"
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: Patient has no clinical records or admissions at your hospital.",
            )

        # 4. Doctor access
        if user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if not doc:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Doctor profile not found.",
                )

            # Check direct relationship (appointment)
            has_rel = await self.consent_service._has_clinical_relationship(doc.id, patient_profile_id)
            if has_rel:
                return True, "DIRECT_RELATIONSHIP"

            # Check if bundle export with at least one active clinical scope
            if required_scope == "BUNDLE_EXPORT":
                for candidate in ["ALL", "EHR_ACCESS", "PRESCRIPTION_ACCESS", "DIAGNOSTIC_ACCESS", "MEDICAL_DATA_USE"]:
                    has_c, _ = await self.consent_service._has_active_consent(patient_profile_id, doc.id, candidate)
                    if has_c:
                        return True, "CONSENT_GRANTED"

            # Check active consent
            has_consent, _ = await self.consent_service._has_active_consent(
                patient_profile_id, doc.id, required_scope
            )
            if has_consent:
                return True, "CONSENT_GRANTED"

            # Check universal wildcard scope "ALL"
            if required_scope != "ALL":
                has_all_consent, _ = await self.consent_service._has_active_consent(
                    patient_profile_id, doc.id, "ALL"
                )
                if has_all_consent:
                    return True, "CONSENT_GRANTED_WILDCARD"

            await self._log_audit(
                user_id=user.id,
                action="FHIR_ACCESS_DENIED",
                entity_type="Patient",
                entity_id=str(patient_profile_id),
                details={"scope": required_scope, "reason": "NO_RELATIONSHIP_OR_CONSENT"},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: No clinical relationship or active consent for scope '{required_scope}'.",
            )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role not authorized to access healthcare interoperability domain.",
        )

    # -------------------------------------------------------------------------
    # Public Domain Endpoints
    # -------------------------------------------------------------------------

    async def get_patient_resource(
        self, user: User, patient_profile_id: uuid.UUID
    ) -> dict[str, Any]:
        """Retrieve single patient record as standard FHIR Patient resource."""
        await self.authorize_patient_access(user, patient_profile_id, required_scope="EHR_ACCESS")

        patient = await self._get_patient_profile_by_id(patient_profile_id)
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient record not found.",
            )

        patient_user = await self._get_patient_user(patient)
        resource = FHIRResourceMapper.map_patient(patient, patient_user)

        await self._log_audit(
            user_id=user.id,
            action="FHIR_RESOURCE_ACCESSED",
            entity_type="Patient",
            entity_id=str(patient_profile_id),
            details={"scope": "EHR_ACCESS"},
        )
        return resource

    async def get_patient_bundle(
        self, user: User, patient_profile_id: uuid.UUID, limit: int = 20
    ) -> dict[str, Any]:
        """Compile a deterministic, consent-scoped FHIR Bundle collection for a patient."""
        # Baseline access verification
        await self.authorize_patient_access(user, patient_profile_id, required_scope="BUNDLE_EXPORT")

        patient = await self._get_patient_profile_by_id(patient_profile_id)
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient record not found.",
            )

        # Cap limit safely
        capped_limit = min(max(1, limit), 100)
        patient_user = await self._get_patient_user(patient)

        # 1. Base Patient Resource (always included)
        resources: list[dict[str, Any]] = [FHIRResourceMapper.map_patient(patient, patient_user)]

        # Check clinician permissions for granular domains in bundle
        can_access_ehr = True
        can_access_rx = True
        can_access_diag = True

        if user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if doc:
                has_rel = await self.consent_service._has_clinical_relationship(doc.id, patient_profile_id)
                if not has_rel:
                    has_all, _ = await self.consent_service._has_active_consent(patient_profile_id, doc.id, "ALL")
                    has_ehr, _ = await self.consent_service._has_active_consent(patient_profile_id, doc.id, "EHR_ACCESS")
                    has_rx, _ = await self.consent_service._has_active_consent(patient_profile_id, doc.id, "PRESCRIPTION_ACCESS")
                    has_diag, _ = await self.consent_service._has_active_consent(patient_profile_id, doc.id, "DIAGNOSTIC_ACCESS")

                    can_access_ehr = has_all or has_ehr
                    can_access_rx = has_all or has_rx
                    can_access_diag = has_all or has_diag

        # 2. Medical Records / Encounters
        if can_access_ehr:
            mr_q = (
                select(MedicalRecord)
                .where(MedicalRecord.patient_id == patient_profile_id)
                .order_by(MedicalRecord.created_at.desc())
                .limit(capped_limit)
            )
            records = (await self.db.execute(mr_q)).scalars().all()
            for r in records:
                resources.append(FHIRResourceMapper.map_encounter(r, patient_profile_id))
                resources.append(FHIRResourceMapper.map_observation(r, patient_profile_id))

        # 3. Prescriptions / MedicationRequests
        if can_access_rx:
            rx_q = (
                select(Prescription)
                .where(Prescription.patient_id == patient_profile_id)
                .order_by(Prescription.created_at.desc())
                .limit(capped_limit)
            )
            prescriptions = (await self.db.execute(rx_q)).scalars().all()
            for rx in prescriptions:
                resources.append(FHIRResourceMapper.map_medication_request(rx, patient_profile_id))

        # 4. Diagnostic Reports
        if can_access_diag:
            dr_q = (
                select(MedicalReport)
                .where(MedicalReport.patient_id == patient_profile_id)
                .order_by(MedicalReport.created_at.desc())
                .limit(capped_limit)
            )
            reports = (await self.db.execute(dr_q)).scalars().all()
            for rep in reports:
                resources.append(FHIRResourceMapper.map_diagnostic_report(rep, patient_profile_id))

        # 5. Appointments
        if can_access_ehr:
            app_q = (
                select(Appointment)
                .where(Appointment.patient_user_id == patient.user_id)
                .order_by(Appointment.start_time.desc())
                .limit(capped_limit)
            )
            appointments = (await self.db.execute(app_q)).scalars().all()
            for ap in appointments:
                resources.append(FHIRResourceMapper.map_appointment(ap, patient_profile_id, ap.doctor_id))

        # 6. Consents
        consents_q = (
            select(Consent)
            .where(Consent.patient_id == patient_profile_id)
            .order_by(Consent.created_at.desc())
            .limit(capped_limit)
        )
        consents = (await self.db.execute(consents_q)).scalars().all()
        for c in consents:
            resources.append(FHIRResourceMapper.map_consent(c, patient_profile_id))

        bundle = FHIRResourceMapper.map_bundle(resources)

        await self._log_audit(
            user_id=user.id,
            action="FHIR_BUNDLE_EXPORTED",
            entity_type="Bundle",
            entity_id=str(patient_profile_id),
            details={"total_resources": len(resources), "limit": capped_limit},
        )
        return bundle

    async def get_appointment_resource(
        self, user: User, appointment_id: uuid.UUID
    ) -> dict[str, Any]:
        """Retrieve single appointment as standard FHIR Appointment resource."""
        appointment = await self.db.get(Appointment, appointment_id)
        if not appointment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Appointment record not found.",
            )

        patient = await self._get_patient_profile(appointment.patient_user_id)
        patient_id = patient.id if patient else uuid.uuid4()

        # Authorization: Patient owner, assigned doctor, or admin
        if user.role == Role.PATIENT:
            if appointment.patient_user_id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Appointment record not found.",
                )
        elif user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if not doc or appointment.doctor_id != doc.id:
                # If not direct doctor, verify consent
                if patient:
                    await self.authorize_patient_access(user, patient.id, required_scope="EHR_ACCESS")
                else:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Unauthorized to access this appointment record.",
                    )

        resource = FHIRResourceMapper.map_appointment(appointment, patient_id, appointment.doctor_id)

        await self._log_audit(
            user_id=user.id,
            action="FHIR_RESOURCE_ACCESSED",
            entity_type="Appointment",
            entity_id=str(appointment_id),
            details={"status": appointment.status.value},
        )
        return resource

    async def get_observations(
        self, user: User, patient_profile_id: uuid.UUID, limit: int = 20
    ) -> dict[str, Any]:
        """Retrieve patient observations collection (vitals & diagnostic test results)."""
        await self.authorize_patient_access(user, patient_profile_id, required_scope="DIAGNOSTIC_ACCESS")

        capped_limit = min(max(1, limit), 100)
        resources: list[dict[str, Any]] = []

        # Fetch clinical observations from medical records
        mr_q = (
            select(MedicalRecord)
            .where(MedicalRecord.patient_id == patient_profile_id)
            .order_by(MedicalRecord.created_at.desc())
            .limit(capped_limit)
        )
        records = (await self.db.execute(mr_q)).scalars().all()
        for r in records:
            resources.append(FHIRResourceMapper.map_observation(r, patient_profile_id))

        bundle = FHIRResourceMapper.map_bundle(resources)

        await self._log_audit(
            user_id=user.id,
            action="FHIR_RESOURCE_ACCESSED",
            entity_type="Observation",
            entity_id=str(patient_profile_id),
            details={"count": len(resources)},
        )
        return bundle

    async def get_diagnostic_reports(
        self, user: User, patient_profile_id: uuid.UUID, limit: int = 20
    ) -> dict[str, Any]:
        """Retrieve patient diagnostic reports collection."""
        await self.authorize_patient_access(user, patient_profile_id, required_scope="DIAGNOSTIC_ACCESS")

        capped_limit = min(max(1, limit), 100)
        dr_q = (
            select(MedicalReport)
            .where(MedicalReport.patient_id == patient_profile_id)
            .order_by(MedicalReport.created_at.desc())
            .limit(capped_limit)
        )
        reports = (await self.db.execute(dr_q)).scalars().all()
        resources = [FHIRResourceMapper.map_diagnostic_report(rep, patient_profile_id) for rep in reports]

        bundle = FHIRResourceMapper.map_bundle(resources)

        await self._log_audit(
            user_id=user.id,
            action="FHIR_RESOURCE_ACCESSED",
            entity_type="DiagnosticReport",
            entity_id=str(patient_profile_id),
            details={"count": len(resources)},
        )
        return bundle

    async def get_medication_requests(
        self, user: User, patient_profile_id: uuid.UUID, limit: int = 20
    ) -> dict[str, Any]:
        """Retrieve patient medication requests (prescriptions) collection."""
        await self.authorize_patient_access(user, patient_profile_id, required_scope="PRESCRIPTION_ACCESS")

        capped_limit = min(max(1, limit), 100)
        rx_q = (
            select(Prescription)
            .where(Prescription.patient_id == patient_profile_id)
            .order_by(Prescription.created_at.desc())
            .limit(capped_limit)
        )
        prescriptions = (await self.db.execute(rx_q)).scalars().all()
        resources = [FHIRResourceMapper.map_medication_request(rx, patient_profile_id) for rx in prescriptions]

        bundle = FHIRResourceMapper.map_bundle(resources)

        await self._log_audit(
            user_id=user.id,
            action="FHIR_RESOURCE_ACCESSED",
            entity_type="MedicationRequest",
            entity_id=str(patient_profile_id),
            details={"count": len(resources)},
        )
        return bundle

    async def get_encounters(
        self, user: User, patient_profile_id: uuid.UUID, limit: int = 20
    ) -> dict[str, Any]:
        """Retrieve patient clinical encounters collection."""
        await self.authorize_patient_access(user, patient_profile_id, required_scope="EHR_ACCESS")

        capped_limit = min(max(1, limit), 100)
        patient = await self._get_patient_profile_by_id(patient_profile_id)
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient record not found.",
            )

        resources: list[dict[str, Any]] = []

        # From MedicalRecord
        mr_q = (
            select(MedicalRecord)
            .where(MedicalRecord.patient_id == patient_profile_id)
            .order_by(MedicalRecord.created_at.desc())
            .limit(capped_limit)
        )
        records = (await self.db.execute(mr_q)).scalars().all()
        for r in records:
            resources.append(FHIRResourceMapper.map_encounter(r, patient_profile_id))

        # From completed Appointments
        app_q = (
            select(Appointment)
            .where(
                Appointment.patient_user_id == patient.user_id,
                Appointment.status == AppointmentStatus.COMPLETED,
            )
            .order_by(Appointment.start_time.desc())
            .limit(capped_limit)
        )
        appointments = (await self.db.execute(app_q)).scalars().all()
        for a in appointments:
            resources.append(FHIRResourceMapper.map_encounter(a, patient_profile_id))

        bundle = FHIRResourceMapper.map_bundle(resources)

        await self._log_audit(
            user_id=user.id,
            action="FHIR_RESOURCE_ACCESSED",
            entity_type="Encounter",
            entity_id=str(patient_profile_id),
            details={"count": len(resources)},
        )
        return bundle

    async def get_consent_resource(
        self, user: User, patient_profile_id: uuid.UUID, limit: int = 20
    ) -> dict[str, Any]:
        """Retrieve patient consent resource collection."""
        await self.authorize_patient_access(user, patient_profile_id, required_scope="EHR_ACCESS")

        capped_limit = min(max(1, limit), 100)
        c_q = (
            select(Consent)
            .where(Consent.patient_id == patient_profile_id)
            .order_by(Consent.created_at.desc())
            .limit(capped_limit)
        )
        consents = (await self.db.execute(c_q)).scalars().all()
        resources = [FHIRResourceMapper.map_consent(c, patient_profile_id) for c in consents]

        bundle = FHIRResourceMapper.map_bundle(resources)

        await self._log_audit(
            user_id=user.id,
            action="FHIR_RESOURCE_ACCESSED",
            entity_type="Consent",
            entity_id=str(patient_profile_id),
            details={"count": len(resources)},
        )
        return bundle

    async def get_care_plans(
        self, user: User, patient_profile_id: uuid.UUID, limit: int = 20
    ) -> dict[str, Any]:
        """Retrieve patient multidisciplinary CarePlans formatted as a FHIR R4 Bundle."""
        await self.authorize_patient_access(user, patient_profile_id, required_scope="EHR_ACCESS")

        capped_limit = min(max(1, limit), 100)
        cp_q = (
            select(ClinicalCarePlan)
            .where(ClinicalCarePlan.patient_id == patient_profile_id)
            .order_by(ClinicalCarePlan.updated_at.desc())
            .limit(capped_limit)
        )
        plans = (await self.db.execute(cp_q)).scalars().all()
        resources = [FHIRResourceMapper.map_care_plan(p, patient_profile_id) for p in plans]
        bundle = FHIRResourceMapper.map_bundle(resources)

        await self._log_audit(
            user_id=user.id,
            action="FHIR_RESOURCE_ACCESSED",
            entity_type="CarePlan",
            entity_id=str(patient_profile_id),
            details={"count": len(resources)},
        )
        return bundle

    # -------------------------------------------------------------------------
    # Structural Validation (Read-Only)
    # -------------------------------------------------------------------------

    async def validate_resource(
        self, user: User, resource: dict[str, Any]
    ) -> FHIRValidationResponse:
        """Validate candidate FHIR resource structurally with ZERO database alteration."""
        outcome = FHIRResourceMapper.validate_resource(resource)

        await self._log_audit(
            user_id=user.id,
            action="FHIR_VALIDATION_REQUESTED",
            entity_type="FHIR_VALIDATION",
            entity_id=outcome.resource_id,
            details={
                "resource_type": outcome.resource_type,
                "status": outcome.status,
                "valid": outcome.valid,
                "issues_count": len(outcome.issues),
            },
        )
        return outcome

    # -------------------------------------------------------------------------
    # ABDM Integration Status
    # -------------------------------------------------------------------------

    async def get_abdm_gateway_status(self, user: User) -> ABDMGatewayStatusResponse:
        """Return truthful ABDM gateway readiness report."""
        adapter_state = await ABDMGatewayAdapter().get_gateway_status()
        return ABDMGatewayStatusResponse(
            gateway_status=adapter_state["gateway_status"],
            integration_mode=adapter_state["integration_mode"],
        )
