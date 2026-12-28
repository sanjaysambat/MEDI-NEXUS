"""MediNexus AI - Phase 18 P1 Workspace Integration & Security Regression Suite."""

from datetime import date, datetime, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.government import GovernmentScheme
from app.models.hospital import Hospital
from app.models.insurance import (
    InsurancePolicy,
    InsurancePreAuthorization,
    InsuranceProvider,
)
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine, Pharmacy
from app.models.user import Role, User


def _auth_header(user_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


# ---------------------------------------------------------------------------
# 1. Government Scheme Partial Update Preservation & Optimistic Locking
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_government_scheme_partial_update_preserves_omitted_fields(
    client: AsyncClient, db_session: AsyncSession
):
    admin_user = User(
        id=uuid.uuid4(),
        email=f"p18_gov_admin_{uuid.uuid4().hex[:8]}@medinexus.test",
        hashed_password=hash_password("AdminPass!123"),
        full_name="Phase18 Gov Admin",
        role=Role.SYSTEM_ADMIN,
        is_active=True,
        email_verified=True,
    )
    scheme = GovernmentScheme(
        id=uuid.uuid4(),
        name="Ayushman Bharat Baseline",
        description="Initial comprehensive description",
        eligibility="Low income households",
        benefits="Rs 5 Lakh secondary and tertiary cover",
        category="HEALTH_INSURANCE",
        target_group="BPL Families",
        state_or_region="National",
        official_reference_url="https://pmjay.gov.in",
        verification_status="VERIFIED",
        last_verified_at=datetime.now(timezone.utc).replace(tzinfo=None),
        eligibility_rules={"income": {"label": "Annual Income", "inputType": "number", "maximum": 500000}},
        required_documents=[{"name": "Ration Card", "officiallyRequired": True, "sourceReference": "https://pmjay.gov.in"}],
        application_guidance="Visit nearest empaneled kiosk",
        scheme_status="ACTIVE",
        active_status=True,
        version=1,
    )
    db_session.add_all([admin_user, scheme])
    await db_session.commit()

    headers = _auth_header(admin_user.id)

    # Partial PATCH changing ONLY description + expectedVersion
    patch_res = await client.patch(
        f"/api/v1/government/admin/schemes/{scheme.id}",
        headers=headers,
        json={
            "description": "Updated partial description without sending omitted fields",
            "expectedVersion": 1,
        },
    )
    assert patch_res.status_code == 200, patch_res.text
    body = patch_res.json().get("data") or patch_res.json()
    assert body["version"] == 2
    assert body["name"] == "Ayushman Bharat Baseline"
    assert body["description"] == "Updated partial description without sending omitted fields"
    assert body["eligibility"] == "Low income households"
    assert body["benefits"] == "Rs 5 Lakh secondary and tertiary cover"
    assert body["verificationStatus"] == "VERIFIED"
    assert "income" in (body["eligibilityRules"] or {})
    assert len(body["requiredDocuments"]) == 1

    # Stale expectedVersion=1 must return 409 Conflict
    stale_res = await client.patch(
        f"/api/v1/government/admin/schemes/{scheme.id}",
        headers=headers,
        json={"description": "Stale overwrite", "expectedVersion": 1},
    )
    assert stale_res.status_code == 409


# ---------------------------------------------------------------------------
# 2. Insurance Pre-Authorization Draft Submit & Cancel Lifecycle
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_preauthorization_draft_submit_and_cancel_lifecycle(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    other_patient_user = User(
        id=uuid.uuid4(),
        email=f"p18_other_pat_{uuid.uuid4().hex[:8]}@medinexus.test",
        hashed_password=hash_password("PatPass!123"),
        full_name="Other Patient",
        role=Role.PATIENT,
        is_active=True,
        email_verified=True,
    )
    p_prof = PatientProfile(id=uuid.uuid4(), user_id=seed_patient["id"], gender="MALE")
    other_prof = PatientProfile(id=uuid.uuid4(), user_id=other_patient_user.id, gender="FEMALE")
    prov = InsuranceProvider(id=uuid.uuid4(), name="Star Care Insurance", verification_status="VERIFIED")
    hosp = Hospital(id=uuid.uuid4(), name="MediNexus General", city="Chennai", verification="VERIFIED")
    db_session.add_all([other_patient_user, p_prof, other_prof, prov, hosp])
    await db_session.flush()

    policy = InsurancePolicy(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        provider_id=prov.id,
        policy_number_reference="STAR-P18-001",
        policy_type="Comprehensive",
        start_date=date(2025, 1, 1),
        end_date=date(2027, 1, 1),
        status="ACTIVE",
    )
    pa_cancel = InsurancePreAuthorization(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        policy_id=policy.id,
        hospital_id=hosp.id,
        request_reference="PA-DRAFT-CANCEL",
        service_date=date(2026, 12, 28),
        amount=45000.0,
        status="DRAFT",
        description="Elective knee arthroscopy",
    )
    pa_submit = InsurancePreAuthorization(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        policy_id=policy.id,
        hospital_id=hosp.id,
        request_reference="PA-DRAFT-SUBMIT",
        service_date=date(2026, 12, 29),
        amount=62000.0,
        status="DRAFT",
        description="Laparoscopic cholecystectomy",
    )
    db_session.add_all([policy, pa_cancel, pa_submit])
    await db_session.commit()

    pat_headers = _auth_header(seed_patient["id"])
    other_headers = _auth_header(other_patient_user.id)

    # Other patient cannot cancel victim's preauth (IDOR blocked)
    idor_res = await client.post(
        f"/api/v1/insurance/preauthorizations/{pa_cancel.id}/cancel",
        headers=other_headers,
    )
    assert idor_res.status_code == 404

    # Owner cancels draft preauth cleanly
    cancel_res = await client.post(
        f"/api/v1/insurance/preauthorizations/{pa_cancel.id}/cancel",
        headers=pat_headers,
    )
    assert cancel_res.status_code == 200, cancel_res.text
    assert cancel_res.json()["status"] == "CANCELLED"

    # Submitting already-cancelled preauth fails with 409 Conflict
    sub_cancelled = await client.post(
        f"/api/v1/insurance/preauthorizations/{pa_cancel.id}/submit",
        headers=pat_headers,
    )
    assert sub_cancelled.status_code == 409

    # Owner submits valid draft preauth -> SUBMITTED; cancelling afterwards fails with 409
    sub_ok = await client.post(
        f"/api/v1/insurance/preauthorizations/{pa_submit.id}/submit",
        headers=pat_headers,
    )
    assert sub_ok.status_code == 200, sub_ok.text
    assert sub_ok.json()["status"] == "SUBMITTED"

    cancel_submitted = await client.post(
        f"/api/v1/insurance/preauthorizations/{pa_submit.id}/cancel",
        headers=pat_headers,
    )
    assert cancel_submitted.status_code == 409


# ---------------------------------------------------------------------------
# 3. Hospital Department/Service CRUD & Ownership + Pharmacy Stock/Ledger
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_hospital_dept_service_and_pharmacy_inventory_workflows(
    client: AsyncClient, db_session: AsyncSession
):
    h_admin = User(
        id=uuid.uuid4(),
        email=f"p18_hadmin_{uuid.uuid4().hex[:8]}@medinexus.test",
        hashed_password=hash_password("HospPass!123"),
        full_name="Hospital Owner",
        role=Role.HOSPITAL_ADMIN,
        is_active=True,
        email_verified=True,
    )
    other_h_admin = User(
        id=uuid.uuid4(),
        email=f"p18_other_hadmin_{uuid.uuid4().hex[:8]}@medinexus.test",
        hashed_password=hash_password("HospPass!123"),
        full_name="Foreign Hospital Admin",
        role=Role.HOSPITAL_ADMIN,
        is_active=True,
        email_verified=True,
    )
    pharm_admin = User(
        id=uuid.uuid4(),
        email=f"p18_pharm_{uuid.uuid4().hex[:8]}@medinexus.test",
        hashed_password=hash_password("PharmPass!123"),
        full_name="Pharmacy Owner",
        role=Role.PHARMACY_ADMIN,
        is_active=True,
        email_verified=True,
    )
    hosp = Hospital(
        id=uuid.uuid4(),
        admin_user_id=h_admin.id,
        name="City Care Hospital",
        city="Bengaluru",
        verification="VERIFIED",
    )
    pharm = Pharmacy(
        id=uuid.uuid4(),
        name="City Care Pharmacy",
        city="Bengaluru",
        email=pharm_admin.email,
        verification_status="VERIFIED",
    )
    med = Medicine(
        id=uuid.uuid4(),
        name="Paracetamol 500mg",
        generic_name="Acetaminophen",
        prescription_required=False,
    )
    db_session.add_all([h_admin, other_h_admin, pharm_admin, hosp, pharm, med])
    await db_session.flush()
    pharm_admin.pharmacy_id = pharm.id
    await db_session.commit()

    # Hospital Department Create -> Update -> Foreign Reject -> Delete
    h_headers = _auth_header(h_admin.id)
    other_h_headers = _auth_header(other_h_admin.id)

    dept_create = await client.post(
        f"/api/v1/hospitals/{hosp.id}/departments",
        headers=h_headers,
        json={"name": "Neurology", "description": "Brain & Spine", "is_active": True},
    )
    assert dept_create.status_code == 201, dept_create.text
    dept_id = dept_create.json()["data"]["id"]

    # Cross-hospital admin blocked
    foreign_patch = await client.patch(
        f"/api/v1/hospitals/{hosp.id}/departments/{dept_id}",
        headers=other_h_headers,
        json={"name": "Hijacked Dept"},
    )
    assert foreign_patch.status_code == 403

    dept_patch = await client.patch(
        f"/api/v1/hospitals/{hosp.id}/departments/{dept_id}",
        headers=h_headers,
        json={"name": "Clinical Neurology", "is_active": False},
    )
    assert dept_patch.status_code == 200
    assert dept_patch.json()["data"]["name"] == "Clinical Neurology"
    assert dept_patch.json()["data"]["isActive"] is False

    dept_del = await client.delete(
        f"/api/v1/hospitals/{hosp.id}/departments/{dept_id}",
        headers=h_headers,
    )
    assert dept_del.status_code == 204

    # Pharmacy Inventory Add -> Adjust -> Negative Stock Rejected -> Ledger Verified
    p_headers = _auth_header(pharm_admin.id)
    add_res = await client.post(
        f"/api/v1/pharmacy/{pharm.id}/inventory",
        headers=p_headers,
        json={
            "medicine_id": str(med.id),
            "quantity": 25,
            "price": 18.5,
            "batch_number": "LOT-P18-1",
            "reason": "Opening dispensary stock",
        },
    )
    assert add_res.status_code == 201, add_res.text
    inv_id = add_res.json()["id"]
    assert add_res.json()["stock_quantity"] == 25

    neg_res = await client.patch(
        f"/api/v1/pharmacy/{pharm.id}/inventory/{inv_id}",
        headers=p_headers,
        json={"quantity_delta": -50, "transaction_type": "CORRECTION", "reason": "Negative test"},
    )
    assert neg_res.status_code in (400, 409, 422)

    adj_res = await client.patch(
        f"/api/v1/pharmacy/{pharm.id}/inventory/{inv_id}",
        headers=p_headers,
        json={"quantity_delta": 10, "transaction_type": "RESTOCK", "reason": "Restocked 10 packs"},
    )
    assert adj_res.status_code == 200
    assert adj_res.json()["stock_quantity"] == 35

    ledger_res = await client.get(
        f"/api/v1/pharmacy/{pharm.id}/inventory/transactions?limit=20",
        headers=p_headers,
    )
    assert ledger_res.status_code == 200
    assert ledger_res.json()["total"] >= 2


# ---------------------------------------------------------------------------
# 4. Super Admin Facility Ownership Assignment, HR CRUD, Quality CRUD & Nurse RBAC
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_admin_assignment_hr_quality_crud_and_nurse_rbac(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    sys_admin = User(
        id=uuid.uuid4(),
        email=f"p18_sysadmin_{uuid.uuid4().hex[:8]}@medinexus.test",
        hashed_password=hash_password("SysAdmin!123"),
        full_name="Phase18 SysAdmin",
        role=Role.SYSTEM_ADMIN,
        is_active=True,
        email_verified=True,
    )
    hr_user = User(
        id=uuid.uuid4(),
        email=f"p18_hr_{uuid.uuid4().hex[:8]}@medinexus.test",
        hashed_password=hash_password("HrPass!123"),
        full_name="Phase18 HR",
        role=Role.HR_ADMIN,
        is_active=True,
        email_verified=True,
    )
    qual_user = User(
        id=uuid.uuid4(),
        email=f"p18_qual_{uuid.uuid4().hex[:8]}@medinexus.test",
        hashed_password=hash_password("QualPass!123"),
        full_name="Phase18 Quality",
        role=Role.QUALITY_ADMIN,
        is_active=True,
        email_verified=True,
    )
    nurse_user = User(
        id=uuid.uuid4(),
        email=f"p18_nurse_{uuid.uuid4().hex[:8]}@medinexus.test",
        hashed_password=hash_password("NursePass!123"),
        full_name="Phase18 Nurse",
        role=Role.NURSE,
        is_active=True,
        email_verified=True,
    )
    target_staff = User(
        id=uuid.uuid4(),
        email=f"p18_staff_{uuid.uuid4().hex[:8]}@medinexus.test",
        hashed_password=hash_password("StaffPass!123"),
        full_name="Target Hospital Staff",
        role=Role.HOSPITAL_ADMIN,
        is_active=True,
        email_verified=True,
    )
    hosp = Hospital(id=uuid.uuid4(), name="Apex Medical Center", city="Kochi", verification="VERIFIED")
    db_session.add_all([sys_admin, hr_user, qual_user, nurse_user, target_staff, hosp])
    await db_session.commit()

    sys_headers = _auth_header(sys_admin.id)
    hr_headers = _auth_header(hr_user.id)
    qual_headers = _auth_header(qual_user.id)
    nurse_headers = _auth_header(nurse_user.id)
    pat_headers = _auth_header(seed_patient["id"])

    # Super Admin assigns hospital ownership
    assign_res = await client.post(
        f"/api/v1/admin/users/{target_staff.id}/assignments",
        headers=sys_headers,
        json={"hospitalId": str(hosp.id), "department": "Operations", "roleTitle": "Facility Director"},
    )
    assert assign_res.status_code == 200, assign_res.text
    assert assign_res.json()["hospitalId"] == str(hosp.id)

    # HR Staff Create -> Update -> Delete (Patient blocked 403)
    hr_forbid = await client.get("/api/v1/hr/staff", headers=pat_headers)
    assert hr_forbid.status_code == 403

    hr_create = await client.post(
        "/api/v1/hr/staff",
        headers=hr_headers,
        json={
            "employeeCode": f"EMP-{uuid.uuid4().hex[:6].upper()}",
            "fullName": "Nurse Lakshmi",
            "email": f"lakshmi_{uuid.uuid4().hex[:6]}@medinexus.org",
            "roleTitle": "ICU Charge Nurse",
            "department": "Intensive Care",
            "verificationStatus": "PENDING",
        },
    )
    assert hr_create.status_code == 201, hr_create.text
    hr_id = hr_create.json()["id"]

    hr_patch = await client.patch(
        f"/api/v1/hr/staff/{hr_id}",
        headers=hr_headers,
        json={"verificationStatus": "VERIFIED"},
    )
    assert hr_patch.status_code == 200
    assert hr_patch.json()["verificationStatus"] == "VERIFIED"

    hr_del = await client.delete(f"/api/v1/hr/staff/{hr_id}", headers=hr_headers)
    assert hr_del.status_code == 204

    # Quality Indicators Create -> Update -> Delete
    ind_create = await client.post(
        "/api/v1/quality/indicators",
        headers=qual_headers,
        json={
            "name": "Medication Reconciliation Within 24h",
            "category": "MEDICATION_SAFETY",
            "currentValue": "96.5%",
            "benchmarkTarget": ">= 95%",
            "status": "MONITORED",
            "isMeasured": True,
        },
    )
    assert ind_create.status_code == 201, ind_create.text
    ind_id = ind_create.json()["id"]

    ind_patch = await client.patch(
        f"/api/v1/quality/indicators/{ind_id}",
        headers=qual_headers,
        json={"status": "MEETING_TARGET"},
    )
    assert ind_patch.status_code == 200
    assert ind_patch.json()["status"] == "MEETING_TARGET"

    ind_del = await client.delete(f"/api/v1/quality/indicators/{ind_id}", headers=qual_headers)
    assert ind_del.status_code == 204

    # Nurse RBAC boundary remains strictly intact (EHR timeline & Admin health metrics stay blocked)
    nurse_ehr = await client.get(f"/api/v1/ehr/timeline?patient_id={uuid.uuid4()}", headers=nurse_headers)
    assert nurse_ehr.status_code == 403

    # System Admin can retrieve /api/v1/metrics
    metrics_res = await client.get("/api/v1/metrics", headers=sys_headers)
    assert metrics_res.status_code == 200
    assert "requests_total" in metrics_res.json()
    assert "latency_summary_ms" in metrics_res.json()
