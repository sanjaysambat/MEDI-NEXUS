"""MediNexus AI API v2 - Analytics, Audit & Operational Intelligence Service.

Provides read-oriented operational intelligence across all MediNexus AI domains:
Appointments, Telemedicine, Prescriptions, Diagnostics, EHR, Clinical AI,
Insurance, Emergency Coordination, Notifications, and System Audit.

Original domain records are NEVER modified. All metrics are aggregated directly
from the existing PostgreSQL tables using database-side aggregations.
"""

from datetime import datetime, timezone
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import case, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import (
    DataQualityAssessment,
    HealthTimelineEvent,
    PatientRiskScore,
)
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.audit import AuditLog
from app.models.clinical_alert import ClinicalAlert
from app.models.diagnostic_order import DiagnosticOrder
from app.models.diagnostic_report import DiagnosticReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.emergency import (
    AmbulanceService,
    BloodAvailability,
    BloodBank,
    EmergencyAccessGrant,
    EmergencyPatientInfo,
)
from app.models.hospital import Hospital
from app.models.hr_quality import HrStaffMember
from app.models.inpatient import InpatientAdmission
from app.models.insurance import InsuranceClaim, InsurancePolicy, InsurancePreAuthorization, InsuranceProvider
from app.models.laboratory import Laboratory
from app.models.medical_record import MedicalRecord
from app.models.notification import Notification
from app.models.patient import PatientProfile
from app.models.prescription import Prescription, PrescriptionStatus
from app.models.telemedicine import TelemedicineSession
from app.models.user import Role, User
from app.models.vitals import PatientVital
from app.services.ehr import EHRService
from app.schemas.analytics import (
    ActivitySummary,
    AnalyticsSummaryResponse,
    AppointmentAnalyticsOut,
    AuditAnalyticsResponse,
    AuditLogItemOut,
    ClinicalAIAnalyticsOut,
    DataQualitySummary,
    DoctorAnalyticsOverview,
    EHRAnalyticsOut,
    EmergencyAnalyticsOut,
    InsuranceAnalyticsOut,
    LaboratoryAnalyticsOut,
    NotificationAnalyticsOut,
    PatientRiskScoreSummary,
    PrescriptionAnalyticsOut,
    SystemHealthOut,
    TelemedicineAnalyticsOut,
    TimelineEventOut,
    TimelineResponse,
)


def _now_utc() -> datetime:
    """Return naive UTC timestamp consistent with PostgreSQL column representations."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AnalyticsService:
    """Read-oriented operational intelligence service."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # -----------------------------------------------------------------------
    # Internal Helpers & Scoping
    # -----------------------------------------------------------------------

    def _validate_date_range(self, date_from: datetime | None, date_to: datetime | None) -> None:
        """Validate date_from <= date_to."""
        if date_from and date_to and date_from > date_to:
            raise HTTPException(
                status_code=422,
                detail="date_from must be less than or equal to date_to",
            )

    async def _get_patient_profile(self, user_id: uuid.UUID) -> PatientProfile | None:
        """Resolve patient profile for a user ID."""
        q = select(PatientProfile).where(PatientProfile.user_id == user_id).limit(1)
        return (await self.db.execute(q)).scalar_one_or_none()

    async def _get_doctor_profile(self, user_id: uuid.UUID) -> DoctorProfile | None:
        """Resolve doctor profile for a user ID."""
        q = select(DoctorProfile).where(DoctorProfile.user_id == user_id).limit(1)
        return (await self.db.execute(q)).scalar_one_or_none()

    async def _get_hospital_profile(self, user_id: uuid.UUID) -> Hospital | None:
        """Resolve hospital profile where user is designated facility admin."""
        q = select(Hospital).where(Hospital.admin_user_id == user_id).limit(1)
        return (await self.db.execute(q)).scalar_one_or_none()

    async def _get_hospital_doctor_ids(self, hospital_id: uuid.UUID) -> list[uuid.UUID]:
        """Return list of doctor profile IDs affiliated with a given hospital."""
        q = select(DoctorProfile.id).where(DoctorProfile.hospital_id == hospital_id)
        result = await self.db.execute(q)
        return list(result.scalars().all())

    async def _verify_patient_scope_access(
        self, user: User, target_profile: PatientProfile
    ) -> None:
        """Enforce anti-IDOR patient scope checks across summary & timeline analytics."""
        role = user.effective_role
        if role == Role.PATIENT:
            if target_profile.user_id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Patient profile not found",
                )
            return

        if role == Role.SYSTEM_ADMIN:
            return

        if role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if not doc or doc.verification != VerificationStatus.VERIFIED:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Verified doctor profile required for patient analytics access",
                )
            allowed, _ = await EHRService(self.db).check_doctor_patient_access(
                doc.id, target_profile.id
            )
            if allowed:
                return
            if doc.hospital_id is not None:
                in_hosp = await self.db.scalar(
                    select(func.count(InpatientAdmission.id)).where(
                        InpatientAdmission.patient_id == target_profile.id,
                        InpatientAdmission.hospital_id == doc.hospital_id,
                    )
                )
                in_rec = await self.db.scalar(
                    select(func.count(MedicalRecord.id)).where(
                        MedicalRecord.patient_id == target_profile.id,
                        MedicalRecord.hospital_id == doc.hospital_id,
                    )
                )
                if (in_hosp or 0) > 0 or (in_rec or 0) > 0:
                    return
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: No clinical relationship, facility affiliation, or active consent exists for this patient",
            )

        if role == Role.HOSPITAL_ADMIN:
            owned_hids = list(
                (
                    await self.db.execute(
                        select(Hospital.id).where(Hospital.admin_user_id == user.id)
                    )
                ).scalars().all()
            )
            if owned_hids:
                in_hosp = await self.db.scalar(
                    select(func.count(InpatientAdmission.id)).where(
                        InpatientAdmission.patient_id == target_profile.id,
                        InpatientAdmission.hospital_id.in_(owned_hids),
                    )
                )
                in_rec = await self.db.scalar(
                    select(func.count(MedicalRecord.id)).where(
                        MedicalRecord.patient_id == target_profile.id,
                        MedicalRecord.hospital_id.in_(owned_hids),
                    )
                )
                if (in_hosp or 0) > 0 or (in_rec or 0) > 0:
                    return
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: Patient is not affiliated with your managed hospital",
            )

        if role == Role.NURSE:
            staff_hids = list(
                (
                    await self.db.execute(
                        select(HrStaffMember.hospital_id).where(
                            HrStaffMember.user_id == user.id,
                            HrStaffMember.hospital_id.is_not(None),
                        )
                    )
                ).scalars().all()
            )
            if staff_hids:
                in_hosp = await self.db.scalar(
                    select(func.count(InpatientAdmission.id)).where(
                        InpatientAdmission.patient_id == target_profile.id,
                        InpatientAdmission.hospital_id.in_(staff_hids),
                    )
                )
                in_rec = await self.db.scalar(
                    select(func.count(MedicalRecord.id)).where(
                        MedicalRecord.patient_id == target_profile.id,
                        MedicalRecord.hospital_id.in_(staff_hids),
                    )
                )
                in_vit = await self.db.scalar(
                    select(func.count(PatientVital.id)).where(
                        PatientVital.patient_id == target_profile.id,
                        PatientVital.hospital_id.in_(staff_hids),
                    )
                )
                if (in_hosp or 0) > 0 or (in_rec or 0) > 0 or (in_vit or 0) > 0:
                    return
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: Patient is not affiliated with your hospital facility",
            )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Insufficient permissions to access patient analytics",
        )

    # -----------------------------------------------------------------------
    # 1. Summary Overview
    # -----------------------------------------------------------------------

    async def get_summary(self, user: User) -> AnalyticsSummaryResponse:
        """Role-scoped summary overview."""
        actor_role = user.effective_role
        role_str = actor_role.value if hasattr(actor_role, "value") else str(actor_role)

        # A. Patient Scope
        if actor_role == Role.PATIENT:
            patient = await self._get_patient_profile(user.id)
            if not patient:
                return AnalyticsSummaryResponse(
                    role=role_str,
                    user_id=user.id,
                    activity_summary=ActivitySummary(),
                )

            # Parallel counts
            appts_q = select(func.count(Appointment.id)).where(Appointment.patient_user_id == user.id)
            rx_q = select(func.count(Prescription.id)).where(Prescription.patient_id == patient.id)
            labs_q = select(func.count(DiagnosticOrder.id)).where(DiagnosticOrder.patient_id == patient.id)
            tele_q = select(func.count(TelemedicineSession.id)).where(TelemedicineSession.patient_user_id == user.id)
            ehr_q = select(func.count(MedicalRecord.id)).where(MedicalRecord.patient_id == patient.id)
            notifs_q = select(func.count(Notification.id)).where(Notification.user_id == user.id)
            unread_q = select(func.count(Notification.id)).where(
                Notification.user_id == user.id, Notification.is_read.is_(False)
            )

            total_appts = (await self.db.execute(appts_q)).scalar() or 0
            total_rx = (await self.db.execute(rx_q)).scalar() or 0
            total_labs = (await self.db.execute(labs_q)).scalar() or 0
            total_tele = (await self.db.execute(tele_q)).scalar() or 0
            total_ehr = (await self.db.execute(ehr_q)).scalar() or 0
            total_notifs = (await self.db.execute(notifs_q)).scalar() or 0
            unread_notifs = (await self.db.execute(unread_q)).scalar() or 0

            # Latest risk scores
            rs_q = (
                select(PatientRiskScore)
                .where(PatientRiskScore.patient_id == patient.id)
                .order_by(PatientRiskScore.prediction_timestamp.desc())
                .limit(5)
            )
            risk_scores_rows = (await self.db.execute(rs_q)).scalars().all()
            risk_summaries = [
                PatientRiskScoreSummary(
                    model_name=rs.model_name,
                    model_status="PROTOTYPE",
                    risk_category=rs.risk_category,
                    confidence=rs.confidence,
                    prediction_timestamp=rs.prediction_timestamp,
                )
                for rs in risk_scores_rows
            ]

            # Data quality
            dq_q = (
                select(DataQualityAssessment)
                .where(DataQualityAssessment.patient_id == patient.id)
                .order_by(DataQualityAssessment.assessed_at.desc())
                .limit(1)
            )
            dq_row = (await self.db.execute(dq_q)).scalar_one_or_none()
            data_quality = (
                DataQualitySummary(
                    overall_score=dq_row.overall_score,
                    assessed_at=dq_row.assessed_at,
                )
                if dq_row
                else None
            )

            return AnalyticsSummaryResponse(
                role=role_str,
                user_id=user.id,
                patient_id=patient.id,
                activity_summary=ActivitySummary(
                    total_appointments=total_appts,
                    total_prescriptions=total_rx,
                    total_lab_results=total_labs,
                    total_telemedicine_sessions=total_tele,
                    total_medical_records=total_ehr,
                    total_notifications=total_notifs,
                    unread_notifications=unread_notifs,
                ),
                data_quality=data_quality,
                latest_risk_scores=risk_summaries,
            )

        # B. Doctor Scope
        if actor_role == Role.DOCTOR:
            doc_overview = await self.get_doctor_overview(user)
            return AnalyticsSummaryResponse(
                role=role_str,
                user_id=user.id,
                doctor_summary=doc_overview.model_dump(),
            )

        # C. Facility Scope (Hospital Admin / Bound Quality / Bound HR)
        if actor_role in (Role.HOSPITAL_ADMIN, Role.QUALITY_ADMIN, Role.HR_ADMIN):
            hosp = await self._get_hospital_profile(user.id)
            if not hosp:
                from app.models.hr_quality import HrStaffMember

                staff_hid = await self.db.scalar(
                    select(HrStaffMember.hospital_id)
                    .where(HrStaffMember.user_id == user.id, HrStaffMember.hospital_id.is_not(None))
                    .limit(1)
                )
                if staff_hid is not None:
                    hosp = await self.db.get(Hospital, staff_hid)
            if not hosp:
                return AnalyticsSummaryResponse(
                    role=role_str,
                    user_id=user.id,
                    hospital_summary={"facility_found": False, "message": "No hospital facility mapped to this account."},
                )

            doc_ids = await self._get_hospital_doctor_ids(hosp.id)
            doctors_count = len(doc_ids)

            appts_count = 0
            if doc_ids:
                appts_q = select(func.count(Appointment.id)).where(Appointment.doctor_id.in_(doc_ids))
                appts_count = (await self.db.execute(appts_q)).scalar() or 0

            tele_q = select(func.count(TelemedicineSession.id)).where(
                TelemedicineSession.doctor_id.in_(doc_ids) if doc_ids else False
            )
            tele_count = (await self.db.execute(tele_q)).scalar() or 0

            amb_q = select(func.count(AmbulanceService.id))
            if hosp.city:
                amb_q = amb_q.where(AmbulanceService.city == hosp.city)
            amb_count = (await self.db.execute(amb_q)).scalar() or 0

            blood_q = select(func.count(BloodBank.id)).where(BloodBank.hospital_id == hosp.id)
            blood_count = (await self.db.execute(blood_q)).scalar() or 0

            return AnalyticsSummaryResponse(
                role=role_str,
                user_id=user.id,
                hospital_summary={
                    "facility_id": str(hosp.id),
                    "facility_name": hosp.name,
                    "affiliated_doctors_count": doctors_count,
                    "facility_appointments_count": appts_count,
                    "telemedicine_sessions_count": tele_count,
                    "ambulances_count": amb_count,
                    "blood_banks_count": blood_count,
                },
            )

        # D. System Admin Scope (fail closed for any other non-admin role)
        if actor_role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Platform-wide summary analytics require SYSTEM_ADMIN privileges",
            )

        users_count_q = select(func.count(User.id))
        active_users_q = select(func.count(User.id)).where(User.is_active.is_(True))
        appts_count_q = select(func.count(Appointment.id))
        rx_count_q = select(func.count(Prescription.id))
        tele_count_q = select(func.count(TelemedicineSession.id))
        claims_count_q = select(func.count(InsuranceClaim.id))
        alerts_count_q = select(func.count(ClinicalAlert.id))
        notifs_count_q = select(func.count(Notification.id))

        total_users = (await self.db.execute(users_count_q)).scalar() or 0
        active_users = (await self.db.execute(active_users_q)).scalar() or 0
        total_appts = (await self.db.execute(appts_count_q)).scalar() or 0
        total_rx = (await self.db.execute(rx_count_q)).scalar() or 0
        total_tele = (await self.db.execute(tele_count_q)).scalar() or 0
        total_claims = (await self.db.execute(claims_count_q)).scalar() or 0
        total_alerts = (await self.db.execute(alerts_count_q)).scalar() or 0
        total_notifs = (await self.db.execute(notifs_count_q)).scalar() or 0

        return AnalyticsSummaryResponse(
            role=role_str,
            user_id=user.id,
            system_summary={
                "total_users": total_users,
                "active_users": active_users,
                "total_appointments": total_appts,
                "total_prescriptions": total_rx,
                "total_telemedicine_sessions": total_tele,
                "total_insurance_claims": total_claims,
                "total_clinical_alerts": total_alerts,
                "total_notifications": total_notifs,
            },
        )

    # -----------------------------------------------------------------------
    # 2. Patient-Specific Summary & Doctor Overview (Frontend Compatibility)
    # -----------------------------------------------------------------------

    async def get_patient_summary(self, user: User, patient_id: uuid.UUID) -> AnalyticsSummaryResponse:
        """Lightweight patient analytics summary with strict anti-IDOR checks."""
        target_profile = await self.db.get(PatientProfile, patient_id)
        if not target_profile:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")

        await self._verify_patient_scope_access(user, target_profile)

        # Mock User object representing the target patient for get_summary computation
        target_user = await self.db.get(User, target_profile.user_id)
        if not target_user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User account not found")

        return await self.get_summary(target_user)

    async def get_doctor_overview(self, user: User) -> DoctorAnalyticsOverview:
        """Doctor clinical overview matching frontend contract."""
        actor_role = user.effective_role
        if actor_role not in (Role.DOCTOR, Role.SYSTEM_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Doctor overview is restricted to clinicians and system administrators",
            )

        doctor = await self._get_doctor_profile(user.id)
        if not doctor and actor_role != Role.SYSTEM_ADMIN:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor profile not found")

        doc_filter = (Appointment.doctor_id == doctor.id) if doctor else True

        # Total distinct patients
        pt_q = select(func.count(distinct(Appointment.patient_user_id))).where(doc_filter)
        total_patients = (await self.db.execute(pt_q)).scalar() or 0

        # Total appointments
        appt_q = select(func.count(Appointment.id)).where(doc_filter)
        total_appts = (await self.db.execute(appt_q)).scalar() or 0

        # Total prescriptions
        rx_filter = (Prescription.doctor_id == doctor.id) if doctor else True
        rx_q = select(func.count(Prescription.id)).where(rx_filter)
        total_rx = (await self.db.execute(rx_q)).scalar() or 0

        # Total telemedicine sessions
        tele_filter = (TelemedicineSession.doctor_id == doctor.id) if doctor else True
        tele_q = select(func.count(TelemedicineSession.id)).where(tele_filter)
        total_tele = (await self.db.execute(tele_q)).scalar() or 0

        # Active alert count
        alert_filter = (ClinicalAlert.doctor_id == doctor.id) if doctor else True
        alert_q = select(func.count(ClinicalAlert.id)).where(alert_filter, ClinicalAlert.status == "ACTIVE")
        active_alerts = (await self.db.execute(alert_q)).scalar() or 0

        # Risk score summaries for doctor's patients
        risk_summary: dict[str, int] = {"LOW": 0, "MODERATE": 0, "HIGH": 0, "INSUFFICIENT_DATA": 0}
        pending_reviews = 0
        if doctor:
            # Patients associated with doctor
            patient_users_q = select(Appointment.patient_user_id).distinct().where(Appointment.doctor_id == doctor.id)
            patient_users = (await self.db.execute(patient_users_q)).scalars().all()
            if patient_users:
                p_profiles_q = select(PatientProfile.id).where(PatientProfile.user_id.in_(patient_users))
                p_ids = (await self.db.execute(p_profiles_q)).scalars().all()
                if p_ids:
                    # Risk categories
                    rs_counts_q = (
                        select(PatientRiskScore.risk_category, func.count(PatientRiskScore.id))
                        .where(PatientRiskScore.patient_id.in_(p_ids))
                        .group_by(PatientRiskScore.risk_category)
                    )
                    for cat, count_val in (await self.db.execute(rs_counts_q)).all():
                        cat_str = str(cat)
                        risk_summary[cat_str] = risk_summary.get(cat_str, 0) + count_val

                    # Pending reviews
                    pr_q = select(func.count(PatientRiskScore.id)).where(
                        PatientRiskScore.patient_id.in_(p_ids), PatientRiskScore.status == "GENERATED"
                    )
                    pending_reviews = (await self.db.execute(pr_q)).scalar() or 0

        return DoctorAnalyticsOverview(
            total_patients=total_patients,
            total_appointments=total_appts,
            risk_summary=risk_summary,
            active_alert_count=active_alerts,
            pending_reviews=pending_reviews,
            total_prescriptions=total_rx,
            total_telemedicine_sessions=total_tele,
        )

    # -----------------------------------------------------------------------
    # 3. Appointments Domain Analytics
    # -----------------------------------------------------------------------

    async def get_appointment_analytics(
        self,
        user: User,
        date_from: datetime | None,
        date_to: datetime | None,
        status_filter: AppointmentStatus | None,
        appointment_type: AppointmentType | None,
    ) -> AppointmentAnalyticsOut:
        """Aggregate appointment volume, statuses, and consultation modes."""
        self._validate_date_range(date_from, date_to)

        actor_role = user.effective_role
        conditions: list[Any] = []
        if actor_role == Role.PATIENT:
            conditions.append(Appointment.patient_user_id == user.id)
        elif actor_role == Role.DOCTOR:
            doctor = await self._get_doctor_profile(user.id)
            if not doctor:
                return AppointmentAnalyticsOut(date_from=date_from, date_to=date_to)
            conditions.append(Appointment.doctor_id == doctor.id)
        elif actor_role == Role.HOSPITAL_ADMIN:
            hosp = await self._get_hospital_profile(user.id)
            if not hosp:
                return AppointmentAnalyticsOut(date_from=date_from, date_to=date_to)
            doc_ids = await self._get_hospital_doctor_ids(hosp.id)
            if not doc_ids:
                return AppointmentAnalyticsOut(date_from=date_from, date_to=date_to)
            conditions.append(Appointment.doctor_id.in_(doc_ids))
        elif actor_role != Role.SYSTEM_ADMIN:
            return AppointmentAnalyticsOut(date_from=date_from, date_to=date_to)

        if date_from:
            conditions.append(Appointment.start_time >= date_from)
        if date_to:
            conditions.append(Appointment.start_time <= date_to)
        if status_filter:
            conditions.append(Appointment.status == status_filter)
        if appointment_type:
            conditions.append(Appointment.appointment_type == appointment_type.value)

        # Status aggregation
        status_q = (
            select(Appointment.status, func.count(Appointment.id))
            .where(*conditions)
            .group_by(Appointment.status)
        )
        status_counts: dict[str, int] = {}
        for row in (await self.db.execute(status_q)).all():
            st_val = row[0].value if hasattr(row[0], "value") else str(row[0])
            status_counts[st_val] = row[1]

        # Type aggregation
        type_q = (
            select(Appointment.appointment_type, func.count(Appointment.id))
            .where(*conditions)
            .group_by(Appointment.appointment_type)
        )
        type_counts: dict[str, int] = {}
        for row in (await self.db.execute(type_q)).all():
            type_counts[str(row[0])] = row[1]

        total = sum(status_counts.values())
        return AppointmentAnalyticsOut(
            total=total,
            pending=status_counts.get("PENDING", 0),
            confirmed=status_counts.get("CONFIRMED", 0),
            completed=status_counts.get("COMPLETED", 0),
            cancelled=status_counts.get("CANCELLED", 0),
            telemedicine=type_counts.get("TELEMEDICINE", 0),
            in_person=type_counts.get("CONSULTATION", 0) + type_counts.get("FOLLOW_UP", 0),
            by_status=status_counts,
            by_type=type_counts,
            date_from=date_from,
            date_to=date_to,
        )

    # -----------------------------------------------------------------------
    # 4. Telemedicine Domain Analytics
    # -----------------------------------------------------------------------

    async def get_telemedicine_analytics(
        self,
        user: User,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> TelemedicineAnalyticsOut:
        """Aggregate telemedicine consultations, session status, and duration metrics."""
        self._validate_date_range(date_from, date_to)

        actor_role = user.effective_role
        conditions: list[Any] = []
        if actor_role == Role.PATIENT:
            conditions.append(TelemedicineSession.patient_user_id == user.id)
        elif actor_role == Role.DOCTOR:
            doctor = await self._get_doctor_profile(user.id)
            doc_id = doctor.id if doctor else uuid.uuid4()
            conditions.append(TelemedicineSession.doctor_id == doc_id)
        elif actor_role == Role.HOSPITAL_ADMIN:
            hosp = await self._get_hospital_profile(user.id)
            if not hosp:
                return TelemedicineAnalyticsOut(date_from=date_from, date_to=date_to)
            doc_ids = await self._get_hospital_doctor_ids(hosp.id)
            conditions.append(TelemedicineSession.doctor_id.in_(doc_ids) if doc_ids else False)
        elif actor_role != Role.SYSTEM_ADMIN:
            return TelemedicineAnalyticsOut(date_from=date_from, date_to=date_to)

        if date_from:
            conditions.append(TelemedicineSession.created_at >= date_from)
        if date_to:
            conditions.append(TelemedicineSession.created_at <= date_to)

        status_q = (
            select(TelemedicineSession.status, func.count(TelemedicineSession.id))
            .where(*conditions)
            .group_by(TelemedicineSession.status)
        )
        status_counts: dict[str, int] = {}
        for row in (await self.db.execute(status_q)).all():
            status_counts[str(row[0])] = row[1]

        # Calculate durations for completed sessions with timestamps
        dur_q = select(TelemedicineSession).where(
            *conditions,
            TelemedicineSession.status == "COMPLETED",
            TelemedicineSession.actual_start.is_not(None),
            TelemedicineSession.actual_end.is_not(None),
        )
        completed_sessions = (await self.db.execute(dur_q)).scalars().all()
        durations = [
            max(0.0, (s.actual_end - s.actual_start).total_seconds() / 60.0)
            for s in completed_sessions
            if s.actual_end and s.actual_start
        ]
        total_mins = round(sum(durations), 2)
        avg_mins = round(total_mins / len(durations), 2) if durations else 0.0

        total = sum(status_counts.values())
        return TelemedicineAnalyticsOut(
            total_sessions=total,
            completed_sessions=status_counts.get("COMPLETED", 0),
            cancelled_sessions=status_counts.get("CANCELLED", 0),
            in_progress_sessions=status_counts.get("IN_PROGRESS", 0),
            scheduled_sessions=status_counts.get("SCHEDULED", 0),
            average_duration_minutes=avg_mins,
            total_consultation_minutes=total_mins,
            by_status=status_counts,
            date_from=date_from,
            date_to=date_to,
        )

    # -----------------------------------------------------------------------
    # 5. Prescriptions Domain Analytics
    # -----------------------------------------------------------------------

    async def get_prescription_analytics(
        self,
        user: User,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> PrescriptionAnalyticsOut:
        """Aggregate prescription volume and lifecycle states."""
        self._validate_date_range(date_from, date_to)

        actor_role = user.effective_role
        conditions: list[Any] = []
        if actor_role == Role.PATIENT:
            patient = await self._get_patient_profile(user.id)
            if not patient:
                return PrescriptionAnalyticsOut(date_from=date_from, date_to=date_to)
            conditions.append(Prescription.patient_id == patient.id)
        elif actor_role == Role.DOCTOR:
            doctor = await self._get_doctor_profile(user.id)
            if not doctor:
                return PrescriptionAnalyticsOut(date_from=date_from, date_to=date_to)
            conditions.append(Prescription.doctor_id == doctor.id)
        elif actor_role == Role.HOSPITAL_ADMIN:
            hosp = await self._get_hospital_profile(user.id)
            if not hosp:
                return PrescriptionAnalyticsOut(date_from=date_from, date_to=date_to)
            doc_ids = await self._get_hospital_doctor_ids(hosp.id)
            if not doc_ids:
                return PrescriptionAnalyticsOut(date_from=date_from, date_to=date_to)
            conditions.append(Prescription.doctor_id.in_(doc_ids))
        elif actor_role == Role.PHARMACY_ADMIN:
            staff_hids = list(
                (
                    await self.db.execute(
                        select(HrStaffMember.hospital_id).where(
                            HrStaffMember.user_id == user.id,
                            HrStaffMember.hospital_id.is_not(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
            if not staff_hids:
                return PrescriptionAnalyticsOut(date_from=date_from, date_to=date_to)
            doc_ids = list(
                (
                    await self.db.execute(
                        select(DoctorProfile.id).where(DoctorProfile.hospital_id.in_(staff_hids))
                    )
                )
                .scalars()
                .all()
            )
            if not doc_ids:
                return PrescriptionAnalyticsOut(date_from=date_from, date_to=date_to)
            conditions.append(Prescription.doctor_id.in_(doc_ids))
        elif actor_role != Role.SYSTEM_ADMIN:
            return PrescriptionAnalyticsOut(date_from=date_from, date_to=date_to)

        if date_from:
            conditions.append(Prescription.created_at >= date_from)
        if date_to:
            conditions.append(Prescription.created_at <= date_to)

        status_q = (
            select(Prescription.status, func.count(Prescription.id))
            .where(*conditions)
            .group_by(Prescription.status)
        )
        status_counts: dict[str, int] = {}
        for row in (await self.db.execute(status_q)).all():
            st_val = row[0].value if hasattr(row[0], "value") else str(row[0])
            status_counts[st_val.upper()] = row[1]

        total = sum(status_counts.values())
        return PrescriptionAnalyticsOut(
            total_prescriptions=total,
            active=status_counts.get("ACTIVE", 0),
            dispensed=status_counts.get("DISPENSED", 0),
            cancelled=status_counts.get("CANCELLED", 0),
            expired=status_counts.get("EXPIRED", 0),
            by_status=status_counts,
            date_from=date_from,
            date_to=date_to,
        )

    # -----------------------------------------------------------------------
    # 6. Laboratory & Diagnostics Analytics
    # -----------------------------------------------------------------------

    async def get_laboratory_analytics(
        self,
        user: User,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> LaboratoryAnalyticsOut:
        """Aggregate diagnostic orders and reports."""
        self._validate_date_range(date_from, date_to)

        actor_role = user.effective_role
        order_conditions: list[Any] = []
        rep_conditions: list[Any] = []
        if actor_role == Role.PATIENT:
            patient = await self._get_patient_profile(user.id)
            if not patient:
                return LaboratoryAnalyticsOut(date_from=date_from, date_to=date_to)
            order_conditions.append(DiagnosticOrder.patient_id == patient.id)
            rep_conditions.append(DiagnosticReport.patient_id == patient.id)
        elif actor_role == Role.DOCTOR:
            doctor = await self._get_doctor_profile(user.id)
            if not doctor:
                return LaboratoryAnalyticsOut(date_from=date_from, date_to=date_to)
            order_conditions.append(DiagnosticOrder.doctor_id == doctor.id)
            rep_conditions.append(DiagnosticReport.doctor_id == doctor.id)
        elif actor_role == Role.LAB_ADMIN:
            assigned_lab = await self.db.scalar(
                select(Laboratory).where(Laboratory.email == user.email).limit(1)
            )
            if not assigned_lab:
                return LaboratoryAnalyticsOut(date_from=date_from, date_to=date_to)
            order_conditions.append(DiagnosticOrder.laboratory_id == assigned_lab.id)
            rep_conditions.append(DiagnosticReport.report_text.like(f"%[LAB_ORDER_ID:%"))
            lab_order_ids = list(
                (
                    await self.db.execute(
                        select(DiagnosticOrder.id).where(DiagnosticOrder.laboratory_id == assigned_lab.id)
                    )
                ).scalars().all()
            )
            if not lab_order_ids:
                rep_conditions.append(DiagnosticReport.id.is_(None))
            else:
                from sqlalchemy import or_
                rep_conditions.append(
                    or_(*[DiagnosticReport.report_text.like(f"%[LAB_ORDER_ID:{oid}]%") for oid in lab_order_ids])
                )
        elif actor_role == Role.HOSPITAL_ADMIN:
            hosp = await self._get_hospital_profile(user.id)
            if not hosp:
                return LaboratoryAnalyticsOut(date_from=date_from, date_to=date_to)
            doc_ids = await self._get_hospital_doctor_ids(hosp.id)
            if not doc_ids:
                return LaboratoryAnalyticsOut(date_from=date_from, date_to=date_to)
            order_conditions.append(DiagnosticOrder.doctor_id.in_(doc_ids))
            rep_conditions.append(DiagnosticReport.doctor_id.in_(doc_ids))
        elif actor_role != Role.SYSTEM_ADMIN:
            return LaboratoryAnalyticsOut(date_from=date_from, date_to=date_to)

        if date_from:
            order_conditions.append(DiagnosticOrder.created_at >= date_from)
            rep_conditions.append(DiagnosticReport.created_at >= date_from)
        if date_to:
            order_conditions.append(DiagnosticOrder.created_at <= date_to)
            rep_conditions.append(DiagnosticReport.created_at <= date_to)

        orders_q = (
            select(DiagnosticOrder.status, func.count(DiagnosticOrder.id))
            .where(*order_conditions)
            .group_by(DiagnosticOrder.status)
        )
        order_counts: dict[str, int] = {}
        for row in (await self.db.execute(orders_q)).all():
            st_val = row[0].value if hasattr(row[0], "value") else str(row[0])
            order_counts[st_val.upper()] = row[1]

        rep_q = (
            select(DiagnosticReport.status, func.count(DiagnosticReport.id))
            .where(*rep_conditions)
            .group_by(DiagnosticReport.status)
        )
        report_counts: dict[str, int] = {}
        for row in (await self.db.execute(rep_q)).all():
            st_val = row[0].value if hasattr(row[0], "value") else str(row[0])
            report_counts[st_val.upper()] = row[1]

        return LaboratoryAnalyticsOut(
            orders_total=sum(order_counts.values()),
            orders_by_status=order_counts,
            reports_total=sum(report_counts.values()),
            reports_by_status=report_counts,
            date_from=date_from,
            date_to=date_to,
        )

    # -----------------------------------------------------------------------
    # 7. EHR & Medical Records Analytics
    # -----------------------------------------------------------------------

    async def get_ehr_analytics(
        self,
        user: User,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> EHRAnalyticsOut:
        """Aggregate medical records and diagnostic document workflow."""
        self._validate_date_range(date_from, date_to)

        actor_role = user.effective_role
        conditions: list[Any] = []
        rep_conditions: list[Any] = []
        if actor_role == Role.PATIENT:
            patient = await self._get_patient_profile(user.id)
            if not patient:
                return EHRAnalyticsOut(date_from=date_from, date_to=date_to)
            conditions.append(MedicalRecord.patient_id == patient.id)
            rep_conditions.append(DiagnosticReport.patient_id == patient.id)
        elif actor_role == Role.DOCTOR:
            doctor = await self._get_doctor_profile(user.id)
            if not doctor:
                return EHRAnalyticsOut(date_from=date_from, date_to=date_to)
            conditions.append(MedicalRecord.doctor_id == doctor.id)
            rep_conditions.append(DiagnosticReport.doctor_id == doctor.id)
        elif actor_role == Role.HOSPITAL_ADMIN:
            hosp = await self._get_hospital_profile(user.id)
            if not hosp:
                return EHRAnalyticsOut(date_from=date_from, date_to=date_to)
            doc_ids = await self._get_hospital_doctor_ids(hosp.id)
            conditions.append(MedicalRecord.hospital_id == hosp.id)
            if doc_ids:
                rep_conditions.append(DiagnosticReport.doctor_id.in_(doc_ids))
            else:
                rep_conditions.append(DiagnosticReport.id.is_(None))
        elif actor_role != Role.SYSTEM_ADMIN:
            return EHRAnalyticsOut(date_from=date_from, date_to=date_to)

        if date_from:
            conditions.append(MedicalRecord.created_at >= date_from)
        if date_to:
            conditions.append(MedicalRecord.created_at <= date_to)

        rec_q = (
            select(MedicalRecord.record_type, func.count(MedicalRecord.id))
            .where(*conditions)
            .group_by(MedicalRecord.record_type)
        )
        record_counts: dict[str, int] = {}
        for row in (await self.db.execute(rec_q)).all():
            record_counts[str(row[0])] = row[1]

        # Reports status (strictly role-scoped matching MedicalRecord filters)
        if date_from:
            rep_conditions.append(DiagnosticReport.created_at >= date_from)
        if date_to:
            rep_conditions.append(DiagnosticReport.created_at <= date_to)

        rep_q = (
            select(DiagnosticReport.status, func.count(DiagnosticReport.id))
            .where(*rep_conditions)
            .group_by(DiagnosticReport.status)
        )
        report_counts: dict[str, int] = {}
        for row in (await self.db.execute(rep_q)).all():
            st_val = row[0].value if hasattr(row[0], "value") else str(row[0])
            report_counts[st_val] = row[1]

        return EHRAnalyticsOut(
            total_records=sum(record_counts.values()),
            records_by_type=record_counts,
            total_reports=sum(report_counts.values()),
            reports_by_status=report_counts,
            date_from=date_from,
            date_to=date_to,
        )

    # -----------------------------------------------------------------------
    # 8. Clinical AI & Decision Support Analytics
    # -----------------------------------------------------------------------

    async def get_clinical_ai_analytics(
        self,
        user: User,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> ClinicalAIAnalyticsOut:
        """Aggregate clinical safety alerts and decision support request statistics."""
        self._validate_date_range(date_from, date_to)

        actor_role = user.effective_role
        if actor_role == Role.PATIENT:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Patients are not authorized to view clinician decision support analytics",
            )

        conditions: list[Any] = []
        if actor_role == Role.DOCTOR:
            doctor = await self._get_doctor_profile(user.id)
            if doctor:
                conditions.append(ClinicalAlert.doctor_id == doctor.id)
            else:
                return ClinicalAIAnalyticsOut(date_from=date_from, date_to=date_to)
        elif actor_role == Role.HOSPITAL_ADMIN:
            hosp = await self._get_hospital_profile(user.id)
            if not hosp:
                return ClinicalAIAnalyticsOut(date_from=date_from, date_to=date_to)
            doc_ids = await self._get_hospital_doctor_ids(hosp.id)
            if not doc_ids:
                return ClinicalAIAnalyticsOut(date_from=date_from, date_to=date_to)
            conditions.append(ClinicalAlert.doctor_id.in_(doc_ids))
        elif actor_role != Role.SYSTEM_ADMIN:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient privileges")

        if date_from:
            conditions.append(ClinicalAlert.created_at >= date_from)
        if date_to:
            conditions.append(ClinicalAlert.created_at <= date_to)

        # Category
        cat_q = (
            select(ClinicalAlert.alert_category, func.count(ClinicalAlert.id))
            .where(*conditions)
            .group_by(ClinicalAlert.alert_category)
        )
        categories: dict[str, int] = {}
        for row in (await self.db.execute(cat_q)).all():
            categories[str(row[0])] = row[1]

        # Severity
        sev_q = (
            select(ClinicalAlert.severity, func.count(ClinicalAlert.id))
            .where(*conditions)
            .group_by(ClinicalAlert.severity)
        )
        severities: dict[str, int] = {}
        for row in (await self.db.execute(sev_q)).all():
            severities[str(row[0])] = row[1]

        # Status
        st_q = (
            select(ClinicalAlert.status, func.count(ClinicalAlert.id))
            .where(*conditions)
            .group_by(ClinicalAlert.status)
        )
        status_counts: dict[str, int] = {}
        for row in (await self.db.execute(st_q)).all():
            status_counts[str(row[0])] = row[1]

        total = sum(categories.values())
        return ClinicalAIAnalyticsOut(
            total_alerts=total,
            active_alerts=status_counts.get("ACTIVE", 0),
            acknowledged_alerts=status_counts.get("ACKNOWLEDGED", 0),
            resolved_alerts=status_counts.get("RESOLVED", 0),
            alerts_by_category=categories,
            alerts_by_severity=severities,
            high_priority_alerts=severities.get("CRITICAL", 0) + severities.get("WARNING", 0),
            date_from=date_from,
            date_to=date_to,
        )

    # -----------------------------------------------------------------------
    # 9. Insurance Domain Analytics
    # -----------------------------------------------------------------------

    async def get_insurance_analytics(
        self,
        user: User,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> InsuranceAnalyticsOut:
        """Aggregate insurance claims, reimbursement amounts, and prior authorizations."""
        self._validate_date_range(date_from, date_to)

        actor_role = user.effective_role
        conditions: list[Any] = []
        if actor_role == Role.PATIENT:
            patient = await self._get_patient_profile(user.id)
            if not patient:
                return InsuranceAnalyticsOut(date_from=date_from, date_to=date_to)
            conditions.append(InsuranceClaim.patient_id == patient.id)
        elif actor_role == Role.HOSPITAL_ADMIN:
            hosp = await self._get_hospital_profile(user.id)
            if not hosp:
                return InsuranceAnalyticsOut(date_from=date_from, date_to=date_to)
            conditions.append(InsuranceClaim.hospital_id == hosp.id)
        elif actor_role == Role.INSURANCE_AGENT:
            provider_ids = list(
                (
                    await self.db.execute(
                        select(InsuranceProvider.id).where(InsuranceProvider.owner_user_id == user.id)
                    )
                ).scalars().all()
            )
            if not provider_ids:
                return InsuranceAnalyticsOut(date_from=date_from, date_to=date_to)
            owned_policy_ids = select(InsurancePolicy.id).where(
                InsurancePolicy.provider_id.in_(provider_ids)
            )
            conditions.append(InsuranceClaim.policy_id.in_(owned_policy_ids))
        elif actor_role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insurance analytics are restricted to authorized insurance agents, patients, and admins",
            )

        if date_from:
            conditions.append(InsuranceClaim.created_at >= date_from)
        if date_to:
            conditions.append(InsuranceClaim.created_at <= date_to)

        claims_q = (
            select(InsuranceClaim.status, func.count(InsuranceClaim.id), func.coalesce(func.sum(InsuranceClaim.amount), 0.0))
            .where(*conditions)
            .group_by(InsuranceClaim.status)
        )
        claim_counts: dict[str, int] = {}
        total_amount = 0.0
        for row in (await self.db.execute(claims_q)).all():
            st_val = str(row[0])
            claim_counts[st_val] = row[1]
            total_amount += float(row[2])

        # Pre-authorizations
        preauth_conditions: list[Any] = []
        if actor_role == Role.PATIENT and patient:
            preauth_conditions.append(InsurancePreAuthorization.patient_id == patient.id)
        elif actor_role == Role.HOSPITAL_ADMIN and hosp:
            preauth_conditions.append(InsurancePreAuthorization.hospital_id == hosp.id)
        elif actor_role == Role.INSURANCE_AGENT:
            preauth_conditions.append(InsurancePreAuthorization.policy_id.in_(owned_policy_ids))

        preauth_q = (
            select(InsurancePreAuthorization.status, func.count(InsurancePreAuthorization.id))
            .where(*preauth_conditions)
            .group_by(InsurancePreAuthorization.status)
        )
        preauth_counts: dict[str, int] = {}
        for row in (await self.db.execute(preauth_q)).all():
            preauth_counts[str(row[0])] = row[1]

        return InsuranceAnalyticsOut(
            total_claims=sum(claim_counts.values()),
            claims_by_status=claim_counts,
            total_claimed_amount=round(total_amount, 2),
            pre_authorizations_total=sum(preauth_counts.values()),
            pre_authorizations_by_status=preauth_counts,
            date_from=date_from,
            date_to=date_to,
        )

    # -----------------------------------------------------------------------
    # 10. Emergency & Critical Care Analytics
    # -----------------------------------------------------------------------

    async def get_emergency_analytics(
        self,
        user: User,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> EmergencyAnalyticsOut:
        """Aggregate emergency registries, break-glass access grants, and resource readiness."""
        self._validate_date_range(date_from, date_to)

        actor_role = user.effective_role
        now = _now_utc()

        # Role-based scoping for grants, emergency PHI records, ambulances, and blood banks
        grant_conditions: list[Any] = []
        info_conditions: list[Any] = []
        amb_conditions: list[Any] = []
        bb_conditions: list[Any] = []

        if actor_role == Role.PATIENT:
            patient = await self._get_patient_profile(user.id)
            if not patient:
                return EmergencyAnalyticsOut(date_from=date_from, date_to=date_to)
            grant_conditions.append(EmergencyAccessGrant.patient_id == patient.id)
            info_conditions.append(EmergencyPatientInfo.patient_id == patient.id)
        elif actor_role in (Role.DOCTOR, Role.NURSE, Role.PARAMEDIC):
            grant_conditions.append(EmergencyAccessGrant.actor_user_id == user.id)
            granted_patient_ids = select(EmergencyAccessGrant.patient_id).where(
                EmergencyAccessGrant.actor_user_id == user.id,
                EmergencyAccessGrant.expires_at > now,
                EmergencyAccessGrant.revoked_at.is_(None),
            )
            info_conditions.append(EmergencyPatientInfo.patient_id.in_(granted_patient_ids))
        elif actor_role == Role.HOSPITAL_ADMIN:
            hosp = await self._get_hospital_profile(user.id)
            if not hosp:
                return EmergencyAnalyticsOut(date_from=date_from, date_to=date_to)
            doc_user_ids = list(
                (
                    await self.db.execute(
                        select(DoctorProfile.user_id).where(DoctorProfile.hospital_id == hosp.id)
                    )
                ).scalars().all()
            )
            if doc_user_ids:
                grant_conditions.append(EmergencyAccessGrant.actor_user_id.in_(doc_user_ids))
                granted_patient_ids = select(EmergencyAccessGrant.patient_id).where(
                    EmergencyAccessGrant.actor_user_id.in_(doc_user_ids),
                    EmergencyAccessGrant.expires_at > now,
                    EmergencyAccessGrant.revoked_at.is_(None),
                )
                info_conditions.append(EmergencyPatientInfo.patient_id.in_(granted_patient_ids))
            else:
                grant_conditions.append(False)
                info_conditions.append(False)
            if hosp.city:
                amb_conditions.append(AmbulanceService.city == hosp.city)
            bb_conditions.append(BloodBank.hospital_id == hosp.id)
        elif actor_role != Role.SYSTEM_ADMIN:
            return EmergencyAnalyticsOut(date_from=date_from, date_to=date_to)

        active_grants_q = select(func.count(EmergencyAccessGrant.id)).where(
            *grant_conditions,
            EmergencyAccessGrant.expires_at > now,
            EmergencyAccessGrant.revoked_at.is_(None),
        )
        expired_grants_q = select(func.count(EmergencyAccessGrant.id)).where(
            *grant_conditions,
            (EmergencyAccessGrant.expires_at <= now) | EmergencyAccessGrant.revoked_at.is_not(None),
        )

        active_grants = (await self.db.execute(active_grants_q)).scalar() or 0
        expired_grants = (await self.db.execute(expired_grants_q)).scalar() or 0

        # Emergency info records (strictly scoped by actor)
        info_q = select(func.count(EmergencyPatientInfo.id)).where(*info_conditions)
        total_info = (await self.db.execute(info_q)).scalar() or 0

        # Ambulances
        tot_amb_q = select(func.count(AmbulanceService.id)).where(*amb_conditions)
        avail_amb_q = select(func.count(AmbulanceService.id)).where(
            *amb_conditions, AmbulanceService.availability_status == "AVAILABLE"
        )
        total_amb = (await self.db.execute(tot_amb_q)).scalar() or 0
        avail_amb = (await self.db.execute(avail_amb_q)).scalar() or 0

        # Blood banks (hospital-scoped when hospital admin)
        bb_q = select(func.count(BloodBank.id)).where(*bb_conditions)
        total_bb = (await self.db.execute(bb_q)).scalar() or 0

        if bb_conditions:
            hosp_bb_ids = select(BloodBank.id).where(*bb_conditions)
            ba_q = select(func.count(BloodAvailability.id)).where(
                BloodAvailability.blood_bank_id.in_(hosp_bb_ids),
                BloodAvailability.availability_status == "AVAILABLE",
            )
        else:
            ba_q = select(func.count(BloodAvailability.id)).where(
                BloodAvailability.availability_status == "AVAILABLE"
            )
        total_units = (await self.db.execute(ba_q)).scalar() or 0

        return EmergencyAnalyticsOut(
            emergency_info_records=total_info,
            active_access_grants=active_grants,
            expired_access_grants=expired_grants,
            total_ambulances=total_amb,
            available_ambulances=avail_amb,
            total_blood_banks=total_bb,
            blood_units_available=int(total_units),
            date_from=date_from,
            date_to=date_to,
        )

    # -----------------------------------------------------------------------
    # 11. Notification Domain Analytics
    # -----------------------------------------------------------------------

    async def get_notification_analytics(
        self,
        user: User,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> NotificationAnalyticsOut:
        """Aggregate notification volume, read status, and channel dispositions."""
        self._validate_date_range(date_from, date_to)

        conditions: list[Any] = []
        if user.effective_role != Role.SYSTEM_ADMIN:
            conditions.append(Notification.user_id == user.id)

        if date_from:
            conditions.append(Notification.created_at >= date_from)
        if date_to:
            conditions.append(Notification.created_at <= date_to)

        # Unread vs Read
        read_q = (
            select(Notification.is_read, func.count(Notification.id))
            .where(*conditions)
            .group_by(Notification.is_read)
        )
        read_counts: dict[bool, int] = {}
        for row in (await self.db.execute(read_q)).all():
            read_counts[bool(row[0])] = row[1]

        # By Type
        type_q = (
            select(Notification.type, func.count(Notification.id))
            .where(*conditions)
            .group_by(Notification.type)
        )
        type_counts: dict[str, int] = {}
        for row in (await self.db.execute(type_q)).all():
            type_counts[str(row[0])] = row[1]

        # By Channel
        chan_q = (
            select(Notification.channel, func.count(Notification.id))
            .where(*conditions)
            .group_by(Notification.channel)
        )
        channel_counts: dict[str, int] = {}
        for row in (await self.db.execute(chan_q)).all():
            channel_counts[str(row[0])] = row[1]

        total = sum(type_counts.values())
        return NotificationAnalyticsOut(
            total_notifications=total,
            unread_notifications=read_counts.get(False, 0),
            read_notifications=read_counts.get(True, 0),
            notifications_by_type=type_counts,
            notifications_by_channel=channel_counts,
            date_from=date_from,
            date_to=date_to,
        )

    # -----------------------------------------------------------------------
    # 12. Audit Analytics & Trail Access
    # -----------------------------------------------------------------------

    async def get_audit_logs(
        self,
        user: User,
        date_from: datetime | None,
        date_to: datetime | None,
        action: str | None,
        entity_type: str | None,
        limit: int,
        offset: int,
    ) -> AuditAnalyticsResponse:
        """Secure paginated audit trail access for system and facility administrators."""
        actor_role = user.effective_role
        if actor_role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.HR_ADMIN, Role.QUALITY_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Audit trail access is restricted to system, facility, HR, and quality administrators",
            )

        self._validate_date_range(date_from, date_to)

        conditions: list[Any] = []
        if actor_role in (Role.HOSPITAL_ADMIN, Role.HR_ADMIN, Role.QUALITY_ADMIN):
            from app.models.hr_quality import HrStaffMember

            hosp = await self._get_hospital_profile(user.id)
            if not hosp:
                staff_hid = await self.db.scalar(
                    select(HrStaffMember.hospital_id)
                    .where(HrStaffMember.user_id == user.id, HrStaffMember.hospital_id.is_not(None))
                    .limit(1)
                )
                if staff_hid is not None:
                    hosp = await self.db.get(Hospital, staff_hid)
            if not hosp:
                return AuditAnalyticsResponse(items=[], total=0, limit=limit, offset=offset)
            doc_user_ids = list(
                (
                    await self.db.execute(
                        select(DoctorProfile.user_id).where(DoctorProfile.hospital_id == hosp.id)
                    )
                )
                .scalars()
                .all()
            )
            staff_user_ids = list(
                (
                    await self.db.execute(
                        select(HrStaffMember.user_id).where(
                            HrStaffMember.hospital_id == hosp.id,
                            HrStaffMember.user_id.is_not(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
            scoped_actors = list({user.id, *doc_user_ids, *staff_user_ids})
            # Filter audit records to facility-bound actors or target hospital entity
            conditions.append(
                (AuditLog.user_id.in_(scoped_actors))
                | (AuditLog.entity_id == str(hosp.id))
            )
            if actor_role == Role.HR_ADMIN:
                conditions.append(AuditLog.entity_type.in_(["hr_staff_record", "hr_workforce", "hr_payroll", "user"]))
            elif actor_role == Role.QUALITY_ADMIN:
                conditions.append(
                    AuditLog.entity_type.in_(["clinical_quality_audit", "quality_corrective_action", "quality_indicator"])
                )

        if date_from:
            conditions.append(AuditLog.created_at >= date_from)
        if date_to:
            conditions.append(AuditLog.created_at <= date_to)
        if action:
            conditions.append(AuditLog.action == action)
        if entity_type:
            conditions.append(AuditLog.entity_type == entity_type)

        count_q = select(func.count(AuditLog.id)).where(*conditions)
        total = (await self.db.execute(count_q)).scalar() or 0

        logs_q = (
            select(AuditLog)
            .where(*conditions)
            .order_by(AuditLog.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        logs = (await self.db.execute(logs_q)).scalars().all()

        items = [
            AuditLogItemOut(
                id=log.id,
                action=log.action,
                entity_type=log.entity_type,
                entity_id=log.entity_id,
                user_id=log.user_id,
                ip_address=log.ip_address,
                user_agent=log.user_agent,
                created_at=log.created_at,
            )
            for log in logs
        ]

        return AuditAnalyticsResponse(
            items=items,
            total=total,
            limit=limit,
            offset=offset,
        )

    # -----------------------------------------------------------------------
    # 13. System Health & Observability
    # -----------------------------------------------------------------------

    async def get_system_health(self, user: User) -> SystemHealthOut:
        """Role-restricted operational health status with zero credential leakage."""
        if user.effective_role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Operational system health metrics are restricted to administrators",
            )

        # Verify PostgreSQL database responsiveness
        db_connected = True
        try:
            await self.db.execute(select(1))
        except Exception:
            db_connected = False

        subsystems = {
            "api_v2_core": "OPERATIONAL",
            "postgresql_database": "CONNECTED" if db_connected else "DISCONNECTED",
            "in_app_notification_persistence": "OPERATIONAL",
            "external_notification_transports": "DEFERRED_UNCONFIGURED_VENDOR_CREDENTIALS",
            "telemedicine_control_plane": "OPERATIONAL",
            "telemedicine_media_plane": "DEFERRED_MEDIA_LAYER",
            "regulatory_audit_logging": "OPERATIONAL",
            "analytics_intelligence_engine": "ACTIVE_READ_ONLY",
        }

        return SystemHealthOut(
            status="HEALTHY" if db_connected else "DEGRADED",
            api_version="v2",
            database_connected=db_connected,
            migration_baseline="0011_reference_catalogs_and_provenance",
            subsystems=subsystems,
            checked_at=_now_utc(),
        )

    # -----------------------------------------------------------------------
    # 14. Patient Timeline Events
    # -----------------------------------------------------------------------

    async def get_patient_timeline(
        self,
        user: User,
        patient_id: uuid.UUID,
        page: int,
        limit: int,
    ) -> TimelineResponse:
        """Paginated chronological timeline events for a patient."""
        target_profile = await self.db.get(PatientProfile, patient_id)
        if not target_profile:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")

        await self._verify_patient_scope_access(user, target_profile)

        count_q = select(func.count(HealthTimelineEvent.id)).where(HealthTimelineEvent.patient_id == patient_id)
        total = (await self.db.execute(count_q)).scalar() or 0

        events_q = (
            select(HealthTimelineEvent)
            .where(HealthTimelineEvent.patient_id == patient_id)
            .order_by(HealthTimelineEvent.event_date.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        events = (await self.db.execute(events_q)).scalars().all()

        items = [
            TimelineEventOut(
                id=str(e.id),
                event_type=e.event_type,
                event_date=e.event_date,
                title=e.title,
                description=e.description,
                source_table=e.source_table,
                source_id=e.source_id,
            )
            for e in events
        ]

        return TimelineResponse(
            events=items,
            total=total,
            page=page,
            limit=limit,
        )
