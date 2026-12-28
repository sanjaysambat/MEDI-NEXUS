import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.dependencies import DB, CurrentUser, require_roles
from app.models.profiles import DoctorProfile
from app.models.user import Role, User
from app.schemas.common import ok, paged
from app.schemas.domain import AppointmentIn, AppointmentPatch, AppointmentRescheduleIn, AppointmentCompleteIn
from app.services.appointments import AppointmentService, to_out, detail_out

router = APIRouter(prefix="/appointments", tags=["Appointments"])


async def _name(db, doctor_id: uuid.UUID) -> str:
    q = select(User.full_name).join(DoctorProfile, DoctorProfile.user_id == User.id).where(DoctorProfile.id == doctor_id)
    return (await db.execute(q)).scalar_one()


@router.post("", status_code=201, summary="Book an appointment (patients)")
async def book(data: AppointmentIn, db: DB, user: User = Depends(require_roles(Role.PATIENT))):
    a = await AppointmentService(db).book(user, data)
    return ok(to_out(a, await _name(db, a.doctor_id)), "Appointment booked")


@router.get("", summary="List my appointments")
async def list_(db: DB, user: CurrentUser, page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100)):
    rows, total = await AppointmentService(db).list(user, page, limit)
    return paged([to_out(a, u.full_name) for a, _, u in rows], page, limit, total)


@router.get("/{appointment_id}", summary="Get one appointment")
async def get(appointment_id: uuid.UUID, db: DB, user: CurrentUser):
    a = await AppointmentService(db).get(user, appointment_id)
    return ok(detail_out(a, await _name(db, a.doctor_id), is_doctor=user.role == Role.DOCTOR))


@router.patch("/{appointment_id}", summary="Change appointment status")
async def patch(appointment_id: uuid.UUID, data: AppointmentPatch, db: DB, user: CurrentUser):
    a = await AppointmentService(db).change_status(user, appointment_id, data.status)
    return ok(to_out(a, await _name(db, a.doctor_id)), "Appointment updated")


@router.delete("/{appointment_id}", summary="Cancel an appointment")
async def cancel(appointment_id: uuid.UUID, db: DB, user: CurrentUser):
    from app.models.appointment import AppointmentStatus
    a = await AppointmentService(db).change_status(user, appointment_id, AppointmentStatus.CANCELLED)
    return ok(to_out(a, await _name(db, a.doctor_id)), "Appointment cancelled")

@router.post("/{appointment_id}/reschedule", summary="Reschedule an appointment")
async def reschedule(appointment_id: uuid.UUID, data: AppointmentRescheduleIn, db: DB, user: CurrentUser):
    a = await AppointmentService(db).reschedule(user, appointment_id, data.new_start_time, data.reason)
    return ok(to_out(a, await _name(db, a.doctor_id)), "Appointment rescheduled")

@router.post("/{appointment_id}/check-in", summary="Check in for an appointment")
async def check_in(appointment_id: uuid.UUID, db: DB, user: CurrentUser):
    from app.models.appointment import AppointmentStatus
    a = await AppointmentService(db).change_status(user, appointment_id, AppointmentStatus.CHECKED_IN)
    return ok(to_out(a, await _name(db, a.doctor_id)), "Checked in")

@router.post("/{appointment_id}/complete", summary="Complete an appointment")
async def complete(appointment_id: uuid.UUID, data: AppointmentCompleteIn, db: DB, user: CurrentUser):
    a = await AppointmentService(db).complete(user, appointment_id, data.doctor_notes)
    return ok(to_out(a, await _name(db, a.doctor_id)), "Appointment completed")
