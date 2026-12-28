"""MediNexus AI P2 Phase 20 - Hospital Operations, Workforce, Payroll, Denials & Surveillance Tests."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.audit import AuditLog
from app.models.consent import Consent
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.hr_quality import HrStaffMember
from app.models.imaging import MedicalDocument
from app.models.insurance import InsuranceClaim, InsurancePolicy, InsuranceProvider
from app.models.ops_clinical import HospitalStoreStock
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine, Pharmacy, PharmacyInventory
from app.models.user import Role, User


def _hdr(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def _mk_user(db: AsyncSession, role: Role, email: str, name: str) -> User:
    u = User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password("Phase20TestPass!99"),
        full_name=name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def _seed_ops_world(db: AsyncSession):
    h1_admin = await _mk_user(db, Role.HOSPITAL_ADMIN, "p20_h1_admin@medinexus.org", "H1 Admin")
    h2_admin = await _mk_user(db, Role.HOSPITAL_ADMIN, "p20_h2_admin@medinexus.org", "H2 Admin")
    h1 = Hospital(
        id=uuid.uuid4(),
        admin_user_id=h1_admin.id,
        name="MediNexus Central H1",
        type=HospitalType.PRIVATE,
        city="Chennai",
    )
    h2 = Hospital(
        id=uuid.uuid4(),
        admin_user_id=h2_admin.id,
        name="MediNexus West H2",
        type=HospitalType.GOVERNMENT,
        city="Madurai",
    )
    db.add_all([h1, h2])
    await db.flush()

    doc1_u = await _mk_user(db, Role.DOCTOR, "p20_doc1@medinexus.org", "Dr. Surgeon One")
    doc1 = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc1_u.id,
        hospital_id=h1.id,
        specialty="General Surgery",
        registration_number=f"REG-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    db.add(doc1)

    hr1_u = await _mk_user(db, Role.HR_ADMIN, "p20_hr1@medinexus.org", "HR Admin H1")
    hr1_staff = HrStaffMember(
        id=uuid.uuid4(),
        user_id=hr1_u.id,
        hospital_id=h1.id,
        employee_code="HR-001",
        full_name="HR Admin H1",
        email="p20_hr1@medinexus.org",
        role_title="HR Manager",
        department="Human Resources",
        employment_status="ACTIVE",
        verification_status="VERIFIED",
    )
    nurse_u = await _mk_user(db, Role.NURSE, "p20_nurse1@medinexus.org", "Nurse Staff H1")
    nurse_staff = HrStaffMember(
        id=uuid.uuid4(),
        user_id=nurse_u.id,
        hospital_id=h1.id,
        employee_code="NUR-101",
        full_name="Nurse Staff H1",
        email="p20_nurse1@medinexus.org",
        role_title="Senior Nurse",
        department="OT & Surgical Care",
        employment_status="ACTIVE",
        verification_status="VERIFIED",
    )
    other_emp_u = await _mk_user(db, Role.NURSE, "p20_nurse2@medinexus.org", "Nurse Staff Two")
    other_emp_staff = HrStaffMember(
        id=uuid.uuid4(),
        user_id=other_emp_u.id,
        hospital_id=h1.id,
        employee_code="NUR-102",
        full_name="Nurse Staff Two",
        email="p20_nurse2@medinexus.org",
        role_title="Ward Nurse",
        department="General Ward",
        employment_status="ACTIVE",
        verification_status="VERIFIED",
    )
    db.add_all([hr1_staff, nurse_staff, other_emp_staff])

    pat1_u = await _mk_user(db, Role.PATIENT, "p20_pat1@medinexus.org", "Patient One")
    pat1 = PatientProfile(id=uuid.uuid4(), user_id=pat1_u.id, city="Chennai")
    pat2_u = await _mk_user(db, Role.PATIENT, "p20_pat2@medinexus.org", "Patient Two")
    pat2 = PatientProfile(id=uuid.uuid4(), user_id=pat2_u.id, city="Chennai")
    db.add_all([pat1, pat2])
    await db.commit()
    return {
        "h1": h1,
        "h2": h2,
        "h1_admin": h1_admin,
        "h2_admin": h2_admin,
        "doc1_u": doc1_u,
        "doc1": doc1,
        "hr1_u": hr1_u,
        "nurse_u": nurse_u,
        "nurse_staff": nurse_staff,
        "other_emp_u": other_emp_u,
        "other_emp_staff": other_emp_staff,
        "pat1_u": pat1_u,
        "pat1": pat1,
        "pat2_u": pat2_u,
        "pat2": pat2,
    }


@pytest.mark.asyncio
async def test_ot_management_conflict_consent_transitions_and_isolation(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_ops_world(db_session)

    # Create OT theatre in H1
    r = await client.post(
        "/api/v1/ot/theatres",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "name": "Modular OT Suite A",
            "theatre_code": "OT-A1",
            "theatre_type": "CARDIAC",
            "equipment_inventory": [{"name": "Ventilator", "status": "READY"}],
        },
    )
    assert r.status_code == 201, r.text
    theatre_id = r.json()["id"]

    # Create valid active Consent for pat1
    consent = Consent(
        id=uuid.uuid4(),
        user_id=ctx["pat1_u"].id,
        patient_id=ctx["pat1"].id,
        consent_type="surgery",
        granted=True,
        granted_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db_session.add(consent)
    await db_session.commit()

    start1 = (datetime.now(timezone.utc) + timedelta(hours=2)).replace(microsecond=0)
    end1 = start1 + timedelta(hours=2)

    s1 = await client.post(
        "/api/v1/ot/surgeries",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "operation_theatre_id": theatre_id,
            "patient_id": str(ctx["pat1"].id),
            "lead_surgeon_id": str(ctx["doc1"].id),
            "procedure_name": "Laparoscopic Cholecystectomy",
            "scheduled_start": start1.isoformat(),
            "scheduled_end": end1.isoformat(),
            "consent_id": str(consent.id),
        },
    )
    assert s1.status_code == 201, s1.text
    surgery_id = s1.json()["id"]

    # Overlapping slot in same OT must fail with 409 Conflict
    overlap = await client.post(
        "/api/v1/ot/surgeries",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "operation_theatre_id": theatre_id,
            "patient_id": str(ctx["pat2"].id),
            "lead_surgeon_id": str(ctx["doc1"].id),
            "procedure_name": "Conflicting Appendectomy",
            "scheduled_start": (start1 + timedelta(minutes=30)).isoformat(),
            "scheduled_end": (end1 + timedelta(minutes=30)).isoformat(),
        },
    )
    assert overlap.status_code == 409

    # Lifecycle transition SCHEDULED -> PRE_OP -> IN_THEATRE -> POST_OP -> COMPLETED
    for next_st in ("PRE_OP", "IN_THEATRE", "POST_OP", "COMPLETED"):
        tr = await client.post(
            f"/api/v1/ot/surgeries/{surgery_id}/transition",
            headers=_hdr(ctx["doc1_u"]),
            json={"status": next_st, "post_op_notes": "Stable vitals" if next_st == "COMPLETED" else None},
        )
        assert tr.status_code == 200, tr.text
        assert tr.json()["status"] == next_st

    # Cross-hospital admin H2 cannot touch H1 OT or surgeries
    iso = await client.post(
        f"/api/v1/ot/surgeries/{surgery_id}/cancel",
        headers=_hdr(ctx["h2_admin"]),
        json={"reason": "Unauthorized cross-hospital attempt"},
    )
    assert iso.status_code == 403

    # Audit log verified
    audits = (
        await db_session.execute(
            select(AuditLog).where(AuditLog.entity_type == "surgery_schedule")
        )
    ).scalars().all()
    assert len(audits) >= 4


@pytest.mark.asyncio
async def test_opd_queue_tokens_priority_call_next_and_duplicate_block(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_ops_world(db_session)
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    appt1 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=ctx["pat1_u"].id,
        doctor_id=ctx["doc1"].id,
        start_time=now + timedelta(minutes=15),
        end_time=now + timedelta(minutes=45),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    appt2 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=ctx["pat2_u"].id,
        doctor_id=ctx["doc1"].id,
        start_time=now + timedelta(minutes=50),
        end_time=now + timedelta(minutes=80),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    db_session.add_all([appt1, appt2])
    await db_session.commit()

    # Routine check-in #1
    c1 = await client.post(
        "/api/v1/opd-queue/check-in",
        headers=_hdr(ctx["nurse_u"]),
        json={"appointment_id": str(appt1.id), "priority_level": "ROUTINE"},
    )
    assert c1.status_code == 201, c1.text
    e1_id = c1.json()["id"]
    assert c1.json()["token_number"] == 1

    # Duplicate check-in for same appointment must be blocked
    dup = await client.post(
        "/api/v1/opd-queue/check-in",
        headers=_hdr(ctx["nurse_u"]),
        json={"appointment_id": str(appt1.id), "priority_level": "ROUTINE"},
    )
    assert dup.status_code == 409

    # Check-in #2 + priority escalation without clinical justification must fail 422
    c2 = await client.post(
        "/api/v1/opd-queue/check-in",
        headers=_hdr(ctx["nurse_u"]),
        json={"appointment_id": str(appt2.id), "priority_level": "ROUTINE"},
    )
    assert c2.status_code == 201
    e2_id = c2.json()["id"]

    bad_prio = await client.post(
        f"/api/v1/opd-queue/{e2_id}/priority",
        headers=_hdr(ctx["nurse_u"]),
        json={"priority_level": "URGENT", "priority_justification": "short"},
    )
    assert bad_prio.status_code == 422

    # Escalate #2 with clinical justification -> should be called BEFORE #1
    ok_prio = await client.post(
        f"/api/v1/opd-queue/{e2_id}/priority",
        headers=_hdr(ctx["doc1_u"]),
        json={
            "priority_level": "URGENT",
            "priority_justification": "Acute chest discomfort with elevated respiratory rate",
        },
    )
    assert ok_prio.status_code == 200

    nxt = await client.post(
        "/api/v1/opd-queue/call-next",
        headers=_hdr(ctx["doc1_u"]),
        json={"doctor_id": str(ctx["doc1"].id)},
    )
    assert nxt.status_code == 200
    assert nxt.json()["id"] == e2_id
    assert nxt.json()["status"] == "IN_CONSULTATION"

    comp = await client.post(f"/api/v1/opd-queue/{e2_id}/complete", headers=_hdr(ctx["doc1_u"]))
    assert comp.status_code == 200
    assert comp.json()["status"] == "COMPLETED"
    assert e1_id != e2_id

    # Cross-hospital isolation
    h2_list = await client.get(
        f"/api/v1/opd-queue?hospital_id={ctx['h1'].id}",
        headers=_hdr(ctx["h2_admin"]),
    )
    assert h2_list.status_code == 403


@pytest.mark.asyncio
async def test_central_procurement_grn_stock_integration_and_returns(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_ops_world(db_session)
    pharm = Pharmacy(
        id=uuid.uuid4(),
        name="Central Hospital Pharmacy",
        registration_number=f"PH-{uuid.uuid4().hex[:6]}",
        email=ctx["h1_admin"].email,
        verification_status="VERIFIED",
    )
    med = Medicine(id=uuid.uuid4(), name="Ceftriaxone 1g IV", generic_name="Ceftriaxone", prescription_required=True)
    db_session.add_all([pharm, med])
    await db_session.flush()
    db_session.add(
        AuditLog(
            user_id=ctx["h1_admin"].id,
            action="PHARMACY_OWNER_ASSIGNED",
            entity_type="pharmacy",
            entity_id=str(pharm.id),
            log_metadata={"owner_user_id": str(ctx["h1_admin"].id)},
        )
    )
    await db_session.commit()

    v = await client.post(
        "/api/v1/procurement/vendors",
        headers=_hdr(ctx["h1_admin"]),
        json={"vendor_code": "VND-APEX", "name": "Apex Pharma Supplies"},
    )
    assert v.status_code == 201, v.text
    vendor_id = v.json()["id"]

    req = await client.post(
        "/api/v1/procurement/requisitions",
        headers=_hdr(ctx["nurse_u"]),
        json={
            "department_name": "Surgical ICU",
            "items": [
                {
                    "item_name": "Ceftriaxone 1g IV",
                    "item_type": "MEDICINE",
                    "medicine_id": str(med.id),
                    "quantity": 100,
                    "estimated_unit_cost": "45.00",
                },
                {
                    "item_name": "Sterile Surgical Gloves",
                    "item_type": "CONSUMABLE",
                    "quantity": 200,
                    "estimated_unit_cost": "15.00",
                },
            ],
        },
    )
    assert req.status_code == 201, req.text
    req_id = req.json()["id"]

    app_r = await client.post(
        f"/api/v1/procurement/requisitions/{req_id}/approve",
        headers=_hdr(ctx["h1_admin"]),
    )
    assert app_r.status_code == 200
    assert app_r.json()["status"] == "APPROVED"

    po = await client.post(
        "/api/v1/procurement/orders",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "vendor_id": vendor_id,
            "requisition_id": req_id,
            "items": [
                {
                    "item_name": "Ceftriaxone 1g IV",
                    "item_type": "MEDICINE",
                    "medicine_id": str(med.id),
                    "ordered_qty": 100,
                    "unit_price": "45.00",
                },
                {
                    "item_name": "Sterile Surgical Gloves",
                    "item_type": "CONSUMABLE",
                    "ordered_qty": 200,
                    "unit_price": "15.00",
                },
            ],
        },
    )
    assert po.status_code == 201, po.text
    po_data = po.json()
    po_id = po_data["id"]
    med_item_id = po_data["line_items"][0]["id"]
    cons_item_id = po_data["line_items"][1]["id"]

    # Partial GRN first (40 of 100 meds, 50 of 200 consumables with 5 damaged)
    grn1 = await client.post(
        f"/api/v1/procurement/orders/{po_id}/grn",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "pharmacy_id": str(pharm.id),
            "discrepancy_notes": "Batch 1 partial arrival; 5 glove boxes torn",
            "items": [
                {"po_item_id": med_item_id, "received_qty": 40, "damaged_or_short_qty": 0, "batch_number": "B101"},
                {"po_item_id": cons_item_id, "received_qty": 50, "damaged_or_short_qty": 5},
            ],
        },
    )
    assert grn1.status_code == 201, grn1.text
    assert grn1.json()["delivery_status"] == "DISCREPANCY"

    # Second GRN completing remaining quantities (60 meds, 150 consumables)
    grn2 = await client.post(
        f"/api/v1/procurement/orders/{po_id}/grn",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "pharmacy_id": str(pharm.id),
            "items": [
                {"po_item_id": med_item_id, "received_qty": 60, "damaged_or_short_qty": 0, "batch_number": "B102"},
                {"po_item_id": cons_item_id, "received_qty": 150, "damaged_or_short_qty": 0},
            ],
        },
    )
    assert grn2.status_code == 201, grn2.text
    assert grn2.json()["delivery_status"] == "COMPLETE"

    # Verify PharmacyInventory updated (100) AND HospitalStoreStock updated (200)
    pinv = await db_session.scalar(
        select(PharmacyInventory).where(
            PharmacyInventory.pharmacy_id == pharm.id,
            PharmacyInventory.medicine_id == med.id,
        )
    )
    assert pinv is not None and pinv.stock_quantity == 100

    store = await db_session.scalar(
        select(HospitalStoreStock).where(
            HospitalStoreStock.hospital_id == ctx["h1"].id,
            HospitalStoreStock.item_name == "Sterile Surgical Gloves",
        )
    )
    assert store is not None and store.quantity_on_hand == 200

    # Purchase Return for 20 gloves -> store stock drops to 180
    ret = await client.post(
        "/api/v1/procurement/returns",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "purchase_order_id": po_id,
            "reason": "Outer box moisture damage detected on secondary inspection",
            "items": [{"po_item_id": cons_item_id, "return_qty": 20}],
        },
    )
    assert ret.status_code == 201, ret.text
    await db_session.refresh(store)
    assert store.quantity_on_hand == 180


@pytest.mark.asyncio
async def test_hr_workforce_recruitment_and_decimal_attendance_payroll(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_ops_world(db_session)
    staff_id = str(ctx["nurse_staff"].id)

    # 1. Roster assignment
    ros = await client.post(
        "/api/v1/workforce/rosters",
        headers=_hdr(ctx["hr1_u"]),
        json={
            "staff_id": staff_id,
            "shift_date": "2026-12-01",
            "shift_type": "MORNING",
            "start_time": "08:00",
            "end_time": "16:00",
            "scheduled_hours": "8.00",
            "unit_or_ward": "OT Recovery",
        },
    )
    assert ros.status_code == 201, ros.text

    # 2. Employee records 10 PRESENT attendance days + 1 HALF_DAY = 10.50 attended days
    for day_num in range(1, 11):
        att = await client.post(
            "/api/v1/workforce/attendance",
            headers=_hdr(ctx["nurse_u"]),
            json={
                "attendance_date": f"2026-12-{day_num:02d}",
                "worked_hours": "8.00",
                "status": "PRESENT",
            },
        )
        assert att.status_code == 201, att.text

    half_att = await client.post(
        "/api/v1/workforce/attendance",
        headers=_hdr(ctx["nurse_u"]),
        json={"attendance_date": "2026-12-11", "worked_hours": "4.00", "status": "HALF_DAY"},
    )
    assert half_att.status_code == 201

    # 3. Employee applies for 2.50 days ANNUAL leave; HR approves
    lv = await client.post(
        "/api/v1/workforce/leaves",
        headers=_hdr(ctx["nurse_u"]),
        json={
            "leave_type": "ANNUAL",
            "start_date": "2026-12-15",
            "end_date": "2026-12-17",
            "total_days": "2.50",
            "reason": "Scheduled family leave",
        },
    )
    assert lv.status_code == 201, lv.text
    lv_id = lv.json()["id"]

    lv_dec = await client.post(
        f"/api/v1/workforce/leaves/{lv_id}/decide",
        headers=_hdr(ctx["hr1_u"]),
        json={"decision": "APPROVED", "reviewer_notes": "Coverage verified"},
    )
    assert lv_dec.status_code == 200

    # 4. Employee logs 4.00 overtime hours; HR authorizes (2.00 unapproved ignored)
    ot1 = await client.post(
        "/api/v1/workforce/overtime",
        headers=_hdr(ctx["nurse_u"]),
        json={"work_date": "2026-12-03", "hours": "4.00", "reason": "Emergency trauma extension"},
    )
    assert ot1.status_code == 201
    ot_auth = await client.post(
        f"/api/v1/workforce/overtime/{ot1.json()['id']}/authorize",
        headers=_hdr(ctx["hr1_u"]),
        json={"decision": "AUTHORIZED"},
    )
    assert ot_auth.status_code == 200

    await client.post(
        "/api/v1/workforce/overtime",
        headers=_hdr(ctx["nurse_u"]),
        json={"work_date": "2026-12-04", "hours": "2.00", "reason": "Pending unapproved OT"},
    )

    # 5. Recruitment posting -> HIRED creates HrStaffMember
    jp = await client.post(
        "/api/v1/workforce/recruitment/postings",
        headers=_hdr(ctx["hr1_u"]),
        json={"title": "Scrub Nurse", "department": "Surgery", "role_title": "OT Scrub Nurse", "openings_count": 2},
    )
    assert jp.status_code == 201
    cand = await client.post(
        "/api/v1/workforce/recruitment/applicants",
        headers=_hdr(ctx["hr1_u"]),
        json={"posting_id": jp.json()["id"], "full_name": "Kavya R", "email": "kavya.r@example.org"},
    )
    assert cand.status_code == 201
    hired = await client.post(
        f"/api/v1/workforce/recruitment/applicants/{cand.json()['id']}/stage",
        headers=_hdr(ctx["hr1_u"]),
        json={"stage": "HIRED", "employee_code": "NUR-NEW-01"},
    )
    assert hired.status_code == 200
    assert hired.json()["hired_staff_id"] is not None

    # 6. Configure salary structure: base=26000 over 26 days -> 1000/day; 10.5+2.5=13 payable days => 13000.00
    # + allowance 2000.00 + OT (4.00 * 500 = 2000.00) = Gross 17000.00 - Deduction 500.00 = Net 16500.00
    sal = await client.post(
        "/api/v1/workforce/payroll/salary-structures",
        headers=_hdr(ctx["hr1_u"]),
        json={
            "staff_id": staff_id,
            "currency": "INR",
            "base_monthly_salary": "26000.00",
            "allowances": {"HRA": "2000.00"},
            "deductions": {"StaffCanteen": "500.00"},
            "overtime_hourly_rate": "500.00",
            "working_days_basis": 26,
            "effective_from": "2026-01-01",
        },
    )
    assert sal.status_code == 201, sal.text
    assert "not auto-computed" in sal.json()["tax_jurisdiction_note"]

    run = await client.post(
        "/api/v1/workforce/payroll/runs",
        headers=_hdr(ctx["hr1_u"]),
        json={"period_year": 2026, "period_month": 12},
    )
    assert run.status_code == 201, run.text
    run_id = run.json()["id"]
    assert Decimal(run.json()["total_gross"]) == Decimal("17000.00")
    assert Decimal(run.json()["total_net"]) == Decimal("16500.00")

    # Duplicate payroll run for same hospital+year+month must fail 409
    dup_run = await client.post(
        "/api/v1/workforce/payroll/runs",
        headers=_hdr(ctx["hr1_u"]),
        json={"period_year": 2026, "period_month": 12},
    )
    assert dup_run.status_code == 409

    # Approve run -> payslips ISSUED
    app_run = await client.post(f"/api/v1/workforce/payroll/runs/{run_id}/approve", headers=_hdr(ctx["hr1_u"]))
    assert app_run.status_code == 200
    assert app_run.json()["status"] == "APPROVED"

    # Nurse views own payslip; other employee blocked with 403
    my_slips = await client.get("/api/v1/workforce/payroll/payslips?self_only=true", headers=_hdr(ctx["nurse_u"]))
    assert my_slips.status_code == 200
    assert len(my_slips.json()) == 1
    slip_id = my_slips.json()[0]["id"]
    assert Decimal(my_slips.json()[0]["net_pay"]) == Decimal("16500.00")

    other_try = await client.get(f"/api/v1/workforce/payroll/payslips/{slip_id}", headers=_hdr(ctx["other_emp_u"]))
    assert other_try.status_code == 403


@pytest.mark.asyncio
async def test_insurance_denial_appeal_document_link_and_analytics(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_ops_world(db_session)
    agent1 = await _mk_user(db_session, Role.INSURANCE_AGENT, "p20_ins1@medinexus.org", "Insurer Agent 1")
    agent2 = await _mk_user(db_session, Role.INSURANCE_AGENT, "p20_ins2@medinexus.org", "Insurer Agent 2")
    prov1 = InsuranceProvider(id=uuid.uuid4(), owner_user_id=agent1.id, name="Star Health", verification_status="VERIFIED")
    prov2 = InsuranceProvider(id=uuid.uuid4(), owner_user_id=agent2.id, name="Other Payer", verification_status="VERIFIED")
    db_session.add_all([prov1, prov2])
    await db_session.flush()

    pol = InsurancePolicy(
        id=uuid.uuid4(),
        patient_id=ctx["pat1"].id,
        provider_id=prov1.id,
        policy_number_reference="POL-9901",
        policy_type="INPATIENT",
        start_date=date(2026, 1, 1),
    )
    db_session.add(pol)
    await db_session.flush()

    claim = InsuranceClaim(
        id=uuid.uuid4(),
        patient_id=ctx["pat1"].id,
        policy_id=pol.id,
        hospital_id=ctx["h1"].id,
        claim_reference="CLM-P20-001",
        claim_type="CASHLESS",
        service_date=date(2026, 12, 5),
        amount=Decimal("45000.00"),
        status="UNDER_REVIEW",
    )
    doc_pat1 = MedicalDocument(
        id=uuid.uuid4(),
        patient_id=ctx["pat1"].id,
        document_type="discharge_summary",
        file_name="discharge.pdf",
        file_url="vault://doc1",
        status="ACTIVE",
    )
    doc_pat2 = MedicalDocument(
        id=uuid.uuid4(),
        patient_id=ctx["pat2"].id,
        document_type="lab_report",
        file_name="other.pdf",
        file_url="vault://doc2",
        status="ACTIVE",
    )
    db_session.add_all([claim, doc_pat1, doc_pat2])
    await db_session.commit()

    # Agent 1 records denial
    den = await client.post(
        "/api/v1/denials",
        headers=_hdr(agent1),
        json={
            "claim_id": str(claim.id),
            "denial_category": "DOCUMENTATION_INCOMPLETE",
            "denial_code": "CO-16",
            "denial_reason": "Missing signed discharge summary",
            "denied_amount": "45000.00",
            "follow_up_deadline": (date.today() - timedelta(days=1)).isoformat(),
        },
    )
    assert den.status_code == 201, den.text
    denial_id = den.json()["id"]

    # Cross-insurer Agent 2 blocked 403
    cross_ins = await client.post(
        f"/api/v1/denials/{denial_id}/resolve",
        headers=_hdr(agent2),
        json={"resolution": "WRITTEN_OFF"},
    )
    assert cross_ins.status_code == 403

    # Hospital Admin H1 cannot attach Patient 2's document -> 403
    bad_doc = await client.post(
        f"/api/v1/denials/{denial_id}/appeal",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "appeal_justification": "Attaching discharge summary",
            "supporting_document_ids": [str(doc_pat2.id)],
            "resubmit_claim": True,
        },
    )
    assert bad_doc.status_code == 403

    # Attach Patient 1's valid document & resubmit
    resub = await client.post(
        f"/api/v1/denials/{denial_id}/appeal",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "appeal_justification": "Attached verified discharge summary PDF",
            "supporting_document_ids": [str(doc_pat1.id)],
            "resubmit_claim": True,
        },
    )
    assert resub.status_code == 200, resub.text
    assert resub.json()["status"] == "RESUBMITTED"
    assert resub.json()["resubmission_count"] == 1

    # Overturn denial -> recovered amount reflected in analytics
    ov = await client.post(
        f"/api/v1/denials/{denial_id}/resolve",
        headers=_hdr(agent1),
        json={"resolution": "OVERTURNED", "notes": "Verified documentation"},
    )
    assert ov.status_code == 200

    stats = await client.get("/api/v1/denials/analytics", headers=_hdr(ctx["h1_admin"]))
    assert stats.status_code == 200
    assert Decimal(stats.json()["recovered_amount"]) == Decimal("45000.00")
    assert stats.json()["overturned_count"] == 1


@pytest.mark.asyncio
async def test_disease_surveillance_deidentified_aggregates_and_rbac(
    client: AsyncClient, db_session: AsyncSession
):
    ctx = await _seed_ops_world(db_session)
    sys_admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "p20_sys@medinexus.org", "Sys Admin")

    # Patient blocked 403
    pat_blk = await client.get("/api/v1/surveillance/definitions", headers=_hdr(ctx["pat1_u"]))
    assert pat_blk.status_code == 403

    d = await client.post(
        "/api/v1/surveillance/definitions",
        headers=_hdr(sys_admin),
        json={
            "code": "SARI_RESP",
            "title": "Severe Acute Respiratory Infection",
            "clinical_criteria": "Fever >= 38C and cough with hospitalization within 10 days",
            "icd10_or_loinc_codes": ["J18.9", "U07.1"],
            "severity_tier": "NOTIFIABLE",
        },
    )
    assert d.status_code == 201, d.text
    def_id = d.json()["id"]

    # PII key rejection inside age_group_breakdown
    pii_bad = await client.post(
        "/api/v1/surveillance/aggregates",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "case_definition_id": def_id,
            "reporting_period_start": "2026-12-01",
            "reporting_period_end": "2026-12-07",
            "confirmed_case_count": 4,
            "suspected_case_count": 2,
            "hospitalized_count": 1,
            "age_group_breakdown": {"patient_name": 1},
        },
    )
    assert pii_bad.status_code == 422

    # Valid de-identified submission
    agg = await client.post(
        "/api/v1/surveillance/aggregates",
        headers=_hdr(ctx["h1_admin"]),
        json={
            "case_definition_id": def_id,
            "reporting_period_start": "2026-12-01",
            "reporting_period_end": "2026-12-07",
            "confirmed_case_count": 4,
            "suspected_case_count": 2,
            "hospitalized_count": 1,
            "age_group_breakdown": {"0_17": 1, "18_59": 2, "60_plus": 1},
        },
    )
    assert agg.status_code == 201, agg.text
    assert agg.json()["deidentification_status"] == "DEIDENTIFIED_AGGREGATE_ONLY"

    exp = await client.get("/api/v1/surveillance/export", headers=_hdr(ctx["h1_admin"]))
    assert exp.status_code == 200
    assert exp.json()["external_gateway_connected"] is False
    assert exp.json()["total_confirmed_cases"] == 4
