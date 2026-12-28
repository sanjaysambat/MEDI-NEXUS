"""Backend slot engine: working hours - breaks - time off - existing appointments, timezone-aware."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import select, and_
from sqlalchemy.orm import Session
from .models import Doctor, DoctorAvailability, DoctorTimeOff, Appointment, ACTIVE

def _overlaps(a0, a1, b0, b1): return a0 < b1 and b0 < a1

def get_slots(db: Session, doctor: Doctor, day: date, now: datetime | None = None) -> list[dict]:
    tz = ZoneInfo(doctor.timezone)
    now = now or datetime.now(timezone.utc)
    dur = timedelta(minutes=doctor.slot_minutes)
    step = dur + timedelta(minutes=doctor.buffer_minutes)

    windows = db.scalars(select(DoctorAvailability).where(
        DoctorAvailability.doctor_id == doctor.id,
        DoctorAvailability.day_of_week == day.weekday(),
        DoctorAvailability.active.is_(True))).all()
    if not windows:
        return []

    day_start = datetime.combine(day, datetime.min.time(), tz).astimezone(timezone.utc)
    day_end = day_start + timedelta(days=1)
    off = db.scalars(select(DoctorTimeOff).where(
        DoctorTimeOff.doctor_id == doctor.id,
        DoctorTimeOff.start_at < day_end, DoctorTimeOff.end_at > day_start)).all()
    booked = db.scalars(select(Appointment).where(
        Appointment.doctor_id == doctor.id,
        Appointment.status.in_(ACTIVE),
        Appointment.start_at < day_end, Appointment.block_end > day_start)).all()

    slots = []
    for w in windows:
        cur = datetime.combine(day, w.start_time, tz)
        end = datetime.combine(day, w.end_time, tz)
        while cur + dur <= end:
            s, e = cur.astimezone(timezone.utc), (cur + dur).astimezone(timezone.utc)
            blocked_end = e + timedelta(minutes=doctor.buffer_minutes)
            in_break = bool(w.break_start and w.break_end and _overlaps(
                s, e, datetime.combine(day, w.break_start, tz).astimezone(timezone.utc),
                datetime.combine(day, w.break_end, tz).astimezone(timezone.utc)))
            if (s > now and not in_break
                    and not any(_overlaps(s, blocked_end, o.start_at, o.end_at) for o in off)
                    and not any(_overlaps(s, blocked_end, b.start_at, b.block_end) for b in booked)):
                slots.append({"start": s.isoformat(), "end": e.isoformat(),
                              "local_start": s.astimezone(tz).strftime("%H:%M")})
            cur += step
    return sorted(slots, key=lambda x: x["start"])
