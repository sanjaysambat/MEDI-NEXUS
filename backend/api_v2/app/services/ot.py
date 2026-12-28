"""MediNexus AI API v2 - Operation Theatre (OT) Management Service."""

from datetime import datetime, timezone
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import HealthTimelineEvent, TimelineEventType
from app.models.consent import Consent
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital
from app.models.medical_record import MedicalRecord
from app.models.ops_clinical import OperationTheatre, SurgerySchedule
from app.models.user import Role, User
from app.schemas.ot import (
    OperationTheatreCreate,
    OperationTheatreOut,
    OperationTheatreUpdate,
    SurgeryCancelIn,
    SurgeryRescheduleIn,
    SurgeryScheduleCreate,
    SurgeryScheduleOut,
    SurgeryStatus,
    SurgeryTransitionIn,
    TheatreStatus,
)
from app.services.clinical_access import ClinicalAccessHelper, utcnow_naive

INACTIVE_SURGERY_STATUSES = (
    SurgeryStatus.COMPLETED.value,
    SurgeryStatus.CANCELLED.value,
)


def _to_naive_utc(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


class OperationTheatreService:
    """Service managing OT rooms, equipment, conflict-free surgery scheduling, and pre/post-op transitions."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.access = ClinicalAccessHelper(db)

    async def _resolve_write_hospital(
        self, actor: User, requested_hospital_id: uuid.UUID | None
    ) -> uuid.UUID:
        role = actor.effective_role
        if role == Role.SYSTEM_ADMIN:
            if not requested_hospital_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="hospital_id is required",
                )
            return requested_hospital_id
        if role == Role.HOSPITAL_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor)
            if not owned:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Hospital administrator has no assigned hospital",
                )
            if requested_hospital_id is not None and requested_hospital_id not in owned:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital OT access forbidden",
                )
            return requested_hospital_id or next(iter(owned))
        if role in (Role.DOCTOR, Role.NURSE):
            hids = await self.access.get_staff_hospital_ids(actor)
            if not hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Clinician is not bound to a hospital facility",
                )
            if requested_hospital_id is not None and requested_hospital_id not in hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital OT access forbidden",
                )
            return requested_hospital_id or next(iter(hids))
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions for operation theatre management",
        )

    async def create_theatre(
        self, actor: User, payload: OperationTheatreCreate
    ) -> OperationTheatreOut:
        if actor.effective_role not in (Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only hospital or system administrators may configure operation theatres",
            )
        hospital_id = await self._resolve_write_hospital(actor, payload.hospital_id)
        hosp = await self.db.get(Hospital, hospital_id)
        if not hosp:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")

        ot = OperationTheatre(
            id=uuid.uuid4(),
            hospital_id=hospital_id,
            name=payload.name.strip(),
            theatre_code=payload.theatre_code.strip().upper(),
            theatre_type=payload.theatre_type.strip().upper(),
            equipment_inventory=payload.equipment_inventory,
            status=TheatreStatus.AVAILABLE.value,
            is_active=True,
        )
        self.db.add(ot)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Operation theatre code already exists in this hospital",
            ) from exc

        await self.access.log_audit(
            actor.id,
            "OT_THEATRE_CREATED",
            "operation_theatre",
            str(ot.id),
            {"hospital_id": str(hospital_id), "theatre_code": ot.theatre_code},
        )
        await self.db.commit()
        await self.db.refresh(ot)
        return OperationTheatreOut.model_validate(ot)

    async def update_theatre(
        self, actor: User, theatre_id: uuid.UUID, payload: OperationTheatreUpdate
    ) -> OperationTheatreOut:
        if actor.effective_role not in (Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only hospital or system administrators may modify operation theatres",
            )
        ot = await self.db.get(OperationTheatre, theatre_id)
        if not ot:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Operation theatre not found")
        await self._resolve_write_hospital(actor, ot.hospital_id)

        fields = payload.model_fields_set
        if "name" in fields and payload.name is not None:
            ot.name = payload.name.strip()
        if "theatre_type" in fields and payload.theatre_type is not None:
            ot.theatre_type = payload.theatre_type.strip().upper()
        if "equipment_inventory" in fields:
            ot.equipment_inventory = payload.equipment_inventory
        if "status" in fields and payload.status is not None:
            ot.status = payload.status.value
        if "is_active" in fields and payload.is_active is not None:
            ot.is_active = payload.is_active

        await self.access.log_audit(
            actor.id,
            "OT_THEATRE_UPDATED",
            "operation_theatre",
            str(ot.id),
            {"status": ot.status, "is_active": ot.is_active},
        )
        await self.db.commit()
        await self.db.refresh(ot)
        return OperationTheatreOut.model_validate(ot)

    async def list_theatres(
        self, actor: User, *, hospital_id: uuid.UUID | None = None
    ) -> list[OperationTheatreOut]:
        role = actor.effective_role
        stmt = select(OperationTheatre)
        if role == Role.HOSPITAL_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor)
            if not owned:
                return []
            stmt = stmt.where(OperationTheatre.hospital_id.in_(owned))
        elif role in (Role.DOCTOR, Role.NURSE):
            hids = await self.access.get_staff_hospital_ids(actor)
            if not hids:
                return []
            stmt = stmt.where(OperationTheatre.hospital_id.in_(hids))
        elif role != Role.SYSTEM_ADMIN:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to view operation theatres")

        if hospital_id is not None:
            stmt = stmt.where(OperationTheatre.hospital_id == hospital_id)

        rows = (await self.db.execute(stmt.order_by(OperationTheatre.theatre_code))).scalars().all()
        return [OperationTheatreOut.model_validate(r) for r in rows]

    async def _check_conflicts(
        self,
        theatre_id: uuid.UUID,
        surgeon_id: uuid.UUID,
        start_dt: datetime,
        end_dt: datetime,
        *,
        exclude_surgery_id: uuid.UUID | None = None,
    ) -> None:
        if end_dt <= start_dt:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="scheduled_end must be strictly after scheduled_start",
            )
        stmt = select(SurgerySchedule).where(
            SurgerySchedule.status.notin_(INACTIVE_SURGERY_STATUSES),
            SurgerySchedule.scheduled_start < end_dt,
            SurgerySchedule.scheduled_end > start_dt,
            or_(
                SurgerySchedule.operation_theatre_id == theatre_id,
                SurgerySchedule.lead_surgeon_id == surgeon_id,
            ),
        )
        if exclude_surgery_id is not None:
            stmt = stmt.where(SurgerySchedule.id != exclude_surgery_id)
        conflict = (await self.db.execute(stmt.limit(1))).scalar_one_or_none()
        if conflict is not None:
            reason = (
                "Operation theatre is already booked during the requested window"
                if conflict.operation_theatre_id == theatre_id
                else "Lead surgeon is already assigned to another overlapping procedure"
            )
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=reason)

    async def _verify_patient_consent(
        self, consent_id: uuid.UUID, patient_user_id: uuid.UUID
    ) -> Consent:
        consent = await self.db.get(Consent, consent_id)
        if not consent or consent.user_id != patient_user_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Surgical consent record not found for target patient",
            )
        if not consent.granted or consent.revoked_at is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Surgical consent has been revoked or not granted",
            )
        return consent

    async def schedule_surgery(
        self, actor: User, payload: SurgeryScheduleCreate
    ) -> SurgeryScheduleOut:
        if actor.effective_role not in (Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized doctors or hospital/system administrators may schedule surgeries",
            )

        # Lock OT row for serialization of overlapping theatre bookings
        ot = (
            await self.db.execute(
                select(OperationTheatre)
                .where(OperationTheatre.id == payload.operation_theatre_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if not ot:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Operation theatre not found")
        if not ot.is_active or ot.status == TheatreStatus.MAINTENANCE.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Operation theatre is inactive or under maintenance",
            )

        hospital_id = await self._resolve_write_hospital(actor, payload.hospital_id or ot.hospital_id)
        if ot.hospital_id != hospital_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Operation theatre belongs to a different hospital facility",
            )

        patient = await self.access.get_patient_or_404(payload.patient_id)
        surgeon = await self.db.get(DoctorProfile, payload.lead_surgeon_id)
        if not surgeon or surgeon.verification != VerificationStatus.VERIFIED:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Lead surgeon must be a verified DoctorProfile",
            )
        if surgeon.hospital_id and surgeon.hospital_id != hospital_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Lead surgeon belongs to a different hospital facility",
            )

        if payload.consent_id is not None:
            await self._verify_patient_consent(payload.consent_id, patient.user_id)

        start_dt = _to_naive_utc(payload.scheduled_start)
        end_dt = _to_naive_utc(payload.scheduled_end)
        await self._check_conflicts(ot.id, surgeon.id, start_dt, end_dt)

        surgery = SurgerySchedule(
            id=uuid.uuid4(),
            hospital_id=hospital_id,
            operation_theatre_id=ot.id,
            patient_id=patient.id,
            lead_surgeon_id=surgeon.id,
            surgical_team_user_ids=[str(u) for u in payload.surgical_team_user_ids],
            procedure_name=payload.procedure_name.strip(),
            procedure_code=payload.procedure_code.strip() if payload.procedure_code else None,
            priority=payload.priority.strip().upper(),
            scheduled_start=start_dt,
            scheduled_end=end_dt,
            status=SurgeryStatus.SCHEDULED.value,
            consent_id=payload.consent_id,
            pre_op_checklist=payload.pre_op_checklist,
            created_by_user_id=actor.id,
            version=1,
        )
        self.db.add(surgery)
        await self.access.log_audit(
            actor.id,
            "OT_SURGERY_SCHEDULED",
            "surgery_schedule",
            str(surgery.id),
            {
                "hospital_id": str(hospital_id),
                "operation_theatre_id": str(ot.id),
                "lead_surgeon_id": str(surgeon.id),
                "priority": surgery.priority,
            },
        )
        await self.db.commit()
        await self.db.refresh(surgery)
        return SurgeryScheduleOut.model_validate(surgery)

    async def transition_surgery(
        self, actor: User, surgery_id: uuid.UUID, payload: SurgeryTransitionIn
    ) -> SurgeryScheduleOut:
        if actor.effective_role not in (Role.DOCTOR, Role.NURSE, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role for OT workflow")

        surgery = (
            await self.db.execute(
                select(SurgerySchedule).where(SurgerySchedule.id == surgery_id).with_for_update()
            )
        ).scalar_one_or_none()
        if not surgery:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Surgery schedule not found")
        await self._resolve_write_hospital(actor, surgery.hospital_id)

        if payload.expected_version is not None and surgery.version != payload.expected_version:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Surgery version conflict")
        if surgery.status in INACTIVE_SURGERY_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot transition surgery from terminal status '{surgery.status}'",
            )

        allowed = {
            SurgeryStatus.SCHEDULED.value: {SurgeryStatus.PRE_OP.value},
            SurgeryStatus.RESCHEDULED.value: {SurgeryStatus.PRE_OP.value},
            SurgeryStatus.PRE_OP.value: {SurgeryStatus.IN_THEATRE.value},
            SurgeryStatus.IN_THEATRE.value: {SurgeryStatus.POST_OP.value},
            SurgeryStatus.POST_OP.value: {SurgeryStatus.COMPLETED.value},
        }
        if payload.status.value not in allowed.get(surgery.status, set()):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Invalid OT transition from '{surgery.status}' to '{payload.status.value}'",
            )

        if payload.consent_id is not None:
            pat = await self.access.get_patient_or_404(surgery.patient_id)
            await self._verify_patient_consent(payload.consent_id, pat.user_id)
            surgery.consent_id = payload.consent_id

        # Safety check: entering theatre requires verified consent OR explicit emergency justification
        if payload.status == SurgeryStatus.IN_THEATRE:
            if surgery.consent_id is None:
                if surgery.priority != "EMERGENCY" or not (payload.emergency_override_reason and len(payload.emergency_override_reason.strip()) >= 8):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Verified patient surgical consent is required before entering theatre (or EMERGENCY override justification)",
                    )
            else:
                pat = await self.access.get_patient_or_404(surgery.patient_id)
                await self._verify_patient_consent(surgery.consent_id, pat.user_id)

        now = utcnow_naive()
        ot = await self.db.get(OperationTheatre, surgery.operation_theatre_id)

        if payload.pre_op_checklist is not None:
            surgery.pre_op_checklist = payload.pre_op_checklist
        if payload.post_op_notes is not None:
            surgery.post_op_notes = payload.post_op_notes.strip()

        if payload.status == SurgeryStatus.IN_THEATRE:
            surgery.actual_start = now
            if ot:
                ot.status = TheatreStatus.IN_USE.value
        elif payload.status == SurgeryStatus.POST_OP:
            surgery.actual_end = now
            if ot:
                ot.status = TheatreStatus.CLEANING.value
        elif payload.status == SurgeryStatus.COMPLETED:
            if ot and ot.status != TheatreStatus.MAINTENANCE.value:
                ot.status = TheatreStatus.AVAILABLE.value
            med_rec = MedicalRecord(
                id=uuid.uuid4(),
                patient_id=surgery.patient_id,
                doctor_id=surgery.lead_surgeon_id,
                hospital_id=surgery.hospital_id,
                record_type="surgical_procedure",
                title=f"Surgical Procedure: {surgery.procedure_name}",
                description=f"[SURGERY_ID:{surgery.id}] [THEATRE_ID:{surgery.operation_theatre_id}]",
                clinical_notes=surgery.post_op_notes or "Surgical procedure completed cleanly.",
                ai_generated=False,
                authored_by_clinician=True,
            )
            self.db.add(med_rec)
            await self.db.flush()
            surgery.medical_record_id = med_rec.id
            self.db.add(
                HealthTimelineEvent(
                    id=uuid.uuid4(),
                    patient_id=surgery.patient_id,
                    event_type=TimelineEventType.MEDICAL_RECORD.value,
                    event_date=surgery.actual_end or now,
                    title=f"Surgery Completed: {surgery.procedure_name}",
                    description=surgery.post_op_notes or "Procedure recorded to clinical chart.",
                    source_table="surgery_schedules",
                    source_id=str(surgery.id),
                    doctor_id=surgery.lead_surgeon_id,
                )
            )

        surgery.status = payload.status.value
        surgery.version += 1
        await self.access.log_audit(
            actor.id,
            f"OT_SURGERY_{surgery.status}",
            "surgery_schedule",
            str(surgery.id),
            {"status": surgery.status, "version": surgery.version},
        )
        await self.db.commit()
        await self.db.refresh(surgery)
        return SurgeryScheduleOut.model_validate(surgery)

    async def reschedule_surgery(
        self, actor: User, surgery_id: uuid.UUID, payload: SurgeryRescheduleIn
    ) -> SurgeryScheduleOut:
        if actor.effective_role not in (Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to reschedule surgery")

        surgery = (
            await self.db.execute(
                select(SurgerySchedule).where(SurgerySchedule.id == surgery_id).with_for_update()
            )
        ).scalar_one_or_none()
        if not surgery:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Surgery schedule not found")
        await self._resolve_write_hospital(actor, surgery.hospital_id)

        if payload.expected_version is not None and surgery.version != payload.expected_version:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Surgery version conflict")
        if surgery.status not in (SurgeryStatus.SCHEDULED.value, SurgeryStatus.RESCHEDULED.value, SurgeryStatus.PRE_OP.value):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot reschedule surgery in status '{surgery.status}'",
            )

        target_ot_id = payload.operation_theatre_id or surgery.operation_theatre_id
        ot = (
            await self.db.execute(
                select(OperationTheatre).where(OperationTheatre.id == target_ot_id).with_for_update()
            )
        ).scalar_one_or_none()
        if not ot or ot.hospital_id != surgery.hospital_id or not ot.is_active or ot.status == TheatreStatus.MAINTENANCE.value:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Target operation theatre is unavailable")

        start_dt = _to_naive_utc(payload.scheduled_start)
        end_dt = _to_naive_utc(payload.scheduled_end)
        await self._check_conflicts(
            target_ot_id,
            surgery.lead_surgeon_id,
            start_dt,
            end_dt,
            exclude_surgery_id=surgery.id,
        )

        surgery.operation_theatre_id = target_ot_id
        surgery.scheduled_start = start_dt
        surgery.scheduled_end = end_dt
        surgery.status = SurgeryStatus.RESCHEDULED.value
        surgery.cancellation_or_reschedule_reason = payload.reason.strip()
        surgery.version += 1

        await self.access.log_audit(
            actor.id,
            "OT_SURGERY_RESCHEDULED",
            "surgery_schedule",
            str(surgery.id),
            {"operation_theatre_id": str(target_ot_id), "scheduled_start": start_dt.isoformat()},
        )
        await self.db.commit()
        await self.db.refresh(surgery)
        return SurgeryScheduleOut.model_validate(surgery)

    async def cancel_surgery(
        self, actor: User, surgery_id: uuid.UUID, payload: SurgeryCancelIn
    ) -> SurgeryScheduleOut:
        if actor.effective_role not in (Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to cancel surgery")

        surgery = (
            await self.db.execute(
                select(SurgerySchedule).where(SurgerySchedule.id == surgery_id).with_for_update()
            )
        ).scalar_one_or_none()
        if not surgery:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Surgery schedule not found")
        await self._resolve_write_hospital(actor, surgery.hospital_id)

        if surgery.status in (SurgeryStatus.IN_THEATRE.value, SurgeryStatus.POST_OP.value, SurgeryStatus.COMPLETED.value, SurgeryStatus.CANCELLED.value):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot cancel surgery in status '{surgery.status}'",
            )
        surgery.status = SurgeryStatus.CANCELLED.value
        surgery.cancellation_or_reschedule_reason = payload.reason.strip()
        surgery.version += 1
        await self.access.log_audit(
            actor.id,
            "OT_SURGERY_CANCELLED",
            "surgery_schedule",
            str(surgery.id),
            {"reason": surgery.cancellation_or_reschedule_reason},
        )
        await self.db.commit()
        await self.db.refresh(surgery)
        return SurgeryScheduleOut.model_validate(surgery)

    async def list_surgeries(
        self,
        actor: User,
        *,
        hospital_id: uuid.UUID | None = None,
        status_filter: str | None = None,
        limit: int = 100,
    ) -> list[SurgeryScheduleOut]:
        role = actor.effective_role
        stmt = select(SurgerySchedule)
        if role == Role.PATIENT:
            pat = await self.access.get_patient_by_user_or_404(actor.id)
            stmt = stmt.where(SurgerySchedule.patient_id == pat.id)
        elif role == Role.HOSPITAL_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor)
            if not owned:
                return []
            stmt = stmt.where(SurgerySchedule.hospital_id.in_(owned))
        elif role in (Role.DOCTOR, Role.NURSE):
            hids = await self.access.get_staff_hospital_ids(actor)
            if not hids:
                return []
            stmt = stmt.where(SurgerySchedule.hospital_id.in_(hids))
        elif role != Role.SYSTEM_ADMIN:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized")

        if hospital_id is not None:
            stmt = stmt.where(SurgerySchedule.hospital_id == hospital_id)
        if status_filter:
            stmt = stmt.where(SurgerySchedule.status == status_filter.strip().upper())

        rows = (
            await self.db.execute(stmt.order_by(desc(SurgerySchedule.scheduled_start)).limit(limit))
        ).scalars().all()
        return [SurgeryScheduleOut.model_validate(r) for r in rows]
