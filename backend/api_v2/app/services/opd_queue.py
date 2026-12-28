"""MediNexus AI API v2 - OPD Queue Management Service."""

from datetime import date
import uuid

from fastapi import HTTPException, status
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment, AppointmentStatus
from app.models.doctor import DoctorProfile
from app.models.hospital import HospitalDepartment
from app.models.ops_clinical import OpdQueueEntry
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.schemas.opd_queue import (
    OpdCallNextIn,
    OpdCheckInIn,
    OpdPriorityUpdateIn,
    OpdQueueEntryOut,
    QueueEntryStatus,
    QueuePriorityLevel,
)
from app.services.clinical_access import ClinicalAccessHelper, utcnow_naive

PRIORITY_RANK = case(
    (OpdQueueEntry.priority_level == QueuePriorityLevel.URGENT.value, 0),
    (OpdQueueEntry.priority_level == QueuePriorityLevel.PRIORITY.value, 1),
    else_=2,
)


class OpdQueueService:
    """Service orchestrating appointment-linked OPD tokens, priority escalation, wait estimation, and call-next concurrency."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.access = ClinicalAccessHelper(db)

    async def check_in_appointment(
        self, actor: User, payload: OpdCheckInIn
    ) -> OpdQueueEntryOut:
        role = actor.effective_role
        if role not in (
            Role.HOSPITAL_ADMIN,
            Role.NURSE,
            Role.DOCTOR,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized clinical or reception staff can check patients into the OPD queue",
            )

        if payload.priority_level != QueuePriorityLevel.ROUTINE:
            if not payload.priority_justification or len(payload.priority_justification.strip()) < 8:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Clinical justification (>= 8 chars) is required for PRIORITY or URGENT queue tokens",
                )

        appt = (
            await self.db.execute(
                select(Appointment)
                .where(Appointment.id == payload.appointment_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if not appt:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
        if appt.status in (AppointmentStatus.CANCELLED, AppointmentStatus.COMPLETED, AppointmentStatus.NO_SHOW):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot generate OPD token for appointment in status '{appt.status.value if hasattr(appt.status, 'value') else appt.status}'",
            )

        # Lock DoctorProfile to serialize token_number sequence per doctor + date cleanly under concurrency
        doc = (
            await self.db.execute(
                select(DoctorProfile).where(DoctorProfile.id == appt.doctor_id).with_for_update()
            )
        ).scalar_one_or_none()
        if not doc or not doc.hospital_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Appointment doctor must belong to a registered hospital facility for OPD queue check-in",
            )

        await self.access.enforce_facility_scope(
            actor, doc.hospital_id, resource_label="OPD queue check-in"
        )

        if payload.department_id:
            dept = await self.db.get(HospitalDepartment, payload.department_id)
            if not dept or dept.hospital_id != doc.hospital_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Hospital department not found for this facility",
                )

        pat = await self.access.get_patient_by_user_or_404(appt.patient_user_id)
        existing_entry = await self.db.scalar(
            select(OpdQueueEntry).where(OpdQueueEntry.appointment_id == appt.id)
        )
        if existing_entry is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Duplicate OPD token blocked: appointment is already checked into the queue",
            )

        q_date = appt.start_time.date()
        max_tok = await self.db.scalar(
            select(func.max(OpdQueueEntry.token_number)).where(
                OpdQueueEntry.doctor_id == doc.id,
                OpdQueueEntry.queue_date == q_date,
            )
        )
        next_tok = int(max_tok or 0) + 1

        ahead_count = int(
            (
                await self.db.scalar(
                    select(func.count(OpdQueueEntry.id)).where(
                        OpdQueueEntry.doctor_id == doc.id,
                        OpdQueueEntry.queue_date == q_date,
                        OpdQueueEntry.status.in_(
                            [
                                QueueEntryStatus.WAITING.value,
                                QueueEntryStatus.CALLED.value,
                                QueueEntryStatus.IN_CONSULTATION.value,
                            ]
                        ),
                    )
                )
            )
            or 0
        )
        slot_mins = max(5, int(doc.slot_minutes or 15))
        est_wait = 0 if payload.priority_level == QueuePriorityLevel.URGENT else ahead_count * slot_mins

        entry = OpdQueueEntry(
            id=uuid.uuid4(),
            hospital_id=doc.hospital_id,
            department_id=payload.department_id,
            doctor_id=doc.id,
            patient_id=pat.id,
            appointment_id=appt.id,
            queue_date=q_date,
            token_number=next_tok,
            token_display=f"OPD-{next_tok:03d}",
            priority_level=payload.priority_level.value,
            priority_justification=(
                payload.priority_justification.strip()
                if payload.priority_justification
                else None
            ),
            priority_authorized_by_user_id=(
                actor.id if payload.priority_level != QueuePriorityLevel.ROUTINE else None
            ),
            status=QueueEntryStatus.WAITING.value,
            estimated_wait_minutes=est_wait,
            created_by_user_id=actor.id,
            version=1,
        )
        appt.status = AppointmentStatus.CHECKED_IN
        self.db.add(entry)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Concurrent OPD token allocation conflict; please retry",
            ) from exc

        await self.access.log_audit(
            actor.id,
            "OPD_QUEUE_CHECKED_IN",
            "opd_queue_entry",
            str(entry.id),
            {
                "appointment_id": str(appt.id),
                "token_display": entry.token_display,
                "priority": entry.priority_level,
            },
        )
        await self.db.commit()
        await self.db.refresh(entry)
        return OpdQueueEntryOut.model_validate(entry)

    async def update_priority(
        self, actor: User, entry_id: uuid.UUID, payload: OpdPriorityUpdateIn
    ) -> OpdQueueEntryOut:
        if actor.effective_role not in (Role.DOCTOR, Role.NURSE, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized clinical staff can change OPD queue priority",
            )
        entry = (
            await self.db.execute(
                select(OpdQueueEntry).where(OpdQueueEntry.id == entry_id).with_for_update()
            )
        ).scalar_one_or_none()
        if not entry:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Queue entry not found")
        await self.access.enforce_facility_scope(actor, entry.hospital_id, resource_label="OPD queue")

        if payload.expected_version is not None and entry.version != payload.expected_version:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Queue version conflict")
        if entry.status in (QueueEntryStatus.COMPLETED.value, QueueEntryStatus.CANCELLED.value):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot reprioritize finalized queue token")

        entry.priority_level = payload.priority_level.value
        entry.priority_justification = payload.priority_justification.strip()
        entry.priority_authorized_by_user_id = actor.id
        if payload.priority_level == QueuePriorityLevel.URGENT:
            entry.estimated_wait_minutes = 0
        entry.version += 1

        await self.access.log_audit(
            actor.id,
            "OPD_QUEUE_PRIORITY_UPDATED",
            "opd_queue_entry",
            str(entry.id),
            {"priority_level": entry.priority_level},
        )
        await self.db.commit()
        await self.db.refresh(entry)
        return OpdQueueEntryOut.model_validate(entry)

    async def call_next_patient(
        self, actor: User, payload: OpdCallNextIn
    ) -> OpdQueueEntryOut:
        role = actor.effective_role
        if role not in (Role.DOCTOR, Role.NURSE, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to advance OPD queue")

        target_doctor_id = payload.doctor_id
        if role == Role.DOCTOR:
            doc = await self.access.get_verified_doctor_or_403(actor.id)
            if target_doctor_id is not None and target_doctor_id != doc.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Doctors can only advance their own queue")
            target_doctor_id = doc.id
        elif target_doctor_id is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="doctor_id is required")

        doc = await self.db.get(DoctorProfile, target_doctor_id)
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor profile not found")
        await self.access.enforce_facility_scope(actor, doc.hospital_id, resource_label="OPD queue")

        q_date = payload.queue_date or date.today()
        # Prevent concurrent double-call of multiple patients while one is already IN_CONSULTATION
        active_consult = await self.db.scalar(
            select(OpdQueueEntry.id).where(
                OpdQueueEntry.doctor_id == doc.id,
                OpdQueueEntry.queue_date == q_date,
                OpdQueueEntry.status == QueueEntryStatus.IN_CONSULTATION.value,
            )
        )
        if active_consult is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Complete the active consultation before calling the next patient in queue",
            )

        next_entry = (
            await self.db.execute(
                select(OpdQueueEntry)
                .where(
                    OpdQueueEntry.doctor_id == doc.id,
                    OpdQueueEntry.queue_date == q_date,
                    OpdQueueEntry.status == QueueEntryStatus.WAITING.value,
                )
                .order_by(PRIORITY_RANK, OpdQueueEntry.token_number.asc())
                .limit(1)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if not next_entry:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No waiting patients in queue")

        now = utcnow_naive()
        next_entry.status = QueueEntryStatus.IN_CONSULTATION.value
        next_entry.called_at = now
        next_entry.consultation_started_at = now
        next_entry.estimated_wait_minutes = 0
        next_entry.version += 1

        appt = await self.db.get(Appointment, next_entry.appointment_id)
        if appt:
            appt.status = AppointmentStatus.IN_PROGRESS

        await self.access.log_audit(
            actor.id,
            "OPD_QUEUE_CALLED_NEXT",
            "opd_queue_entry",
            str(next_entry.id),
            {"token_display": next_entry.token_display, "doctor_id": str(doc.id)},
        )
        await self.db.commit()
        await self.db.refresh(next_entry)
        return OpdQueueEntryOut.model_validate(next_entry)

    async def complete_consultation(
        self, actor: User, entry_id: uuid.UUID
    ) -> OpdQueueEntryOut:
        role = actor.effective_role
        if role not in (Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only doctor or admin can complete OPD consultation")

        entry = (
            await self.db.execute(
                select(OpdQueueEntry).where(OpdQueueEntry.id == entry_id).with_for_update()
            )
        ).scalar_one_or_none()
        if not entry:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Queue entry not found")
        if role == Role.DOCTOR:
            doc = await self.access.get_verified_doctor_or_403(actor.id)
            if entry.doctor_id != doc.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot complete another doctor's consultation")
        else:
            await self.access.enforce_facility_scope(actor, entry.hospital_id, resource_label="OPD queue")

        if entry.status not in (QueueEntryStatus.IN_CONSULTATION.value, QueueEntryStatus.CALLED.value):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot complete queue token from status '{entry.status}'",
            )

        now = utcnow_naive()
        entry.status = QueueEntryStatus.COMPLETED.value
        entry.completed_at = now
        entry.version += 1

        appt = await self.db.get(Appointment, entry.appointment_id)
        if appt:
            appt.status = AppointmentStatus.COMPLETED

        await self.access.log_audit(
            actor.id,
            "OPD_QUEUE_COMPLETED",
            "opd_queue_entry",
            str(entry.id),
            {"token_display": entry.token_display},
        )
        await self.db.commit()
        await self.db.refresh(entry)
        return OpdQueueEntryOut.model_validate(entry)

    async def list_queue(
        self,
        actor: User,
        *,
        hospital_id: uuid.UUID | None = None,
        department_id: uuid.UUID | None = None,
        doctor_id: uuid.UUID | None = None,
        queue_date: date | None = None,
    ) -> list[OpdQueueEntryOut]:
        role = actor.effective_role
        stmt = select(OpdQueueEntry)
        if role == Role.PATIENT:
            pat = await self.access.get_patient_by_user_or_404(actor.id)
            stmt = stmt.where(OpdQueueEntry.patient_id == pat.id)
        elif role == Role.DOCTOR:
            doc = await self.access.get_verified_doctor_or_403(actor.id)
            stmt = stmt.where(OpdQueueEntry.doctor_id == (doctor_id or doc.id))
            if doctor_id is not None and doctor_id != doc.id and doc.hospital_id:
                stmt = stmt.where(OpdQueueEntry.hospital_id == doc.hospital_id)
        elif role == Role.HOSPITAL_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor)
            if not owned:
                return []
            stmt = stmt.where(OpdQueueEntry.hospital_id.in_(owned))
        elif role == Role.NURSE:
            hids = await self.access.get_staff_hospital_ids(actor)
            if not hids:
                return []
            stmt = stmt.where(OpdQueueEntry.hospital_id.in_(hids))
        elif role != Role.SYSTEM_ADMIN:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to view OPD queue")

        if hospital_id is not None:
            if role in (Role.HOSPITAL_ADMIN, Role.NURSE):
                await self.access.enforce_facility_scope(actor, hospital_id, resource_label="OPD queue")
            elif role == Role.DOCTOR:
                doc = await self.access.get_verified_doctor_or_403(actor.id)
                if doc.hospital_id and hospital_id != doc.hospital_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Cross-hospital OPD queue access forbidden",
                    )
            stmt = stmt.where(OpdQueueEntry.hospital_id == hospital_id)
        if department_id is not None:
            stmt = stmt.where(OpdQueueEntry.department_id == department_id)
        if doctor_id is not None and role != Role.DOCTOR:
            stmt = stmt.where(OpdQueueEntry.doctor_id == doctor_id)
        if queue_date is not None:
            stmt = stmt.where(OpdQueueEntry.queue_date == queue_date)

        rows = (
            await self.db.execute(
                stmt.order_by(OpdQueueEntry.queue_date.desc(), PRIORITY_RANK, OpdQueueEntry.token_number.asc())
            )
        ).scalars().all()
        return [OpdQueueEntryOut.model_validate(r) for r in rows]
