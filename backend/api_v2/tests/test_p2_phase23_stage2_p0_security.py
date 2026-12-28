"""Phase 23 Stage 2 - Targeted P0 Backend Security, RBAC & Cross-Tenant Isolation Tests.

Covers:
1. P0-1: Inpatient PHI Leak (`GET /wards`, `/wards/{id}`, `/beds`, `/beds/{id}`, `/occupancy`) blocked for PATIENT.
2. P0-2: Clinical Quality tenant isolation (`QualityCorrectiveAction`, `QualityIndicatorRecord`) across bound/unbound/foreign hospitals.
3. P0-3: Analytics RBAC (`GET /analytics/summary` denies non-admin aggregate leaks; `GET /analytics/audit` scopes HR_ADMIN / QUALITY_ADMIN).
4. P0-4: IAM Governance `IntegrityError -> 409` handling for pre-0018 primary role constraint.
5. P0-6: Employee self-service portal (`GET/POST /api/v1/employee/me/*`) blocks PATIENT (403) and allows staff.
6. P0-7: Nurse shift appointments (`GET /api/v1/appointments/nurse/shift`), check-in, patients directory/profile, and prescriptions across NURSE/DOCTOR/HOSPITAL_ADMIN/SYSTEM_ADMIN/PATIENT.
7. P0-8: Cross-tenant mutations in procurement GRN (`HOSPITAL_ADMIN` cross-pharmacy 403), laboratory catalog (`create_lab_test` cross-lab 403), and `ClinicalAccessService.enforce_facility_scope` for DOCTOR.
"""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi import HTTPException
from httpx import AsyncClient
import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.hr_quality import HrStaffMember
from app.models.inpatient import Bed, BedStatus, BedType, Ward, WardType
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine, Pharmacy
from app.models.prescription import Prescription, PrescriptionStatus
from app.models.user import Role, User
from app.schemas.enterprise_iam import AdminUserCreate, AdminUserUpdate
from app.services.clinical_access import ClinicalAccessHelper
from app.services.enterprise_iam import AdminUserGovernanceService


def _hdr(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def _mk_user(db: AsyncSession, role: Role, prefix: str, name: str) -> User:
    user = User(
        id=uuid.uuid4(),
        email=f"{prefix}_{uuid.uuid4().hex[:8]}@medinexus.org",
        hashed_password=hash_password("P23SecurityPass!99"),
        full_name=name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _mk_hospital(db: AsyncSession, name: str, admin_user: User | None = None) -> Hospital:
    hosp = Hospital(
        id=uuid.uuid4(),
        name=name,
        type=HospitalType.PRIVATE,
        admin_user_id=admin_user.id if admin_user else None,
        emergency=True,
        verification="VERIFIED",
    )
    db.add(hosp)
    await db.commit()
    await db.refresh(hosp)
    return hosp


async def _bind_staff(db: AsyncSession, user: User, hospital: Hospital, role_title: str) -> HrStaffMember:
    staff = HrStaffMember(
        hospital_id=hospital.id,
        user_id=user.id,
        employee_code=f"EMP-{uuid.uuid4().hex[:8]}",
        full_name=user.full_name,
        email=user.email,
        role_title=role_title,
        department="Clinical Operations",
        employment_status="ACTIVE",
        verification_status="VERIFIED",
    )
    db.add(staff)
    await db.commit()
    await db.refresh(staff)
    return staff


@pytest.mark.asyncio
async def test_p0_1_inpatient_wards_beds_occupancy_block_patients(
    client: AsyncClient, db_session: AsyncSession
):
    admin_a = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "p01_ha", "Hospital Admin A")
    admin_b = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "p01_hb", "Hospital Admin B")
    hosp_a = await _mk_hospital(db_session, "Inpatient Hosp A", admin_a)
    _hosp_b = await _mk_hospital(db_session, "Inpatient Hosp B", admin_b)

    ward = Ward(
        id=uuid.uuid4(),
        hospital_id=hosp_a.id,
        name="ICU Ward A",
        ward_type=WardType.ICU,
        capacity=10,
        is_active=True,
    )
    db_session.add(ward)
    await db_session.flush()
    bed = Bed(
        id=uuid.uuid4(),
        ward_id=ward.id,
        hospital_id=hosp_a.id,
        bed_number="ICU-01",
        bed_type=BedType.ICU,
        status=BedStatus.AVAILABLE,
        is_active=True,
    )
    db_session.add(bed)
    await db_session.commit()

    pat_u = await _mk_user(db_session, Role.PATIENT, "p01_pat", "Patient Viewer")
    nurse_a = await _mk_user(db_session, Role.NURSE, "p01_na", "Nurse A")
    await _bind_staff(db_session, nurse_a, hosp_a, "ICU Nurse")

    # PATIENT strictly denied on all hospital-wide ward/bed/occupancy endpoints
    for path in (
        f"/api/v1/inpatient/wards?hospital_id={hosp_a.id}",
        f"/api/v1/inpatient/wards/{ward.id}",
        f"/api/v1/inpatient/beds?hospital_id={hosp_a.id}",
        f"/api/v1/inpatient/beds/{bed.id}",
        f"/api/v1/inpatient/occupancy?hospital_id={hosp_a.id}",
    ):
        res = await client.get(path, headers=_hdr(pat_u))
        assert res.status_code == 403, f"Expected 403 for PATIENT on {path}, got {res.status_code}"

    # Facility-bound nurse succeeds on own facility and fails on foreign hospital
    assert (await client.get(f"/api/v1/inpatient/wards?hospital_id={hosp_a.id}", headers=_hdr(nurse_a))).status_code == 200
    assert (await client.get(f"/api/v1/inpatient/occupancy?hospital_id={hosp_a.id}", headers=_hdr(nurse_a))).status_code == 200
    assert (await client.get(f"/api/v1/inpatient/wards?hospital_id={_hosp_b.id}", headers=_hdr(nurse_a))).status_code == 403


@pytest.mark.asyncio
async def test_p0_2_clinical_quality_capa_and_indicator_tenant_isolation(
    client: AsyncClient, db_session: AsyncSession
):
    qa_u = await _mk_user(db_session, Role.QUALITY_ADMIN, "p02_qa", "Quality A")
    qb_u = await _mk_user(db_session, Role.QUALITY_ADMIN, "p02_qb", "Quality B")
    qu1_u = await _mk_user(db_session, Role.QUALITY_ADMIN, "p02_qu1", "Quality Unbound 1")
    qu2_u = await _mk_user(db_session, Role.QUALITY_ADMIN, "p02_qu2", "Quality Unbound 2")

    hosp_a = await _mk_hospital(db_session, "Quality Hosp A")
    hosp_b = await _mk_hospital(db_session, "Quality Hosp B")
    await _bind_staff(db_session, qa_u, hosp_a, "Quality Director A")
    await _bind_staff(db_session, qb_u, hosp_b, "Quality Director B")

    # Audit in Hospital A and Audit in Hospital B
    audit_b = await client.post(
        "/api/v1/quality/audits",
        headers=_hdr(qb_u),
        json={
            "title": "Hosp B Audit",
            "category": "SAFETY",
            "department": "ICU",
            "auditDate": "2026-12-20",
            "status": "OPEN",
            "findingsSummary": "Facility B baseline audit",
        },
    )
    assert audit_b.status_code == 201, audit_b.text
    audit_b_id = audit_b.json()["id"]

    # Bound A cannot create CAPA targeting Hospital B or linked to Hospital B's audit
    for bad_payload in (
        {
            "hospitalId": str(hosp_b.id),
            "title": "Cross Hospital CAPA",
            "ownerName": "Quality A",
            "dueDate": "2027-01-15",
        },
        {
            "auditId": audit_b_id,
            "title": "Linked Foreign Audit CAPA",
            "ownerName": "Quality A",
            "dueDate": "2027-01-15",
        },
    ):
        res = await client.post("/api/v1/quality/corrective-actions", headers=_hdr(qa_u), json=bad_payload)
        assert res.status_code == 403, res.text

    # Unbound creator creates unbound CAPA + Indicator
    capa_u = await client.post(
        "/api/v1/quality/corrective-actions",
        headers=_hdr(qu1_u),
        json={"title": "Unbound CAPA", "ownerName": "Unbound 1", "dueDate": "2027-02-01"},
    )
    assert capa_u.status_code == 201, capa_u.text
    capa_u_id = capa_u.json()["id"]

    # Bound A creates A-scoped CAPA + Indicator
    capa_a = await client.post(
        "/api/v1/quality/corrective-actions",
        headers=_hdr(qa_u),
        json={"title": "Hosp A CAPA", "ownerName": "Quality A", "dueDate": "2027-02-01"},
    )
    assert capa_a.status_code == 201, capa_a.text
    capa_a_id = capa_a.json()["id"]
    assert capa_a.json()["hospitalId"] == str(hosp_a.id)

    ind_a = await client.post(
        "/api/v1/quality/indicators",
        headers=_hdr(qa_u),
        json={"name": "Hand Hygiene Rate", "category": "IPC", "benchmarkTarget": "95%"},
    )
    assert ind_a.status_code == 201, ind_a.text
    ind_a_id = ind_a.json()["id"]
    assert ind_a.json()["hospitalId"] == str(hosp_a.id)

    # Bound A must NEVER access unbound CAPA (fail closed when hospital_id is None),
    # Unbound 2 must NEVER access Unbound 1's CAPA or Bound A's CAPA,
    # Bound B must NEVER access Bound A's CAPA/Indicator
    assert (await client.patch(f"/api/v1/quality/corrective-actions/{capa_u_id}", headers=_hdr(qa_u), json={"status": "IN_PROGRESS"})).status_code == 403
    assert (await client.delete(f"/api/v1/quality/corrective-actions/{capa_u_id}", headers=_hdr(qu2_u))).status_code == 403
    assert (await client.patch(f"/api/v1/quality/corrective-actions/{capa_a_id}", headers=_hdr(qu2_u), json={"status": "IN_PROGRESS"})).status_code == 403
    assert (await client.delete(f"/api/v1/quality/corrective-actions/{capa_a_id}", headers=_hdr(qb_u))).status_code == 403
    assert (await client.patch(f"/api/v1/quality/indicators/{ind_a_id}", headers=_hdr(qb_u), json={"currentValue": "80%"})).status_code == 403
    assert (await client.delete(f"/api/v1/quality/indicators/{ind_a_id}", headers=_hdr(qb_u))).status_code == 403

    # Lists filter strictly per tenant
    b_list = await client.get("/api/v1/quality/corrective-actions", headers=_hdr(qb_u))
    assert b_list.status_code == 200 and b_list.json()["items"] == []
    b_inds = await client.get("/api/v1/quality/indicators", headers=_hdr(qb_u))
    assert b_inds.status_code == 200 and b_inds.json()["items"] == []
    a_list = await client.get("/api/v1/quality/corrective-actions", headers=_hdr(qa_u))
    assert [i["id"] for i in a_list.json()["items"]] == [capa_a_id]


@pytest.mark.asyncio
async def test_p0_3_analytics_rbac_blocks_global_summary_leak_and_scopes_audit_logs(
    client: AsyncClient, db_session: AsyncSession
):
    sys_admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "p03_sys", "Sys Admin")
    hosp_a = await _mk_hospital(db_session, "Analytics Hosp A")
    hosp_b = await _mk_hospital(db_session, "Analytics Hosp B")

    hr_a = await _mk_user(db_session, Role.HR_ADMIN, "p03_hra", "HR Admin A")
    qual_a = await _mk_user(db_session, Role.QUALITY_ADMIN, "p03_quala", "Quality Admin A")
    qual_unbound = await _mk_user(db_session, Role.QUALITY_ADMIN, "p03_qu", "Quality Unbound")
    await _bind_staff(db_session, hr_a, hosp_a, "HR Director")
    await _bind_staff(db_session, qual_a, hosp_a, "Quality Lead")

    # Non-admin domain roles must NEVER fall through to global SYSTEM_ADMIN summary
    for denied_role in (
        Role.LAB_ADMIN,
        Role.PHARMACY_ADMIN,
        Role.INSURANCE_AGENT,
        Role.NURSE,
        Role.PARAMEDIC,
        Role.RADIOLOGIST,
    ):
        usr = await _mk_user(db_session, denied_role, f"p03_{denied_role.value.lower()}", denied_role.value)
        res = await client.get("/api/v1/analytics/summary", headers=_hdr(usr))
        assert res.status_code == 403, f"Expected 403 for {denied_role.value} on /analytics/summary, got {res.status_code}"

    # SYSTEM_ADMIN receives platform-wide summary
    sys_res = await client.get("/api/v1/analytics/summary", headers=_hdr(sys_admin))
    assert sys_res.status_code == 200 and sys_res.json().get("system_summary") is not None

    # Bound HR_ADMIN & QUALITY_ADMIN receive hospital-scoped summary; unbound gets facility_found: False
    hr_sum = await client.get("/api/v1/analytics/summary", headers=_hdr(hr_a))
    assert hr_sum.status_code == 200
    assert hr_sum.json()["hospital_summary"]["facility_id"] == str(hosp_a.id)
    assert hr_sum.json().get("system_summary") is None

    qu_sum = await client.get("/api/v1/analytics/summary", headers=_hdr(qual_unbound))
    assert qu_sum.status_code == 200
    assert qu_sum.json()["hospital_summary"]["facility_found"] is False

    # Seed AuditLogs spanning Hosp A (HR, Quality) and Hosp B (Quality)
    db_session.add_all([
        AuditLog(user_id=hr_a.id, action="HR_TEST_LOG", entity_type="hr_staff_record", entity_id=str(hosp_a.id)),
        AuditLog(user_id=qual_a.id, action="QA_TEST_LOG", entity_type="quality_corrective_action", entity_id=str(hosp_a.id)),
        AuditLog(user_id=sys_admin.id, action="FOREIGN_LOG", entity_type="quality_corrective_action", entity_id=str(hosp_b.id)),
    ])
    await db_session.commit()

    hr_audit = await client.get("/api/v1/analytics/audit", headers=_hdr(hr_a))
    assert hr_audit.status_code == 200
    assert all(item["entity_type"] == "hr_staff_record" for item in hr_audit.json()["items"])
    assert len(hr_audit.json()["items"]) == 1

    qa_audit = await client.get("/api/v1/analytics/audit", headers=_hdr(qual_a))
    assert qa_audit.status_code == 200
    assert all(item["entity_type"] == "quality_corrective_action" for item in qa_audit.json()["items"])
    assert len(qa_audit.json()["items"]) == 1

    assert (await client.get("/api/v1/analytics/audit", headers=_hdr(qual_unbound))).json()["items"] == []


@pytest.mark.asyncio
async def test_p0_4_admin_user_governance_pre0018_role_constraint_returns_409(
    db_session: AsyncSession, monkeypatch
):
    sys_admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "p04_sys", "Sys Admin")
    target = await _mk_user(db_session, Role.PATIENT, "p04_pat", "Target User")
    target_id = target.id
    svc = AdminUserGovernanceService(db_session)

    async def _raise_integrity(*args, **kwargs):
        raise IntegrityError("INSERT INTO users", {}, Exception("ck_users_role_valid"))

    monkeypatch.setattr(db_session, "flush", _raise_integrity)
    with pytest.raises(HTTPException) as create_exc:
        await svc.create_user(
            sys_admin,
            AdminUserCreate(
                email="nurse_pre0018@medinexus.org",
                password="StrongPassword!9",
                full_name="Nurse Account",
                role=Role.NURSE,
            ),
        )
    assert create_exc.value.status_code == 409
    assert "0018_expand_users_role_check" in create_exc.value.detail

    monkeypatch.undo()
    await db_session.refresh(sys_admin)
    monkeypatch.setattr(db_session, "commit", _raise_integrity)
    with pytest.raises(HTTPException) as upd_exc:
        await svc.update_user(sys_admin, target_id, AdminUserUpdate(role=Role.RADIOLOGIST))
    assert upd_exc.value.status_code == 409
    assert "0018_expand_users_role_check" in upd_exc.value.detail


@pytest.mark.asyncio
async def test_p0_6_employee_portal_blocks_patient_allows_clinical_staff(
    client: AsyncClient, db_session: AsyncSession
):
    pat_u = await _mk_user(db_session, Role.PATIENT, "p06_pat", "Patient Non-Employee")
    nurse_u = await _mk_user(db_session, Role.NURSE, "p06_nurse", "Nurse Staff")
    hosp_a = await _mk_hospital(db_session, "Employee Hosp A")
    await _bind_staff(db_session, nurse_u, hosp_a, "Registered Nurse")

    assert (await client.get("/api/v1/employee/me/profile", headers=_hdr(pat_u))).status_code == 403
    assert (await client.get("/api/v1/employee/me/requests", headers=_hdr(pat_u))).status_code == 403
    assert (
        await client.post(
            "/api/v1/employee/me/requests",
            headers=_hdr(pat_u),
            json={"requestType": "LEAVE", "subject": "Blocked", "details": "Patient should not submit employee leave"},
        )
    ).status_code == 403

    prof = await client.get("/api/v1/employee/me/profile", headers=_hdr(nurse_u))
    assert prof.status_code == 200
    assert prof.json()["email"] == nurse_u.email


@pytest.mark.asyncio
async def test_p0_7_nurse_shift_appointments_checkin_patients_and_prescriptions(
    client: AsyncClient, db_session: AsyncSession
):
    sys_admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "p07_sys", "Sys Admin")
    ha_u = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "p07_ha", "Admin A")
    hosp_a = await _mk_hospital(db_session, "Nurse Hosp A", ha_u)
    hosp_b = await _mk_hospital(db_session, "Nurse Hosp B")

    nurse_a = await _mk_user(db_session, Role.NURSE, "p07_na", "Nurse A")
    nurse_unbound = await _mk_user(db_session, Role.NURSE, "p07_nu", "Nurse Unbound")
    await _bind_staff(db_session, nurse_a, hosp_a, "Shift Nurse")

    doc_a_u = await _mk_user(db_session, Role.DOCTOR, "p07_da", "Dr. A")
    doc_b_u = await _mk_user(db_session, Role.DOCTOR, "p07_db", "Dr. B")
    doc_a = DoctorProfile(id=uuid.uuid4(), user_id=doc_a_u.id, hospital_id=hosp_a.id, specialty="Medicine", verification=VerificationStatus.VERIFIED)
    doc_b = DoctorProfile(id=uuid.uuid4(), user_id=doc_b_u.id, hospital_id=hosp_b.id, specialty="Medicine", verification=VerificationStatus.VERIFIED)

    pat_a_u = await _mk_user(db_session, Role.PATIENT, "p07_pa", "Patient A")
    pat_b_u = await _mk_user(db_session, Role.PATIENT, "p07_pb", "Patient B")
    pat_a = PatientProfile(id=uuid.uuid4(), user_id=pat_a_u.id, city="Chennai")
    pat_b = PatientProfile(id=uuid.uuid4(), user_id=pat_b_u.id, city="Madurai")
    db_session.add_all([doc_a, doc_b, pat_a, pat_b])
    await db_session.flush()

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    appt_a = Appointment(
        id=uuid.uuid4(),
        patient_user_id=pat_a_u.id,
        doctor_id=doc_a.id,
        start_time=now_utc + timedelta(hours=1),
        end_time=now_utc + timedelta(hours=1, minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION,
    )
    appt_b = Appointment(
        id=uuid.uuid4(),
        patient_user_id=pat_b_u.id,
        doctor_id=doc_b.id,
        start_time=now_utc + timedelta(hours=2),
        end_time=now_utc + timedelta(hours=2, minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION,
    )
    rx_a = Prescription(id=uuid.uuid4(), patient_id=pat_a.id, doctor_id=doc_a.id, status=PrescriptionStatus.ACTIVE.value)
    rx_b = Prescription(id=uuid.uuid4(), patient_id=pat_b.id, doctor_id=doc_b.id, status=PrescriptionStatus.ACTIVE.value)
    db_session.add_all([appt_a, appt_b, rx_a, rx_b])
    await db_session.commit()

    # /appointments/nurse/shift across roles
    na_shift = await client.get("/api/v1/appointments/nurse/shift", headers=_hdr(nurse_a))
    assert na_shift.status_code == 200
    assert [a["id"] for a in na_shift.json()["items"]] == [str(appt_a.id)]

    assert [a["id"] for a in (await client.get("/api/v1/appointments/nurse/shift", headers=_hdr(ha_u))).json()["items"]] == [str(appt_a.id)]
    assert [a["id"] for a in (await client.get("/api/v1/appointments/nurse/shift", headers=_hdr(doc_a_u))).json()["items"]] == [str(appt_a.id)]
    assert len((await client.get("/api/v1/appointments/nurse/shift", headers=_hdr(sys_admin))).json()["items"]) == 2
    assert (await client.get("/api/v1/appointments/nurse/shift", headers=_hdr(nurse_unbound))).json()["items"] == []
    assert (await client.get("/api/v1/appointments/nurse/shift", headers=_hdr(pat_a_u))).status_code == 403

    # Nurse check-in allowed in own facility, blocked in foreign facility
    chk_ok = await client.post(f"/api/v1/appointments/{appt_a.id}/check-in", headers=_hdr(nurse_a))
    assert chk_ok.status_code == 200 and chk_ok.json()["status"].upper() == "CHECKED_IN"
    assert (await client.post(f"/api/v1/appointments/{appt_b.id}/check-in", headers=_hdr(nurse_a))).status_code == 404

    # Patients list & profile by id: facility-scoped nurse allowed for pat_a, denied for pat_b
    p_list = await client.get("/api/v1/patients", headers=_hdr(nurse_a))
    assert p_list.status_code == 200
    assert [p["id"] for p in p_list.json()["items"]] == [str(pat_a.id)]
    assert (await client.get(f"/api/v1/patients/{pat_a.id}", headers=_hdr(nurse_a))).status_code == 200
    assert (await client.get(f"/api/v1/patients/{pat_b.id}", headers=_hdr(nurse_a))).status_code == 403
    assert (await client.get(f"/api/v1/patients/{pat_a.id}", headers=_hdr(nurse_unbound))).status_code == 403

    # Prescriptions read: facility-scoped nurse sees rx_a, denied rx_b; unbound nurse denied 403
    rx_list = await client.get("/api/v1/prescriptions", headers=_hdr(nurse_a))
    assert rx_list.status_code == 200
    assert [r["id"] for r in rx_list.json()["items"]] == [str(rx_a.id)]
    assert (await client.get(f"/api/v1/prescriptions/{rx_a.id}", headers=_hdr(nurse_a))).status_code == 200
    assert (await client.get(f"/api/v1/prescriptions/{rx_b.id}", headers=_hdr(nurse_a))).status_code == 404
    assert (await client.get("/api/v1/prescriptions", headers=_hdr(nurse_unbound))).status_code == 403


@pytest.mark.asyncio
async def test_p0_8_cross_tenant_procurement_grn_lab_tests_and_doctor_scope(
    client: AsyncClient, db_session: AsyncSession
):
    sys_admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "p08_sys", "Sys Admin")
    ha_u = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "p08_ha", "Hospital Admin A")
    hosp_a = await _mk_hospital(db_session, "Proc Hosp A", ha_u)
    hosp_b = await _mk_hospital(db_session, "Proc Hosp B")

    pharm_b = Pharmacy(
        id=uuid.uuid4(),
        name="External Pharmacy B",
        registration_number=f"PHB-{uuid.uuid4().hex[:6]}",
        email="other_owner@external.org",
        verification_status="VERIFIED",
    )
    med = Medicine(id=uuid.uuid4(), name="Paracetamol 500mg", prescription_required=False)
    db_session.add_all([pharm_b, med])
    await db_session.commit()

    # Hospital A creates Vendor & PO, then tries GRN targeting external Pharmacy B -> must 403
    vnd = await client.post("/api/v1/procurement/vendors", headers=_hdr(ha_u), json={"vendor_code": "VND-P08", "name": "MedVendor"})
    assert vnd.status_code == 201
    po = await client.post(
        "/api/v1/procurement/orders",
        headers=_hdr(ha_u),
        json={
            "vendor_id": vnd.json()["id"],
            "items": [{"item_name": "Paracetamol 500mg", "item_type": "MEDICINE", "medicine_id": str(med.id), "ordered_qty": 10, "unit_price": "5.00"}],
        },
    )
    assert po.status_code == 201
    po_item_id = po.json()["line_items"][0]["id"]
    bad_grn = await client.post(
        f"/api/v1/procurement/orders/{po.json()['id']}/grn",
        headers=_hdr(ha_u),
        json={"pharmacy_id": str(pharm_b.id), "items": [{"po_item_id": po_item_id, "received_qty": 5}]},
    )
    assert bad_grn.status_code == 403, bad_grn.text

    # Laboratory catalog cross-lab mutation protection
    lab_admin_a = await _mk_user(db_session, Role.LAB_ADMIN, "p08_la", "Lab Admin A")
    lab_admin_b = await _mk_user(db_session, Role.LAB_ADMIN, "p08_lb", "Lab Admin B")
    lab_res = await client.post("/api/v1/laboratories", headers=_hdr(lab_admin_a), json={"name": "Alpha Diagnostics", "city": "Chennai"})
    assert lab_res.status_code == 201
    lab_id = lab_res.json()["id"]

    assert (await client.post(f"/api/v1/laboratories/{lab_id}/tests", headers=_hdr(lab_admin_a), json={"name": "CBC", "code": "CBC01", "price": 250.0})).status_code == 201
    assert (await client.post(f"/api/v1/laboratories/{lab_id}/tests", headers=_hdr(lab_admin_b), json={"name": "LFT", "code": "LFT01", "price": 500.0})).status_code == 403
    assert (await client.post(f"/api/v1/laboratories/{lab_id}/tests", headers=_hdr(sys_admin), json={"name": "Sys Test", "code": "SYS01", "price": 100.0})).status_code == 201

    # ClinicalAccessService.enforce_facility_scope DOCTOR check
    doc_u = await _mk_user(db_session, Role.DOCTOR, "p08_doc", "Dr. Bound")
    doc_unb_u = await _mk_user(db_session, Role.DOCTOR, "p08_docu", "Dr. Unbound")
    db_session.add_all([
        DoctorProfile(id=uuid.uuid4(), user_id=doc_u.id, hospital_id=hosp_a.id, specialty="General", verification=VerificationStatus.VERIFIED),
        DoctorProfile(id=uuid.uuid4(), user_id=doc_unb_u.id, hospital_id=None, specialty="General", verification=VerificationStatus.VERIFIED),
    ])
    await db_session.commit()

    ca = ClinicalAccessHelper(db_session)
    await ca.enforce_facility_scope(doc_u, hospital_id=hosp_a.id, require_for_non_global=True)
    with pytest.raises(HTTPException) as cross_doc_exc:
        await ca.enforce_facility_scope(doc_u, hospital_id=hosp_b.id, require_for_non_global=True)
    assert cross_doc_exc.value.status_code == 403
    with pytest.raises(HTTPException) as unbound_doc_exc:
        await ca.enforce_facility_scope(doc_unb_u, hospital_id=hosp_a.id, require_for_non_global=True)
    assert unbound_doc_exc.value.status_code == 403
