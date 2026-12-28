"""Booking/cancel/reschedule. Concurrency: validate via slot engine, then INSERT/UPDATE;
the Postgres exclusion constraint is the final arbiter, so racing requests cannot both win."""
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .models import Appointment, AppointmentStatus as S, Doctor
from .slots import get_slots

CONFLICT = HTTPException(409, "This time slot was just booked. Please select another available time.")

# allowed transitions
TRANSITIONS = {
    S.PENDING: {S.CONFIRMED, S.CANCELLED, S.RESCHEDULED},
    S.CONFIRMED: {S.RESCHEDULED, S.CHECKED_IN, S.CANCELLED, S.NO_SHOW},
    S.RESCHEDULED: {S.RESCHEDULED, S.CHECKED_IN, S.CANCELLED, S.NO_SHOW},
    S.CHECKED_IN: {S.IN_PROGRESS, S.CANCELLED},
    S.IN_PROGRESS: {S.COMPLETED},
}
def _transition(appt, new):
    if new not in TRANSITIONS.get(appt.status, set()):
        raise HTTPException(409, f"Cannot change appointment from {appt.status.value} to {new.value}")
    appt.status = new

def _validate_slot(db, doctor, start_at: datetime):
    start_at = start_at.astimezone(timezone.utc)
    local_day = start_at.astimezone(__import__("zoneinfo").ZoneInfo(doctor.timezone)).date()
    if start_at.isoformat() not in {s["start"] for s in get_slots(db, doctor, local_day)}:
        raise CONFLICT
    return start_at

def _times(doctor, start_at):
    end = start_at + timedelta(minutes=doctor.slot_minutes)
    return end, end + timedelta(minutes=doctor.buffer_minutes)

def book(db: Session, patient_id, doctor_id, start_at, appt_type, reason, audit, notify):
    doctor = db.get(Doctor, doctor_id)
    if not doctor or not doctor.verified:
        raise HTTPException(404, "Doctor not found")
    start_at = _validate_slot(db, doctor, start_at)
    end, block_end = _times(doctor, start_at)
    appt = Appointment(patient_id=patient_id, doctor_id=doctor.id, hospital_id=doctor.hospital_id,
                       start_at=start_at, end_at=end, block_end=block_end,
                       appointment_type=appt_type, reason=reason)
    db.add(appt)
    try:
        db.flush()                       # exclusion constraint fires here
    except IntegrityError:
        db.rollback(); raise CONFLICT
    audit(db, "APPOINTMENT_CREATED", appt); db.commit()
    notify(appt, "booked")
    return appt

def reschedule(db: Session, appt: Appointment, new_start, audit, notify):
    doctor = db.get(Doctor, appt.doctor_id)
    new_start = _validate_slot(db, doctor, new_start)
    end, block_end = _times(doctor, new_start)
    _transition(appt, S.RESCHEDULED)
    appt.start_at, appt.end_at, appt.block_end = new_start, end, block_end   # single atomic UPDATE
    try:
        db.flush()
    except IntegrityError:
        db.rollback(); raise CONFLICT
    audit(db, "APPOINTMENT_RESCHEDULED", appt); db.commit(); notify(appt, "rescheduled")
    return appt

def cancel(db, appt, audit, notify):
    _transition(appt, S.CANCELLED)       # cancelled rows fall out of the constraint -> slot released
    audit(db, "APPOINTMENT_CANCELLED", appt); db.commit(); notify(appt, "cancelled")
    return appt

def set_status(db, appt, new, action, audit, notify=None):
    _transition(appt, new); audit(db, action, appt); db.commit()
    if notify: notify(appt, new.value.lower())
    return appt

def lock(db, appt_id):
    """Row lock to serialize concurrent state changes on one appointment."""
    a = db.scalar(select(Appointment).where(Appointment.id == appt_id).with_for_update())
    if not a: raise HTTPException(404, "Appointment not found")
    return a
