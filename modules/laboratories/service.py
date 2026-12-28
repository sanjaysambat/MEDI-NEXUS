"""Business rules: transitions, access control, publish -> vault -> medical record. Placeholders = EXISTING services."""
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import select, exists
from .models import *
from app.services.audit import audit_log as audit                      # existing
from app.services.notifications import notify_user                     # existing
from app.services.consent import doctor_has_access                     # existing Step 6 consent check
from app.services.vault import store_document, user_can_read_document  # existing Step 6 vault
from app.services.medical_records import create_record_from_lab_result # existing Step 6 timeline service

S = OrderStatus
TRANSITIONS = {
    S.REQUESTED: {S.CONFIRMED, S.CANCELLED},
    S.CONFIRMED: {S.SAMPLE_PENDING, S.SAMPLE_COLLECTED, S.CANCELLED},
    S.SAMPLE_PENDING: {S.SAMPLE_COLLECTED, S.CANCELLED},
    S.SAMPLE_COLLECTED: {S.PROCESSING},
    S.PROCESSING: {S.RESULT_READY},
    S.RESULT_READY: {S.REVIEWED},
}
def transition(order, new):
    if new not in TRANSITIONS.get(order.status, set()):
        raise HTTPException(409, f"Order cannot move from {order.status.value} to {new.value}")
    order.status = new

def is_lab_staff(db, user, lab_id):
    return db.scalar(select(exists().where(LabStaff.user_id == user.id, LabStaff.laboratory_id == lab_id)))

def can_access_order(db, user, order) -> str:
    """Returns role of access or raises 404 (no existence leak)."""
    if order.patient_id == user.id: return "patient"
    if is_lab_staff(db, user, order.laboratory_id): return "lab"
    if user.role == "doctor" and doctor_has_access(db, user.id, order.patient_id, scope="lab_results"):
        return "doctor"      # consent-based, NOT automatic
    raise HTTPException(404, "Not found")

def create_order(db, patient, lab_id, test_ids, method, day):
    lab = db.get(Laboratory, lab_id)
    if not lab or lab.verification_status != "VERIFIED": raise HTTPException(404, "Laboratory not found")
    if method == "HOME" and not lab.home_collection: raise HTTPException(400, "Home collection is not offered by this laboratory")
    if day < datetime.now(timezone.utc).date(): raise HTTPException(400, "Date is in the past")
    tests = db.scalars(select(DiagnosticTest).where(DiagnosticTest.id.in_(test_ids),
            DiagnosticTest.laboratory_id == lab_id, DiagnosticTest.availability_status == "AVAILABLE")).all()
    if len(tests) != len(set(test_ids)): raise HTTPException(400, "One or more tests are unavailable")
    o = LabOrder(patient_id=patient.id, laboratory_id=lab_id, collection_method=method, collection_date=day)
    db.add(o); db.flush()
    db.add_all(LabOrderItem(order_id=o.id, test_id=t.id) for t in tests)
    audit(db, "LAB_ORDER_CREATED", o); db.commit()
    notify_user(patient.id, "Your lab order was received.")             # no medical detail in text
    return o

def register_sample(db, order, staff, specimen_type, collected_at):
    if order.status not in (S.CONFIRMED, S.SAMPLE_PENDING): raise HTTPException(409, "Order is not ready for sample collection")
    db.add(Sample(order_id=order.id, specimen_type=specimen_type, collected_at=collected_at))
    transition(order, S.SAMPLE_COLLECTED)
    audit(db, "SAMPLE_COLLECTED", order); db.commit()
    notify_user(order.patient_id, "Your sample has been collected.")

def save_result(db, order, test_id, params: list[dict]):
    """Lab staff enter values exactly as provided; flag may be None."""
    if order.status not in (S.PROCESSING, S.SAMPLE_COLLECTED): raise HTTPException(409, "Order not in a state that accepts results")
    if not db.scalar(select(exists().where(LabOrderItem.order_id == order.id, LabOrderItem.test_id == test_id))):
        raise HTTPException(400, "Test is not part of this order")
    r = db.scalar(select(LabResult).where(LabResult.order_id == order.id, LabResult.test_id == test_id))
    if r and r.result_status == "PUBLISHED": raise HTTPException(409, "Published results cannot be silently edited")
    r = r or LabResult(order_id=order.id, patient_id=order.patient_id, laboratory_id=order.laboratory_id, test_id=test_id,
                       collected_at=datetime.now(timezone.utc))
    db.add(r); db.flush()
    for p in params: db.add(ResultParameter(result_id=r.id, source=ResultSource.LAB_CONFIRMED, **p))
    audit(db, "RESULT_UPDATED", r)    # audit stores ids/action only, never values
    db.commit(); return r

def attach_report(db, order, result, upload, staff):
    doc = store_document(db, owner_user_id=order.patient_id, uploaded_by=staff.id, file=upload,
                         category="LAB_REPORT")           # Step 6 validation + encrypted storage; no 2nd storage
    result.report_document_id = doc.id
    audit(db, "REPORT_UPLOADED", result); db.commit()
    return doc

def publish(db, order, result):
    if result.result_status == "PUBLISHED": return result
    result.result_status, result.resulted_at = "PUBLISHED", datetime.now(timezone.utc)
    if not result.medical_record_id:                      # idempotent: never duplicate records
        result.medical_record_id = create_record_from_lab_result(db, result).id
    if order.status == S.PROCESSING: transition(order, S.RESULT_READY)
    audit(db, "RESULT_UPDATED", result); db.commit()
    notify_user(order.patient_id, "Your diagnostic report is ready. Open MediNexus AI to view it securely.")
    return result

def review(db, result, doctor, note):
    if result.result_status != "PUBLISHED": raise HTTPException(409, "Result is not published")
    result.reviewed_at, result.reviewed_by_doctor_id, result.clinical_note = datetime.now(timezone.utc), doctor.id, note
    audit(db, "RESULT_REVIEWED", result); db.commit()
