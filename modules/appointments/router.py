"""Routes. Replace get_db/get_current_user/audit/notify with your EXISTING dependencies."""
from datetime import date, datetime
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user          # existing
from app.services.audit import audit_log as audit           # existing: (db, action, appt)
from app.services.notifications import notify_appointment as notify  # existing
from . import service
from .models import Doctor, Appointment, AppointmentStatus as S
from .slots import get_slots

router = APIRouter()

class BookIn(BaseModel):
    doctor_id: UUID; start_at: datetime
    appointment_type: str = Field(pattern="^(CONSULTATION|FOLLOW_UP|TELEMEDICINE)$")
    reason: str | None = Field(None, max_length=1000)
class RescheduleIn(BaseModel): start_at: datetime

def _doctor_of(db, user):
    return db.scalar(select(Doctor).where(Doctor.user_id == user.id))

def _authorize(db, user, appt, *, doctor_only=False):
    doc = _doctor_of(db, user) if user.role == "doctor" else None
    is_patient = appt.patient_id == user.id and not doctor_only
    is_doctor = doc is not None and appt.doctor_id == doc.id
    if not (is_patient or is_doctor): raise HTTPException(404, "Appointment not found")  # no existence leak
    return is_doctor

def _out(a: Appointment, include_private: bool):
    d = {"id": a.id, "doctor_id": a.doctor_id, "patient_id": a.patient_id, "start_at": a.start_at,
         "end_at": a.end_at, "type": a.appointment_type, "status": a.status.value,
         "reason": a.reason, "patient_notes": a.patient_notes}
    if include_private: d["doctor_notes"] = a.doctor_notes
    return d

@router.get("/doctors")
def search(q: str | None = None, specialization: str | None = None, location: str | None = None,
           language: str | None = None, mode: str | None = None, min_exp: int | None = None,
           max_fee: float | None = None, verified: bool = True,
           page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=50),
           db: Session = Depends(get_db), user=Depends(get_current_user)):
    st = select(Doctor).where(Doctor.verified.is_(verified))
    if q: st = st.where(or_(Doctor.specialization.ilike(f"%{q}%"), Doctor.location.ilike(f"%{q}%")))
    if specialization: st = st.where(Doctor.specialization.ilike(specialization))
    if location: st = st.where(Doctor.location.ilike(f"%{location}%"))
    if language: st = st.where(Doctor.languages.any(language))
    if mode: st = st.where(Doctor.consultation_modes.any(mode))
    if min_exp: st = st.where(Doctor.experience_years >= min_exp)
    if max_fee: st = st.where(Doctor.fee <= max_fee)
    total = db.scalar(select(func.count()).select_from(st.subquery()))
    rows = db.scalars(st.order_by(Doctor.id).offset((page-1)*size).limit(size)).all()
    return {"total": total, "page": page, "items": rows}   # map to your DoctorOut schema (join users for name/photo)

@router.get("/doctors/{doctor_id}/availability")
def availability(doctor_id: UUID, day: date, db: Session = Depends(get_db), user=Depends(get_current_user)):
    doc = db.get(Doctor, doctor_id)
    if not doc: raise HTTPException(404)
    return {"timezone": doc.timezone, "slots": get_slots(db, doc, day)}

@router.post("/appointments", status_code=201)
def create(body: BookIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if user.role != "patient": raise HTTPException(403, "Only patients can book")
    a = service.book(db, user.id, body.doctor_id, body.start_at, body.appointment_type, body.reason, audit, notify)
    return _out(a, False)

@router.get("/appointments")
def list_mine(status: S | None = None, scope: str = "upcoming", page: int = 1, size: int = 20,
              db: Session = Depends(get_db), user=Depends(get_current_user)):
    st = select(Appointment)
    if user.role == "doctor":
        doc = _doctor_of(db, user); st = st.where(Appointment.doctor_id == doc.id)
    else:
        st = st.where(Appointment.patient_id == user.id)
    now = datetime.now().astimezone()
    if status: st = st.where(Appointment.status == status)
    elif scope == "upcoming": st = st.where(Appointment.start_at >= now)
    rows = db.scalars(st.order_by(Appointment.start_at).offset((page-1)*size).limit(size)).all()
    return [_out(a, user.role == "doctor") for a in rows]

@router.post("/appointments/{aid}/cancel")
def cancel(aid: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    a = service.lock(db, aid); _authorize(db, user, a)
    return _out(service.cancel(db, a, audit, notify), user.role == "doctor")

@router.post("/appointments/{aid}/reschedule")
def reschedule(aid: UUID, body: RescheduleIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    a = service.lock(db, aid); _authorize(db, user, a)
    return _out(service.reschedule(db, a, body.start_at, audit, notify), user.role == "doctor")

@router.post("/appointments/{aid}/confirm")
def confirm(aid: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    a = service.lock(db, aid); _authorize(db, user, a, doctor_only=True)
    return _out(service.set_status(db, a, S.CONFIRMED, "APPOINTMENT_CONFIRMED", audit, notify), True)

@router.post("/appointments/{aid}/check-in")
def check_in(aid: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    a = service.lock(db, aid); _authorize(db, user, a)
    return _out(service.set_status(db, a, S.CHECKED_IN, "APPOINTMENT_CHECKED_IN", audit), user.role == "doctor")

class CompleteIn(BaseModel): doctor_notes: str | None = None; summary: str | None = None

@router.post("/appointments/{aid}/complete")
def complete(aid: UUID, body: CompleteIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    a = service.lock(db, aid); _authorize(db, user, a, doctor_only=True)
    a.doctor_notes = body.doctor_notes
    if a.status == S.CHECKED_IN: service.set_status(db, a, S.IN_PROGRESS, "APPOINTMENT_CHECKED_IN", audit)
    # Reuse Step 6 service; guard against duplicates via a.medical_record_id
    if body.summary and not a.medical_record_id:
        from app.services.medical_records import create_record_from_appointment  # existing Step 6 service
        a.medical_record_id = create_record_from_appointment(db, a, body.summary).id
    return _out(service.set_status(db, a, S.COMPLETED, "APPOINTMENT_COMPLETED", audit, notify), True)
