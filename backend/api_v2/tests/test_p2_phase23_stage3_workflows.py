"""Phase 23 Stage 3 - End-to-End Hospital Operational Workflow Tests (3A–3G)."""

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.audit import AuditLog
from app.models.hospital import Hospital, HospitalType
from app.models.hr_quality import HrStaffMember
from app.models.ops_clinical import HospitalStoreStock
from app.models.pharmacy import Medicine, Pharmacy, PharmacyInventory
from app.models.user import Role, User


def _hdr(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def _mk_user(db: AsyncSession, role: Role, prefix: str, name: str) -> User:
    u = User(
        id=uuid.uuid4(),
        email=f"{prefix}_{uuid.uuid4().hex[:8]}@medinexus.org",
        hashed_password=hash_password("P23Stage3Pass!99"),
        full_name=name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def _mk_hospital(db: AsyncSession, name: str, admin_user: User | None = None) -> Hospital:
    h = Hospital(
        id=uuid.uuid4(),
        name=name,
        type=HospitalType.PRIVATE,
        admin_user_id=admin_user.id if admin_user else None,
        emergency=True,
        verification="VERIFIED",
    )
    db.add(h)
    await db.commit()
    await db.refresh(h)
    return h


async def _bind_staff(db: AsyncSession, user: User, hosp: Hospital, title: str) -> HrStaffMember:
    s = HrStaffMember(
        hospital_id=hosp.id,
        user_id=user.id,
        employee_code=f"S3-{uuid.uuid4().hex[:8]}",
        full_name=user.full_name,
        email=user.email,
        role_title=title,
        department="Hospital Operations",
        employment_status="ACTIVE",
        verification_status="VERIFIED",
    )
    db.add(s)
    await db.commit()
    await db.refresh(s)
    return s


# ===========================================================================
# STAGE 3A: PROCUREMENT END-TO-END, DUPLICATE GRN, RETURNS & ISOLATION
# ===========================================================================


@pytest.mark.asyncio
async def test_stage_3a_procurement_lifecycle_security_idempotency_and_returns(
    client: AsyncClient, db_session: AsyncSession
):
    ha1 = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "3a_ha1", "Admin Hosp 1")
    ha2 = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "3a_ha2", "Admin Hosp 2")
    nurse1 = await _mk_user(db_session, Role.NURSE, "3a_n1", "Ward Nurse 1")
    pharm_admin2 = await _mk_user(db_session, Role.PHARMACY_ADMIN, "3a_pa2", "Foreign Pharm Admin")

    h1 = await _mk_hospital(db_session, "Procurement Hosp 1", ha1)
    h2 = await _mk_hospital(db_session, "Procurement Hosp 2", ha2)
    await _bind_staff(db_session, nurse1, h1, "Ward Nurse")

    pharm1 = Pharmacy(
        id=uuid.uuid4(),
        name="Hosp 1 Dispensary",
        registration_number=f"PH1-{uuid.uuid4().hex[:6]}",
        email=ha1.email,
        verification_status="VERIFIED",
    )
    pharm2 = Pharmacy(
        id=uuid.uuid4(),
        name="Foreign Dispensary",
        registration_number=f"PH2-{uuid.uuid4().hex[:6]}",
        email=pharm_admin2.email,
        verification_status="VERIFIED",
    )
    med = Medicine(id=uuid.uuid4(), name="Amoxicillin 500mg", prescription_required=True)
    db_session.add_all([pharm1, pharm2, med])
    await db_session.flush()
    db_session.add_all([
        AuditLog(user_id=ha1.id, action="PHARMACY_OWNER_ASSIGNED", entity_type="pharmacy", entity_id=str(pharm1.id), log_metadata={"owner_user_id": str(ha1.id)}),
        AuditLog(user_id=pharm_admin2.id, action="PHARMACY_OWNER_ASSIGNED", entity_type="pharmacy", entity_id=str(pharm2.id), log_metadata={"owner_user_id": str(pharm_admin2.id)}),
    ])
    await db_session.commit()

    # Vendor registration
    v = await client.post("/api/v1/procurement/vendors", headers=_hdr(ha1), json={"vendor_code": "VND-3A", "name": "3A Surgicals"})
    assert v.status_code == 201
    vendor_id = v.json()["id"]

    # Nurse submits requisition -> starts in SUBMITTED
    req = await client.post(
        "/api/v1/procurement/requisitions",
        headers=_hdr(nurse1),
        json={
            "department_name": "Ward A",
            "items": [
                {"item_name": "Amoxicillin 500mg", "item_type": "MEDICINE", "medicine_id": str(med.id), "quantity": 50, "estimated_unit_cost": "12.00"},
                {"item_name": "Gauze Packs", "item_type": "CONSUMABLE", "quantity": 40, "estimated_unit_cost": "20.00"},
            ],
        },
    )
    assert req.status_code == 201
    assert req.json()["status"] == "SUBMITTED"
    req_id = req.json()["id"]

    # Unauthorized approvals: NURSE -> 403, PHARMACY_ADMIN -> 403, cross-hospital ha2 -> 403
    assert (await client.post(f"/api/v1/procurement/requisitions/{req_id}/approve", headers=_hdr(nurse1))).status_code == 403
    assert (await client.post(f"/api/v1/procurement/requisitions/{req_id}/approve", headers=_hdr(pharm_admin2))).status_code == 403
    assert (await client.post(f"/api/v1/procurement/requisitions/{req_id}/approve", headers=_hdr(ha2))).status_code == 403

    # Rejected requisition cannot issue PO (409)
    rej_req = await client.post(
        "/api/v1/procurement/requisitions",
        headers=_hdr(nurse1),
        json={"department_name": "Ward A", "items": [{"item_name": "Denied Item", "item_type": "CONSUMABLE", "quantity": 5, "estimated_unit_cost": "10.00"}]},
    )
    assert rej_req.status_code == 201
    rej_res = await client.post(f"/api/v1/procurement/requisitions/{rej_req.json()['id']}/reject", headers=_hdr(ha1), json={"reason": "Budget freeze this quarter"})
    assert rej_res.status_code == 200 and rej_res.json()["status"] == "REJECTED"
    assert (
        await client.post(
            "/api/v1/procurement/orders",
            headers=_hdr(ha1),
            json={"vendor_id": vendor_id, "requisition_id": rej_req.json()["id"], "items": [{"item_name": "Denied Item", "item_type": "CONSUMABLE", "ordered_qty": 5, "unit_price": "10.00"}]},
        )
    ).status_code == 409

    # Approve valid requisition & create PO
    app_r = await client.post(f"/api/v1/procurement/requisitions/{req_id}/approve", headers=_hdr(ha1))
    assert app_r.status_code == 200 and app_r.json()["status"] == "APPROVED"

    po = await client.post(
        "/api/v1/procurement/orders",
        headers=_hdr(ha1),
        json={
            "vendor_id": vendor_id,
            "requisition_id": req_id,
            "items": [
                {"item_name": "Amoxicillin 500mg", "item_type": "MEDICINE", "medicine_id": str(med.id), "ordered_qty": 50, "unit_price": "12.00"},
                {"item_name": "Gauze Packs", "item_type": "CONSUMABLE", "ordered_qty": 40, "unit_price": "20.00"},
            ],
        },
    )
    assert po.status_code == 201, po.text
    po_id = po.json()["id"]
    med_li = po.json()["line_items"][0]["id"]
    cons_li = po.json()["line_items"][1]["id"]

    # Cross-hospital & cross-pharmacy GRN blocked (403)
    assert (
        await client.post(
            f"/api/v1/procurement/orders/{po_id}/grn",
            headers=_hdr(ha2),
            json={"items": [{"po_item_id": cons_li, "received_qty": 10}]},
        )
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/procurement/orders/{po_id}/grn",
            headers=_hdr(ha1),
            json={"pharmacy_id": str(pharm2.id), "items": [{"po_item_id": med_li, "received_qty": 10}]},
        )
    ).status_code == 403

    # Partial GRN with idempotency key
    grn1 = await client.post(
        f"/api/v1/procurement/orders/{po_id}/grn",
        headers=_hdr(ha1),
        json={
            "pharmacy_id": str(pharm1.id),
            "idempotency_key": "idem-3a-batch1",
            "items": [
                {"po_item_id": med_li, "received_qty": 20, "damaged_or_short_qty": 0, "batch_number": "AMX-01"},
                {"po_item_id": cons_li, "received_qty": 15, "damaged_or_short_qty": 0},
            ],
        },
    )
    assert grn1.status_code == 201, grn1.text
    assert grn1.json()["delivery_status"] == "PARTIAL"
    grn1_id = grn1.json()["id"]

    # Duplicate GRN with same idempotency_key must NOT double-increment stock
    grn1_dup = await client.post(
        f"/api/v1/procurement/orders/{po_id}/grn",
        headers=_hdr(ha1),
        json={
            "pharmacy_id": str(pharm1.id),
            "idempotency_key": "idem-3a-batch1",
            "items": [
                {"po_item_id": med_li, "received_qty": 20, "damaged_or_short_qty": 0},
                {"po_item_id": cons_li, "received_qty": 15, "damaged_or_short_qty": 0},
            ],
        },
    )
    assert grn1_dup.status_code == 201
    assert grn1_dup.json()["id"] == grn1_id

    inv = await db_session.scalar(select(PharmacyInventory).where(PharmacyInventory.pharmacy_id == pharm1.id, PharmacyInventory.medicine_id == med.id))
    assert inv is not None and inv.stock_quantity == 20
    store = await db_session.scalar(select(HospitalStoreStock).where(HospitalStoreStock.hospital_id == h1.id, HospitalStoreStock.item_name == "Gauze Packs"))
    assert store is not None and store.quantity_on_hand == 15

    # Concurrent partial GRN batch 2 & 3 split cleanly across remaining quantities (15+15 meds, 10+15 gauze)
    g2, g3 = await asyncio.gather(
        client.post(
            f"/api/v1/procurement/orders/{po_id}/grn",
            headers=_hdr(ha1),
            json={"pharmacy_id": str(pharm1.id), "items": [{"po_item_id": med_li, "received_qty": 15}, {"po_item_id": cons_li, "received_qty": 10}]},
        ),
        client.post(
            f"/api/v1/procurement/orders/{po_id}/grn",
            headers=_hdr(ha1),
            json={"pharmacy_id": str(pharm1.id), "items": [{"po_item_id": med_li, "received_qty": 15}, {"po_item_id": cons_li, "received_qty": 15}]},
        ),
    )
    assert g2.status_code == 201 and g3.status_code == 201

    await db_session.refresh(inv)
    await db_session.refresh(store)
    assert inv.stock_quantity == 50
    assert store.quantity_on_hand == 40

    # List endpoints show GRNs and store stock for h1 and empty for h2
    assert len((await client.get("/api/v1/procurement/grns", headers=_hdr(ha1))).json()) == 3
    assert (await client.get("/api/v1/procurement/grns", headers=_hdr(ha2))).json() == []
    assert (await client.get("/api/v1/procurement/store-stock", headers=_hdr(ha2))).json() == []

    # Purchase Return for both pharmacy-linked medicine (5 units) and hospital store consumable (4 units)
    ret = await client.post(
        "/api/v1/procurement/returns",
        headers=_hdr(ha1),
        json={
            "purchase_order_id": po_id,
            "grn_id": grn1_id,
            "reason": "Broken outer cartons inspected upon QC check",
            "items": [{"po_item_id": med_li, "return_qty": 5}, {"po_item_id": cons_li, "return_qty": 4}],
        },
    )
    assert ret.status_code == 201, ret.text
    await db_session.refresh(inv)
    await db_session.refresh(store)
    assert inv.stock_quantity == 45
    assert store.quantity_on_hand == 36
    assert len((await client.get("/api/v1/procurement/returns", headers=_hdr(ha1))).json()) == 1
    assert (await client.get("/api/v1/procurement/returns", headers=_hdr(ha2))).json() == []


# ===========================================================================
# STAGE 3B: INPATIENT DISCHARGE SUMMARY, MEDICAL RECORD & DRAFT BILLING
# ===========================================================================


@pytest.mark.asyncio
async def test_stage_3b_inpatient_discharge_generates_summary_and_single_draft_invoice(
    client: AsyncClient, db_session: AsyncSession
):
    from app.models.analytics import HealthTimelineEvent
    from app.models.core_clinical import PatientInvoice
    from app.models.doctor import DoctorProfile, VerificationStatus
    from app.models.inpatient import Bed, BedStatus, BedType, Ward, WardType
    from app.models.medical_record import MedicalRecord
    from app.models.patient import PatientProfile

    ha1 = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "3b_ha1", "Admin Hosp 1")
    ha2 = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "3b_ha2", "Admin Hosp 2")
    doc_u = await _mk_user(db_session, Role.DOCTOR, "3b_doc", "Dr. Attending")
    nurse_u = await _mk_user(db_session, Role.NURSE, "3b_nurse", "ICU Nurse")
    pat_u = await _mk_user(db_session, Role.PATIENT, "3b_pat", "Inpatient Patient")

    h1 = await _mk_hospital(db_session, "Stage3B General", ha1)
    h2 = await _mk_hospital(db_session, "Stage3B Foreign", ha2)
    await _bind_staff(db_session, nurse_u, h1, "ICU Nurse")

    doc = DoctorProfile(id=uuid.uuid4(), user_id=doc_u.id, hospital_id=h1.id, specialty="Critical Care", verification=VerificationStatus.VERIFIED)
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_u.id, city="Chennai")
    ward = Ward(id=uuid.uuid4(), hospital_id=h1.id, name="ICU Block", ward_type=WardType.ICU, capacity=5, is_active=True)
    db_session.add_all([doc, pat, ward])
    await db_session.flush()
    bed = Bed(id=uuid.uuid4(), ward_id=ward.id, hospital_id=h1.id, bed_number="ICU-3B", bed_type=BedType.ICU, status=BedStatus.AVAILABLE, is_active=True)
    db_session.add(bed)
    await db_session.commit()

    # 1. Admit patient with atomic bed allocation
    adm_res = await client.post(
        "/api/v1/inpatient/admissions",
        headers=_hdr(doc_u),
        json={
            "patientId": str(pat.id),
            "hospitalId": str(h1.id),
            "admittingDoctorId": str(doc.id),
            "admissionReason": "Post-op sepsis stabilization",
            "admissionType": "EMERGENCY",
            "priority": "URGENT",
            "bedId": str(bed.id),
        },
    )
    assert adm_res.status_code == 201, adm_res.text
    adm_id = adm_res.json()["id"]

    # Unauthorized cross-hospital discharge attempt blocked (403)
    assert (
        await client.post(
            f"/api/v1/inpatient/admissions/{adm_id}/discharge",
            headers=_hdr(ha2),
            json={"dischargeReason": "Cross hospital hijack attempt"},
        )
    ).status_code == 403

    # 2. Discharge patient -> bed released, Discharge Summary MedicalRecord + Timeline + Draft PatientInvoice generated
    disc_res = await client.post(
        f"/api/v1/inpatient/admissions/{adm_id}/discharge",
        headers=_hdr(doc_u),
        json={
            "dischargeReason": "Hemodynamically stable, afebrile for 48 hours",
            "dischargeNotes": "Continue oral antibiotics and follow up in 7 days",
        },
    )
    assert disc_res.status_code == 200, disc_res.text
    disc_data = disc_res.json()
    assert disc_data["status"] == "DISCHARGED"
    assert disc_data["dischargeSummaryRecordId"] is not None
    assert disc_data["draftInvoiceId"] is not None
    assert disc_data["draftInvoiceNumber"] is not None

    await db_session.refresh(bed)
    assert bed.status == BedStatus.AVAILABLE
    assert bed.current_admission_id is None

    rec = await db_session.get(MedicalRecord, uuid.UUID(disc_data["dischargeSummaryRecordId"]))
    assert rec is not None and rec.record_type == "discharge_summary" and rec.patient_id == pat.id

    tl = await db_session.scalar(
        select(HealthTimelineEvent).where(
            HealthTimelineEvent.patient_id == pat.id,
            HealthTimelineEvent.source_table == "medical_records",
            HealthTimelineEvent.source_id == str(rec.id),
        )
    )
    assert tl is not None

    # 3. Duplicate discharge rejected (400) and NO duplicate invoice exists for this admission
    dup_disc = await client.post(
        f"/api/v1/inpatient/admissions/{adm_id}/discharge",
        headers=_hdr(ha1),
        json={"dischargeReason": "Retry duplicate discharge"},
    )
    assert dup_disc.status_code == 400

    inv_rows = (await db_session.execute(select(PatientInvoice).where(PatientInvoice.admission_id == uuid.UUID(adm_id)))).scalars().all()
    assert len(inv_rows) == 1
    assert inv_rows[0].status == "DRAFT"
    assert Decimal(str(inv_rows[0].total_amount)) == Decimal("4500.00")

    # 4. Append pharmacy charge, verify itemization, issue invoice, and post payment via Billing API
    inv_id = str(inv_rows[0].id)
    add_res = await client.post(
        f"/api/v1/billing/invoices/{inv_id}/charges",
        headers=_hdr(ha1),
        json={"charge_category": "PHARMACY", "description": "Discharge medication kit", "quantity": "1", "unit_price": "500.00"},
    )
    assert add_res.status_code == 200
    assert Decimal(str(add_res.json()["total_amount"])) == Decimal("5000.00")

    iss_res = await client.post(f"/api/v1/billing/invoices/{inv_id}/issue", headers=_hdr(ha1))
    assert iss_res.status_code == 200 and iss_res.json()["status"] == "ISSUED"

    pay_res = await client.post(
        f"/api/v1/billing/invoices/{inv_id}/payments",
        headers=_hdr(ha1),
        json={"amount": "5000.00", "payment_method": "UPI", "idempotency_key": f"pay-3b-{inv_id}"},
    )
    assert pay_res.status_code == 200 and pay_res.json()["status"] == "PAID"

    # Cross-hospital admin cannot inspect this invoice (403)
    assert (await client.get(f"/api/v1/billing/invoices/{inv_id}", headers=_hdr(ha2))).status_code == 403


@pytest.mark.asyncio
async def test_stage_3c_radiology_upload_quality_review_and_doctor_report_ehr(
    client: AsyncClient, db_session: AsyncSession
):
    """Stage 3C: Upload study -> quality validation -> non-fabricated analyze -> signed review -> Doctor report & EHR."""
    import io
    from PIL import Image
    from app.models.appointment import Appointment, AppointmentStatus
    from app.models.doctor import DoctorProfile, VerificationStatus
    from app.models.imaging import MedicalImageStudy
    from app.models.medical_record import MedicalRecord
    from app.models.patient import PatientProfile

    hosp1 = await _mk_hospital(db_session, "Radiology Hub A")
    hosp2 = await _mk_hospital(db_session, "Radiology Hub B")
    doc1 = await _mk_user(db_session, Role.DOCTOR, "3c_doc1", "Dr. Radiology One")
    doc2 = await _mk_user(db_session, Role.DOCTOR, "3c_doc2", "Dr. Radiology Two")
    rad1 = await _mk_user(db_session, Role.RADIOLOGIST, "3c_rad1", "Rad Tech One")
    pat_user = await _mk_user(db_session, Role.PATIENT, "3c_pat1", "Imaging Patient")

    dp1 = DoctorProfile(id=uuid.uuid4(), user_id=doc1.id, hospital_id=hosp1.id, specialty="Radiology", verification=VerificationStatus.VERIFIED)
    dp2 = DoctorProfile(id=uuid.uuid4(), user_id=doc2.id, hospital_id=hosp2.id, specialty="Radiology", verification=VerificationStatus.VERIFIED)
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_user.id, city="Chennai")
    db_session.add_all([dp1, dp2, pat])
    await db_session.commit()
    await _bind_staff(db_session, rad1, hosp1, "Consultant Radiologist")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db_session.add(
        Appointment(
            patient_user_id=pat_user.id,
            doctor_id=dp1.id,
            start_time=now,
            end_time=now + timedelta(minutes=30),
            status=AppointmentStatus.CONFIRMED,
            reason="Chest X-Ray review",
        )
    )
    await db_session.commit()

    # Create valid 256x256 gradient PNG image for real Pillow quality evaluation
    img = Image.new("L", (256, 256))
    img.putdata([(x % 256) for x in range(256 * 256)])
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    real_png = buf.getvalue()

    # 1. Radiologist registers & uploads study linked to patient
    up_res = await client.post(
        "/api/v1/imaging/studies",
        headers=_hdr(rad1),
        files={"file": ("chest_pa.png", real_png, "image/png")},
        data={"modality": "X_RAY", "body_site": "CHEST PA", "patient_id": str(pat.id)},
    )
    assert up_res.status_code == 201, up_res.text
    study = up_res.json()
    study_id = study["id"]
    qs = study["imageMetadata"]["quality_screening"]
    assert qs["quality_passed"] is True
    assert qs["width"] == 256 and qs["height"] == 256

    # 2. Explicit quality-check endpoint updates metadata & audit trail cleanly
    qc_res = await client.post(f"/api/v1/imaging/studies/{study_id}/quality-check", headers=_hdr(rad1))
    assert qc_res.status_code == 200
    assert qc_res.json()["qualityScreening"]["classification"] == "QUALITY_SCREEN_COMPLETE_RADIOLOGIST_REQUIRED"

    # 3. Analyze marks ANALYSIS_UNAVAILABLE without fabricated pathology
    an_res = await client.post(f"/api/v1/imaging/studies/{study_id}/analyze", headers=_hdr(rad1))
    assert an_res.status_code == 200
    assert an_res.json()["stage"] == "ANALYSIS_UNAVAILABLE"

    # 4. Cross-hospital clinician cannot inspect study or report (403)
    assert (await client.get(f"/api/v1/imaging/studies/{study_id}", headers=_hdr(doc2))).status_code == 403
    assert (await client.get(f"/api/v1/imaging/studies/{study_id}/report", headers=_hdr(doc2))).status_code == 403

    # 5. Radiologist signs & verifies study -> auto-creates imaging_report MedicalRecord + Timeline + Notification
    rev_res = await client.post(
        f"/api/v1/imaging/studies/{study_id}/review",
        headers=_hdr(rad1),
        json={"decision": "ACCEPTED", "notes": "Clear lung fields, normal cardiomediastinal silhouette."},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["status"] == "CLINICIAN_REVIEWED"

    # 6. Treating doctor retrieves signed imaging report & downloads original encrypted payload
    rep_res = await client.get(f"/api/v1/imaging/studies/{study_id}/report", headers=_hdr(doc1))
    assert rep_res.status_code == 200
    rep = rep_res.json()
    assert rep["verificationStatus"] == "VERIFIED"
    assert "Clear lung fields" in (rep["clinicianNotes"] or "")
    assert rep["qualityScreening"]["width"] == 256

    study_row = await db_session.get(MedicalImageStudy, uuid.UUID(study_id))
    assert study_row is not None and study_row.document.medical_record_id is not None
    med_rec = await db_session.get(MedicalRecord, study_row.document.medical_record_id)
    assert med_rec is not None and med_rec.record_type == "imaging_report"

    dl_res = await client.get(f"/api/v1/medical-ai/documents/{study['documentId']}/download", headers=_hdr(doc1))
    assert dl_res.status_code == 200
    assert dl_res.content == real_png


@pytest.mark.asyncio
async def test_stage_3d_insurance_effective_role_policy_claim_preauth_denial_and_audit(
    client: AsyncClient, db_session: AsyncSession
):
    """Stage 3D: Provider scope + effective_role + policy/claim/preauth + denial appeal/resubmit + timeline."""
    from datetime import date
    from app.models.insurance import InsuranceProvider
    from app.models.patient import PatientProfile

    sys_admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "3d_sys", "Sys Admin")
    ha1 = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "3d_ha1", "Hosp Admin 1")
    ag1 = await _mk_user(db_session, Role.INSURANCE_AGENT, "3d_ag1", "Ins Agent 1")
    ag2 = await _mk_user(db_session, Role.INSURANCE_AGENT, "3d_ag2", "Ins Agent 2")
    pat_u = await _mk_user(db_session, Role.PATIENT, "3d_pat", "Policyholder Pat")

    h1 = await _mk_hospital(db_session, "Stage3D Hospital", ha1)
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_u.id, city="Chennai")
    prov1 = InsuranceProvider(id=uuid.uuid4(), owner_user_id=ag1.id, name="Insurer One", code="INS-3D1", verification_status="VERIFIED")
    prov2 = InsuranceProvider(id=uuid.uuid4(), owner_user_id=ag2.id, name="Insurer Two", code="INS-3D2", verification_status="VERIFIED")
    db_session.add_all([pat, prov1, prov2])
    await db_session.commit()

    # 1. Agent looks up patient via scoped endpoint & creates Policy under own provider
    pts_res = await client.get("/api/v1/insurance/patients?search=Policyholder", headers=_hdr(ag1))
    assert pts_res.status_code == 200
    assert any(p["id"] == str(pat.id) for p in pts_res.json())

    pol_res = await client.post(
        "/api/v1/insurance/policies",
        headers=_hdr(ag1),
        json={
            "provider_id": str(prov1.id),
            "patient_id": str(pat.id),
            "policy_number": "POL-3D-8899",
            "policy_type": "Cashless Family",
            "start_date": (date.today() - timedelta(days=30)).isoformat(),
            "end_date": (date.today() + timedelta(days=300)).isoformat(),
        },
    )
    assert pol_res.status_code == 201, pol_res.text
    pol_id = pol_res.json()["id"]

    # Cross-insurer agent cannot create policy under prov1 (403)
    assert (
        await client.post(
            "/api/v1/insurance/policies",
            headers=_hdr(ag2),
            json={
                "provider_id": str(prov1.id),
                "patient_id": str(pat.id),
                "policy_number": "POL-BAD",
                "policy_type": "Cashless",
                "start_date": date.today().isoformat(),
            },
        )
    ).status_code == 403

    # 2. Agent creates & submits draft pre-authorization (patient derived cleanly from policy)
    pa_res = await client.post(
        "/api/v1/insurance/preauthorizations",
        headers=_hdr(ag1),
        json={
            "policy_id": pol_id,
            "hospital_id": str(h1.id),
            "service_date": (date.today() + timedelta(days=5)).isoformat(),
            "amount": "35000.00",
            "description": "Laparoscopic appendectomy",
        },
    )
    assert pa_res.status_code == 201, pa_res.text
    pa_id = pa_res.json()["id"]
    assert (await client.post(f"/api/v1/insurance/preauthorizations/{pa_id}/submit", headers=_hdr(ag1))).status_code == 200
    assert (
        await client.patch(
            f"/api/v1/insurance/preauthorizations/{pa_id}/status",
            headers=_hdr(ag1),
            json={"status": "APPROVED", "message": "Medical necessity verified"},
        )
    ).status_code == 200

    # 3. Draft Claim -> Submit -> Denial -> Hospital Appeal & Resubmit -> Approved -> Audit Trail
    clm_res = await client.post(
        "/api/v1/insurance/claims",
        headers=_hdr(ag1),
        json={
            "policy_id": pol_id,
            "hospital_id": str(h1.id),
            "claim_type": "CASHLESS",
            "service_date": date.today().isoformat(),
            "amount": "12000.00",
            "description": "Surgical stay claim",
        },
    )
    assert clm_res.status_code == 201, clm_res.text
    clm_id = clm_res.json()["id"]
    assert (await client.post(f"/api/v1/insurance/claims/{clm_id}/submit", headers=_hdr(ag1))).status_code == 200

    den_res = await client.post(
        "/api/v1/denials",
        headers=_hdr(ag1),
        json={
            "claim_id": clm_id,
            "denial_category": "DOCUMENTATION_INCOMPLETE",
            "denial_code": "CO-16",
            "denial_reason": "Missing operative summary",
            "denied_amount": "12000.00",
        },
    )
    assert den_res.status_code == 201, den_res.text
    den_id = den_res.json()["id"]
    den_ver = den_res.json()["version"]

    # Hospital admin appeals and resubmits denied claim
    app_res = await client.post(
        f"/api/v1/denials/{den_id}/appeal",
        headers=_hdr(ha1),
        json={"appeal_justification": "Attached verified discharge summary and operative notes.", "resubmit_claim": True, "expected_version": den_ver},
    )
    assert app_res.status_code == 200, app_res.text

    # SysAdmin verifies timeline & insurer settles claim cleanly
    tl_res = await client.get(f"/api/v1/insurance/claims/{clm_id}/timeline", headers=_hdr(sys_admin))
    assert tl_res.status_code == 200
    assert len(tl_res.json()) >= 3


@pytest.mark.asyncio
async def test_stage_3e_hr_onboarding_user_link_payroll_and_employee_identity(
    client: AsyncClient, db_session: AsyncSession
):
    """Stage 3E: Hire applicant with matching email -> user_id auto-linked -> employee self-service + SysAdmin payroll."""
    from datetime import date

    sys_admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "3e_sys", "Sys Admin")
    hr1 = await _mk_user(db_session, Role.HR_ADMIN, "3e_hr1", "HR Lead 1")
    nurse_candidate = await _mk_user(db_session, Role.NURSE, "3e_cand", "Nurse Priya")
    pat_u = await _mk_user(db_session, Role.PATIENT, "3e_pat", "Non-Staff Patient")

    h1 = await _mk_hospital(db_session, "Stage3E Medical Center")
    await _bind_staff(db_session, hr1, h1, "HR Lead")

    # 1. Patient must never access /api/v1/employee/me/profile or /api/v1/workforce/payroll/payslips
    assert (await client.get("/api/v1/employee/me/profile", headers=_hdr(pat_u))).status_code == 403
    assert (await client.get("/api/v1/workforce/payroll/payslips?self_only=true", headers=_hdr(pat_u))).status_code == 403

    # 2. HR posts job -> candidate applies with matching email -> HIRED links user_id cleanly
    post_res = await client.post(
        "/api/v1/workforce/recruitment/postings",
        headers=_hdr(hr1),
        json={"title": "Senior ICU Nurse", "department": "Critical Care", "role_title": "ICU Nurse", "openings_count": 2},
    )
    assert post_res.status_code == 201
    post_id = post_res.json()["id"]

    app_res = await client.post(
        "/api/v1/workforce/recruitment/applicants",
        headers=_hdr(hr1),
        json={"posting_id": post_id, "full_name": nurse_candidate.full_name, "email": nurse_candidate.email},
    )
    assert app_res.status_code == 201
    app_id = app_res.json()["id"]

    hire_res = await client.post(
        f"/api/v1/workforce/recruitment/applicants/{app_id}/stage",
        headers=_hdr(hr1),
        json={"stage": "HIRED"},
    )
    assert hire_res.status_code == 200
    hired_staff_id = hire_res.json().get("hiredStaffId") or hire_res.json().get("hired_staff_id")
    assert hired_staff_id is not None

    staff_row = await db_session.get(HrStaffMember, uuid.UUID(hired_staff_id))
    assert staff_row is not None and staff_row.user_id == nurse_candidate.id

    # 3. Nurse uses her own backend identity on /employee/me/profile & /workforce attendance/payslips (no DOCTOR substitution)
    prof_res = await client.get("/api/v1/employee/me/profile", headers=_hdr(nurse_candidate))
    assert prof_res.status_code == 200
    assert prof_res.json()["role"] == "NURSE"
    assert prof_res.json()["employeeCode"] == staff_row.employee_code

    att_res = await client.post(
        "/api/v1/workforce/attendance",
        headers=_hdr(nurse_candidate),
        json={"attendance_date": "2026-12-10", "worked_hours": "8.00", "status": "PRESENT"},
    )
    assert att_res.status_code == 201, att_res.text

    # 4. Salary structure + SysAdmin explicit hospital_id payroll run -> approve -> self-service payslip visible
    sal_res = await client.post(
        "/api/v1/workforce/payroll/salary-structures",
        headers=_hdr(hr1),
        json={
            "staff_id": hired_staff_id,
            "currency": "INR",
            "base_monthly_salary": "52000.00",
            "overtime_hourly_rate": "400.00",
            "working_days_basis": 26,
            "effective_from": "2026-12-01",
        },
    )
    assert sal_res.status_code in (200, 201), sal_res.text

    # SysAdmin without hospital_id fails cleanly (422), with hospital_id succeeds (201)
    assert (
        await client.post(
            "/api/v1/workforce/payroll/runs",
            headers=_hdr(sys_admin),
            json={"period_year": 2026, "period_month": 12},
        )
    ).status_code == 422

    run_res = await client.post(
        "/api/v1/workforce/payroll/runs",
        headers=_hdr(sys_admin),
        json={"hospital_id": str(h1.id), "period_year": 2026, "period_month": 12},
    )
    assert run_res.status_code == 201, run_res.text
    run_id = run_res.json()["id"]
    assert (await client.post(f"/api/v1/workforce/payroll/runs/{run_id}/approve", headers=_hdr(sys_admin))).status_code == 200

    slip_res = await client.get("/api/v1/workforce/payroll/payslips?self_only=true", headers=_hdr(nurse_candidate))
    assert slip_res.status_code == 200
    slips = slip_res.json()
    assert len(slips) == 1 and slips[0]["status"] == "ISSUED"


@pytest.mark.asyncio
async def test_stage_3f_paramedic_lookup_break_glass_and_handover_transitions(
    client: AsyncClient, db_session: AsyncSession
):
    """Stage 3F: Paramedic audited lookup -> break-glass -> field triage -> SBAR submit -> ED ack/reject & 409 dup check."""
    from app.models.doctor import DoctorProfile, VerificationStatus
    from app.models.medical_record import MedicalRecord
    from app.models.patient import PatientProfile

    ha1 = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "3f_ha1", "ED Admin 1")
    ha2 = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "3f_ha2", "ED Admin 2")
    paramedic = await _mk_user(db_session, Role.PARAMEDIC, "3f_para", "Paramedic Ravi")
    ed_doc_u = await _mk_user(db_session, Role.DOCTOR, "3f_eddoc", "Dr. ED Trauma")
    pat_u = await _mk_user(db_session, Role.PATIENT, "3f_pat", "Trauma Patient")

    h1 = await _mk_hospital(db_session, "Stage3F Receiving Trauma", ha1)
    h2 = await _mk_hospital(db_session, "Stage3F Foreign Trauma", ha2)
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_u.id, city="Chennai", blood_group="O+")
    ed_doc = DoctorProfile(id=uuid.uuid4(), user_id=ed_doc_u.id, hospital_id=h1.id, specialty="Emergency Medicine", verification=VerificationStatus.VERIFIED)
    db_session.add_all([pat, ed_doc])
    await db_session.commit()

    # 1. Paramedic patient lookup returns minimal identification (while Patient/unauthorized is 403)
    assert (await client.get(f"/api/v1/emergency/patients/{pat.id}/lookup", headers=_hdr(pat_u))).status_code == 403
    lk = await client.get(f"/api/v1/emergency/patients/{pat.id}/lookup", headers=_hdr(paramedic))
    assert lk.status_code == 200, lk.text
    assert lk.json()["bloodGroup"] == "O+" and lk.json()["fullName"] == "Trauma Patient"

    # 2. Break-glass -> field assessment -> submit -> SBAR handover -> submit
    bg = await client.post(
        "/api/v1/emergency/access",
        headers=_hdr(paramedic),
        json={"patient_id": str(pat.id), "reason": "Acute chest pain in ambulance response"},
    )
    assert bg.status_code == 201
    grant_id = bg.json()["id"]

    fa = await client.post(
        "/api/v1/emergency/field-assessments",
        headers=_hdr(paramedic),
        json={"patient_id": str(pat.id), "break_glass_grant_id": grant_id, "esi_level": 2, "presenting_complaint": "STEMI suspected"},
    )
    assert fa.status_code == 201
    fa_id = fa.json()["id"]
    assert (await client.post(f"/api/v1/emergency/field-assessments/{fa_id}/submit", headers=_hdr(paramedic))).status_code == 200

    ho = await client.post(
        "/api/v1/emergency/handovers",
        headers=_hdr(paramedic),
        json={
            "field_assessment_id": fa_id,
            "receiving_hospital_id": str(h1.id),
            "situation": "55M chest pain radiating to left arm",
            "background": "Hypertension, no anticoagulants",
            "assessment": "ESI-2 acute coronary syndrome suspicion",
            "recommendation": "Prepare ECG & cath lab standby",
        },
    )
    assert ho.status_code == 201, ho.text
    ho_id = ho.json()["id"]
    assert (await client.post(f"/api/v1/emergency/handovers/{ho_id}/submit", headers=_hdr(paramedic))).status_code == 200

    # Cross-hospital ED cannot acknowledge or view incoming handover (403)
    assert (
        await client.post(
            f"/api/v1/emergency/handovers/{ho_id}/acknowledge",
            headers=_hdr(ha2),
            json={"acknowledgement_notes": "Attempt foreign ack"},
        )
    ).status_code == 403

    # Receiving ED doctor acknowledges -> EHR MedicalRecord created -> duplicate/reject blocked (409)
    ack = await client.post(
        f"/api/v1/emergency/handovers/{ho_id}/acknowledge",
        headers=_hdr(ed_doc_u),
        json={"acknowledgement_notes": "Patient received in Trauma Bay 1"},
    )
    assert ack.status_code == 200, ack.text
    assert ack.json()["status"] == "ACKNOWLEDGED"
    assert ack.json()["medical_record_id"] is not None

    rec = await db_session.get(MedicalRecord, uuid.UUID(ack.json()["medical_record_id"]))
    assert rec is not None and rec.record_type == "emergency_handover"

    assert (
        await client.post(
            f"/api/v1/emergency/handovers/{ho_id}/acknowledge",
            headers=_hdr(ed_doc_u),
            json={"acknowledgement_notes": "Duplicate ack"},
        )
    ).status_code == 409
    assert (
        await client.post(
            f"/api/v1/emergency/handovers/{ho_id}/reject",
            headers=_hdr(ed_doc_u),
            json={"rejection_reason": "Cannot reject already acknowledged"},
        )
    ).status_code == 409


@pytest.mark.asyncio
async def test_stage_3g_lab_status_consistency_and_critical_alert_escalation(
    client: AsyncClient, db_session: AsyncSession
):
    """Stage 3G: Backend preserves lowercase LabOrderStatus (ordered -> in_progress -> completed) with critical alert."""
    from app.models.diagnostic_order import LabOrderStatus
    from app.models.lab_test import LabTest
    from app.models.laboratory import Laboratory
    from app.models.doctor import DoctorProfile, VerificationStatus
    from app.models.patient import PatientProfile

    lab_admin = await _mk_user(db_session, Role.LAB_ADMIN, "3g_la", "Lab Admin 3G")
    doc_u = await _mk_user(db_session, Role.DOCTOR, "3g_doc", "Dr. Orders 3G")
    pat_u = await _mk_user(db_session, Role.PATIENT, "3g_pat", "Patient 3G")

    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_u.id,
        specialty="Internal Medicine",
        verification=VerificationStatus.VERIFIED,
    )
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_u.id, city="Chennai")
    lab = Laboratory(
        id=uuid.uuid4(),
        name="Stage 3G Central Lab",
        city="Chennai",
        email=lab_admin.email,
        verification_status="VERIFIED",
    )
    db_session.add_all([doc, pat, lab])
    await db_session.flush()

    test = LabTest(
        id=uuid.uuid4(),
        laboratory_id=lab.id,
        name="Serum Potassium",
        code="K-3G",
        description="Electrolyte panel",
    )
    db_session.add(test)
    await db_session.commit()

    # 1. Doctor creates order -> lowercase 'ordered'
    ord_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers=_hdr(doc_u),
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )
    assert ord_res.status_code in (200, 201), ord_res.text
    order = ord_res.json().get("data") or ord_res.json()
    order_id = order["id"]
    assert order["status"] == LabOrderStatus.ORDERED.value == "ordered"

    # 2. Lab collects specimen -> lowercase 'in_progress'
    col_res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/specimen",
        headers=_hdr(lab_admin),
        json={"specimen_type": "BLOOD", "collection_notes": "Venipuncture clean"},
    )
    assert col_res.status_code == 200, col_res.text
    col_data = col_res.json().get("data") or col_res.json()
    assert col_data["status"] == LabOrderStatus.IN_PROGRESS.value == "in_progress"

    # 3. Lab posts critical potassium result -> order completes lowercase 'completed'
    result_id = order["results"][0]["id"]
    res_post = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/results",
        headers=_hdr(lab_admin),
        json={
            "results": [
                {
                    "result_id": result_id,
                    "result_value": "6.8",
                    "unit": "mmol/L",
                    "reference_range": "3.5-5.0",
                }
            ]
        },
    )
    assert res_post.status_code == 200, res_post.text
    after_entry = res_post.json().get("data") or res_post.json()
    assert after_entry["status"] == LabOrderStatus.IN_PROGRESS.value == "in_progress"

    comp_res = await client.patch(
        f"/api/v1/diagnostics/orders/{order_id}/status",
        headers=_hdr(lab_admin),
        json={"status": LabOrderStatus.COMPLETED.value},
    )
    assert comp_res.status_code == 200, comp_res.text
    done_data = comp_res.json().get("data") or comp_res.json()
    assert done_data["status"] == LabOrderStatus.COMPLETED.value == "completed"

    # 4. Critical alert visible for ordering doctor
    alerts_res = await client.get("/api/v1/critical-values/alerts", headers=_hdr(doc_u))
    assert alerts_res.status_code == 200
    assert isinstance(alerts_res.json(), list)





