"""MediNexus AI API v2 - Patient Vitals Time-Series Service Layer.

Implements transactional business logic for recording vitals observations,
time-series querying, inpatient admission linkage, physiological sanity checks,
and strict role-based access control with IDOR prevention.
"""

from datetime import datetime, timezone
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.emergency import EmergencyAccessGrant
from app.models.hospital import Hospital
from app.models.hr_quality import HrStaffMember
from app.models.inpatient import InpatientAdmission
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.models.vitals import PatientVital, VitalsSource
from app.schemas.vitals import (
    VitalsCreate,
    VitalsHistoryResponse,
    VitalsResponse,
    VitalsSourceEnum,
)
from app.services.ehr import EHRService


def _now_utc() -> datetime:
    """Return naive UTC timestamp."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


CLINICAL_STAFF_ROLES = {
    Role.DOCTOR.value,
    Role.HOSPITAL_ADMIN.value,
    Role.SYSTEM_ADMIN.value,
    Role.NURSE.value,
}


class VitalsService:
    """Core domain service for patient vitals ingestion and time-series history."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # -------------------------------------------------------------------------
    # Authorization & Permission Helpers
    # -------------------------------------------------------------------------

    async def _patient_hospital_ids(self, patient_id: uuid.UUID) -> set[uuid.UUID]:
        hids: set[uuid.UUID] = set()
        adm_hids = (
            await self.db.execute(
                select(InpatientAdmission.hospital_id).where(InpatientAdmission.patient_id == patient_id)
            )
        ).scalars().all()
        hids.update(h for h in adm_hids if h is not None)
        rec_hids = (
            await self.db.execute(
                select(MedicalRecord.hospital_id).where(
                    MedicalRecord.patient_id == patient_id,
                    MedicalRecord.hospital_id.is_not(None),
                )
            )
        ).scalars().all()
        hids.update(h for h in rec_hids if h is not None)
        vit_hids = (
            await self.db.execute(
                select(PatientVital.hospital_id).where(
                    PatientVital.patient_id == patient_id,
                    PatientVital.hospital_id.is_not(None),
                )
            )
        ).scalars().all()
        hids.update(h for h in vit_hids if h is not None)
        return hids

    async def _verify_staff_patient_access(
        self,
        user: User,
        patient_id: uuid.UUID,
        *,
        hospital_id: uuid.UUID | None = None,
        for_write: bool = False,
    ) -> None:
        """Enforce care-relationship, consent, or hospital-facility isolation for clinical staff."""
        user_roles = set(user.roles_list)
        if Role.SYSTEM_ADMIN.value in user_roles:
            return

        pat_hids = await self._patient_hospital_ids(patient_id)

        if Role.HOSPITAL_ADMIN.value in user_roles:
            owned_hids = set(
                (
                    await self.db.execute(
                        select(Hospital.id).where(Hospital.admin_user_id == user.id)
                    )
                ).scalars().all()
            )
            if not owned_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: Hospital Administrator has no assigned hospital facility",
                )
            if hospital_id is not None and hospital_id not in owned_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: Cross-hospital vitals operation is forbidden",
                )
            if pat_hids and not (owned_hids & pat_hids):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: Patient belongs to a different hospital facility",
                )
            if not pat_hids and not for_write:
                vit_count = await self.db.scalar(
                    select(func.count(PatientVital.id)).where(PatientVital.patient_id == patient_id)
                )
                if (vit_count or 0) > 0:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Access denied: Patient vitals are outside your managed hospital",
                    )
            return

        if Role.NURSE.value in user_roles:
            staff_hids = set(
                (
                    await self.db.execute(
                        select(HrStaffMember.hospital_id).where(
                            HrStaffMember.user_id == user.id,
                            HrStaffMember.hospital_id.is_not(None),
                        )
                    )
                ).scalars().all()
            )
            if not staff_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: Nurse account is not bound to an authorized hospital facility",
                )
            if hospital_id is not None and hospital_id not in staff_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: Cross-hospital nursing vitals operation is forbidden",
                )
            if pat_hids and not (staff_hids & pat_hids):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: Cross-hospital patient vitals access is forbidden",
                )
            if not pat_hids and not for_write:
                vit_count = await self.db.scalar(
                    select(func.count(PatientVital.id)).where(PatientVital.patient_id == patient_id)
                )
                if (vit_count or 0) > 0:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Access denied: Unaffiliated outpatient vitals require clinical authorization",
                    )
            return

        if Role.DOCTOR.value in user_roles:
            doc = await self.db.scalar(
                select(DoctorProfile).where(DoctorProfile.user_id == user.id).limit(1)
            )
            if not doc or doc.verification != VerificationStatus.VERIFIED:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: Verified doctor profile required for patient vitals access",
                )
            active_grant = await self.db.scalar(
                select(EmergencyAccessGrant.id)
                .where(
                    EmergencyAccessGrant.patient_id == patient_id,
                    EmergencyAccessGrant.actor_user_id == user.id,
                    EmergencyAccessGrant.revoked_at.is_(None),
                    EmergencyAccessGrant.expires_at > _now_utc(),
                )
                .limit(1)
            )
            if active_grant is not None:
                return
            doc_hids: set[uuid.UUID] = set()
            if doc.hospital_id:
                doc_hids.add(doc.hospital_id)
            hr_hids = (
                await self.db.execute(
                    select(HrStaffMember.hospital_id).where(
                        HrStaffMember.user_id == user.id,
                        HrStaffMember.hospital_id.is_not(None),
                    )
                )
            ).scalars().all()
            doc_hids.update(h for h in hr_hids if h is not None)

            if hospital_id is not None and (not doc_hids or hospital_id not in doc_hids):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: Cross-hospital clinician vitals operation is forbidden",
                )

            allowed, _ = await EHRService(self.db).check_doctor_patient_access(doc.id, patient_id)
            if allowed:
                return
            if doc_hids and pat_hids and (doc_hids & pat_hids):
                return
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: No clinical relationship, facility affiliation, or active consent exists for this patient",
            )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to access patient vitals",
        )

    async def verify_read_access(self, user: User, patient_id: uuid.UUID) -> None:
        """Verify user is authorized to view vitals for this patient."""
        user_roles = set(user.roles_list)
        if user_roles & CLINICAL_STAFF_ROLES:
            await self._verify_staff_patient_access(user, patient_id, for_write=False)
            return

        # If user is a patient, verify ownership
        if Role.PATIENT.value in user_roles:
            pat_res = await self.db.execute(
                select(PatientProfile.id).where(PatientProfile.user_id == user.id)
            )
            owned_patient_id = pat_res.scalar_one_or_none()
            if owned_patient_id == patient_id:
                return

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: Patients may only view their own vitals observations",
            )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions to view patient vitals",
        )

    def verify_ingestion_role(self, user: User) -> None:
        """Verify user is authorized to record/ingest clinical vitals."""
        user_roles = set(user.roles_list)
        if not (user_roles & CLINICAL_STAFF_ROLES):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: Recording clinical vitals requires Nurse, Doctor, or Hospital Admin authorization",
            )

    # -------------------------------------------------------------------------
    # Ingestion / Record Vitals
    # -------------------------------------------------------------------------

    async def record_vitals(self, user: User, payload: VitalsCreate) -> VitalsResponse:
        """Record a validated clinical vitals observation.

        Ensures patient exists, verifies optional inpatient admission belonging,
        enforces clinical staff authorization, and persists the observation.
        """
        self.verify_ingestion_role(user)

        # 1. Validate target patient exists
        patient = await self.db.get(PatientProfile, payload.patient_id)
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Patient {payload.patient_id} not found",
            )

        # 2. Validate inpatient admission if referenced
        hospital_id = payload.hospital_id
        admission_id = payload.inpatient_admission_id or payload.admission_id
        if admission_id:
            admission = await self.db.get(InpatientAdmission, admission_id)
            if not admission:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Inpatient admission {admission_id} not found",
                )
            if admission.patient_id != payload.patient_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Referenced inpatient admission does not belong to the specified patient",
                )
            if hospital_id is None:
                hospital_id = admission.hospital_id
            elif hospital_id != admission.hospital_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="hospital_id does not match the referenced inpatient admission",
                )

        # Verify clinical relationship / facility authorization BEFORE ingesting vitals
        await self._verify_staff_patient_access(
            user,
            payload.patient_id,
            hospital_id=hospital_id,
            for_write=True,
        )

        # 3. Create observation record
        recorded_time = payload.recorded_at or _now_utc()
        vitals_record = PatientVital(
            patient_id=payload.patient_id,
            recorded_at=recorded_time,
            recorded_by_user_id=user.id,
            hospital_id=hospital_id,
            inpatient_admission_id=admission_id,
            encounter_id=payload.encounter_id,
            source=payload.source.value if hasattr(payload.source, "value") else str(payload.source),
            temperature=payload.temperature,
            heart_rate=payload.heart_rate,
            respiratory_rate=payload.respiratory_rate,
            systolic_bp=payload.systolic_bp,
            diastolic_bp=payload.diastolic_bp,
            spo2=payload.spo2,
            weight=payload.weight,
            height=payload.height,
            blood_glucose=payload.blood_glucose,
            temperature_unit=payload.temperature_unit or "C",
            blood_pressure_unit=payload.blood_pressure_unit or "mmHg",
            weight_unit=payload.weight_unit or "kg",
            glucose_unit=payload.glucose_unit or "mg/dL",
            notes=payload.notes.strip() if payload.notes else None,
            created_at=_now_utc(),
            updated_at=_now_utc(),
        )

        self.db.add(vitals_record)
        await self.db.commit()
        await self.db.refresh(vitals_record)

        return VitalsResponse.model_validate(vitals_record)

    # -------------------------------------------------------------------------
    # Time-Series Queries
    # -------------------------------------------------------------------------

    async def get_patient_vitals_history(
        self,
        user: User,
        patient_id: uuid.UUID,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        encounter_id: uuid.UUID | None = None,
        inpatient_admission_id: uuid.UUID | None = None,
        source: str | None = None,
        limit: int = 50,
        skip: int = 0,
    ) -> VitalsHistoryResponse:
        """Retrieve paginated time-series vitals history for a patient."""
        await self.verify_read_access(user, patient_id)

        # Base filter
        stmt = select(PatientVital).where(PatientVital.patient_id == patient_id)
        count_stmt = select(func.count(PatientVital.id)).where(PatientVital.patient_id == patient_id)

        if start_date:
            stmt = stmt.where(PatientVital.recorded_at >= start_date)
            count_stmt = count_stmt.where(PatientVital.recorded_at >= start_date)
        if end_date:
            stmt = stmt.where(PatientVital.recorded_at <= end_date)
            count_stmt = count_stmt.where(PatientVital.recorded_at <= end_date)
        if encounter_id:
            stmt = stmt.where(PatientVital.encounter_id == encounter_id)
            count_stmt = count_stmt.where(PatientVital.encounter_id == encounter_id)
        if inpatient_admission_id:
            stmt = stmt.where(PatientVital.inpatient_admission_id == inpatient_admission_id)
            count_stmt = count_stmt.where(PatientVital.inpatient_admission_id == inpatient_admission_id)
        if source:
            stmt = stmt.where(PatientVital.source == source)
            count_stmt = count_stmt.where(PatientVital.source == source)

        total_res = await self.db.execute(count_stmt)
        total_records = total_res.scalar_one_or_none() or 0

        # Order by newest first
        stmt = stmt.order_by(desc(PatientVital.recorded_at)).offset(skip).limit(min(limit, 200))
        res = await self.db.execute(stmt)
        records = res.scalars().all()

        return VitalsHistoryResponse(
            patient_id=patient_id,
            total_records=total_records,
            items=[VitalsResponse.model_validate(r) for r in records],
            device_integration_status="Not Connected",
        )

    async def get_latest_vitals(self, user: User, patient_id: uuid.UUID) -> VitalsResponse | None:
        """Get the most recent vitals observation for a patient."""
        await self.verify_read_access(user, patient_id)

        stmt = (
            select(PatientVital)
            .where(PatientVital.patient_id == patient_id)
            .order_by(desc(PatientVital.recorded_at))
            .limit(1)
        )
        res = await self.db.execute(stmt)
        record = res.scalar_one_or_none()
        if not record:
            return None

        return VitalsResponse.model_validate(record)

    async def get_admission_vitals(
        self,
        user: User,
        admission_id: uuid.UUID,
    ) -> list[VitalsResponse]:
        """Get all vitals observations recorded during an inpatient admission stay."""
        admission = await self.db.get(InpatientAdmission, admission_id)
        if not admission:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Inpatient admission {admission_id} not found",
            )

        await self.verify_read_access(user, admission.patient_id)

        stmt = (
            select(PatientVital)
            .where(PatientVital.inpatient_admission_id == admission_id)
            .order_by(desc(PatientVital.recorded_at))
        )
        res = await self.db.execute(stmt)
        records = res.scalars().all()
        return [VitalsResponse.model_validate(r) for r in records]
