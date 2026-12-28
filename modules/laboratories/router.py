from datetime import date
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_, exists
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user, get_optional_user   # existing
from app.services.audit import audit_log as audit
from app.services.vault import open_document_stream                    # existing: authorizes + streams (no public URLs)
from app.models import Doctor
from . import service as svc
from .models import *
from modules.hospitals.map_service import MapService, haversine_km      # reuse Step 8

router = APIRouter()

def _lab_card(l, d=None):
    return {"id": l.id, "name": l.name, "city": l.city, "district": l.district, "home_collection": l.home_collection,
            "verification_status": l.verification_status, "accreditation": l.accreditation,
            "distance_km": round(d, 1) if d is not None else None}

@router.get("/laboratories")
def search_labs(q: str | None = None, city: str | None = None, test: str | None = None, category: str | None = None,
                home_collection: bool | None = None, lat: float | None = Query(None, ge=-90, le=90),
                lon: float | None = Query(None, ge=-180, le=180), radius_km: float = Query(25, gt=0, le=200),
                page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=50),
                db: Session = Depends(get_db), user=Depends(get_optional_user)):
    st = select(Laboratory).where(Laboratory.verification_status == "VERIFIED")
    if q: st = st.where(or_(Laboratory.name.ilike(f"%{q}%"), Laboratory.city.ilike(f"%{q}%")))
    if city: st = st.where(Laboratory.city.ilike(city))
    if home_collection is not None: st = st.where(Laboratory.home_collection == home_collection)
    if test or category:
        c = [DiagnosticTest.laboratory_id == Laboratory.id, DiagnosticTest.availability_status == "AVAILABLE"]
        if test: c.append(DiagnosticTest.name.ilike(f"%{test}%"))
        if category: c.append(DiagnosticTest.category == category.upper())
        st = st.where(exists().where(*c))
    if lat is not None and lon is not None:
        a, b, c0, d0 = MapService.bounding_box(lat, lon, radius_km)
        rows = db.scalars(st.where(Laboratory.latitude.between(a, b), Laboratory.longitude.between(c0, d0))).all()
        sc = sorted(((haversine_km(lat, lon, l.latitude, l.longitude), l) for l in rows if l.latitude is not None), key=lambda t: t[0])
        sc = [t for t in sc if t[0] <= radius_km]
        return {"total": len(sc), "items": [_lab_card(l, d) for d, l in sc[(page-1)*size: page*size]]}
    total = db.scalar(select(func.count()).select_from(st.subquery()))
    rows = db.scalars(st.order_by(Laboratory.name).offset((page-1)*size).limit(size)).all()
    return {"total": total, "items": [_lab_card(l) for l in rows]}

@router.get("/laboratories/{lid}")
def lab_detail(lid: UUID, db: Session = Depends(get_db)):
    l = db.get(Laboratory, lid)
    if not l or l.verification_status != "VERIFIED": raise HTTPException(404, "Laboratory not found")
    return _lab_card(l) | {"description": l.description, "address": l.address, "phone": l.phone, "email": l.email,
                           "hospital_id": l.hospital_id}

@router.get("/laboratories/{lid}/tests")
def lab_tests(lid: UUID, category: str | None = None, q: str | None = None, page: int = Query(1, ge=1),
              size: int = Query(50, le=100), db: Session = Depends(get_db)):
    st = select(DiagnosticTest).where(DiagnosticTest.laboratory_id == lid)
    if category: st = st.where(DiagnosticTest.category == category.upper())
    if q: st = st.where(DiagnosticTest.name.ilike(f"%{q}%"))
    return db.scalars(st.order_by(DiagnosticTest.name).offset((page-1)*size).limit(size)).all()

# ---------- orders ----------
class OrderIn(BaseModel):
    laboratory_id: UUID; test_ids: list[UUID] = Field(min_length=1, max_length=20)
    collection_method: str = Field(pattern="^(LAB_VISIT|HOME)$"); collection_date: date

@router.post("/lab-orders", status_code=201)
def create_order(b: OrderIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if user.role != "patient": raise HTTPException(403, "Only patients can place orders here")
    o = svc.create_order(db, user, b.laboratory_id, b.test_ids, b.collection_method, b.collection_date)
    return {"id": o.id, "status": o.status.value}

@router.get("/lab-orders")
def list_orders(status: OrderStatus | None = None, page: int = Query(1, ge=1), size: int = Query(20, le=50),
                db: Session = Depends(get_db), user=Depends(get_current_user)):
    st = select(LabOrder)
    if user.role == "lab":
        st = st.where(LabOrder.laboratory_id.in_(select(LabStaff.laboratory_id).where(LabStaff.user_id == user.id)))
    else:
        st = st.where(LabOrder.patient_id == user.id)
    if status: st = st.where(LabOrder.status == status)
    return db.scalars(st.order_by(LabOrder.created_at.desc()).offset((page-1)*size).limit(size)).all()

@router.get("/lab-orders/{oid}")
def get_order(oid: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    o = db.get(LabOrder, oid)
    if not o: raise HTTPException(404)
    svc.can_access_order(db, user, o); return o

class StatusIn(BaseModel): status: OrderStatus

@router.patch("/lab-orders/{oid}")
def update_status(oid: UUID, b: StatusIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    o = db.get(LabOrder, oid)
    if not o: raise HTTPException(404)
    role = svc.can_access_order(db, user, o)
    if role == "patient" and b.status != OrderStatus.CANCELLED: raise HTTPException(403, "Patients may only cancel")
    if role == "doctor": raise HTTPException(403)
    svc.transition(o, b.status); audit(db, f"LAB_ORDER_{b.status.value}", o); db.commit()
    return {"id": o.id, "status": o.status.value}

class SampleIn(BaseModel): specimen_type: str | None = None; collected_at: datetime

@router.post("/lab-orders/{oid}/sample")
def sample(oid: UUID, b: SampleIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    o = db.get(LabOrder, oid)
    if not o or not svc.is_lab_staff(db, user, o.laboratory_id): raise HTTPException(404)
    svc.register_sample(db, o, user, b.specimen_type, b.collected_at); return {"status": o.status.value}

class ParamIn(BaseModel):
    name: str; value: str; unit: str | None = None; reference_range: str | None = None
    flag: ResultFlag | None = None          # lab-supplied only

class ResultIn(BaseModel): test_id: UUID; parameters: list[ParamIn] = Field(min_length=1)

@router.post("/lab-orders/{oid}/results", status_code=201)
def add_result(oid: UUID, b: ResultIn, publish: bool = False, db: Session = Depends(get_db), user=Depends(get_current_user)):
    o = db.get(LabOrder, oid)
    if not o or not svc.is_lab_staff(db, user, o.laboratory_id): raise HTTPException(404)
    if o.status == OrderStatus.SAMPLE_COLLECTED: svc.transition(o, OrderStatus.PROCESSING)
    r = svc.save_result(db, o, b.test_id, [p.model_dump() for p in b.parameters])
    if publish: svc.publish(db, o, r)
    return {"id": r.id, "result_status": r.result_status}

@router.post("/lab-orders/{oid}/report")
def upload_report(oid: UUID, test_id: UUID, file: UploadFile = File(...), db: Session = Depends(get_db), user=Depends(get_current_user)):
    o = db.get(LabOrder, oid)
    if not o or not svc.is_lab_staff(db, user, o.laboratory_id): raise HTTPException(404)
    r = db.scalar(select(LabResult).where(LabResult.order_id == oid, LabResult.test_id == test_id))
    if not r: raise HTTPException(409, "Create the result before attaching a report")
    svc.attach_report(db, o, r, file, user); return {"result_id": r.id, "report_attached": True}

# ---------- results ----------
def _result_out(db, r):
    ps = db.scalars(select(ResultParameter).where(ResultParameter.result_id == r.id)).all()
    return {"id": r.id, "test_id": r.test_id, "laboratory_id": r.laboratory_id, "status": r.result_status,
            "collected_at": r.collected_at, "resulted_at": r.resulted_at, "reviewed_at": r.reviewed_at,
            "has_report": r.report_document_id is not None,
            "parameters": [{"name": p.name, "value": p.value, "unit": p.unit, "reference_range": p.reference_range,
                            "flag": p.flag.value if p.flag else None,   # null => show "No lab flag"
                            "source": p.source.value,
                            "needs_verification": p.source == ResultSource.AI_EXTRACTED and p.verified_by_user_id is None}
                           for p in ps]}

def _result_for(db, user, rid):
    r = db.get(LabResult, rid)
    if not r: raise HTTPException(404)
    if r.result_status != "PUBLISHED" and not svc.is_lab_staff(db, user, r.laboratory_id): raise HTTPException(409, "Report not ready")
    o = db.get(LabOrder, r.order_id); svc.can_access_order(db, user, o)
    return r

@router.get("/lab-results")
def list_results(page: int = Query(1, ge=1), size: int = Query(20, le=50), db: Session = Depends(get_db), user=Depends(get_current_user)):
    st = select(LabResult).where(LabResult.patient_id == user.id, LabResult.result_status == "PUBLISHED")
    return [_result_out(db, r) for r in db.scalars(st.order_by(LabResult.resulted_at.desc()).offset((page-1)*size).limit(size))]

@router.get("/lab-results/{rid}")
def get_result(rid: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    r = _result_for(db, user, rid); audit(db, "REPORT_VIEWED", r); db.commit(); return _result_out(db, r)

@router.get("/lab-results/{rid}/report")
def download(rid: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    r = _result_for(db, user, rid)
    if not r.report_document_id: raise HTTPException(404, "No report file")
    audit(db, "REPORT_DOWNLOADED", r); db.commit()
    return StreamingResponse(open_document_stream(db, user, r.report_document_id),   # re-checks authorization
                             media_type="application/pdf", headers={"Cache-Control": "no-store"})

class ReviewIn(BaseModel): clinical_note: str = Field(max_length=4000)

@router.post("/lab-results/{rid}/review")
def review(rid: UUID, b: ReviewIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    if user.role != "doctor": raise HTTPException(403)
    r = _result_for(db, user, rid)                                  # enforces consent
    doc = db.scalar(select(Doctor).where(Doctor.user_id == user.id))
    svc.review(db, r, doc, b.clinical_note); return {"reviewed": True}
