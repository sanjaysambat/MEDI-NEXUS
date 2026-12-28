"""MediNexus AI API v2 - Patient Service.

Encapsulates patient profile retrieval, creation, updates, and clinical lookups.
Guarantees strict ownership isolation, duplicate prevention, and zero PHI leakage.
"""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment
from app.models.consent import Consent
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital
from app.models.hr_quality import HrStaffMember
from app.models.inpatient import InpatientAdmission
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.schemas.patient import (
    PatientListResponse,
    PatientProfileCreate,
    PatientProfileResponse,
    PatientProfileUpdate,
)
from app.services.ehr import EHRService


class PatientService:
    """Service handling patient profile lifecycle and clinical access."""

    def __init__(self, db: AsyncSession):
        self.db = db

    def _build_response(
        self,
        profile: PatientProfile,
        user: User | None = None,
    ) -> PatientProfileResponse:
        """Compose a safe PatientProfileResponse blending profile and user identity attributes."""
        u = user or profile.user
        return PatientProfileResponse(
            id=profile.id,
            user_id=profile.user_id,
            full_name=u.full_name if u else "",
            email=u.email if u else "",
            phone=u.phone if u else None,
            date_of_birth=profile.date_of_birth,
            gender=profile.gender,
            blood_group=profile.blood_group,
            address=profile.address,
            city=profile.city,
            state=profile.state,
            country=profile.country,
            emergency_notes=profile.emergency_notes,
            created_at=profile.created_at,
            updated_at=profile.updated_at,
        )

    async def get_profile_by_user(self, user: User) -> PatientProfileResponse:
        """Retrieve patient profile for the authenticated user."""
        stmt = select(PatientProfile).where(PatientProfile.user_id == user.id)
        result = await self.db.execute(stmt)
        profile = result.scalar_one_or_none()

        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found",
            )

        return self._build_response(profile, user)

    async def create_profile(
        self,
        user: User,
        data: PatientProfileCreate,
    ) -> PatientProfileResponse:
        """Create a new patient profile bound strictly to the authenticated user."""
        # Prevent duplicate patient profiles for the same user
        stmt = select(PatientProfile).where(PatientProfile.user_id == user.id)
        result = await self.db.execute(stmt)
        if result.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Patient profile already exists for this user",
            )

        profile = PatientProfile(
            user_id=user.id,
            date_of_birth=data.date_of_birth,
            gender=data.gender.strip() if data.gender else None,
            blood_group=data.blood_group.strip().upper() if data.blood_group else None,
            address=data.address.strip() if data.address else None,
            city=data.city.strip() if data.city else None,
            state=data.state.strip() if data.state else None,
            country=data.country.strip() if data.country else None,
            emergency_notes=data.emergency_notes.strip() if data.emergency_notes else None,
        )

        self.db.add(profile)
        await self.db.commit()
        await self.db.refresh(profile)

        return self._build_response(profile, user)

    async def update_profile(
        self,
        user: User,
        data: PatientProfileUpdate,
    ) -> PatientProfileResponse:
        """Update permitted self-editable demographic fields for the authenticated patient."""
        stmt = select(PatientProfile).where(PatientProfile.user_id == user.id)
        result = await self.db.execute(stmt)
        profile = result.scalar_one_or_none()

        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found",
            )

        # Update only fields explicitly provided in the payload
        update_data = data.model_dump(exclude_unset=True)

        for field, value in update_data.items():
            if isinstance(value, str):
                cleaned = value.strip()
                if field == "blood_group":
                    cleaned = cleaned.upper()
                setattr(profile, field, cleaned if cleaned else None)
            else:
                setattr(profile, field, value)

        await self.db.commit()
        await self.db.refresh(profile)

        return self._build_response(profile, user)

    async def get_profile_by_patient_id(
        self,
        patient_id: uuid.UUID,
        current_user: User | None = None,
    ) -> PatientProfileResponse:
        """Retrieve patient profile by patient ID enforcing clinical relationship/consent/hospital authorization."""
        stmt = select(PatientProfile).where(PatientProfile.id == patient_id)
        result = await self.db.execute(stmt)
        profile = result.scalar_one_or_none()

        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found",
            )

        if current_user is not None:
            role = current_user.effective_role
            if role == Role.DOCTOR:
                doctor = await self.db.scalar(
                    select(DoctorProfile).where(DoctorProfile.user_id == current_user.id).limit(1)
                )
                if not doctor or doctor.verification != VerificationStatus.VERIFIED:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Verified doctor profile required for patient lookup",
                    )
                ehr_svc = EHRService(self.db)
                allowed, _ = await ehr_svc.check_doctor_patient_access(doctor.id, profile.id)
                if not allowed and doctor.hospital_id is not None:
                    # Also allow if patient is admitted/recorded at doctor's bound hospital
                    in_hosp = await self.db.scalar(
                        select(func.count(InpatientAdmission.id)).where(
                            InpatientAdmission.patient_id == profile.id,
                            InpatientAdmission.hospital_id == doctor.hospital_id,
                        )
                    )
                    in_rec = await self.db.scalar(
                        select(func.count(MedicalRecord.id)).where(
                            MedicalRecord.patient_id == profile.id,
                            MedicalRecord.hospital_id == doctor.hospital_id,
                        )
                    )
                    allowed = bool((in_hosp or 0) > 0 or (in_rec or 0) > 0)
                if not allowed:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Access denied: No clinical relationship, hospital affiliation, or active consent exists for this patient",
                    )
            elif role == Role.HOSPITAL_ADMIN:
                owned_hids = list(
                    (
                        await self.db.execute(
                            select(Hospital.id).where(Hospital.admin_user_id == current_user.id)
                        )
                    ).scalars().all()
                )
                in_hosp = (
                    await self.db.scalar(
                        select(func.count(InpatientAdmission.id)).where(
                            InpatientAdmission.patient_id == profile.id,
                            InpatientAdmission.hospital_id.in_(owned_hids),
                        )
                    )
                    if owned_hids
                    else 0
                )
                in_rec = (
                    await self.db.scalar(
                        select(func.count(MedicalRecord.id)).where(
                            MedicalRecord.patient_id == profile.id,
                            MedicalRecord.hospital_id.in_(owned_hids),
                        )
                    )
                    if owned_hids
                    else 0
                )
                if not ((in_hosp or 0) > 0 or (in_rec or 0) > 0):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Access denied: Patient is not affiliated with your managed hospital",
                    )
            elif role == Role.NURSE:
                nurse_hids = list(
                    (
                        await self.db.execute(
                            select(HrStaffMember.hospital_id).where(
                                HrStaffMember.user_id == current_user.id,
                                HrStaffMember.hospital_id.is_not(None),
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                if not nurse_hids:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Nurse account is not bound to an authorized hospital facility",
                    )
                in_hosp = await self.db.scalar(
                    select(func.count(InpatientAdmission.id)).where(
                        InpatientAdmission.patient_id == profile.id,
                        InpatientAdmission.hospital_id.in_(nurse_hids),
                    )
                )
                in_rec = await self.db.scalar(
                    select(func.count(MedicalRecord.id)).where(
                        MedicalRecord.patient_id == profile.id,
                        MedicalRecord.hospital_id.in_(nurse_hids),
                    )
                )
                in_appt = await self.db.scalar(
                    select(func.count(Appointment.id))
                    .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
                    .where(
                        Appointment.patient_user_id == profile.user_id,
                        DoctorProfile.hospital_id.in_(nurse_hids),
                    )
                )
                if not ((in_hosp or 0) > 0 or (in_rec or 0) > 0 or (in_appt or 0) > 0):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Access denied: Patient is not affiliated with your nursing facility",
                    )
            elif role != Role.SYSTEM_ADMIN:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: insufficient privileges to view patient profile",
                )

        user = profile.user or await self.db.get(User, profile.user_id)
        return self._build_response(profile, user)

    async def list_patients(
        self,
        current_user: User,
        *,
        search: str | None = None,
        page: int = 1,
        limit: int = 50,
    ) -> PatientListResponse:
        """List patient profiles strictly scoped by role and clinical relationship."""
        stmt = (
            select(PatientProfile, User)
            .join(User, User.id == PatientProfile.user_id)
            .where(User.is_active.is_(True))
        )

        actor_role = current_user.effective_role
        if actor_role == Role.DOCTOR:
            doctor = await self.db.scalar(
                select(DoctorProfile).where(DoctorProfile.user_id == current_user.id).limit(1)
            )
            if doctor is None:
                return PatientListResponse(items=[], total=0, page=page, limit=limit)

            appt_patient_user_ids = select(Appointment.patient_user_id).where(
                Appointment.doctor_id == doctor.id
            )
            inpatient_patient_ids = select(InpatientAdmission.patient_id).where(
                InpatientAdmission.admitting_doctor_id == doctor.id
            )
            stmt = stmt.where(
                or_(
                    PatientProfile.user_id.in_(appt_patient_user_ids),
                    PatientProfile.id.in_(inpatient_patient_ids),
                )
            )
        elif actor_role in (Role.HOSPITAL_ADMIN, Role.NURSE):
            if actor_role == Role.HOSPITAL_ADMIN:
                owned_hids = list(
                    (
                        await self.db.execute(
                            select(Hospital.id).where(Hospital.admin_user_id == current_user.id)
                        )
                    ).scalars().all()
                )
            else:
                owned_hids = list(
                    (
                        await self.db.execute(
                            select(HrStaffMember.hospital_id).where(
                                HrStaffMember.user_id == current_user.id,
                                HrStaffMember.hospital_id.is_not(None),
                            )
                        )
                    ).scalars().all()
                )
            if not owned_hids:
                return PatientListResponse(items=[], total=0, page=page, limit=limit)
            hosp_adm_pids = select(InpatientAdmission.patient_id).where(
                InpatientAdmission.hospital_id.in_(owned_hids)
            )
            hosp_rec_pids = select(MedicalRecord.patient_id).where(
                MedicalRecord.hospital_id.in_(owned_hids)
            )
            hosp_appt_uids = (
                select(Appointment.patient_user_id)
                .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
                .where(DoctorProfile.hospital_id.in_(owned_hids))
            )
            stmt = stmt.where(
                or_(
                    PatientProfile.id.in_(hosp_adm_pids),
                    PatientProfile.id.in_(hosp_rec_pids),
                    PatientProfile.user_id.in_(hosp_appt_uids),
                )
            )
        elif actor_role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: insufficient privileges to list patient directory",
            )

        if search and search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(or_(User.full_name.ilike(term), User.email.ilike(term)))

        total_stmt = select(func.count()).select_from(stmt.subquery())
        total = int((await self.db.execute(total_stmt)).scalar_one() or 0)

        rows = (
            await self.db.execute(
                stmt.order_by(PatientProfile.created_at.desc())
                .offset((page - 1) * limit)
                .limit(limit)
            )
        ).all()

        items = [self._build_response(profile, usr) for profile, usr in rows]
        return PatientListResponse(items=items, total=total, page=page, limit=limit)
