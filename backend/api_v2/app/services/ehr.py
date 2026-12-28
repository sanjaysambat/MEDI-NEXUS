"""MediNexus AI API v2 - EHR and Clinical Medical Records Service.

Consolidates patient timeline, clinical records, diagnostic reports, prescriptions,
and appointments into a unified, secure electronic health record interface.
"""

from collections.abc import Sequence
from datetime import datetime, timezone
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.consent import Consent
from app.models.diagnostic_order import LabOrder
from app.models.diagnostic_report import MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.laboratory import Laboratory
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.pharmacy import Pharmacy
from app.models.prescription import Prescription
from app.models.user import Role, User
from app.schemas.diagnostic_order import DiagnosticOrderOut
from app.schemas.diagnostic_report import DiagnosticReportOut
from app.schemas.ehr import (
    EHROverviewResponse,
    TimelineEvent,
    TimelineResponse,
)
from app.schemas.medical_record import (
    MedicalRecordIn,
    MedicalRecordListResponse,
    MedicalRecordOut,
    MedicalRecordPatch,
)
from app.schemas.prescription import PrescriptionOut
from app.services.lab_report_pdf import (
    SIGNATURE_SCHEME_LABEL,
    parse_appointment_id_from_order_notes,
    parse_report_integrity_tags,
)


class EHRService:
    """Service orchestrating Electronic Health Record operations and clinical timeline synthesis."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _log_audit(
        self,
        user_id: uuid.UUID | None,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        """Helper to append an audit log entry for compliance tracking."""
        try:
            entry = AuditLog(
                user_id=user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                log_metadata=metadata,
            )
            self.db.add(entry)
            await self.db.commit()
        except Exception:
            # Audit failures should never corrupt core transaction if schema or constraints mismatch
            await self.db.rollback()

    async def _get_patient_profile(self, user_id: uuid.UUID) -> PatientProfile:
        q = select(PatientProfile).where(PatientProfile.user_id == user_id)
        pat = (await self.db.execute(q)).scalar_one_or_none()
        if not pat:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found",
            )
        return pat

    async def _get_doctor_profile(self, user_id: uuid.UUID) -> DoctorProfile:
        q = select(DoctorProfile).where(DoctorProfile.user_id == user_id)
        doc = (await self.db.execute(q)).scalar_one_or_none()
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor profile not found",
            )
        if doc.verification != VerificationStatus.VERIFIED:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Doctor profile must be verified for clinical access",
            )
        return doc

    async def check_doctor_patient_access(
        self, doctor_profile_id: uuid.UUID, patient_profile_id: uuid.UUID
    ) -> tuple[bool, str]:
        """Centralized clinical authorization verifying direct clinical relationship or active consent."""
        # 1. Direct consultation appointment relationship
        patient = await self.db.get(PatientProfile, patient_profile_id)
        if not patient:
            return False, "PATIENT_NOT_FOUND"

        appt_q = select(func.count(Appointment.id)).where(
            Appointment.doctor_id == doctor_profile_id,
            Appointment.patient_user_id == patient.user_id,
        )
        has_appt = (await self.db.execute(appt_q)).scalar_one() > 0
        if has_appt:
            return True, "DIRECT_APPOINTMENT_RELATIONSHIP"

        # 2. Author of existing clinical record
        rec_q = select(func.count(MedicalRecord.id)).where(
            MedicalRecord.doctor_id == doctor_profile_id,
            MedicalRecord.patient_id == patient_profile_id,
        )
        has_rec = (await self.db.execute(rec_q)).scalar_one() > 0
        if has_rec:
            return True, "AUTHORING_CLINICIAN"

        # 3. Active, non-revoked clinical sharing patient consent grant
        doc_tag = f"doctor:{doctor_profile_id}"
        doc_id_str = str(doctor_profile_id)
        clinical_consent_types = (
            "ALL",
            "MEDICAL_DATA_USE",
            "EHR_ACCESS",
            "MEDICAL_RECORD",
            "MEDICAL_RECORDS_ACCESS",
            "LAB_REPORT",
            "PRESCRIPTION",
            "PRESCRIPTION_ACCESS",
            "DIAGNOSTIC_ACCESS",
            "DIAGNOSIS",
            "CLINICAL",
            "CLINICAL_AI_ACCESS",
            "TELEMEDICINE_ACCESS",
        )
        consent_q = select(Consent).where(
            Consent.user_id == patient.user_id,
            Consent.granted == True,
            Consent.revoked_at.is_(None),
            func.upper(Consent.consent_type).in_(clinical_consent_types),
            or_(Consent.source == doc_tag, Consent.source == doc_id_str),
        )
        consents = (await self.db.execute(consent_q)).scalars().all()
        now = datetime.now(timezone.utc)
        for c in consents:
            is_expired = False
            if c.version and c.version.startswith("exp:"):
                try:
                    exp_val = c.version.split("exp:")[1].split("|")[0].strip()
                    exp_dt = (
                        datetime.fromtimestamp(int(exp_val), tz=timezone.utc)
                        if exp_val.isdigit()
                        else datetime.fromisoformat(exp_val)
                    )
                    if exp_dt.tzinfo is None:
                        exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                    if now > exp_dt:
                        is_expired = True
                except Exception:
                    # Fail closed if expiration metadata is malformed
                    is_expired = True
            if not is_expired:
                return True, "CONSENT_GRANTED"

        return False, "NO_RELATIONSHIP_OR_CONSENT"

    async def get_patient_ehr_overview(self, user: User) -> EHROverviewResponse:
        """Consolidated EHR overview for an authenticated patient."""
        if user.effective_role != Role.PATIENT:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only patient accounts can access personal EHR overview",
            )
        pat = await self._get_patient_profile(user.id)

        # 1. Total summary counts
        total_records = (
            await self.db.execute(
                select(func.count(MedicalRecord.id)).where(MedicalRecord.patient_id == pat.id)
            )
        ).scalar_one()

        total_reports = (
            await self.db.execute(
                select(func.count(MedicalReport.id)).where(
                    MedicalReport.patient_id == pat.id, MedicalReport.status == "verified"
                )
            )
        ).scalar_one()

        total_rx = (
            await self.db.execute(
                select(func.count(Prescription.id)).where(Prescription.patient_id == pat.id)
            )
        ).scalar_one()

        total_appts = (
            await self.db.execute(
                select(func.count(Appointment.id)).where(Appointment.patient_user_id == user.id)
            )
        ).scalar_one()

        total_lab_orders = (
            await self.db.execute(
                select(func.count(LabOrder.id)).where(LabOrder.patient_id == pat.id)
            )
        ).scalar_one()

        # 2. Latest records
        rec_q = (
            select(MedicalRecord, User.full_name.label("doctor_name"))
            .outerjoin(DoctorProfile, DoctorProfile.id == MedicalRecord.doctor_id)
            .outerjoin(User, User.id == DoctorProfile.user_id)
            .where(MedicalRecord.patient_id == pat.id)
            .order_by(desc(MedicalRecord.created_at))
            .limit(5)
        )
        rec_rows = (await self.db.execute(rec_q)).all()
        latest_records = [
            MedicalRecordOut(
                id=r.id,
                patient_id=r.patient_id,
                doctor_id=r.doctor_id,
                doctor_name=doc_name,
                hospital_id=r.hospital_id,
                appointment_id=r.appointment_id,
                record_type=r.record_type,
                title=r.title,
                description=r.description,
                diagnosis_notes=r.diagnosis_notes,
                clinical_notes=r.clinical_notes,
                ai_generated=r.ai_generated,
                authored_by_clinician=r.authored_by_clinician,
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
            for r, doc_name in rec_rows
        ]

        # 3. Latest verified reports
        rep_q = (
            select(MedicalReport)
            .where(MedicalReport.patient_id == pat.id, MedicalReport.status == "verified")
            .order_by(desc(MedicalReport.created_at))
            .limit(5)
        )
        reports = (await self.db.execute(rep_q)).scalars().all()
        latest_reports = [DiagnosticReportOut.model_validate(rep) for rep in reports]

        # 4. Recent prescriptions
        rx_q = (
            select(Prescription, User.full_name.label("doctor_name"))
            .outerjoin(DoctorProfile, DoctorProfile.id == Prescription.doctor_id)
            .outerjoin(User, User.id == DoctorProfile.user_id)
            .where(Prescription.patient_id == pat.id)
            .order_by(desc(Prescription.created_at))
            .limit(5)
        )
        rx_rows = (await self.db.execute(rx_q)).all()
        recent_prescriptions = [
            PrescriptionOut(
                id=rx.id,
                patient_id=rx.patient_id,
                doctor_id=rx.doctor_id,
                doctor_name=doc_name,
                appointment_id=rx.appointment_id,
                status=rx.status,
                issued_at=rx.issued_at,
                expires_at=rx.expires_at,
                notes=rx.notes,
                created_at=rx.created_at,
                items=[],
            )
            for rx, doc_name in rx_rows
        ]

        # 5. Recent diagnostic orders
        lab_ord_q = (
            select(LabOrder, Laboratory.name.label("lab_name"))
            .outerjoin(Laboratory, Laboratory.id == LabOrder.laboratory_id)
            .where(LabOrder.patient_id == pat.id)
            .order_by(desc(LabOrder.created_at))
            .limit(5)
        )
        lab_rows = (await self.db.execute(lab_ord_q)).all()
        recent_diagnostics = [
            DiagnosticOrderOut(
                id=o.id,
                patient_id=o.patient_id,
                doctor_id=o.doctor_id,
                laboratory_id=o.laboratory_id,
                laboratory_name=lname,
                status=o.status,
                order_notes=o.order_notes,
                created_at=o.created_at,
                results=[],
            )
            for o, lname in lab_rows
        ]

        await self._log_audit(
            user_id=user.id,
            action="VIEW_EHR_OVERVIEW",
            entity_type="ehr",
            entity_id=str(pat.id),
        )

        return EHROverviewResponse(
            patient={
                "id": str(pat.id),
                "blood_group": pat.blood_group,
                "gender": pat.gender,
                "city": pat.city,
                "emergency_notes": pat.emergency_notes,
            },
            summary={
                "total_records": total_records,
                "total_reports": total_reports,
                "total_prescriptions": total_rx,
                "total_appointments": total_appts,
                "total_lab_orders": total_lab_orders,
            },
            latest_records=latest_records,
            latest_reports=latest_reports,
            recent_prescriptions=recent_prescriptions,
            recent_diagnostics=recent_diagnostics,
        )

    async def get_patient_timeline(
        self,
        user: User,
        patient_id: uuid.UUID | None = None,
        event_type_filter: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> TimelineResponse:
        """Synthesize unified chronological clinical event timeline from clinical records."""
        target_patient_profile: PatientProfile

        actor_role = user.effective_role
        if actor_role == Role.PATIENT:
            own_pat = await self._get_patient_profile(user.id)
            if patient_id and patient_id != own_pat.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: You can only view your own clinical timeline",
                )
            target_patient_profile = own_pat
        elif actor_role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if not patient_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Clinician must specify target patient_id to view timeline",
                )
            target_patient_profile = await self.db.get(PatientProfile, patient_id)
            if not target_patient_profile:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Target patient profile not found",
                )
            allowed, _ = await self.check_doctor_patient_access(doc.id, patient_id)
            if not allowed:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="No clinical relationship or active consent exists with this patient",
                )
        elif actor_role == Role.SYSTEM_ADMIN:
            if not patient_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Administrator must specify target patient_id",
                )
            target_patient_profile = await self.db.get(PatientProfile, patient_id)
            if not target_patient_profile:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Target patient profile not found",
                )
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role to inspect clinical timeline",
            )

        pat_id = target_patient_profile.id
        pat_user_id = target_patient_profile.user_id

        events: list[TimelineEvent] = []

        # 1. Fetch MedicalRecords
        rec_q = (
            select(MedicalRecord, User.full_name.label("doctor_name"))
            .outerjoin(DoctorProfile, DoctorProfile.id == MedicalRecord.doctor_id)
            .outerjoin(User, User.id == DoctorProfile.user_id)
            .where(MedicalRecord.patient_id == pat_id)
        )
        rec_rows = (await self.db.execute(rec_q)).all()
        for r, dname in rec_rows:
            events.append(
                TimelineEvent(
                    event_id=f"medrec_{r.id}",
                    event_type="CLINICAL_RECORD",
                    title=r.title,
                    description=r.diagnosis_notes or r.description or r.clinical_notes,
                    event_date=r.created_at,
                    source_table="medical_records",
                    source_id=str(r.id),
                    doctor_id=r.doctor_id,
                    doctor_name=dname,
                    status=r.record_type,
                    metadata={"record_type": r.record_type, "appointment_id": str(r.appointment_id) if r.appointment_id else None},
                )
            )

        # 2. Fetch MedicalReports (Verified)
        rep_q = select(MedicalReport).where(
            MedicalReport.patient_id == pat_id, MedicalReport.status == "verified"
        )
        reports = (await self.db.execute(rep_q)).scalars().all()
        for rep in reports:
            events.append(
                TimelineEvent(
                    event_id=f"rep_{rep.id}",
                    event_type="LAB_REPORT",
                    title=f"Diagnostic Report ({rep.report_type})",
                    description=rep.report_text[:200] if rep.report_text else "Diagnostic Report Verified",
                    event_date=rep.created_at,
                    source_table="medical_reports",
                    source_id=str(rep.id),
                    doctor_id=rep.doctor_id,
                    status=rep.status,
                    metadata={"report_type": rep.report_type},
                )
            )

        # 3. Fetch Prescriptions
        rx_q = (
            select(Prescription, User.full_name.label("doctor_name"))
            .outerjoin(DoctorProfile, DoctorProfile.id == Prescription.doctor_id)
            .outerjoin(User, User.id == DoctorProfile.user_id)
            .where(Prescription.patient_id == pat_id)
        )
        rx_rows = (await self.db.execute(rx_q)).all()
        for rx, dname in rx_rows:
            events.append(
                TimelineEvent(
                    event_id=f"rx_{rx.id}",
                    event_type="PRESCRIPTION",
                    title=f"Prescription ({rx.status.upper()})",
                    description=rx.notes or "Prescription issued by physician",
                    event_date=rx.issued_at or rx.created_at,
                    source_table="prescriptions",
                    source_id=str(rx.id),
                    doctor_id=rx.doctor_id,
                    doctor_name=dname,
                    status=rx.status,
                    metadata={"appointment_id": str(rx.appointment_id) if rx.appointment_id else None},
                )
            )

        # 4. Fetch Appointments
        appt_q = (
            select(Appointment, User.full_name.label("doctor_name"))
            .outerjoin(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
            .outerjoin(User, User.id == DoctorProfile.user_id)
            .where(Appointment.patient_user_id == pat_user_id)
        )
        appt_rows = (await self.db.execute(appt_q)).all()
        for appt, dname in appt_rows:
            events.append(
                TimelineEvent(
                    event_id=f"appt_{appt.id}",
                    event_type="APPOINTMENT",
                    title=f"Consultation: {appt.appointment_type}",
                    description=appt.reason or appt.doctor_notes or "Clinical Consultation",
                    event_date=appt.start_time,
                    source_table="appointments",
                    source_id=str(appt.id),
                    doctor_id=appt.doctor_id,
                    doctor_name=dname,
                    status=appt.status.value if hasattr(appt.status, "value") else str(appt.status),
                    metadata={"appointment_type": appt.appointment_type},
                )
            )

        # Filter by event_type
        if event_type_filter:
            events = [e for e in events if e.event_type.upper() == event_type_filter.upper()]

        # Filter by date ranges
        if date_from:
            events = [e for e in events if e.event_date >= date_from]
        if date_to:
            events = [e for e in events if e.event_date <= date_to]

        # Sort newest first
        events.sort(key=lambda x: x.event_date, reverse=True)

        total = len(events)
        paged_events = events[skip : skip + limit]
        page = (skip // limit) + 1 if limit > 0 else 1

        await self._log_audit(
            user_id=user.id,
            action="VIEW_EHR_TIMELINE",
            entity_type="ehr_timeline",
            entity_id=str(pat_id),
            metadata={"events_count": total},
        )

        return TimelineResponse(
            items=paged_events,
            total=total,
            page=page,
            page_size=limit,
        )

    async def list_records(
        self,
        user: User,
        patient_id: uuid.UUID | None = None,
        record_type: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> MedicalRecordListResponse:
        """Query clinical medical records respecting patient and doctor authorization."""
        q = (
            select(MedicalRecord, User.full_name.label("doctor_name"))
            .outerjoin(DoctorProfile, DoctorProfile.id == MedicalRecord.doctor_id)
            .outerjoin(User, User.id == DoctorProfile.user_id)
        )

        actor_role = user.effective_role
        if actor_role == Role.PATIENT:
            pat = await self._get_patient_profile(user.id)
            if patient_id and patient_id != pat.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: You can only view your own medical records",
                )
            q = q.where(MedicalRecord.patient_id == pat.id)

        elif actor_role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if patient_id:
                allowed, _ = await self.check_doctor_patient_access(doc.id, patient_id)
                if not allowed:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="No clinical relationship or active consent exists with this patient",
                    )
                q = q.where(MedicalRecord.patient_id == patient_id)
            else:
                q = q.where(MedicalRecord.doctor_id == doc.id)

        elif actor_role == Role.SYSTEM_ADMIN:
            if patient_id:
                q = q.where(MedicalRecord.patient_id == patient_id)
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role to list medical records",
            )

        if record_type:
            q = q.where(MedicalRecord.record_type == record_type)

        count_q = select(func.count()).select_from(q.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        paged_q = q.order_by(desc(MedicalRecord.created_at)).offset(skip).limit(limit)
        rows = (await self.db.execute(paged_q)).all()

        items = [
            MedicalRecordOut(
                id=rec.id,
                patient_id=rec.patient_id,
                doctor_id=rec.doctor_id,
                doctor_name=dname,
                hospital_id=rec.hospital_id,
                appointment_id=rec.appointment_id,
                record_type=rec.record_type,
                title=rec.title,
                description=rec.description,
                diagnosis_notes=rec.diagnosis_notes,
                clinical_notes=rec.clinical_notes,
                ai_generated=rec.ai_generated,
                authored_by_clinician=rec.authored_by_clinician,
                created_at=rec.created_at,
                updated_at=rec.updated_at,
            )
            for rec, dname in rows
        ]

        page = (skip // limit) + 1 if limit > 0 else 1
        return MedicalRecordListResponse(
            items=items,
            total=total,
            page=page,
            page_size=limit,
        )

    async def get_record(self, user: User, record_id: uuid.UUID) -> MedicalRecordOut:
        """Fetch single clinical medical record validating authorization."""
        q = (
            select(MedicalRecord, User.full_name.label("doctor_name"))
            .outerjoin(DoctorProfile, DoctorProfile.id == MedicalRecord.doctor_id)
            .outerjoin(User, User.id == DoctorProfile.user_id)
            .where(MedicalRecord.id == record_id)
        )
        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical record not found",
            )
        rec, dname = row

        if user.role == Role.PATIENT:
            pat = await self._get_patient_profile(user.id)
            if rec.patient_id != pat.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Medical record not found",
                )
        elif user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if rec.doctor_id != doc.id:
                allowed, _ = await self.check_doctor_patient_access(doc.id, rec.patient_id)
                if not allowed:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Medical record not found",
                    )
        elif user.role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role for medical record",
            )

        await self._log_audit(
            user_id=user.id,
            action="VIEW_MEDICAL_RECORD",
            entity_type="medical_record",
            entity_id=str(rec.id),
        )

        return MedicalRecordOut(
            id=rec.id,
            patient_id=rec.patient_id,
            doctor_id=rec.doctor_id,
            doctor_name=dname,
            hospital_id=rec.hospital_id,
            appointment_id=rec.appointment_id,
            record_type=rec.record_type,
            title=rec.title,
            description=rec.description,
            diagnosis_notes=rec.diagnosis_notes,
            clinical_notes=rec.clinical_notes,
            ai_generated=rec.ai_generated,
            authored_by_clinician=rec.authored_by_clinician,
            created_at=rec.created_at,
            updated_at=rec.updated_at,
        )

    async def create_record(self, user: User, data: MedicalRecordIn) -> MedicalRecordOut:
        """Create a clinician-authored clinical medical record (Doctor / Admin only)."""
        doctor_id: uuid.UUID | None = None
        dname: str | None = None

        if user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            doctor_id = doc.id
            dname = user.full_name
            # Verify clinical relationship or consent
            allowed, _ = await self.check_doctor_patient_access(doc.id, data.patient_id)
            if not allowed:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="No clinical relationship or active consent exists with this patient",
                )
        elif user.role == Role.SYSTEM_ADMIN:
            pass
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only clinicians and administrators can author medical records",
            )

        # Validate target patient exists
        patient = await self.db.get(PatientProfile, data.patient_id)
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target patient profile not found",
            )

        # Validate appointment if provided
        if data.appointment_id:
            appt = await self.db.get(Appointment, data.appointment_id)
            if not appt:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Referenced consultation appointment not found",
                )
            if appt.patient_user_id != patient.user_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Referenced appointment does not belong to the target patient",
                )
            if doctor_id and appt.doctor_id != doctor_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Referenced appointment was not conducted by the authoring doctor",
                )

        record = MedicalRecord(
            patient_id=data.patient_id,
            doctor_id=doctor_id,
            hospital_id=None,
            appointment_id=data.appointment_id,
            record_type=data.record_type,
            title=data.title,
            description=data.description,
            diagnosis_notes=data.diagnosis_notes,
            clinical_notes=data.clinical_notes,
            ai_generated=False,
            authored_by_clinician=True,
        )
        self.db.add(record)
        await self.db.commit()
        await self.db.refresh(record)

        await self._log_audit(
            user_id=user.id,
            action="CREATE_MEDICAL_RECORD",
            entity_type="medical_record",
            entity_id=str(record.id),
        )

        return MedicalRecordOut(
            id=record.id,
            patient_id=record.patient_id,
            doctor_id=record.doctor_id,
            doctor_name=dname,
            hospital_id=record.hospital_id,
            appointment_id=record.appointment_id,
            record_type=record.record_type,
            title=record.title,
            description=record.description,
            diagnosis_notes=record.diagnosis_notes,
            clinical_notes=record.clinical_notes,
            ai_generated=record.ai_generated,
            authored_by_clinician=record.authored_by_clinician,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

    async def update_record(
        self, user: User, record_id: uuid.UUID, data: MedicalRecordPatch
    ) -> MedicalRecordOut:
        """Update clinical notes or diagnosis on a medical record (Authoring Doctor / Admin)."""
        record = await self.db.get(MedicalRecord, record_id)
        if not record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical record not found",
            )

        if user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if record.doctor_id != doc.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only the authoring clinician can modify this medical record",
                )
        elif user.role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the authoring clinician or an administrator can update medical records",
            )

        if data.title is not None:
            record.title = data.title
        if data.record_type is not None:
            record.record_type = data.record_type
        if data.description is not None:
            record.description = data.description
        if data.diagnosis_notes is not None:
            record.diagnosis_notes = data.diagnosis_notes
        if data.clinical_notes is not None:
            record.clinical_notes = data.clinical_notes

        await self.db.commit()
        await self.db.refresh(record)

        await self._log_audit(
            user_id=user.id,
            action="UPDATE_MEDICAL_RECORD",
            entity_type="medical_record",
            entity_id=str(record.id),
        )

        dname: str | None = None
        if record.doctor_id:
            d_res = await self.db.execute(
                select(User.full_name)
                .join(DoctorProfile, DoctorProfile.user_id == User.id)
                .where(DoctorProfile.id == record.doctor_id)
            )
            dname = d_res.scalar_one_or_none()

        return MedicalRecordOut(
            id=record.id,
            patient_id=record.patient_id,
            doctor_id=record.doctor_id,
            doctor_name=dname,
            hospital_id=record.hospital_id,
            appointment_id=record.appointment_id,
            record_type=record.record_type,
            title=record.title,
            description=record.description,
            diagnosis_notes=record.diagnosis_notes,
            clinical_notes=record.clinical_notes,
            ai_generated=record.ai_generated,
            authored_by_clinician=record.authored_by_clinician,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

    async def _to_enriched_report_out(self, report: MedicalReport) -> DiagnosticReportOut:
        """Build DiagnosticReportOut with non-fabricated PDF availability and integrity metadata."""
        tags = parse_report_integrity_tags(report.report_text)
        order_id: uuid.UUID | None = None
        if tags.get("order_id"):
            try:
                order_id = uuid.UUID(tags["order_id"])  # type: ignore[arg-type]
            except ValueError:
                order_id = None

        lab_name: str | None = None
        appt_id: uuid.UUID | None = None
        if order_id:
            order = await self.db.get(LabOrder, order_id)
            if order:
                appt_id = parse_appointment_id_from_order_notes(order.order_notes)
                if order.laboratory_id:
                    lab = await self.db.get(Laboratory, order.laboratory_id)
                    lab_name = lab.name if lab else None

        reviewer_name: str | None = None
        if report.reviewed_by:
            rev_user = await self.db.get(User, report.reviewed_by)
            reviewer_name = rev_user.full_name if rev_user else None

        pdf_available = bool(report.document_id and report.status == "verified")
        integrity_status = (
            "SEALED"
            if (pdf_available and tags.get("hmac_seal"))
            else ("UNVERIFIED" if report.status != "verified" else "NO_PDF_ATTACHED")
        )

        return DiagnosticReportOut(
            id=report.id,
            patient_id=report.patient_id,
            doctor_id=report.doctor_id,
            document_id=report.document_id,
            order_id=order_id,
            report_type=report.report_type,
            report_text=report.report_text,
            status=report.status,
            reviewed_by=report.reviewed_by,
            verified_by_name=reviewer_name,
            reviewed_at=report.reviewed_at,
            created_at=report.created_at,
            pdf_available=pdf_available,
            pdf_sha256=tags.get("pdf_sha256"),
            signature_scheme=SIGNATURE_SCHEME_LABEL if tags.get("hmac_seal") else None,
            integrity_status=integrity_status,
            laboratory_name=lab_name,
            appointment_id=appt_id,
        )

    async def list_reports(
        self,
        user: User,
        patient_id: uuid.UUID | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[DiagnosticReportOut]:
        """List verified diagnostic reports respecting patient/doctor authorization and consent."""
        q = select(MedicalReport).where(MedicalReport.status == "verified")

        if user.role == Role.PATIENT:
            pat = await self._get_patient_profile(user.id)
            if patient_id and patient_id != pat.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: You can only view your own diagnostic reports",
                )
            q = q.where(MedicalReport.patient_id == pat.id)
        elif user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if patient_id:
                allowed, _ = await self.check_doctor_patient_access(doc.id, patient_id)
                if not allowed:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="No clinical relationship or active consent exists with this patient",
                    )
                q = q.where(MedicalReport.patient_id == patient_id)
            else:
                q = q.where(MedicalReport.doctor_id == doc.id)
        elif user.role == Role.SYSTEM_ADMIN:
            if patient_id:
                q = q.where(MedicalReport.patient_id == patient_id)
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role to list diagnostic reports",
            )

        q = q.order_by(desc(MedicalReport.created_at)).offset(skip).limit(limit)
        reports = (await self.db.execute(q)).scalars().all()
        return [await self._to_enriched_report_out(r) for r in reports]

    async def get_report(self, user: User, report_id: uuid.UUID) -> DiagnosticReportOut:
        """Retrieve single diagnostic report verifying authorization and relationship/consent."""
        report = await self.db.get(MedicalReport, report_id)
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnostic report not found",
            )

        if user.role == Role.PATIENT:
            pat = await self._get_patient_profile(user.id)
            if report.patient_id != pat.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Diagnostic report not found",
                )
        elif user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if report.doctor_id != doc.id:
                allowed, _ = await self.check_doctor_patient_access(doc.id, report.patient_id)
                if not allowed:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Diagnostic report not found",
                    )
        elif user.role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role for diagnostic report",
            )

        await self._log_audit(
            user_id=user.id,
            action="VIEW_DIAGNOSTIC_REPORT",
            entity_type="diagnostic_report",
            entity_id=str(report.id),
        )

        return await self._to_enriched_report_out(report)


# Clean alias
MedicalRecordService = EHRService
