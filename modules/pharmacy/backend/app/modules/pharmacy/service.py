from __future__ import annotations

import math
import time as _time
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from . import integration as hub
from .enums import (AVAILABILITY_LABELS, AuditAction, MedicineStatus, NotificationEvent,
                    PrescriptionStatus)
from .models import (Medicine, MedicationReminder, Pharmacy, PharmacyInventory, Prescription)

IN_STOCK = [MedicineStatus.AVAILABLE.value, MedicineStatus.LIMITED.value]
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def _like(col, term: str):
    esc = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return col.ilike(f"%{esc}%", escape="\\")


def _medicine_match(term: str):
    return or_(*[_like(c, term) for c in (Medicine.name, Medicine.generic_name,
                                          Medicine.brand_name, Medicine.manufacturer)])


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(a))


def is_open_now(hours: Optional[dict], now: Optional[datetime] = None) -> Optional[bool]:
    if not hours:
        return None
    now = now or datetime.now()
    slot = hours.get(DAYS[now.weekday()])
    if not slot or len(slot) != 2:
        return False
    return slot[0] <= now.strftime("%H:%M") <= slot[1]


def _paginate(db: Session, stmt, page: int, size: int):
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.scalars(stmt.limit(size).offset((page - 1) * size)).all()
    return rows, total


# ---------------- pharmacies ----------------
def search_pharmacies(db: Session, *, q=None, location=None, hospital_id=None, pharmacy_type=None,
                      verified=None, delivery=None, medicine_id=None, medicine=None,
                      lat=None, lng=None, radius_km=None, page=1, size=20):
    stmt = select(Pharmacy).where(Pharmacy.is_active.is_(True))
    if q:
        stmt = stmt.where(_like(Pharmacy.name, q))
    if location:
        stmt = stmt.where(or_(_like(Pharmacy.address, location), _like(Pharmacy.city, location)))
    if hospital_id:
        stmt = stmt.where(Pharmacy.hospital_id == hospital_id)
    if pharmacy_type:
        stmt = stmt.where(Pharmacy.pharmacy_type == pharmacy_type)
    if verified is not None:
        stmt = stmt.where(Pharmacy.is_verified.is_(verified))
    if delivery:
        stmt = stmt.where(Pharmacy.supports_delivery.is_(True))
    if medicine_id or medicine:
        inv = select(PharmacyInventory.id).where(
            PharmacyInventory.pharmacy_id == Pharmacy.id,
            PharmacyInventory.availability_status.in_(IN_STOCK))
        if medicine_id:
            inv = inv.where(PharmacyInventory.medicine_id == medicine_id)
        if medicine:
            inv = inv.join(Medicine, Medicine.id == PharmacyInventory.medicine_id).where(_medicine_match(medicine))
        stmt = stmt.where(inv.exists())
    if lat is not None and lng is not None:
        stmt = stmt.where(Pharmacy.latitude.is_not(None), Pharmacy.longitude.is_not(None))
        if radius_km:
            dlat = radius_km / 111.0
            dlng = radius_km / (111.0 * max(math.cos(math.radians(lat)), 0.01))
            stmt = stmt.where(Pharmacy.latitude.between(lat - dlat, lat + dlat),
                              Pharmacy.longitude.between(lng - dlng, lng + dlng))
        k = math.cos(math.radians(lat)) ** 2
        stmt = stmt.order_by((Pharmacy.latitude - lat) * (Pharmacy.latitude - lat)
                             + k * (Pharmacy.longitude - lng) * (Pharmacy.longitude - lng))
    else:
        stmt = stmt.order_by(Pharmacy.is_verified.desc(), Pharmacy.name)
    rows, total = _paginate(db, stmt, page, size)
    for p in rows:
        p.is_open_now = is_open_now(p.operating_hours)
        p.distance_km = (round(haversine_km(lat, lng, p.latitude, p.longitude), 2)
                         if lat is not None and p.latitude is not None else None)
    return rows, total


# ---------------- medicines ----------------
_ac_cache: dict[str, tuple[float, list]] = {}


def search_medicines(db: Session, *, q=None, dosage_form=None, strength=None, category=None,
                     pharmacy_id=None, available=None, include_discontinued=False, page=1, size=20):
    stmt = select(Medicine)
    if not include_discontinued:
        stmt = stmt.where(Medicine.status != MedicineStatus.DISCONTINUED.value)
    if q:
        stmt = stmt.where(_medicine_match(q))
    if dosage_form:
        stmt = stmt.where(Medicine.dosage_form == dosage_form)
    if strength:
        stmt = stmt.where(Medicine.strength == strength)
    if category:
        stmt = stmt.where(Medicine.category == category)
    if pharmacy_id or available:
        inv = select(PharmacyInventory.id).where(
            PharmacyInventory.medicine_id == Medicine.id,
            PharmacyInventory.availability_status.in_(IN_STOCK))
        if pharmacy_id:
            inv = inv.where(PharmacyInventory.pharmacy_id == pharmacy_id)
        stmt = stmt.where(inv.exists())
    return _paginate(db, stmt.order_by(Medicine.name, Medicine.strength), page, size)


def autocomplete(db: Session, q: str, limit: int = 8):
    key = f"{q.lower()}|{limit}"
    hit = _ac_cache.get(key)
    if hit and _time.time() - hit[0] < 30:
        return hit[1]
    esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    rows = db.scalars(select(Medicine).where(
        Medicine.status != MedicineStatus.DISCONTINUED.value,
        or_(Medicine.name.ilike(f"{esc}%", escape="\\"),
            Medicine.generic_name.ilike(f"{esc}%", escape="\\"),
            Medicine.brand_name.ilike(f"{esc}%", escape="\\"))).order_by(Medicine.name).limit(limit)).all()
    if len(_ac_cache) > 500:
        _ac_cache.clear()
    _ac_cache[key] = (_time.time(), rows)
    return rows


# ---------------- inventory ----------------
def derive_status(quantity: int, threshold: int) -> MedicineStatus:
    if quantity <= 0:
        return MedicineStatus.UNAVAILABLE
    return MedicineStatus.LIMITED if quantity <= threshold else MedicineStatus.AVAILABLE


def upsert_inventory(db: Session, user, pharmacy: Pharmacy, medicine_id: int, data) -> PharmacyInventory:
    med = db.get(Medicine, medicine_id)
    if not med:
        raise LookupError("medicine")
    row = db.scalar(select(PharmacyInventory).where(
        PharmacyInventory.pharmacy_id == pharmacy.id, PharmacyInventory.medicine_id == medicine_id))
    if not row:
        row = PharmacyInventory(pharmacy_id=pharmacy.id, medicine_id=medicine_id)
        db.add(row)
    row.quantity = data.quantity
    row.low_stock_threshold = data.low_stock_threshold
    row.batch_reference = data.batch_reference
    row.expiry_date = data.expiry_date
    status = data.availability_status or derive_status(data.quantity, data.low_stock_threshold)
    if row.expiry_date and row.expiry_date < date.today() and status != MedicineStatus.DISCONTINUED:
        status = MedicineStatus.UNAVAILABLE  # expired batches are never offered
    row.availability_status = status.value
    db.flush()
    hub.audit(db, user, AuditAction.INVENTORY_UPDATED, "pharmacy_inventory", row.id,
              pharmacy_id=pharmacy.id, medicine_id=medicine_id)
    db.commit()
    return row


# ---------------- prescriptions ----------------
def create_prescription(db: Session, doctor, data) -> Prescription:
    if not db.get(Medicine, data.medicine_id):
        raise LookupError("medicine")
    if not hub.doctor_can_prescribe(db, doctor, data.patient_id):
        raise PermissionError("not authorized for this patient")
    start = data.start_date or date.today()
    rx = Prescription(
        doctor_id=doctor.id, patient_id=data.patient_id, medicine_id=data.medicine_id,
        pharmacy_id=data.pharmacy_id, dosage=data.dosage, frequency=data.frequency,
        times_per_day=data.times_per_day, duration_days=data.duration_days,
        instructions=data.instructions, start_date=start, issued_date=date.today(),
        end_date=(start + timedelta(days=data.duration_days)) if data.duration_days else None,
        medical_record_id=data.medical_record_id, document_id=data.document_id,
        status=PrescriptionStatus.ACTIVE.value)
    db.add(rx)
    db.flush()
    hub.audit(db, doctor, AuditAction.PRESCRIPTION_CREATED, "prescription", rx.id, patient_id=rx.patient_id)
    hub.timeline(db, rx.patient_id, "PRESCRIPTION_ADDED", "prescription", rx.id, "Prescription Added")
    hub.notify(db, rx.patient_id, NotificationEvent.PRESCRIPTION_CREATED, {"prescription_id": rx.id})
    db.commit()
    return rx


def set_status(db: Session, doctor, rx: Prescription, status: PrescriptionStatus) -> Prescription:
    """Clinician-driven only. Valid transitions: ACTIVE -> COMPLETED | CANCELLED."""
    if rx.status != PrescriptionStatus.ACTIVE.value or status not in (
            PrescriptionStatus.COMPLETED, PrescriptionStatus.CANCELLED):
        raise ValueError("invalid status transition")
    rx.status = status.value
    for r in db.scalars(select(MedicationReminder).where(MedicationReminder.prescription_id == rx.id)):
        r.is_active = False
    hub.audit(db, doctor, AuditAction.PRESCRIPTION_UPDATED, "prescription", rx.id, status=status.value)
    hub.timeline(db, rx.patient_id, "PRESCRIPTION_UPDATED", "prescription", rx.id,
                 "Medication Completed" if status == PrescriptionStatus.COMPLETED else "Prescription Cancelled")
    hub.notify(db, rx.patient_id, NotificationEvent.PRESCRIPTION_UPDATED, {"prescription_id": rx.id})
    db.commit()
    return rx


def expire_due_prescriptions(db: Session, today: Optional[date] = None) -> int:
    """Business rule: ACTIVE prescription whose end_date has passed -> EXPIRED.
    Run from a scheduler (daily). Never runs implicitly on reads."""
    today = today or date.today()
    rows = db.scalars(select(Prescription).where(
        Prescription.status == PrescriptionStatus.ACTIVE.value,
        Prescription.end_date.is_not(None), Prescription.end_date < today)).all()
    for rx in rows:
        rx.status = PrescriptionStatus.EXPIRED.value
        hub.timeline(db, rx.patient_id, "PRESCRIPTION_EXPIRED", "prescription", rx.id, "Prescription Expired")
        hub.notify(db, rx.patient_id, NotificationEvent.PRESCRIPTION_EXPIRED, {"prescription_id": rx.id})
    db.commit()
    return len(rows)


# ---------------- medications (patient view of prescriptions) ----------------
def medications_query(patient_id: int, bucket: Optional[str]):
    s = select(Prescription).where(Prescription.patient_id == patient_id)
    A, C, X, K = (PrescriptionStatus.ACTIVE.value, PrescriptionStatus.COMPLETED.value,
                  PrescriptionStatus.EXPIRED.value, PrescriptionStatus.CANCELLED.value)
    if bucket == "current":
        s = s.where(Prescription.status == A, Prescription.is_archived.is_(False))
    elif bucket == "previous":
        s = s.where(Prescription.status.in_([X, K]), Prescription.is_archived.is_(False))
    elif bucket == "completed":
        s = s.where(Prescription.status == C, Prescription.is_archived.is_(False))
    elif bucket == "archived":
        s = s.where(Prescription.is_archived.is_(True))
    return s.order_by(Prescription.issued_date.desc(), Prescription.id.desc())


def summary(db: Session, patient_id: int) -> dict:
    active = db.scalar(select(func.count()).select_from(Prescription).where(
        Prescription.patient_id == patient_id, Prescription.status == PrescriptionStatus.ACTIVE.value,
        Prescription.is_archived.is_(False))) or 0
    now = datetime.now()
    best = None
    rems = db.scalars(select(MedicationReminder).join(Prescription).where(
        MedicationReminder.patient_id == patient_id, MedicationReminder.is_active.is_(True),
        Prescription.status == PrescriptionStatus.ACTIVE.value)).all()
    for r in rems:
        for add in range(0, 8):
            d = now.date() + timedelta(days=add)
            if r.days_of_week is not None and d.weekday() not in r.days_of_week:
                continue
            at = datetime.combine(d, r.remind_time)
            if at > now:
                if best is None or at < best[0]:
                    best = (at, r.remind_time)
                break
    return {"active_count": active, "next_reminder": best[1] if best else None}


def create_reminder(db: Session, patient_id: int, data) -> MedicationReminder:
    rx = db.get(Prescription, data.prescription_id)
    if not rx or rx.patient_id != patient_id:
        raise LookupError("prescription")
    if rx.status != PrescriptionStatus.ACTIVE.value:
        raise ValueError("reminders only for ACTIVE prescriptions")
    # Reminders mirror the prescribed schedule: never more than times_per_day.
    cap = rx.times_per_day or 1
    n = db.scalar(select(func.count()).select_from(MedicationReminder).where(
        MedicationReminder.prescription_id == rx.id, MedicationReminder.is_active.is_(True))) or 0
    if n >= cap:
        raise ValueError(f"prescription allows at most {cap} reminder(s) per day")
    r = MedicationReminder(patient_id=patient_id, prescription_id=rx.id,
                           remind_time=data.remind_time, days_of_week=data.days_of_week)
    db.add(r)
    db.commit()
    return r
