"""Shared RBAC, facility ownership, patient access, and HIPAA audit helpers for Phase 19 clinical services."""

from datetime import datetime, timezone
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import get_request_id
from app.core.logging import redact_sensitive_data
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.core_clinical import ClinicalCarePlan, EmarAdministration, PatientInvoice
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital
from app.models.hr_quality import HrStaffMember
from app.models.inpatient import InpatientAdmission
from app.models.laboratory import Laboratory
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.services.ehr import EHRService


def utcnow_naive() -> datetime:
    """Return current UTC timestamp without tzinfo."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ClinicalAccessHelper:
    """Reusable authorization, tenant isolation, and metadata-only audit helper."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def log_audit(
        self,
        user_id: uuid.UUID | None,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        """Append metadata-only audit entry safely within caller transaction or standalone."""
        payload = dict(metadata or {})
        payload["request_id"] = get_request_id()
        entry = AuditLog(
            id=uuid.uuid4(),
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            log_metadata=redact_sensitive_data(payload),
        )
        self.db.add(entry)

    async def get_patient_or_404(self, patient_id: uuid.UUID) -> PatientProfile:
        patient = await self.db.get(PatientProfile, patient_id)
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found",
            )
        return patient

    async def get_patient_by_user_or_404(self, user_id: uuid.UUID) -> PatientProfile:
        patient = await self.db.scalar(
            select(PatientProfile).where(PatientProfile.user_id == user_id).limit(1)
        )
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found",
            )
        return patient

    async def get_verified_doctor_or_403(self, user_id: uuid.UUID) -> DoctorProfile:
        doc = await self.db.scalar(
            select(DoctorProfile).where(DoctorProfile.user_id == user_id).limit(1)
        )
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor profile not found",
            )
        if doc.verification != VerificationStatus.VERIFIED:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Doctor profile must be verified for clinical operations",
            )
        return doc

    async def get_owned_hospital_ids(self, user: User) -> set[uuid.UUID]:
        rows = (
            await self.db.execute(
                select(Hospital.id).where(Hospital.admin_user_id == user.id)
            )
        ).scalars().all()
        return {h for h in rows if h is not None}

    async def get_staff_hospital_ids(self, user: User) -> set[uuid.UUID]:
        hids: set[uuid.UUID] = set()
        hr_rows = (
            await self.db.execute(
                select(HrStaffMember.hospital_id).where(
                    HrStaffMember.user_id == user.id,
                    HrStaffMember.hospital_id.is_not(None),
                )
            )
        ).scalars().all()
        hids.update(h for h in hr_rows if h is not None)
        doc_rows = (
            await self.db.execute(
                select(DoctorProfile.hospital_id).where(
                    DoctorProfile.user_id == user.id,
                    DoctorProfile.hospital_id.is_not(None),
                )
            )
        ).scalars().all()
        hids.update(h for h in doc_rows if h is not None)
        return hids

    async def get_assigned_lab_ids(self, user: User) -> set[uuid.UUID]:
        rows = (
            await self.db.execute(
                select(Laboratory.id).where(Laboratory.email == user.email)
            )
        ).scalars().all()
        return {lid for lid in rows if lid is not None}

    async def get_patient_hospital_ids(self, patient_id: uuid.UUID) -> set[uuid.UUID]:
        hids: set[uuid.UUID] = set()
        for model_col in (
            select(InpatientAdmission.hospital_id).where(
                InpatientAdmission.patient_id == patient_id,
                InpatientAdmission.hospital_id.is_not(None),
            ),
            select(MedicalRecord.hospital_id).where(
                MedicalRecord.patient_id == patient_id,
                MedicalRecord.hospital_id.is_not(None),
            ),
            select(EmarAdministration.hospital_id).where(
                EmarAdministration.patient_id == patient_id,
                EmarAdministration.hospital_id.is_not(None),
            ),
            select(ClinicalCarePlan.hospital_id).where(
                ClinicalCarePlan.patient_id == patient_id,
                ClinicalCarePlan.hospital_id.is_not(None),
            ),
            select(PatientInvoice.hospital_id).where(
                PatientInvoice.patient_id == patient_id,
                PatientInvoice.hospital_id.is_not(None),
            ),
        ):
            vals = (await self.db.execute(model_col)).scalars().all()
            hids.update(v for v in vals if v is not None)
        patient = await self.db.get(PatientProfile, patient_id)
        if patient:
            appt_hids = (
                await self.db.execute(
                    select(DoctorProfile.hospital_id)
                    .join(Appointment, Appointment.doctor_id == DoctorProfile.id)
                    .where(
                        Appointment.patient_user_id == patient.user_id,
                        DoctorProfile.hospital_id.is_not(None),
                    )
                )
            ).scalars().all()
            hids.update(v for v in appt_hids if v is not None)
        return hids

    async def enforce_facility_scope(
        self,
        user: User,
        hospital_id: uuid.UUID | None,
        *,
        require_for_non_global: bool = False,
        resource_label: str = "clinical record",
    ) -> None:
        """Fail closed when a facility-bound role accesses another facility or has no assignment."""
        role = user.effective_role
        if role == Role.SYSTEM_ADMIN:
            return

        if role == Role.HOSPITAL_ADMIN:
            owned = await self.get_owned_hospital_ids(user)
            if not owned:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Hospital administrator has no assigned hospital facility",
                )
            if hospital_id is not None and hospital_id not in owned:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Cross-hospital access forbidden for {resource_label}",
                )
            if hospital_id is None and require_for_non_global:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Hospital binding required for {resource_label}",
                )
            return

        if role == Role.DOCTOR:
            doc = await self.get_verified_doctor_or_403(user.id)
            if doc.hospital_id is None:
                if require_for_non_global:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"Hospital binding required for {resource_label}",
                    )
                return
            if hospital_id is not None and hospital_id != doc.hospital_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Cross-hospital clinical access forbidden for {resource_label}",
                )
            return

        if role == Role.NURSE:
            staff_hids = await self.get_staff_hospital_ids(user)
            if not staff_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Nurse account is not bound to an authorized hospital facility",
                )
            if hospital_id is not None and hospital_id not in staff_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Cross-hospital nursing access forbidden for {resource_label}",
                )
            return

    async def enforce_patient_clinical_access(
        self,
        user: User,
        patient_id: uuid.UUID,
        *,
        hospital_id: uuid.UUID | None = None,
        allow_patient_self: bool = True,
        require_hospital_match_for_facility_roles: bool = False,
    ) -> PatientProfile:
        """Enforce unified RBAC, relationship/consent, and hospital isolation for a patient."""
        patient = await self.get_patient_or_404(patient_id)
        role = user.effective_role

        if role == Role.SYSTEM_ADMIN:
            return patient

        if role == Role.PATIENT:
            if not allow_patient_self or patient.user_id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: cannot access another patient's clinical record",
                )
            return patient

        if role == Role.DOCTOR:
            doc = await self.get_verified_doctor_or_403(user.id)
            ehr = EHRService(self.db)
            allowed, _ = await ehr.check_doctor_patient_access(doc.id, patient.id)
            if not allowed:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="No active clinical relationship or patient consent exists for this patient",
                )
            return patient

        if role in (Role.HOSPITAL_ADMIN, Role.NURSE):
            allowed_hids = (
                await self.get_owned_hospital_ids(user)
                if role == Role.HOSPITAL_ADMIN
                else await self.get_staff_hospital_ids(user)
            )
            if not allowed_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Account is not bound to an authorized hospital facility",
                )
            if hospital_id is not None and hospital_id not in allowed_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital access is forbidden",
                )
            pat_hids = await self.get_patient_hospital_ids(patient.id)
            if pat_hids and not (pat_hids & allowed_hids):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Patient belongs to a different hospital facility",
                )
            if require_hospital_match_for_facility_roles and hospital_id is None and not pat_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Hospital facility association is required for this patient operation",
                )
            return patient

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient role permissions for clinical patient access",
        )
