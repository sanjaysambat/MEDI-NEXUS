"""Public + admin routes. Replace get_db/get_current_user/audit with EXISTING dependencies."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_, exists, and_
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user, get_optional_user   # existing
from app.services.audit import audit_log as audit                        # existing
from app.models import Doctor                                            # Step 7
from .models import *
from .map_service import MapService, haversine_km, directions_url

router = APIRouter()
maps = MapService()
PUBLIC = VerificationStatus.VERIFIED

def _public_hospital(db, hid):
    h = db.get(Hospital, hid)
    if not h or h.verification_status != PUBLIC: raise HTTPException(404, "Hospital not found")
    return h

def _require_admin(db, user, hospital_id):
    """Hospital admins touch ONLY their own hospital; platform admins may verify."""
    ok = db.scalar(select(exists().where(HospitalAdmin.user_id == user.id, HospitalAdmin.hospital_id == hospital_id)))
    if not ok: raise HTTPException(403, "Not allowed for this hospital")

def _card(h: Hospital, dist=None):
    return {"id": h.id, "name": h.name, "type": h.hospital_type, "city": h.city, "district": h.district,
            "emergency_available": h.emergency_available, "insurance_supported": h.insurance_supported,
            "verification_status": h.verification_status.value, "logo_url": h.logo_url,
            "distance_km": round(dist, 1) if dist is not None else None}

@router.get("/hospitals")
def search(q: str | None = None, city: str | None = None, postal_code: str | None = None,
           specialty: str | None = None, service: str | None = None, hospital_type: str | None = None,
           emergency: bool | None = None, insurance: bool | None = None,
           lat: float | None = Query(None, ge=-90, le=90), lon: float | None = Query(None, ge=-180, le=180),
           radius_km: float = Query(25, gt=0, le=200),
           page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=50),
           db: Session = Depends(get_db), user=Depends(get_optional_user)):
    # lat/lon are used for this request only and never stored.
    st = select(Hospital).where(Hospital.verification_status == PUBLIC)
    if q: st = st.where(or_(Hospital.name.ilike(f"%{q}%"), Hospital.city.ilike(f"%{q}%"), Hospital.district.ilike(f"%{q}%")))
    if city: st = st.where(Hospital.city.ilike(city))
    if postal_code: st = st.where(Hospital.postal_code == postal_code)
    if hospital_type: st = st.where(Hospital.hospital_type == hospital_type)
    if emergency is not None: st = st.where(Hospital.emergency_available == emergency)
    if insurance is not None: st = st.where(Hospital.insurance_supported == insurance)
    if specialty:
        st = st.where(exists().where(HospitalDepartment.hospital_id == Hospital.id,
                      HospitalDepartment.status == "ACTIVE", HospitalDepartment.name.ilike(f"%{specialty}%")))
    if service:
        st = st.where(exists().where(HospitalService.hospital_id == Hospital.id,
                      HospitalService.status == "ACTIVE",
                      or_(HospitalService.name.ilike(f"%{service}%"), HospitalService.service_type == service.upper())))
    if lat is not None and lon is not None:
        la0, la1, lo0, lo1 = MapService.bounding_box(lat, lon, radius_km)     # index-friendly prefilter in SQL
        rows = db.scalars(st.where(Hospital.latitude.between(la0, la1), Hospital.longitude.between(lo0, lo1))).all()
        scored = sorted(((haversine_km(lat, lon, h.latitude, h.longitude), h) for h in rows if h.latitude is not None),
                        key=lambda t: t[0])
        scored = [t for t in scored if t[0] <= radius_km]
        part = scored[(page-1)*size: page*size]
        return {"total": len(scored), "page": page, "items": [_card(h, d) for d, h in part]}
    total = db.scalar(select(func.count()).select_from(st.subquery()))
    rows = db.scalars(st.order_by(Hospital.name).offset((page-1)*size).limit(size)).all()
    return {"total": total, "page": page, "items": [_card(h) for h in rows]}

@router.get("/hospitals/{hid}")
def detail(hid: UUID, db: Session = Depends(get_db), user=Depends(get_optional_user)):
    h = _public_hospital(db, hid)
    emergency = None
    if h.emergency_available:   # only what the backend confirms
        amb = db.scalar(select(HospitalFacility).where(HospitalFacility.hospital_id == hid,
                        HospitalFacility.facility_type == "AMBULANCE", HospitalFacility.available.is_(True)))
        emergency = {"phone": h.emergency_phone, "open_24x7": h.emergency_24x7, "ambulance": amb is not None}
    d = _card(h) | {"description": h.description, "address": h.address, "state": h.state,
                    "postal_code": h.postal_code, "phone": h.phone, "email": h.email, "emergency": emergency,
                    "hours": [{"day": x.day_of_week, "opens": x.opens, "closes": x.closes}
                              for x in db.scalars(select(HospitalHours).where(HospitalHours.hospital_id == hid))]}
    if h.latitude is not None:
        d["location"] = {"lat": h.latitude, "lon": h.longitude, "directions_url": directions_url(h.latitude, h.longitude)}
    return d

@router.get("/hospitals/{hid}/departments")
def departments(hid: UUID, db: Session = Depends(get_db)):
    _public_hospital(db, hid)
    return db.scalars(select(HospitalDepartment).where(HospitalDepartment.hospital_id == hid,
                      HospitalDepartment.status == "ACTIVE").order_by(HospitalDepartment.name)).all()

@router.get("/hospitals/{hid}/services")
def services(hid: UUID, service_type: str | None = None, db: Session = Depends(get_db)):
    _public_hospital(db, hid)
    st = select(HospitalService).where(HospitalService.hospital_id == hid, HospitalService.status == "ACTIVE")
    if service_type: st = st.where(HospitalService.service_type == service_type.upper())
    return db.scalars(st).all()

@router.get("/hospitals/{hid}/facilities")
def facilities(hid: UUID, db: Session = Depends(get_db)):
    _public_hospital(db, hid)
    return db.scalars(select(HospitalFacility).where(HospitalFacility.hospital_id == hid,
                      HospitalFacility.available.is_(True))).all()

@router.get("/hospitals/{hid}/doctors")
def hospital_doctors(hid: UUID, department_id: UUID | None = None, page: int = Query(1, ge=1),
                     size: int = Query(20, le=50), db: Session = Depends(get_db)):
    """Doctors list; booking itself goes through Step 7: GET /doctors/{id}/availability + POST /appointments."""
    _public_hospital(db, hid)
    st = (select(Doctor).join(DoctorAffiliation, DoctorAffiliation.doctor_id == Doctor.id)
          .where(DoctorAffiliation.hospital_id == hid, DoctorAffiliation.status == "ACTIVE", Doctor.verified.is_(True)))
    if department_id: st = st.where(DoctorAffiliation.department_id == department_id)
    return db.scalars(st.distinct().offset((page-1)*size).limit(size)).all()   # map to Step 7 DoctorOut

# ---------- hospital admin (scoped) ----------
class HospitalUpdate(BaseModel):
    description: str | None = None; phone: str | None = None; email: str | None = None
    address: str | None = None; emergency_available: bool | None = None
    emergency_phone: str | None = None; emergency_24x7: bool | None = None
    insurance_supported: bool | None = None
    latitude: float | None = Field(None, ge=-90, le=90); longitude: float | None = Field(None, ge=-180, le=180)

@router.patch("/admin/hospitals/{hid}")
def update_hospital(hid: UUID, body: HospitalUpdate, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _require_admin(db, user, hid)
    h = db.get(Hospital, hid)
    for k, v in body.model_dump(exclude_unset=True).items(): setattr(h, k, v)   # verification_status NOT editable here
    audit(db, "HOSPITAL_UPDATED", h); db.commit(); return _card(h)

class DeptIn(BaseModel): name: str = Field(min_length=2, max_length=120); description: str | None = None

@router.post("/admin/hospitals/{hid}/departments", status_code=201)
def add_department(hid: UUID, body: DeptIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _require_admin(db, user, hid)
    d = HospitalDepartment(hospital_id=hid, **body.model_dump()); db.add(d)
    try: db.commit()
    except Exception: db.rollback(); raise HTTPException(409, "Department already exists")
    return d

class AffiliationIn(BaseModel): doctor_id: UUID; department_id: UUID | None = None

@router.post("/admin/hospitals/{hid}/doctors", status_code=201)
def affiliate_doctor(hid: UUID, body: AffiliationIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _require_admin(db, user, hid)
    if body.department_id:
        dep = db.get(HospitalDepartment, body.department_id)
        if not dep or dep.hospital_id != hid: raise HTTPException(400, "Department not in this hospital")
    a = DoctorAffiliation(hospital_id=hid, **body.model_dump()); db.add(a)
    try: db.commit()
    except Exception: db.rollback(); raise HTTPException(409, "Already affiliated")
    audit(db, "DOCTOR_AFFILIATED", a); db.commit(); return a

class VerifyIn(BaseModel): status: VerificationStatus

@router.post("/platform-admin/hospitals/{hid}/verification")
def set_verification(hid: UUID, body: VerifyIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if user.role != "admin": raise HTTPException(403, "Platform admins only")   # use your existing role check
    h = db.get(Hospital, hid)
    if not h: raise HTTPException(404)
    h.verification_status = body.status; audit(db, "HOSPITAL_VERIFICATION_CHANGED", h); db.commit()
    return _card(h)
