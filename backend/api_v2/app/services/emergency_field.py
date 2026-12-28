"""MediNexus AI API v2 - Paramedic Field Triage, Emergency Assessment & Handover Service.

Implements transactional persistence and RBAC/IDOR security for:
- Persistent Emergency Field Assessments (DRAFT -> SUBMITTED)
- Structured ABCDE / AVPU / ESI (1-5) Triage & Append-Only Reassessment History
- Field Vitals Ingestion Reusing Task 21 PatientVital Time-Series Storage
- Persistent SBAR Hospital Handovers (DRAFT -> SUBMITTED -> ACKNOWLEDGED | REJECTED)
- Receiving Hospital Isolation, In-App Notifications, EHR Linkage (post-submission), & Audit Logs
"""

from datetime import datetime, timezone
import secrets
import string
from typing import Any
import uuid

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.emergency import AmbulanceService, EmergencyAccessGrant
from app.models.emergency_field import (
    EmergencyFieldAssessment,
    EmergencyHandoverEvent,
    EmergencyHospitalHandover,
    EmergencyTriageRecord,
)
from app.models.hospital import Hospital
from app.models.medical_record import MedicalRecord
from app.models.notification import Notification
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.models.vitals import PatientVital
from app.schemas.emergency_field import (
    ExternalBoundaryNoticesOut,
    FieldAssessmentCreateIn,
    FieldAssessmentOut,
    FieldAssessmentUpdateIn,
    FieldTriageReassessIn,
    FieldTriageRecordOut,
    FieldVitalsEntryOut,
    FieldVitalsRecordIn,
    FieldVitalsWithAlertsOut,
    HandoverAcknowledgeIn,
    HandoverCreateIn,
    HandoverEventOut,
    HandoverRejectIn,
    HandoverUpdateIn,
    HospitalHandoverOut,
    PatientEmergencyFieldSummaryOut,
)
from app.schemas.vitals import VitalsCreate, VitalsSourceEnum
from app.services.ehr import EHRService
from app.services.vitals import CLINICAL_STAFF_ROLES, VitalsService

FIELD_CLINICIAN_ROLES = {
    "PARAMEDIC",
    Role.DOCTOR.value,
    Role.HOSPITAL_ADMIN.value,
    Role.SYSTEM_ADMIN.value,
}

HOSPITAL_RECEIVING_ROLES = {
    Role.HOSPITAL_ADMIN.value,
    Role.DOCTOR.value,
    Role.SYSTEM_ADMIN.value,
}


def _now_utc() -> datetime:
    """Return naive UTC timestamp matching PostgreSQL DateTime columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _generate_ref(prefix: str) -> str:
    """Generate unique human-readable emergency reference like INC-20261204-AB12."""
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    alphabet = string.ascii_uppercase + string.digits
    suffix = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"{prefix}-{date_part}-{suffix}"


def evaluate_emergency_vital_thresholds(
    *,
    systolic_bp: int | None = None,
    heart_rate: int | None = None,
    spo2: float | None = None,
    respiratory_rate: int | None = None,
    blood_glucose: float | None = None,
    gcs_score: int | None = None,
) -> tuple[bool, list[str]]:
    """Deterministic physiological threshold screening (decision-support flags only)."""
    flags: list[str] = []

    if systolic_bp is not None:
        if systolic_bp < 90:
            flags.append(f"Hypotension / Shock Warning ({systolic_bp} mmHg)")
        elif systolic_bp > 180:
            flags.append(f"Severe Hypertensive Crisis ({systolic_bp} mmHg)")

    if heart_rate is not None:
        if heart_rate > 130:
            flags.append(f"Critical Tachycardia ({heart_rate} bpm)")
        elif heart_rate < 50:
            flags.append(f"Severe Bradycardia ({heart_rate} bpm)")

    if spo2 is not None:
        if spo2 < 90:
            flags.append(f"Severe Hypoxia / Critical SpO2 ({spo2}%)")
        elif spo2 < 95:
            flags.append(f"Hypoxia Warning ({spo2}%)")

    if respiratory_rate is not None:
        if respiratory_rate > 30:
            flags.append(f"Severe Tachypnea ({respiratory_rate} /min)")
        elif respiratory_rate < 10:
            flags.append(f"Severe Bradypnea / Respiratory Failure ({respiratory_rate} /min)")

    if gcs_score is not None:
        if gcs_score <= 8:
            flags.append(f"Severe Traumatic Brain Impairment (GCS {gcs_score}/15)")
        elif gcs_score <= 12:
            flags.append(f"Moderate Neurological Impairment (GCS {gcs_score}/15)")

    if blood_glucose is not None:
        if blood_glucose < 60:
            flags.append(f"Severe Hypoglycemia ({blood_glucose} mg/dL)")
        elif blood_glucose > 300:
            flags.append(f"Severe Hyperglycemia ({blood_glucose} mg/dL)")

    return len(flags) > 0, flags


class EmergencyFieldService:
    """Domain service orchestrating pre-hospital field assessments, triage, and SBAR handovers."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _log_audit(
        self,
        user_id: uuid.UUID | None,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        entry = AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            log_metadata=metadata,
        )
        self.db.add(entry)

    async def _require_field_clinician(self, user: User) -> set[str]:
        roles = set(user.roles_list)
        if not (roles & FIELD_CLINICIAN_ROLES):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: Paramedic or authorized emergency clinician role required",
            )
        # Verified check when operating purely as DOCTOR
        if Role.DOCTOR.value in roles and not (roles & {"PARAMEDIC", Role.HOSPITAL_ADMIN.value, Role.SYSTEM_ADMIN.value}):
            doc = (
                await self.db.execute(select(DoctorProfile).where(DoctorProfile.user_id == user.id))
            ).scalar_one_or_none()
            if not doc or doc.verification != VerificationStatus.VERIFIED:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Verified doctor profile required for emergency clinical operations",
                )
        return roles

    async def _validate_patient_break_glass(
        self,
        *,
        user: User,
        roles: set[str],
        patient_id: uuid.UUID | None,
        break_glass_grant_id: uuid.UUID | None,
    ) -> uuid.UUID | None:
        """Validate patient existence and active break-glass / clinical access authorization."""
        if patient_id is None:
            if break_glass_grant_id is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="break_glass_grant_id cannot be attached without patient_id",
                )
            return None

        patient = await self.db.get(PatientProfile, patient_id)
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target patient profile not found",
            )

        now = _now_utc()

        if break_glass_grant_id is not None:
            grant = await self.db.get(EmergencyAccessGrant, break_glass_grant_id)
            if not grant:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Emergency break-glass grant not found",
                )
            if Role.SYSTEM_ADMIN.value not in roles and grant.actor_user_id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Break-glass grant belongs to another provider",
                )
            if grant.patient_id != patient_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Break-glass grant does not match the specified patient",
                )
            if grant.revoked_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_410_GONE,
                    detail="Emergency break-glass grant has been revoked",
                )
            if grant.expires_at <= now:
                raise HTTPException(
                    status_code=status.HTTP_410_GONE,
                    detail="Emergency break-glass grant has expired",
                )
            return grant.id

        if Role.SYSTEM_ADMIN.value in roles:
            return None

        # Check active break-glass grant for caller & patient
        active_grant = (
            await self.db.execute(
                select(EmergencyAccessGrant)
                .where(
                    EmergencyAccessGrant.patient_id == patient_id,
                    EmergencyAccessGrant.actor_user_id == user.id,
                    EmergencyAccessGrant.revoked_at.is_(None),
                    EmergencyAccessGrant.expires_at > now,
                )
                .order_by(desc(EmergencyAccessGrant.created_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        if active_grant:
            return active_grant.id

        # If caller is a verified DOCTOR with direct clinical consent/appointment relationship
        if Role.DOCTOR.value in roles:
            doc = (
                await self.db.execute(select(DoctorProfile).where(DoctorProfile.user_id == user.id))
            ).scalar_one_or_none()
            if doc and doc.verification == VerificationStatus.VERIFIED:
                allowed, _ = await EHRService(self.db).check_doctor_patient_access(doc.id, patient_id)
                if allowed:
                    return None

        # Check whether an expired or revoked grant existed to give clear clinical status
        prior_grant = (
            await self.db.execute(
                select(EmergencyAccessGrant)
                .where(
                    EmergencyAccessGrant.patient_id == patient_id,
                    EmergencyAccessGrant.actor_user_id == user.id,
                )
                .order_by(desc(EmergencyAccessGrant.created_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        if prior_grant and (prior_grant.revoked_at is not None or prior_grant.expires_at <= now):
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="Break-glass emergency access grant is expired or revoked; renew break-glass access before linking patient records",
            )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active break-glass emergency access grant required to link identifiable patient records",
        )

    async def _validate_hospital(self, hospital_id: uuid.UUID | None, *, require_emergency: bool = False) -> Hospital | None:
        if hospital_id is None:
            return None
        hosp = await self.db.get(Hospital, hospital_id)
        if not hosp:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Destination hospital not found",
            )
        if require_emergency and not hosp.emergency:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected hospital does not provide emergency receiving services",
            )
        return hosp

    async def _user_name_map(self, user_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not user_ids:
            return {}
        rows = (await self.db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))).all()
        return {uid: name for uid, name in rows}

    async def _patient_name_map(self, patient_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not patient_ids:
            return {}
        rows = (
            await self.db.execute(
                select(PatientProfile.id, User.full_name)
                .join(User, User.id == PatientProfile.user_id)
                .where(PatientProfile.id.in_(patient_ids))
            )
        ).all()
        return {pid: name for pid, name in rows}

    async def _hospital_name_map(self, hospital_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not hospital_ids:
            return {}
        rows = (await self.db.execute(select(Hospital.id, Hospital.name).where(Hospital.id.in_(hospital_ids)))).all()
        return {hid: name for hid, name in rows}

    async def _serialize_handover(self, handover: EmergencyHospitalHandover) -> HospitalHandoverOut:
        user_ids: set[uuid.UUID] = {handover.created_by_user_id}
        if handover.submitted_by_user_id:
            user_ids.add(handover.submitted_by_user_id)
        if handover.acknowledged_by_user_id:
            user_ids.add(handover.acknowledged_by_user_id)
        if handover.rejected_by_user_id:
            user_ids.add(handover.rejected_by_user_id)
        for ev in handover.events:
            user_ids.add(ev.actor_user_id)

        names = await self._user_name_map(user_ids)
        hosp = await self.db.get(Hospital, handover.receiving_hospital_id)
        assessment = await self.db.get(EmergencyFieldAssessment, handover.field_assessment_id)

        patient_name: str | None = None
        if handover.patient_id:
            p_map = await self._patient_name_map({handover.patient_id})
            patient_name = p_map.get(handover.patient_id)

        return HospitalHandoverOut(
            id=handover.id,
            handover_reference=handover.handover_reference,
            field_assessment_id=handover.field_assessment_id,
            incident_reference=assessment.incident_reference if assessment else None,
            patient_id=handover.patient_id,
            patient_name=patient_name,
            unidentified_patient_label=assessment.unidentified_patient_label if assessment else None,
            receiving_hospital_id=handover.receiving_hospital_id,
            receiving_hospital_name=hosp.name if hosp else None,
            created_by_user_id=handover.created_by_user_id,
            created_by_name=names.get(handover.created_by_user_id),
            status=handover.status,  # type: ignore[arg-type]
            esi_level_at_handover=handover.esi_level_at_handover,
            situation=handover.situation,
            background=handover.background,
            assessment=handover.assessment,
            recommendation=handover.recommendation,
            receiving_clinician_name=handover.receiving_clinician_name,
            submitted_at=handover.submitted_at,
            submitted_by_user_id=handover.submitted_by_user_id,
            acknowledged_at=handover.acknowledged_at,
            acknowledged_by_user_id=handover.acknowledged_by_user_id,
            acknowledged_by_name=names.get(handover.acknowledged_by_user_id) if handover.acknowledged_by_user_id else None,
            acknowledgement_notes=handover.acknowledgement_notes,
            rejected_at=handover.rejected_at,
            rejected_by_user_id=handover.rejected_by_user_id,
            rejected_by_name=names.get(handover.rejected_by_user_id) if handover.rejected_by_user_id else None,
            rejection_reason=handover.rejection_reason,
            medical_record_id=handover.medical_record_id,
            delivery_channel="INTERNAL_HOSPITAL_QUEUE",
            external_dispatch_status="NOT CONNECTED",
            events=[
                HandoverEventOut(
                    id=ev.id,
                    handover_id=ev.handover_id,
                    event_type=ev.event_type,
                    from_status=ev.from_status,
                    to_status=ev.to_status,
                    actor_user_id=ev.actor_user_id,
                    actor_name=names.get(ev.actor_user_id),
                    notes=ev.notes,
                    occurred_at=ev.occurred_at,
                )
                for ev in handover.events
            ],
            created_at=handover.created_at,
            updated_at=handover.updated_at,
        )

    async def _fetch_assessment_vitals(self, assessment: EmergencyFieldAssessment) -> list[FieldVitalsEntryOut]:
        """Retrieve PatientVital records linked to this emergency assessment encounter."""
        stmt = (
            select(PatientVital)
            .where(PatientVital.encounter_id == assessment.id)
            .order_by(desc(PatientVital.recorded_at))
        )
        rows = (await self.db.execute(stmt)).scalars().all()
        out: list[FieldVitalsEntryOut] = []
        for v in rows:
            is_crit, flags = evaluate_emergency_vital_thresholds(
                systolic_bp=v.systolic_bp,
                heart_rate=v.heart_rate,
                spo2=v.spo2,
                respiratory_rate=v.respiratory_rate,
                blood_glucose=v.blood_glucose,
                gcs_score=assessment.gcs_score,
            )
            out.append(
                FieldVitalsEntryOut(
                    id=v.id,
                    patient_id=v.patient_id,
                    recorded_at=v.recorded_at,
                    recorded_by_user_id=v.recorded_by_user_id,
                    hospital_id=v.hospital_id,
                    encounter_id=v.encounter_id,
                    source=v.source,
                    temperature=v.temperature,
                    heart_rate=v.heart_rate,
                    respiratory_rate=v.respiratory_rate,
                    systolic_bp=v.systolic_bp,
                    diastolic_bp=v.diastolic_bp,
                    spo2=v.spo2,
                    blood_glucose=v.blood_glucose,
                    notes=v.notes,
                    is_critical=is_crit,
                    critical_flags=flags,
                )
            )
        return out

    async def _serialize_assessment(
        self,
        assessment: EmergencyFieldAssessment,
        *,
        include_draft_handovers: bool = True,
    ) -> FieldAssessmentOut:
        user_ids: set[uuid.UUID] = {assessment.created_by_user_id}
        if assessment.latest_triage_by_user_id:
            user_ids.add(assessment.latest_triage_by_user_id)
        for tr in assessment.triage_records:
            user_ids.add(tr.assessed_by_user_id)
        names = await self._user_name_map(user_ids)

        patient_name: str | None = None
        if assessment.patient_id:
            p_map = await self._patient_name_map({assessment.patient_id})
            patient_name = p_map.get(assessment.patient_id)

        dest_hosp_name: str | None = None
        if assessment.destination_hospital_id:
            h_map = await self._hospital_name_map({assessment.destination_hospital_id})
            dest_hosp_name = h_map.get(assessment.destination_hospital_id)

        vitals = await self._fetch_assessment_vitals(assessment)
        serialized_handovers: list[HospitalHandoverOut] = []
        for h in assessment.handovers:
            if not include_draft_handovers and h.status == "DRAFT":
                continue
            serialized_handovers.append(await self._serialize_handover(h))

        return FieldAssessmentOut(
            id=assessment.id,
            incident_reference=assessment.incident_reference,
            patient_id=assessment.patient_id,
            patient_name=patient_name,
            unidentified_patient_label=assessment.unidentified_patient_label,
            break_glass_grant_id=assessment.break_glass_grant_id,
            destination_hospital_id=assessment.destination_hospital_id,
            destination_hospital_name=dest_hosp_name,
            ambulance_service_id=assessment.ambulance_service_id,
            created_by_user_id=assessment.created_by_user_id,
            created_by_name=names.get(assessment.created_by_user_id),
            updated_by_user_id=assessment.updated_by_user_id,
            submitted_by_user_id=assessment.submitted_by_user_id,
            status=assessment.status,  # type: ignore[arg-type]
            submitted_at=assessment.submitted_at,
            incident_location=assessment.incident_location,
            presenting_complaint=assessment.presenting_complaint,
            airway_status=assessment.airway_status,
            breathing_status=assessment.breathing_status,
            circulation_status=assessment.circulation_status,
            consciousness_avpu=assessment.consciousness_avpu,
            bleeding_trauma=assessment.bleeding_trauma,
            gcs_score=assessment.gcs_score,
            pain_score=assessment.pain_score,
            esi_level=assessment.esi_level,
            triage_rationale=assessment.triage_rationale,
            allergies_summary=assessment.allergies_summary,
            relevant_history_summary=assessment.relevant_history_summary,
            interventions_summary=assessment.interventions_summary,
            clinical_notes=assessment.clinical_notes,
            latest_triage_at=assessment.latest_triage_at,
            latest_triage_by_user_id=assessment.latest_triage_by_user_id,
            latest_triage_by_name=names.get(assessment.latest_triage_by_user_id) if assessment.latest_triage_by_user_id else None,
            medical_record_id=assessment.medical_record_id,
            triage_records=[
                FieldTriageRecordOut(
                    id=tr.id,
                    field_assessment_id=tr.field_assessment_id,
                    revision_number=tr.revision_number,
                    esi_level=tr.esi_level,
                    airway_status=tr.airway_status,
                    breathing_status=tr.breathing_status,
                    circulation_status=tr.circulation_status,
                    consciousness_avpu=tr.consciousness_avpu,
                    bleeding_trauma=tr.bleeding_trauma,
                    gcs_score=tr.gcs_score,
                    pain_score=tr.pain_score,
                    triage_rationale=tr.triage_rationale,
                    is_reassessment=tr.is_reassessment,
                    vital_observation_id=tr.vital_observation_id,
                    assessed_by_user_id=tr.assessed_by_user_id,
                    assessed_by_name=names.get(tr.assessed_by_user_id),
                    assessed_at=tr.assessed_at,
                )
                for tr in assessment.triage_records
            ],
            vitals=vitals,
            handovers=serialized_handovers,
            boundaries=ExternalBoundaryNoticesOut(),
            created_at=assessment.created_at,
            updated_at=assessment.updated_at,
        )

    async def _hospital_ids_for_admin(self, user_id: uuid.UUID) -> list[uuid.UUID]:
        rows = (await self.db.execute(select(Hospital.id).where(Hospital.admin_user_id == user_id))).scalars().all()
        return list(rows)

    async def _hospital_id_for_doctor(self, user_id: uuid.UUID) -> uuid.UUID | None:
        doc = (await self.db.execute(select(DoctorProfile).where(DoctorProfile.user_id == user_id))).scalar_one_or_none()
        if doc and doc.verification == VerificationStatus.VERIFIED:
            return doc.hospital_id
        return None

    async def _assert_assessment_read_access(self, user: User, assessment: EmergencyFieldAssessment) -> bool:
        """Verify caller can read this assessment; returns whether drafts should be visible."""
        roles = set(user.roles_list)
        if Role.SYSTEM_ADMIN.value in roles:
            return True
        if assessment.created_by_user_id == user.id:
            return True
        if assessment.status == "DRAFT":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Draft field assessments are accessible only to the authoring emergency provider",
            )

        if Role.PATIENT.value in roles and len(roles) == 1:
            pat = (await self.db.execute(select(PatientProfile).where(PatientProfile.user_id == user.id))).scalar_one_or_none()
            if pat and assessment.patient_id == pat.id:
                return False
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to another patient's emergency field assessment",
            )

        if Role.HOSPITAL_ADMIN.value in roles:
            admin_hosp_ids = await self._hospital_ids_for_admin(user.id)
            target_hospitals = {h.receiving_hospital_id for h in assessment.handovers if h.status != "DRAFT"}
            if assessment.destination_hospital_id:
                target_hospitals.add(assessment.destination_hospital_id)
            if set(admin_hosp_ids) & target_hospitals:
                return False
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-hospital access denied for emergency assessment",
            )

        if Role.DOCTOR.value in roles:
            doc = (await self.db.execute(select(DoctorProfile).where(DoctorProfile.user_id == user.id))).scalar_one_or_none()
            if not doc or doc.verification != VerificationStatus.VERIFIED:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verified doctor profile required")
            # Authorized if doctor is affiliated with receiving/destination hospital or has patient relationship/consent
            target_hospitals = {h.receiving_hospital_id for h in assessment.handovers if h.status != "DRAFT"}
            if assessment.destination_hospital_id:
                target_hospitals.add(assessment.destination_hospital_id)
            if doc.hospital_id and doc.hospital_id in target_hospitals:
                return False
            if assessment.patient_id:
                allowed, _ = await EHRService(self.db).check_doctor_patient_access(doc.id, assessment.patient_id)
                if allowed:
                    return False

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this emergency field assessment",
        )

    # -----------------------------------------------------------------------
    # 1. Field Assessments CRUD & Reassessment
    # -----------------------------------------------------------------------

    async def create_field_assessment(self, user: User, data: FieldAssessmentCreateIn) -> FieldAssessmentOut:
        roles = await self._require_field_clinician(user)
        now = _now_utc()

        grant_id = await self._validate_patient_break_glass(
            user=user,
            roles=roles,
            patient_id=data.patient_id,
            break_glass_grant_id=data.break_glass_grant_id,
        )
        await self._validate_hospital(data.destination_hospital_id, require_emergency=False)

        if data.ambulance_service_id:
            amb = await self.db.get(AmbulanceService, data.ambulance_service_id)
            if not amb:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ambulance service not found")

        incident_ref = (data.incident_reference or _generate_ref("INC")).strip()
        existing_ref = (
            await self.db.execute(
                select(EmergencyFieldAssessment.id).where(EmergencyFieldAssessment.incident_reference == incident_ref)
            )
        ).scalar_one_or_none()
        if existing_ref:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Incident reference '{incident_ref}' already exists",
            )

        rationale = (data.triage_rationale or f"Initial field triage ESI-{data.esi_level}").strip()

        assessment = EmergencyFieldAssessment(
            incident_reference=incident_ref,
            patient_id=data.patient_id,
            unidentified_patient_label=data.unidentified_patient_label.strip() if data.unidentified_patient_label else None,
            break_glass_grant_id=grant_id,
            destination_hospital_id=data.destination_hospital_id,
            ambulance_service_id=data.ambulance_service_id,
            created_by_user_id=user.id,
            updated_by_user_id=user.id,
            status="DRAFT",
            incident_location=data.incident_location.strip() if data.incident_location else None,
            presenting_complaint=data.presenting_complaint.strip() if data.presenting_complaint else None,
            airway_status=data.airway_status,
            breathing_status=data.breathing_status,
            circulation_status=data.circulation_status,
            consciousness_avpu=data.consciousness_avpu,
            bleeding_trauma=data.bleeding_trauma,
            gcs_score=data.gcs_score,
            pain_score=data.pain_score,
            esi_level=data.esi_level,
            triage_rationale=rationale,
            allergies_summary=data.allergies_summary.strip() if data.allergies_summary else None,
            relevant_history_summary=data.relevant_history_summary.strip() if data.relevant_history_summary else None,
            interventions_summary=data.interventions_summary.strip() if data.interventions_summary else None,
            clinical_notes=data.clinical_notes.strip() if data.clinical_notes else None,
            latest_triage_at=now,
            latest_triage_by_user_id=user.id,
            created_at=now,
            updated_at=now,
        )
        self.db.add(assessment)
        await self.db.flush()

        # Initial triage revision 1
        triage_row = EmergencyTriageRecord(
            field_assessment_id=assessment.id,
            revision_number=1,
            esi_level=data.esi_level,
            airway_status=data.airway_status,
            breathing_status=data.breathing_status,
            circulation_status=data.circulation_status,
            consciousness_avpu=data.consciousness_avpu,
            bleeding_trauma=data.bleeding_trauma,
            gcs_score=data.gcs_score,
            pain_score=data.pain_score,
            triage_rationale=rationale,
            is_reassessment=False,
            assessed_by_user_id=user.id,
            assessed_at=now,
            created_at=now,
            updated_at=now,
        )
        self.db.add(triage_row)

        await self._log_audit(
            user.id,
            "FIELD_ASSESSMENT_CREATED",
            "emergency_field_assessment",
            str(assessment.id),
            {
                "incident_reference": incident_ref,
                "esi_level": data.esi_level,
                "has_patient_id": data.patient_id is not None,
                "break_glass_grant_id": str(grant_id) if grant_id else None,
            },
        )
        await self.db.commit()
        await self.db.refresh(assessment)
        return await self._serialize_assessment(assessment)

    async def list_field_assessments(
        self,
        user: User,
        *,
        status_filter: str | None = None,
        patient_id: uuid.UUID | None = None,
        limit: int = 50,
    ) -> list[FieldAssessmentOut]:
        roles = set(user.roles_list)
        q = select(EmergencyFieldAssessment)

        if Role.SYSTEM_ADMIN.value in roles:
            pass
        elif "PARAMEDIC" in roles:
            q = q.where(EmergencyFieldAssessment.created_by_user_id == user.id)
        elif Role.HOSPITAL_ADMIN.value in roles:
            admin_hosp_ids = await self._hospital_ids_for_admin(user.id)
            q = q.where(
                or_(
                    EmergencyFieldAssessment.created_by_user_id == user.id,
                    (
                        EmergencyFieldAssessment.destination_hospital_id.in_(admin_hosp_ids)
                        & (EmergencyFieldAssessment.status == "SUBMITTED")
                    )
                    if admin_hosp_ids
                    else False,
                )
            )
        elif Role.DOCTOR.value in roles:
            hosp_id = await self._hospital_id_for_doctor(user.id)
            if hosp_id:
                q = q.where(
                    or_(
                        EmergencyFieldAssessment.created_by_user_id == user.id,
                        (EmergencyFieldAssessment.destination_hospital_id == hosp_id)
                        & (EmergencyFieldAssessment.status == "SUBMITTED"),
                    )
                )
            else:
                q = q.where(EmergencyFieldAssessment.created_by_user_id == user.id)
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to emergency field assessment feed",
            )

        if status_filter:
            q = q.where(EmergencyFieldAssessment.status == status_filter.upper())
        if patient_id:
            q = q.where(EmergencyFieldAssessment.patient_id == patient_id)

        q = q.order_by(desc(EmergencyFieldAssessment.updated_at)).limit(min(limit, 100))
        rows = (await self.db.execute(q)).scalars().all()
        return [
            await self._serialize_assessment(
                row,
                include_draft_handovers=(Role.SYSTEM_ADMIN.value in roles or row.created_by_user_id == user.id),
            )
            for row in rows
        ]

    async def get_field_assessment(self, user: User, assessment_id: uuid.UUID) -> FieldAssessmentOut:
        assessment = await self.db.get(EmergencyFieldAssessment, assessment_id)
        if not assessment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Emergency field assessment not found",
            )
        include_drafts = await self._assert_assessment_read_access(user, assessment)
        return await self._serialize_assessment(assessment, include_draft_handovers=include_drafts)

    async def update_field_assessment(
        self,
        user: User,
        assessment_id: uuid.UUID,
        data: FieldAssessmentUpdateIn,
    ) -> FieldAssessmentOut:
        roles = await self._require_field_clinician(user)
        assessment = await self.db.get(EmergencyFieldAssessment, assessment_id)
        if not assessment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Emergency field assessment not found")

        if Role.SYSTEM_ADMIN.value not in roles and assessment.created_by_user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the authoring emergency provider can update this field assessment",
            )
        if assessment.status != "DRAFT":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Submitted field assessments cannot be edited directly; use structured reassessment instead",
            )

        now = _now_utc()
        if data.patient_id is not None or data.break_glass_grant_id is not None:
            target_patient_id = data.patient_id if data.patient_id is not None else assessment.patient_id
            grant_id = await self._validate_patient_break_glass(
                user=user,
                roles=roles,
                patient_id=target_patient_id,
                break_glass_grant_id=data.break_glass_grant_id or assessment.break_glass_grant_id,
            )
            assessment.patient_id = target_patient_id
            assessment.break_glass_grant_id = grant_id

        if data.destination_hospital_id is not None:
            await self._validate_hospital(data.destination_hospital_id)
            assessment.destination_hospital_id = data.destination_hospital_id

        if data.ambulance_service_id is not None:
            amb = await self.db.get(AmbulanceService, data.ambulance_service_id)
            if not amb:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ambulance service not found")
            assessment.ambulance_service_id = data.ambulance_service_id

        scalar_fields = [
            "unidentified_patient_label",
            "incident_location",
            "presenting_complaint",
            "airway_status",
            "breathing_status",
            "circulation_status",
            "consciousness_avpu",
            "bleeding_trauma",
            "gcs_score",
            "pain_score",
            "esi_level",
            "triage_rationale",
            "allergies_summary",
            "relevant_history_summary",
            "interventions_summary",
            "clinical_notes",
        ]
        for field in scalar_fields:
            val = getattr(data, field)
            if val is not None:
                setattr(assessment, field, val.strip() if isinstance(val, str) else val)

        assessment.updated_by_user_id = user.id
        assessment.updated_at = now

        await self._log_audit(
            user.id,
            "FIELD_ASSESSMENT_DRAFT_UPDATED",
            "emergency_field_assessment",
            str(assessment.id),
            {"incident_reference": assessment.incident_reference, "esi_level": assessment.esi_level},
        )
        await self.db.commit()
        await self.db.refresh(assessment)
        return await self._serialize_assessment(assessment)

    async def reassess_triage(
        self,
        user: User,
        assessment_id: uuid.UUID,
        data: FieldTriageReassessIn,
    ) -> FieldAssessmentOut:
        """Append an immutable triage reassessment revision without overwriting prior triage history."""
        roles = await self._require_field_clinician(user)
        assessment = await self.db.get(EmergencyFieldAssessment, assessment_id)
        if not assessment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Emergency field assessment not found")

        if Role.SYSTEM_ADMIN.value not in roles and assessment.created_by_user_id != user.id:
            # Allow receiving doctor or hospital admin to record ED arrival reassessment once submitted
            if assessment.status != "SUBMITTED":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot reassess another clinician's draft assessment",
                )
            authorized_hospital = False
            if Role.HOSPITAL_ADMIN.value in roles:
                admin_hosp_ids = await self._hospital_ids_for_admin(user.id)
                authorized_hospital = assessment.destination_hospital_id in admin_hosp_ids
            elif Role.DOCTOR.value in roles:
                doc_hosp_id = await self._hospital_id_for_doctor(user.id)
                authorized_hospital = doc_hosp_id is not None and assessment.destination_hospital_id == doc_hosp_id
            if not authorized_hospital:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied to reassess this emergency patient",
                )

        if data.vital_observation_id:
            vital = await self.db.get(PatientVital, data.vital_observation_id)
            if not vital or vital.encounter_id != assessment.id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Referenced vital observation does not belong to this field assessment",
                )

        now = _now_utc()
        max_rev_q = select(func.coalesce(func.max(EmergencyTriageRecord.revision_number), 0)).where(
            EmergencyTriageRecord.field_assessment_id == assessment.id
        )
        next_rev = int((await self.db.execute(max_rev_q)).scalar_one()) + 1

        reassessment = EmergencyTriageRecord(
            field_assessment_id=assessment.id,
            revision_number=next_rev,
            esi_level=data.esi_level,
            airway_status=data.airway_status,
            breathing_status=data.breathing_status,
            circulation_status=data.circulation_status,
            consciousness_avpu=data.consciousness_avpu,
            bleeding_trauma=data.bleeding_trauma,
            gcs_score=data.gcs_score,
            pain_score=data.pain_score,
            triage_rationale=data.triage_rationale.strip(),
            is_reassessment=True,
            vital_observation_id=data.vital_observation_id,
            assessed_by_user_id=user.id,
            assessed_at=now,
            created_at=now,
            updated_at=now,
        )
        self.db.add(reassessment)

        prior_esi = assessment.esi_level
        assessment.esi_level = data.esi_level
        assessment.airway_status = data.airway_status
        assessment.breathing_status = data.breathing_status
        assessment.circulation_status = data.circulation_status
        assessment.consciousness_avpu = data.consciousness_avpu
        assessment.bleeding_trauma = data.bleeding_trauma
        if data.gcs_score is not None:
            assessment.gcs_score = data.gcs_score
        if data.pain_score is not None:
            assessment.pain_score = data.pain_score
        assessment.triage_rationale = data.triage_rationale.strip()
        assessment.latest_triage_at = now
        assessment.latest_triage_by_user_id = user.id
        assessment.updated_by_user_id = user.id
        assessment.updated_at = now

        await self._log_audit(
            user.id,
            "FIELD_TRIAGE_REASSESSED",
            "emergency_field_assessment",
            str(assessment.id),
            {
                "revision_number": next_rev,
                "prior_esi": prior_esi,
                "new_esi": data.esi_level,
            },
        )
        await self.db.commit()
        await self.db.refresh(assessment)
        return await self._serialize_assessment(assessment)

    async def submit_field_assessment(self, user: User, assessment_id: uuid.UUID) -> FieldAssessmentOut:
        """Validate required field clinical parameters, finalize assessment, and link EHR if patient-identified."""
        roles = await self._require_field_clinician(user)
        assessment = await self.db.get(EmergencyFieldAssessment, assessment_id)
        if not assessment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Emergency field assessment not found")

        if Role.SYSTEM_ADMIN.value not in roles and assessment.created_by_user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the authoring emergency provider can submit this field assessment",
            )
        if assessment.status == "SUBMITTED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Field assessment has already been submitted",
            )

        if assessment.patient_id is not None:
            await self._validate_patient_break_glass(
                user=user,
                roles=roles,
                patient_id=assessment.patient_id,
                break_glass_grant_id=assessment.break_glass_grant_id,
            )

        # Required field validation before submission
        missing: list[str] = []
        if not (assessment.presenting_complaint and assessment.presenting_complaint.strip()):
            missing.append("presenting_complaint")
        if not (assessment.triage_rationale and assessment.triage_rationale.strip()):
            missing.append("triage_rationale")
        if missing:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Cannot submit incomplete field assessment; missing required fields: {', '.join(missing)}",
            )

        now = _now_utc()
        assessment.status = "SUBMITTED"
        assessment.submitted_at = now
        assessment.submitted_by_user_id = user.id
        assessment.updated_by_user_id = user.id
        assessment.updated_at = now

        # Link to EHR MedicalRecord ONLY upon formal submission for an identified patient
        if assessment.patient_id is not None and assessment.medical_record_id is None:
            doc = (
                await self.db.execute(select(DoctorProfile).where(DoctorProfile.user_id == user.id))
            ).scalar_one_or_none()
            vitals = await self._fetch_assessment_vitals(assessment)
            vitals_line = ""
            if vitals:
                v0 = vitals[0]
                vitals_line = (
                    f"Latest Field Vitals: HR {v0.heart_rate or '--'} bpm, "
                    f"BP {v0.systolic_bp or '--'}/{v0.diastolic_bp or '--'} mmHg, "
                    f"SpO2 {v0.spo2 or '--'}%, RR {v0.respiratory_rate or '--'}/min."
                )

            rec = MedicalRecord(
                patient_id=assessment.patient_id,
                doctor_id=doc.id if doc else None,
                hospital_id=assessment.destination_hospital_id,
                record_type="emergency_field_triage",
                title=f"Emergency Field Assessment {assessment.incident_reference} (ESI-{assessment.esi_level})",
                description=(
                    f"Presenting Complaint: {assessment.presenting_complaint}\n"
                    f"Primary Survey: Airway={assessment.airway_status}, Breathing={assessment.breathing_status}, "
                    f"Circulation={assessment.circulation_status}, AVPU={assessment.consciousness_avpu}, "
                    f"Trauma={assessment.bleeding_trauma}\n"
                    f"Allergies: {assessment.allergies_summary or 'None documented'}\n"
                    f"{vitals_line}"
                ).strip(),
                diagnosis_notes=f"ESI-{assessment.esi_level} | Rationale: {assessment.triage_rationale}",
                clinical_notes=(
                    f"Interventions: {assessment.interventions_summary or 'None documented'}\n"
                    f"Clinical Notes: {assessment.clinical_notes or 'None'}"
                ),
                ai_generated=False,
                authored_by_clinician=True,
                created_at=now,
                updated_at=now,
            )
            self.db.add(rec)
            await self.db.flush()
            assessment.medical_record_id = rec.id

        await self._log_audit(
            user.id,
            "FIELD_ASSESSMENT_SUBMITTED",
            "emergency_field_assessment",
            str(assessment.id),
            {
                "incident_reference": assessment.incident_reference,
                "esi_level": assessment.esi_level,
                "medical_record_id": str(assessment.medical_record_id) if assessment.medical_record_id else None,
            },
        )
        await self.db.commit()
        await self.db.refresh(assessment)
        return await self._serialize_assessment(assessment)

    # -----------------------------------------------------------------------
    # 2. Field Vitals Ingestion (Strict Reuse of Task 21 patient_vitals)
    # -----------------------------------------------------------------------

    async def record_field_vitals(
        self,
        user: User,
        assessment_id: uuid.UUID,
        data: FieldVitalsRecordIn,
    ) -> FieldVitalsWithAlertsOut:
        roles = await self._require_field_clinician(user)
        assessment = await self.db.get(EmergencyFieldAssessment, assessment_id)
        if not assessment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Emergency field assessment not found")

        if Role.SYSTEM_ADMIN.value not in roles and assessment.created_by_user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the authoring emergency provider can attach field vitals to this assessment",
            )

        if assessment.patient_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Link a verified patient_id to record physiological vitals in the patient's time-series vitals ledger",
            )

        await self._validate_patient_break_glass(
            user=user,
            roles=roles,
            patient_id=assessment.patient_id,
            break_glass_grant_id=assessment.break_glass_grant_id,
        )

        try:
            vitals_payload = VitalsCreate(
                patient_id=assessment.patient_id,
                recorded_at=data.recorded_at or _now_utc(),
                hospital_id=assessment.destination_hospital_id,
                encounter_id=assessment.id,
                source=VitalsSourceEnum(data.source),
                temperature_c=data.temperature_c,
                heart_rate_bpm=data.heart_rate_bpm,
                respiratory_rate_bpm=data.respiratory_rate_bpm,
                systolic_bp_mmhg=data.systolic_bp_mmhg,
                diastolic_bp_mmhg=data.diastolic_bp_mmhg,
                spo2_percent=data.spo2_percent,
                blood_glucose_mg_dl=data.blood_glucose_mg_dl,
                notes=data.notes or f"Field Emergency Assessment {assessment.incident_reference}",
            )
        except ValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=exc.errors()[0].get("msg", "Invalid vital signs payload") if exc.errors() else str(exc),
            ) from exc

        # Reuse Task 21 VitalsService directly for DOCTOR / HOSPITAL_ADMIN / SYSTEM_ADMIN / NURSE;
        # for standalone PARAMEDIC role persist into the exact same PatientVital model after VitalsCreate validation.
        if roles & CLINICAL_STAFF_ROLES:
            await VitalsService(self.db).record_vitals(user, vitals_payload)
        else:
            now = _now_utc()
            vital_row = PatientVital(
                patient_id=assessment.patient_id,
                recorded_at=vitals_payload.recorded_at or now,
                recorded_by_user_id=user.id,
                hospital_id=assessment.destination_hospital_id,
                encounter_id=assessment.id,
                source=vitals_payload.source.value,
                temperature=vitals_payload.temperature,
                heart_rate=vitals_payload.heart_rate,
                respiratory_rate=vitals_payload.respiratory_rate,
                systolic_bp=vitals_payload.systolic_bp,
                diastolic_bp=vitals_payload.diastolic_bp,
                spo2=vitals_payload.spo2,
                blood_glucose=vitals_payload.blood_glucose,
                notes=vitals_payload.notes,
                created_at=now,
                updated_at=now,
            )
            self.db.add(vital_row)
            await self.db.commit()

        await self._log_audit(
            user.id,
            "FIELD_VITALS_RECORDED",
            "patient_vitals",
            str(assessment.id),
            {"patient_id": str(assessment.patient_id), "source": vitals_payload.source.value},
        )
        await self.db.commit()

        items = await self._fetch_assessment_vitals(assessment)
        return FieldVitalsWithAlertsOut(
            assessment_id=assessment.id,
            patient_id=assessment.patient_id,
            total_records=len(items),
            device_integration_status="Not Connected",
            latest=items[0] if items else None,
            items=items,
        )

    async def get_field_vitals(self, user: User, assessment_id: uuid.UUID) -> FieldVitalsWithAlertsOut:
        assessment = await self.db.get(EmergencyFieldAssessment, assessment_id)
        if not assessment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Emergency field assessment not found")
        await self._assert_assessment_read_access(user, assessment)
        if assessment.patient_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No identifiable patient_id linked to this field assessment",
            )
        items = await self._fetch_assessment_vitals(assessment)
        return FieldVitalsWithAlertsOut(
            assessment_id=assessment.id,
            patient_id=assessment.patient_id,
            total_records=len(items),
            device_integration_status="Not Connected",
            latest=items[0] if items else None,
            items=items,
        )

    # -----------------------------------------------------------------------
    # 3. Persistent SBAR Hospital Handover & Acknowledgement Workflow
    # -----------------------------------------------------------------------

    async def create_handover(self, user: User, data: HandoverCreateIn) -> HospitalHandoverOut:
        roles = await self._require_field_clinician(user)
        assessment = await self.db.get(EmergencyFieldAssessment, data.field_assessment_id)
        if not assessment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Field assessment not found")

        if Role.SYSTEM_ADMIN.value not in roles and assessment.created_by_user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the authoring provider can create a hospital handover for this assessment",
            )

        await self._validate_hospital(data.receiving_hospital_id, require_emergency=True)

        # Prevent conflicting duplicate active handovers for the same assessment
        active_existing = (
            await self.db.execute(
                select(EmergencyHospitalHandover).where(
                    EmergencyHospitalHandover.field_assessment_id == assessment.id,
                    EmergencyHospitalHandover.status.in_(["DRAFT", "SUBMITTED", "ACKNOWLEDGED"]),
                )
            )
        ).scalar_one_or_none()
        if active_existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"An active handover ({active_existing.handover_reference}, status {active_existing.status}) already exists for this field assessment",
            )

        now = _now_utc()
        handover_ref = _generate_ref("HND")
        handover = EmergencyHospitalHandover(
            handover_reference=handover_ref,
            field_assessment_id=assessment.id,
            patient_id=assessment.patient_id,
            receiving_hospital_id=data.receiving_hospital_id,
            created_by_user_id=user.id,
            status="DRAFT",
            esi_level_at_handover=assessment.esi_level,
            situation=data.situation.strip(),
            background=data.background.strip(),
            assessment=data.assessment.strip(),
            recommendation=data.recommendation.strip(),
            receiving_clinician_name=data.receiving_clinician_name.strip() if data.receiving_clinician_name else None,
            created_at=now,
            updated_at=now,
        )
        self.db.add(handover)
        await self.db.flush()

        ev = EmergencyHandoverEvent(
            handover_id=handover.id,
            event_type="CREATED_DRAFT",
            from_status=None,
            to_status="DRAFT",
            actor_user_id=user.id,
            notes="SBAR handover draft initialized",
            occurred_at=now,
            created_at=now,
            updated_at=now,
        )
        self.db.add(ev)

        await self._log_audit(
            user.id,
            "HANDOVER_DRAFT_CREATED",
            "emergency_hospital_handover",
            str(handover.id),
            {
                "handover_reference": handover_ref,
                "receiving_hospital_id": str(data.receiving_hospital_id),
            },
        )
        await self.db.commit()
        await self.db.refresh(handover)
        return await self._serialize_handover(handover)

    async def update_handover_draft(
        self,
        user: User,
        handover_id: uuid.UUID,
        data: HandoverUpdateIn,
    ) -> HospitalHandoverOut:
        roles = await self._require_field_clinician(user)
        handover = await self.db.get(EmergencyHospitalHandover, handover_id)
        if not handover:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital handover not found")

        if Role.SYSTEM_ADMIN.value not in roles and handover.created_by_user_id != user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to edit this handover")

        if handover.status != "DRAFT":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot modify handover in '{handover.status}' state; submitted handovers are immutable",
            )

        now = _now_utc()
        if data.receiving_hospital_id is not None:
            await self._validate_hospital(data.receiving_hospital_id, require_emergency=True)
            handover.receiving_hospital_id = data.receiving_hospital_id
        if data.situation is not None:
            handover.situation = data.situation.strip()
        if data.background is not None:
            handover.background = data.background.strip()
        if data.assessment is not None:
            handover.assessment = data.assessment.strip()
        if data.recommendation is not None:
            handover.recommendation = data.recommendation.strip()
        if data.receiving_clinician_name is not None:
            handover.receiving_clinician_name = data.receiving_clinician_name.strip()
        handover.updated_at = now

        self.db.add(
            EmergencyHandoverEvent(
                handover_id=handover.id,
                event_type="UPDATED_DRAFT",
                from_status="DRAFT",
                to_status="DRAFT",
                actor_user_id=user.id,
                notes="SBAR handover draft updated",
                occurred_at=now,
                created_at=now,
                updated_at=now,
            )
        )
        await self.db.commit()
        await self.db.refresh(handover)
        return await self._serialize_handover(handover)

    async def submit_handover(self, user: User, handover_id: uuid.UUID) -> HospitalHandoverOut:
        """Submit SBAR handover to receiving hospital ED queue and notify hospital clinicians."""
        roles = await self._require_field_clinician(user)
        handover = await self.db.get(EmergencyHospitalHandover, handover_id)
        if not handover:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital handover not found")

        if Role.SYSTEM_ADMIN.value not in roles and handover.created_by_user_id != user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only authoring clinician can submit handover")

        if handover.status != "DRAFT":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Handover cannot be submitted from status '{handover.status}'",
            )

        assessment = await self.db.get(EmergencyFieldAssessment, handover.field_assessment_id)
        if not assessment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked field assessment not found")
        if assessment.status != "SUBMITTED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Submit and validate the linked field emergency assessment before submitting hospital handover",
            )

        hosp = await self._validate_hospital(handover.receiving_hospital_id, require_emergency=True)
        now = _now_utc()

        handover.esi_level_at_handover = assessment.esi_level
        handover.status = "SUBMITTED"
        handover.submitted_at = now
        handover.submitted_by_user_id = user.id
        handover.updated_at = now
        if assessment.destination_hospital_id is None:
            assessment.destination_hospital_id = handover.receiving_hospital_id

        self.db.add(
            EmergencyHandoverEvent(
                handover_id=handover.id,
                event_type="SUBMITTED",
                from_status="DRAFT",
                to_status="SUBMITTED",
                actor_user_id=user.id,
                notes=f"Submitted to internal ED queue for {hosp.name if hosp else handover.receiving_hospital_id}",
                occurred_at=now,
                created_at=now,
                updated_at=now,
            )
        )

        # Dispatch in-app notifications to receiving hospital admin and affiliated verified doctors
        recipient_ids: set[uuid.UUID] = set()
        if hosp and hosp.admin_user_id and hosp.admin_user_id != user.id:
            recipient_ids.add(hosp.admin_user_id)
        doc_rows = (
            await self.db.execute(
                select(DoctorProfile.user_id)
                .where(
                    DoctorProfile.hospital_id == handover.receiving_hospital_id,
                    DoctorProfile.verification == VerificationStatus.VERIFIED,
                )
                .limit(10)
            )
        ).scalars().all()
        for uid in doc_rows:
            if uid != user.id:
                recipient_ids.add(uid)

        for rid in recipient_ids:
            self.db.add(
                Notification(
                    user_id=rid,
                    type="EMERGENCY_HANDOVER",
                    title=f"Incoming ESI-{handover.esi_level_at_handover} Handover ({handover.handover_reference})",
                    message=(
                        f"Pre-hospital SBAR handover {handover.handover_reference} submitted for ED review. "
                        "Open Hospital Emergency Queue to review and acknowledge."
                    ),
                    channel="IN_APP",
                    is_read=False,
                    created_at=now,
                    updated_at=now,
                )
            )

        await self._log_audit(
            user.id,
            "HANDOVER_SUBMITTED",
            "emergency_hospital_handover",
            str(handover.id),
            {
                "handover_reference": handover.handover_reference,
                "receiving_hospital_id": str(handover.receiving_hospital_id),
                "esi_level": handover.esi_level_at_handover,
                "notifications_dispatched": len(recipient_ids),
            },
        )
        await self.db.commit()
        await self.db.refresh(handover)
        return await self._serialize_handover(handover)

    async def _require_receiving_hospital_staff(
        self,
        user: User,
        hospital_id: uuid.UUID,
    ) -> DoctorProfile | None:
        """Enforce strict hospital-level isolation for receiving ED acknowledgement/rejection."""
        roles = set(user.roles_list)
        if Role.SYSTEM_ADMIN.value in roles:
            return None

        if Role.HOSPITAL_ADMIN.value in roles:
            hosp = await self.db.get(Hospital, hospital_id)
            if not hosp or hosp.admin_user_id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital access denied: you are not administrator for the receiving hospital",
                )
            return None

        if Role.DOCTOR.value in roles:
            doc = (await self.db.execute(select(DoctorProfile).where(DoctorProfile.user_id == user.id))).scalar_one_or_none()
            if not doc or doc.verification != VerificationStatus.VERIFIED:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Verified doctor profile required to acknowledge emergency handovers",
                )
            if doc.hospital_id != hospital_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital access denied: doctor is not affiliated with the receiving hospital",
                )
            return doc

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only receiving hospital emergency clinicians or administrators can acknowledge or reject handovers",
        )

    async def acknowledge_handover(
        self,
        user: User,
        handover_id: uuid.UUID,
        data: HandoverAcknowledgeIn,
    ) -> HospitalHandoverOut:
        handover = await self.db.get(EmergencyHospitalHandover, handover_id)
        if not handover:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital handover not found")

        doc = await self._require_receiving_hospital_staff(user, handover.receiving_hospital_id)

        if handover.status != "SUBMITTED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Only SUBMITTED handovers can be acknowledged (current status: {handover.status})",
            )

        now = _now_utc()
        handover.status = "ACKNOWLEDGED"
        handover.acknowledged_at = now
        handover.acknowledged_by_user_id = user.id
        if data.receiving_clinician_name:
            handover.receiving_clinician_name = data.receiving_clinician_name.strip()
        elif not handover.receiving_clinician_name:
            handover.receiving_clinician_name = user.full_name
        handover.acknowledgement_notes = data.acknowledgement_notes.strip() if data.acknowledgement_notes else None
        handover.updated_at = now

        # Link acknowledged SBAR handover to EHR MedicalRecord when identified patient is present
        if handover.patient_id is not None and handover.medical_record_id is None:
            hosp = await self.db.get(Hospital, handover.receiving_hospital_id)
            rec = MedicalRecord(
                patient_id=handover.patient_id,
                doctor_id=doc.id if doc else None,
                hospital_id=handover.receiving_hospital_id,
                record_type="emergency_handover",
                title=f"Hospital ED Handover {handover.handover_reference} ({hosp.name if hosp else 'Receiving ED'})",
                description=f"SBAR Situation: {handover.situation}\nBackground: {handover.background}",
                diagnosis_notes=f"ESI-{handover.esi_level_at_handover} | Assessment: {handover.assessment}",
                clinical_notes=(
                    f"Recommendation: {handover.recommendation}\n"
                    f"Hospital ED Acknowledgement ({handover.receiving_clinician_name}): "
                    f"{handover.acknowledgement_notes or 'Handover accepted by receiving ED'}"
                ),
                ai_generated=False,
                authored_by_clinician=True,
                created_at=now,
                updated_at=now,
            )
            self.db.add(rec)
            await self.db.flush()
            handover.medical_record_id = rec.id

        self.db.add(
            EmergencyHandoverEvent(
                handover_id=handover.id,
                event_type="ACKNOWLEDGED",
                from_status="SUBMITTED",
                to_status="ACKNOWLEDGED",
                actor_user_id=user.id,
                notes=handover.acknowledgement_notes or "Acknowledged by receiving emergency department",
                occurred_at=now,
                created_at=now,
                updated_at=now,
            )
        )

        notify_user_id = handover.submitted_by_user_id or handover.created_by_user_id
        if notify_user_id != user.id:
            self.db.add(
                Notification(
                    user_id=notify_user_id,
                    type="EMERGENCY_HANDOVER",
                    title=f"Handover Acknowledged ({handover.handover_reference})",
                    message=f"Receiving hospital ED acknowledged SBAR handover {handover.handover_reference}.",
                    channel="IN_APP",
                    is_read=False,
                    created_at=now,
                    updated_at=now,
                )
            )

        await self._log_audit(
            user.id,
            "HANDOVER_ACKNOWLEDGED",
            "emergency_hospital_handover",
            str(handover.id),
            {
                "handover_reference": handover.handover_reference,
                "receiving_hospital_id": str(handover.receiving_hospital_id),
                "medical_record_id": str(handover.medical_record_id) if handover.medical_record_id else None,
            },
        )
        await self.db.commit()
        await self.db.refresh(handover)
        return await self._serialize_handover(handover)

    async def reject_handover(
        self,
        user: User,
        handover_id: uuid.UUID,
        data: HandoverRejectIn,
    ) -> HospitalHandoverOut:
        handover = await self.db.get(EmergencyHospitalHandover, handover_id)
        if not handover:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital handover not found")

        await self._require_receiving_hospital_staff(user, handover.receiving_hospital_id)

        if handover.status != "SUBMITTED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Only SUBMITTED handovers can be rejected/returned for clarification (current status: {handover.status})",
            )

        now = _now_utc()
        reason = data.rejection_reason.strip()
        handover.status = "REJECTED"
        handover.rejected_at = now
        handover.rejected_by_user_id = user.id
        handover.rejection_reason = reason
        handover.updated_at = now

        self.db.add(
            EmergencyHandoverEvent(
                handover_id=handover.id,
                event_type="REJECTED",
                from_status="SUBMITTED",
                to_status="REJECTED",
                actor_user_id=user.id,
                notes=reason,
                occurred_at=now,
                created_at=now,
                updated_at=now,
            )
        )

        notify_user_id = handover.submitted_by_user_id or handover.created_by_user_id
        if notify_user_id != user.id:
            self.db.add(
                Notification(
                    user_id=notify_user_id,
                    type="EMERGENCY_HANDOVER",
                    title=f"Handover Clarification Requested ({handover.handover_reference})",
                    message=f"Receiving hospital returned handover {handover.handover_reference} with reason: {reason}",
                    channel="IN_APP",
                    is_read=False,
                    created_at=now,
                    updated_at=now,
                )
            )

        await self._log_audit(
            user.id,
            "HANDOVER_REJECTED",
            "emergency_hospital_handover",
            str(handover.id),
            {
                "handover_reference": handover.handover_reference,
                "receiving_hospital_id": str(handover.receiving_hospital_id),
            },
        )
        await self.db.commit()
        await self.db.refresh(handover)
        return await self._serialize_handover(handover)

    async def list_handovers(
        self,
        user: User,
        *,
        status_filter: str | None = None,
        limit: int = 50,
    ) -> list[HospitalHandoverOut]:
        roles = await self._require_field_clinician(user)
        q = select(EmergencyHospitalHandover)
        if Role.SYSTEM_ADMIN.value not in roles:
            q = q.where(EmergencyHospitalHandover.created_by_user_id == user.id)
        if status_filter:
            q = q.where(EmergencyHospitalHandover.status == status_filter.upper())
        q = q.order_by(desc(EmergencyHospitalHandover.updated_at)).limit(min(limit, 100))
        rows = (await self.db.execute(q)).scalars().all()
        return [await self._serialize_handover(r) for r in rows]

    async def lookup_patient_for_emergency(
        self,
        user: User,
        patient_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Minimal audited emergency patient identity verification prior to break-glass."""
        await self._require_field_clinician(user)
        patient = await self.db.get(PatientProfile, patient_id)
        if not patient:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
        pat_user = await self.db.get(User, patient.user_id)
        await self._log_audit(
            user.id,
            "EMERGENCY_PATIENT_LOOKUP",
            "patient_profile",
            str(patient.id),
            {"lookup_role": str(user.effective_role.value if hasattr(user.effective_role, "value") else user.effective_role)},
        )
        await self.db.commit()
        return {
            "id": str(patient.id),
            "fullName": pat_user.full_name if pat_user else "Emergency Patient",
            "dateOfBirth": patient.date_of_birth.isoformat() if patient.date_of_birth else None,
            "gender": patient.gender,
            "bloodGroup": patient.blood_group,
            "city": patient.city,
        }

    async def list_incoming_hospital_handovers(
        self,
        user: User,
        *,
        hospital_id: uuid.UUID | None = None,
        status_filter: str | None = None,
        limit: int = 50,
    ) -> list[HospitalHandoverOut]:
        """Return hospital-scoped incoming handovers (NEVER draft records)."""
        roles = set(user.roles_list)
        if not (roles & HOSPITAL_RECEIVING_ROLES):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only receiving hospital administrators, affiliated doctors, or system admins can access the ED queue",
            )

        allowed_hospital_ids: list[uuid.UUID] = []
        if Role.SYSTEM_ADMIN.value in roles:
            if hospital_id:
                allowed_hospital_ids = [hospital_id]
        elif Role.HOSPITAL_ADMIN.value in roles:
            admin_hosps = await self._hospital_ids_for_admin(user.id)
            if hospital_id:
                if hospital_id not in admin_hosps:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Cross-hospital access denied",
                    )
                allowed_hospital_ids = [hospital_id]
            else:
                if not admin_hosps:
                    return []
                allowed_hospital_ids = admin_hosps
        elif Role.DOCTOR.value in roles:
            doc_hosp_id = await self._hospital_id_for_doctor(user.id)
            if not doc_hosp_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Verified doctor affiliated with a hospital is required",
                )
            if hospital_id and hospital_id != doc_hosp_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital access denied",
                )
            allowed_hospital_ids = [doc_hosp_id]

        q = select(EmergencyHospitalHandover).where(EmergencyHospitalHandover.status != "DRAFT")
        if allowed_hospital_ids:
            q = q.where(EmergencyHospitalHandover.receiving_hospital_id.in_(allowed_hospital_ids))
        if status_filter:
            sf = status_filter.upper()
            if sf == "DRAFT":
                return []
            q = q.where(EmergencyHospitalHandover.status == sf)

        q = q.order_by(desc(EmergencyHospitalHandover.submitted_at), desc(EmergencyHospitalHandover.created_at)).limit(min(limit, 100))
        rows = (await self.db.execute(q)).scalars().all()
        return [await self._serialize_handover(r) for r in rows]

    async def get_handover(self, user: User, handover_id: uuid.UUID) -> HospitalHandoverOut:
        handover = await self.db.get(EmergencyHospitalHandover, handover_id)
        if not handover:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital handover not found")

        roles = set(user.roles_list)
        if Role.SYSTEM_ADMIN.value in roles or handover.created_by_user_id == user.id:
            return await self._serialize_handover(handover)

        if handover.status == "DRAFT":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Draft handovers are accessible only to the authoring provider",
            )

        if Role.PATIENT.value in roles and len(roles) == 1:
            pat = (await self.db.execute(select(PatientProfile).where(PatientProfile.user_id == user.id))).scalar_one_or_none()
            if pat and handover.patient_id == pat.id:
                return await self._serialize_handover(handover)
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        if Role.HOSPITAL_ADMIN.value in roles:
            admin_hosps = await self._hospital_ids_for_admin(user.id)
            if handover.receiving_hospital_id in admin_hosps:
                return await self._serialize_handover(handover)
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital access denied")

        if Role.DOCTOR.value in roles:
            doc = (await self.db.execute(select(DoctorProfile).where(DoctorProfile.user_id == user.id))).scalar_one_or_none()
            if doc and doc.verification == VerificationStatus.VERIFIED:
                if doc.hospital_id == handover.receiving_hospital_id:
                    return await self._serialize_handover(handover)
                if handover.patient_id:
                    allowed, _ = await EHRService(self.db).check_doctor_patient_access(doc.id, handover.patient_id)
                    if allowed:
                        return await self._serialize_handover(handover)

        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to hospital handover")

    async def get_patient_emergency_field_records(
        self,
        user: User,
        patient_id: uuid.UUID,
    ) -> PatientEmergencyFieldSummaryOut:
        """Authorized patient / receiving clinician summary of SUBMITTED assessments and handovers."""
        patient = await self.db.get(PatientProfile, patient_id)
        if not patient:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")

        roles = set(user.roles_list)
        if Role.PATIENT.value in roles and len(roles) == 1:
            if patient.user_id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: Patients may only view their own emergency clinical records",
                )
        elif Role.DOCTOR.value in roles:
            doc = (await self.db.execute(select(DoctorProfile).where(DoctorProfile.user_id == user.id))).scalar_one_or_none()
            if not doc or doc.verification != VerificationStatus.VERIFIED:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verified doctor profile required")
            allowed, _ = await EHRService(self.db).check_doctor_patient_access(doc.id, patient_id)
            if not allowed:
                now = _now_utc()
                active_grant = (
                    await self.db.execute(
                        select(EmergencyAccessGrant.id).where(
                            EmergencyAccessGrant.patient_id == patient_id,
                            EmergencyAccessGrant.actor_user_id == user.id,
                            EmergencyAccessGrant.revoked_at.is_(None),
                            EmergencyAccessGrant.expires_at > now,
                        )
                    )
                ).scalar_one_or_none()
                hosp_handover = None
                if doc.hospital_id:
                    hosp_handover = (
                        await self.db.execute(
                            select(EmergencyHospitalHandover.id).where(
                                EmergencyHospitalHandover.patient_id == patient_id,
                                EmergencyHospitalHandover.receiving_hospital_id == doc.hospital_id,
                                EmergencyHospitalHandover.status != "DRAFT",
                            )
                        )
                    ).scalar_one_or_none()
                if not active_grant and not hosp_handover:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Access denied: No relationship, active break-glass grant, or hospital handover exists for this patient",
                    )
        elif Role.HOSPITAL_ADMIN.value in roles:
            admin_hosps = await self._hospital_ids_for_admin(user.id)
            if not admin_hosps:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No affiliated hospital found")
            has_patient_handover = (
                await self.db.execute(
                    select(EmergencyHospitalHandover.id).where(
                        EmergencyHospitalHandover.patient_id == patient_id,
                        EmergencyHospitalHandover.receiving_hospital_id.in_(admin_hosps),
                        EmergencyHospitalHandover.status != "DRAFT",
                    )
                )
            ).scalar_one_or_none()
            if not has_patient_handover:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital access denied for patient emergency records",
                )
        elif Role.SYSTEM_ADMIN.value not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions to view patient emergency field records",
            )

        assessments_q = (
            select(EmergencyFieldAssessment)
            .where(
                EmergencyFieldAssessment.patient_id == patient_id,
                EmergencyFieldAssessment.status == "SUBMITTED",
            )
            .order_by(desc(EmergencyFieldAssessment.submitted_at))
        )
        assessments = (await self.db.execute(assessments_q)).scalars().all()

        handovers_q = (
            select(EmergencyHospitalHandover)
            .where(
                EmergencyHospitalHandover.patient_id == patient_id,
                EmergencyHospitalHandover.status != "DRAFT",
            )
            .order_by(desc(EmergencyHospitalHandover.submitted_at))
        )
        handovers = (await self.db.execute(handovers_q)).scalars().all()

        return PatientEmergencyFieldSummaryOut(
            patient_id=patient_id,
            assessments=[
                await self._serialize_assessment(a, include_draft_handovers=False) for a in assessments
            ],
            handovers=[await self._serialize_handover(h) for h in handovers],
            boundaries=ExternalBoundaryNoticesOut(),
        )
