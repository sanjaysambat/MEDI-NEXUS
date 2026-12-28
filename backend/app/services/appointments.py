from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta, date

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, Forbidden, NotFound
from app.models.appointment import Appointment
from app.models.appointment import AppointmentStatus as S
from app.models.base import utcnow
from app.models.profiles import Verification
from app.models.user import Role, User
from app.repositories.domain import AppointmentRepository, DoctorRepository, ScheduleRepository
from app.schemas.domain import AppointmentIn, AppointmentOut, AppointmentDetailOut, AvailableSlotOut

TRANSITIONS: dict[S, set[S]] = {
    S.PENDING: {S.CONFIRMED, S.CANCELLED, S.RESCHEDULED},
    S.CONFIRMED: {S.CHECKED_IN, S.CANCELLED, S.RESCHEDULED},
    S.CHECKED_IN: {S.IN_PROGRESS, S.CANCELLED},
    S.IN_PROGRESS: {S.COMPLETED},
    S.COMPLETED: set(), S.CANCELLED: set(), S.NO_SHOW: set(), S.RESCHEDULED: set(),
}
PATIENT_ALLOWED = {S.CANCELLED}
DOCTOR_ALLOWED = {S.CONFIRMED, S.CHECKED_IN, S.IN_PROGRESS, S.COMPLETED, S.NO_SHOW, S.CANCELLED}


def to_naive_utc(dt: datetime) -> datetime:
    return dt.astimezone(UTC).replace(tzinfo=None) if dt.tzinfo else dt


def to_out(a: Appointment, doctor_name: str) -> AppointmentOut:
    return AppointmentOut(id=a.id, doctor_id=a.doctor_id, doctor_name=doctor_name, date=a.start_time.date().isoformat(),
                          time=a.start_time.strftime("%H:%M"), status=a.status, reason=a.reason)

def detail_out(a: Appointment, doctor_name: str, is_doctor: bool = False) -> AppointmentDetailOut:
    d = AppointmentDetailOut(
        id=a.id, doctor_id=a.doctor_id, doctor_name=doctor_name,
        patient_user_id=a.patient_user_id,
        date=a.start_time.date().isoformat(), time=a.start_time.strftime("%H:%M"),
        end_time=a.end_time.strftime("%H:%M") if a.end_time else None,
        status=a.status, appointment_type=a.appointment_type if hasattr(a, 'appointment_type') and a.appointment_type else "CONSULTATION",
        reason=a.reason, patient_notes=a.patient_notes if hasattr(a, 'patient_notes') else None,
        doctor_notes=a.doctor_notes if is_doctor and hasattr(a, 'doctor_notes') else None,
    )
    return d


class AppointmentService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = AppointmentRepository(db)
        self.doctors = DoctorRepository(db)
        self.schedules = ScheduleRepository(db)

    async def book(self, user: User, data: AppointmentIn) -> Appointment:
        if user.role != Role.PATIENT:
            raise Forbidden("Only patients can book appointments")
        doctor = await self.doctors.lock(data.doctor_id)
        if doctor is None or doctor.verification != Verification.VERIFIED:
            raise NotFound("Doctor")
        start = to_naive_utc(data.start_time)
        end = start + timedelta(minutes=doctor.slot_minutes)
        if start <= utcnow():
            raise AppError("INVALID_SLOT", "Appointment time must be in the future")
        start_minutes = start.hour * 60 + start.minute
        work_start = doctor.work_start_hour * 60
        work_end = doctor.work_end_hour * 60
        if (
            doctor.slot_minutes <= 0
            or start.second != 0
            or start.microsecond != 0
            or start_minutes < work_start
            or start_minutes + doctor.slot_minutes > work_end
            or (start_minutes - work_start) % doctor.slot_minutes != 0
        ):
            raise AppError("INVALID_SLOT", "Appointment time is outside the doctor's available schedule")
        
        # Check overlaps
        if await self.repo.overlapping(doctor.id, start, end):
            raise AppError("SLOT_TAKEN", "This time slot is already booked", 409)
            
        a = Appointment(
            patient_user_id=user.id, doctor_id=doctor.id, 
            start_time=start, end_time=end, reason=data.reason,
            appointment_type=data.appointment_type, patient_notes=data.patient_notes
        )
        self.db.add(a)
        await self.db.flush()
        return a

    async def _authorised(self, user: User, a: Appointment) -> bool:
        if user.role == Role.SYSTEM_ADMIN:
            return True
        if user.role == Role.PATIENT:
            return a.patient_user_id == user.id
        if user.role == Role.DOCTOR:
            d = await self.doctors.by_user(user.id)
            return d is not None and d.id == a.doctor_id
        return False

    async def get(self, user: User, id_: uuid.UUID) -> Appointment:
        a = await self.repo.get(id_)
        if a is None or not await self._authorised(user, a):
            raise NotFound("Appointment")
        return a

    async def change_status(self, user: User, id_: uuid.UUID, new: S) -> Appointment:
        a = await self.get(user, id_)
        allowed = PATIENT_ALLOWED if user.role == Role.PATIENT else DOCTOR_ALLOWED if user.role == Role.DOCTOR else set(S)
        if new not in allowed:
            raise Forbidden("You cannot set this status")
        if new not in TRANSITIONS[a.status]:
            raise AppError("INVALID_TRANSITION", f"Cannot change status from {a.status.value} to {new.value}", 409)
        a.status = new
        return a
        
    async def reschedule(self, user: User, id_: uuid.UUID, new_start: datetime, reason: str | None) -> Appointment:
        a = await self.get(user, id_)
        if a.status not in (S.PENDING, S.CONFIRMED):
            raise AppError("INVALID_TRANSITION", "Cannot reschedule this appointment", 409)
        doctor = await self.doctors.lock(a.doctor_id)
        if doctor is None:
            raise NotFound("Doctor")
        start = to_naive_utc(new_start)
        end = start + timedelta(minutes=doctor.slot_minutes)
        if start <= utcnow():
            raise AppError("INVALID_SLOT", "New time must be in the future")
        if await self.repo.overlapping(doctor.id, start, end):
            raise AppError("SLOT_TAKEN", "This time slot is already booked", 409)
        a.start_time = start
        a.end_time = end
        a.status = S.RESCHEDULED
        a.status = S.PENDING
        return a

    async def complete(self, user: User, id_: uuid.UUID, doctor_notes: str | None) -> Appointment:
        a = await self.get(user, id_)
        if user.role != Role.DOCTOR:
            raise Forbidden("Only doctors can complete appointments")
        if a.status not in TRANSITIONS or S.COMPLETED not in TRANSITIONS.get(a.status, set()):
            raise AppError("INVALID_TRANSITION", f"Cannot complete from {a.status.value}", 409)
        a.status = S.COMPLETED
        if doctor_notes:
            a.doctor_notes = doctor_notes
        return a

    async def list(self, user: User, page: int, limit: int):
        if user.role == Role.PATIENT:
            return await self.repo.list_for(user.id, None, page, limit)
        if user.role == Role.DOCTOR:
            d = await self.doctors.by_user(user.id)
            return ([], 0) if d is None else await self.repo.list_for(None, d.id, page, limit)
        if user.role == Role.SYSTEM_ADMIN:
            return await self.repo.list_for(None, None, page, limit)
        raise Forbidden()

    async def get_available_slots(self, doctor_id: uuid.UUID, target_date: date) -> list[AvailableSlotOut]:
        doctor = await self.doctors.get(doctor_id)
        if not doctor:
            raise NotFound("Doctor")
            
        # Simplified logic for availability
        slots = []
        minutes = doctor.work_start_hour * 60
        end_minutes = doctor.work_end_hour * 60
        
        while minutes + doctor.slot_minutes <= end_minutes:
            h = minutes // 60
            m = minutes % 60
            time_str = f"{h:02d}:{m:02d}"
            slots.append(AvailableSlotOut(time=time_str, available=True))
            minutes += doctor.slot_minutes
            
        return slots
