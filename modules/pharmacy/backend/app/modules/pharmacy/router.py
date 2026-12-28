from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import integration as hub
from . import service
from .enums import AVAILABILITY_LABELS, AuditAction, MedicineStatus, PrescriptionStatus
from .integration import get_current_user, get_db, role_of
from .models import Medicine, MedicationReminder, Pharmacy, PharmacyInventory, Prescription
from . import schemas as S

router = APIRouter()


def _roles(user, *allowed: str):
    if role_of(user) not in allowed:
        raise HTTPException(403, "Forbidden")


def _owned_pharmacy(db: Session, user, pharmacy_id: int) -> Pharmacy:
    ph = db.get(Pharmacy, pharmacy_id)
    if not ph:
        raise HTTPException(404, "Pharmacy not found")
    if role_of(user) != "admin" and not (role_of(user) == "pharmacy" and ph.owner_user_id == user.id):
        raise HTTPException(403, "Forbidden")
    return ph


def _page(items, total, page, size):
    return {"items": items, "total": total, "page": page, "page_size": size}


# ------------------------------ pharmacies ------------------------------
@router.get("/pharmacies", response_model=S.Page[S.PharmacyOut])
def list_pharmacies(
    q: Optional[str] = None, location: Optional[str] = None, hospital_id: Optional[int] = None,
    pharmacy_type: Optional[str] = None, verified: Optional[bool] = None,
    delivery: Optional[bool] = None, medicine_id: Optional[int] = None,
    medicine: Optional[str] = Query(None, max_length=100),
    lat: Optional[float] = Query(None, ge=-90, le=90), lng: Optional[float] = Query(None, ge=-180, le=180),
    radius_km: Optional[float] = Query(None, gt=0, le=200),
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db), user=Depends(get_current_user),
):
    rows, total = service.search_pharmacies(
        db, q=q, location=location, hospital_id=hospital_id, pharmacy_type=pharmacy_type,
        verified=verified, delivery=delivery, medicine_id=medicine_id, medicine=medicine,
        lat=lat, lng=lng, radius_km=radius_km, page=page, size=page_size)
    return _page(rows, total, page, page_size)


@router.get("/pharmacies/{pharmacy_id}", response_model=S.PharmacyOut)
def get_pharmacy(pharmacy_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    ph = db.get(Pharmacy, pharmacy_id)
    if not ph or not ph.is_active:
        raise HTTPException(404, "Pharmacy not found")
    ph.is_open_now = service.is_open_now(ph.operating_hours)
    ph.distance_km = None
    return ph


@router.patch("/pharmacies/{pharmacy_id}", response_model=S.PharmacyOut)
def update_pharmacy(pharmacy_id: int, body: S.PharmacyUpdate, db: Session = Depends(get_db),
                    user=Depends(get_current_user)):
    ph = _owned_pharmacy(db, user, pharmacy_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(ph, k, v)
    hub.audit(db, user, AuditAction.PHARMACY_PROFILE_UPDATED, "pharmacy", ph.id)
    db.commit()
    ph.is_open_now = service.is_open_now(ph.operating_hours)
    ph.distance_km = None
    return ph


@router.get("/pharmacies/{pharmacy_id}/inventory")
def pharmacy_inventory(
    pharmacy_id: int, q: Optional[str] = None, page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50), db: Session = Depends(get_db), user=Depends(get_current_user),
):
    ph = db.get(Pharmacy, pharmacy_id)
    if not ph or not ph.is_active:
        raise HTTPException(404, "Pharmacy not found")
    owner_view = role_of(user) == "admin" or (role_of(user) == "pharmacy" and ph.owner_user_id == user.id)
    stmt = (select(PharmacyInventory).join(Medicine).where(PharmacyInventory.pharmacy_id == pharmacy_id)
            .order_by(Medicine.name))
    if q:
        stmt = stmt.where(service._medicine_match(q))
    rows, total = service._paginate(db, stmt, page, page_size)
    items = []
    for r in rows:
        st = MedicineStatus(r.availability_status)
        base = {"medicine": S.MedicineOut.model_validate(r.medicine),
                "availability": AVAILABILITY_LABELS[st], "status": st.value}
        if owner_view:
            items.append(S.InventoryOwner(**base, quantity=r.quantity,
                                          low_stock_threshold=r.low_stock_threshold,
                                          batch_reference=r.batch_reference, expiry_date=r.expiry_date))
        else:  # patients: label only, no stock numbers, no batch/expiry
            items.append(S.InventoryPublic(**base))
    return _page(items, total, page, page_size)


@router.put("/pharmacies/{pharmacy_id}/inventory/{medicine_id}", response_model=S.InventoryOwner)
def put_inventory(pharmacy_id: int, medicine_id: int, body: S.InventoryUpsert,
                  db: Session = Depends(get_db), user=Depends(get_current_user)):
    ph = _owned_pharmacy(db, user, pharmacy_id)
    try:
        r = service.upsert_inventory(db, user, ph, medicine_id, body)
    except LookupError:
        raise HTTPException(404, "Medicine not found")
    st = MedicineStatus(r.availability_status)
    return S.InventoryOwner(medicine=S.MedicineOut.model_validate(r.medicine),
                            availability=AVAILABILITY_LABELS[st], status=st.value, quantity=r.quantity,
                            low_stock_threshold=r.low_stock_threshold, batch_reference=r.batch_reference,
                            expiry_date=r.expiry_date)


# ------------------------------ medicines ------------------------------
@router.get("/medicines/autocomplete", response_model=list[S.AutocompleteItem])
def medicines_autocomplete(q: str = Query(..., min_length=2, max_length=60), limit: int = Query(8, ge=1, le=15),
                           db: Session = Depends(get_db), user=Depends(get_current_user)):
    return service.autocomplete(db, q, limit)


@router.get("/medicines", response_model=S.Page[S.MedicineOut])
def list_medicines(
    q: Optional[str] = Query(None, max_length=100), dosage_form: Optional[str] = None,
    strength: Optional[str] = None, category: Optional[str] = None, pharmacy_id: Optional[int] = None,
    available: Optional[bool] = None, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db), user=Depends(get_current_user),
):
    rows, total = service.search_medicines(db, q=q, dosage_form=dosage_form, strength=strength,
                                           category=category, pharmacy_id=pharmacy_id,
                                           available=available, page=page, size=page_size)
    return _page(rows, total, page, page_size)


@router.get("/medicines/{medicine_id}", response_model=S.MedicineOut)
def get_medicine(medicine_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    m = db.get(Medicine, medicine_id)
    if not m:
        raise HTTPException(404, "Medicine not found")
    return m


@router.post("/medicines", response_model=S.MedicineOut, status_code=201)
def create_medicine(body: S.MedicineIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _roles(user, "admin", "pharmacy")
    m = Medicine(**{**body.model_dump(), "status": body.status.value})
    db.add(m)
    db.commit()
    return m


# ------------------------------ prescriptions ------------------------------
def _can_read_rx(user, rx: Prescription, db: Session) -> bool:
    role = role_of(user)
    if role == "patient":
        return rx.patient_id == hub.resolve_patient_id(db, user)
    if role == "doctor":
        return rx.doctor_id == user.id
    if role == "pharmacy" and rx.pharmacy_id:
        ph = db.get(Pharmacy, rx.pharmacy_id)
        return bool(ph and ph.owner_user_id == user.id)
    return False  # admins do not get clinical content by default


@router.get("/prescriptions", response_model=S.Page[S.PrescriptionOut])
def list_prescriptions(status: Optional[PrescriptionStatus] = None, patient_id: Optional[int] = None,
                       page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=50),
                       db: Session = Depends(get_db), user=Depends(get_current_user)):
    role = role_of(user)
    stmt = select(Prescription)
    if role == "patient":
        stmt = stmt.where(Prescription.patient_id == hub.resolve_patient_id(db, user))
    elif role == "doctor":
        stmt = stmt.where(Prescription.doctor_id == user.id)
        if patient_id:
            stmt = stmt.where(Prescription.patient_id == patient_id)
    elif role == "pharmacy":
        stmt = stmt.join(Pharmacy, Pharmacy.id == Prescription.pharmacy_id).where(Pharmacy.owner_user_id == user.id)
    else:
        raise HTTPException(403, "Forbidden")
    if status:
        stmt = stmt.where(Prescription.status == status.value)
    rows, total = service._paginate(db, stmt.order_by(Prescription.issued_date.desc(), Prescription.id.desc()),
                                    page, page_size)
    return _page(rows, total, page, page_size)


@router.get("/prescriptions/{rx_id}", response_model=S.PrescriptionOut)
def get_prescription(rx_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    rx = db.get(Prescription, rx_id)
    if not rx or not _can_read_rx(user, rx, db):
        raise HTTPException(404, "Prescription not found")  # 404 avoids leaking existence
    hub.audit(db, user, AuditAction.PRESCRIPTION_VIEWED, "prescription", rx.id)
    return rx


@router.post("/prescriptions", response_model=S.PrescriptionOut, status_code=201)
def create_prescription(body: S.PrescriptionCreate, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _roles(user, "doctor")
    try:
        return service.create_prescription(db, user, body)
    except LookupError:
        raise HTTPException(404, "Medicine not found")
    except PermissionError:
        raise HTTPException(403, "Not authorized for this patient")


@router.patch("/prescriptions/{rx_id}/status", response_model=S.PrescriptionOut)
def update_prescription_status(rx_id: int, body: S.PrescriptionStatusUpdate, db: Session = Depends(get_db),
                               user=Depends(get_current_user)):
    _roles(user, "doctor")
    rx = db.get(Prescription, rx_id)
    if not rx or rx.doctor_id != user.id:
        raise HTTPException(404, "Prescription not found")
    try:
        return service.set_status(db, user, rx, body.status)
    except ValueError as e:
        raise HTTPException(409, str(e))


# ------------------------------ medications (patient) ------------------------------
def _patient(db, user) -> int:
    _roles(user, "patient")
    return hub.resolve_patient_id(db, user)


@router.get("/medications/summary", response_model=S.MedicationSummary)
def medications_summary(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return service.summary(db, _patient(db, user))


@router.get("/medications", response_model=S.Page[S.PrescriptionOut])
def list_medications(bucket: Optional[str] = Query(None, pattern="^(current|previous|completed|archived)$"),
                     page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=50),
                     db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows, total = service._paginate(db, service.medications_query(_patient(db, user), bucket), page, page_size)
    return _page(rows, total, page, page_size)


@router.get("/medications/{rx_id}", response_model=S.PrescriptionOut)
def get_medication(rx_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    pid = _patient(db, user)
    rx = db.get(Prescription, rx_id)
    if not rx or rx.patient_id != pid:
        raise HTTPException(404, "Medication not found")
    hub.audit(db, user, AuditAction.MEDICATION_VIEWED, "prescription", rx.id)
    return rx


@router.patch("/medications/{rx_id}/archive", response_model=S.PrescriptionOut)
def archive_medication(rx_id: int, archived: bool = True, db: Session = Depends(get_db),
                       user=Depends(get_current_user)):
    pid = _patient(db, user)
    rx = db.get(Prescription, rx_id)
    if not rx or rx.patient_id != pid:
        raise HTTPException(404, "Medication not found")
    if rx.status == PrescriptionStatus.ACTIVE.value:
        raise HTTPException(409, "Active medications cannot be archived")
    rx.is_archived = archived
    hub.audit(db, user, AuditAction.MEDICATION_UPDATED, "prescription", rx.id, archived=archived)
    db.commit()
    return rx


# ------------------------------ reminders ------------------------------
@router.get("/medication-reminders", response_model=list[S.ReminderOut])
def list_reminders(db: Session = Depends(get_db), user=Depends(get_current_user)):
    pid = _patient(db, user)
    return db.scalars(select(MedicationReminder).where(MedicationReminder.patient_id == pid)
                      .order_by(MedicationReminder.remind_time)).all()


@router.post("/medication-reminders", response_model=S.ReminderOut, status_code=201)
def create_reminder(body: S.ReminderIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    pid = _patient(db, user)
    try:
        return service.create_reminder(db, pid, body)
    except LookupError:
        raise HTTPException(404, "Prescription not found")
    except ValueError as e:
        raise HTTPException(409, str(e))


def _own_reminder(db, pid, rid) -> MedicationReminder:
    r = db.get(MedicationReminder, rid)
    if not r or r.patient_id != pid:
        raise HTTPException(404, "Reminder not found")
    return r


@router.patch("/medication-reminders/{rid}", response_model=S.ReminderOut)
def patch_reminder(rid: int, body: S.ReminderPatch, db: Session = Depends(get_db), user=Depends(get_current_user)):
    r = _own_reminder(db, _patient(db, user), rid)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(r, k, v)
    db.commit()
    return r


@router.delete("/medication-reminders/{rid}", status_code=204)
def delete_reminder(rid: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    r = _own_reminder(db, _patient(db, user), rid)
    db.delete(r)
    db.commit()
