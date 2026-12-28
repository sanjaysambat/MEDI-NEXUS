"""MediNexus AI - Phase 3 Enterprise IAM CRUD, RBAC, IDOR & AuditLog Tests.

Covers complete CRUD + search + filter + pagination + RBAC + IDOR + AuditLog for:
1. HR Admin (/api/v1/hr/staff)
2. Employee Self-Service (/api/v1/employee/me/*)
3. Clinical Quality (/api/v1/quality/audits, /corrective-actions, /indicators)
4. Super Admin Users Governance (/api/v1/admin/users)
"""

import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.audit import AuditLog
from app.models.user import Role, User


def _headers(user: User) -> dict[str, str]:
    token = create_access_token(user.id, {"role": user.role.value, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


async def _mk_user(db: AsyncSession, role: Role, email: str, name: str) -> User:
    u = User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password("EnterprisePass123!"),
        full_name=name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


@pytest.mark.asyncio
async def test_01_hr_staff_full_crud_search_rbac_audit(client: AsyncClient, db_session: AsyncSession):
    hr_user = await _mk_user(db_session, Role.HR_ADMIN, "hr_adm@medinexus.org", "HR Director")
    pat_user = await _mk_user(db_session, Role.PATIENT, "pat_hr@medinexus.org", "Unauthorized Patient")

    # Non-HR role blocked with 403
    assert (await client.get("/api/v1/hr/staff", headers=_headers(pat_user))).status_code == 403

    # CREATE
    res_c = await client.post(
        "/api/v1/hr/staff",
        headers=_headers(hr_user),
        json={
            "employeeCode": "EMP-1001",
            "fullName": "Dr. Elena Rostova",
            "email": "elena.rostova@medinexus.org",
            "roleTitle": "Senior Cardiologist",
            "department": "Cardiology",
            "employmentStatus": "ACTIVE",
            "licenseNumber": "MED-99221",
            "verificationStatus": "VERIFIED",
        },
    )
    assert res_c.status_code == 201, res_c.text
    staff_id = res_c.json()["id"]

    # READ + search/filter/pagination
    res_list = await client.get(
        "/api/v1/hr/staff?search=Rostova&department=Cardiology&verification_status=VERIFIED&page=1&limit=10",
        headers=_headers(hr_user),
    )
    assert res_list.status_code == 200
    assert res_list.json()["meta"]["total"] == 1
    assert res_list.json()["items"][0]["employeeCode"] == "EMP-1001"

    # UPDATE
    res_u = await client.patch(
        f"/api/v1/hr/staff/{staff_id}",
        headers=_headers(hr_user),
        json={"employmentStatus": "ON_LEAVE"},
    )
    assert res_u.status_code == 200
    assert res_u.json()["employmentStatus"] == "ON_LEAVE"

    # DELETE
    assert (await client.delete(f"/api/v1/hr/staff/{staff_id}", headers=_headers(hr_user))).status_code == 204
    assert (await client.get(f"/api/v1/hr/staff/{staff_id}", headers=_headers(hr_user))).status_code == 404

    # AuditLog verification
    logs = (await db_session.execute(select(AuditLog).where(AuditLog.user_id == hr_user.id))).scalars().all()
    actions = {l.action for l in logs}
    assert {"HR_STAFF_CREATED", "HR_STAFF_UPDATED", "HR_STAFF_DELETED"}.issubset(actions)


@pytest.mark.asyncio
async def test_02_employee_self_service_strict_ownership_idor(client: AsyncClient, db_session: AsyncSession):
    emp_a = await _mk_user(db_session, Role.DOCTOR, "emp_a@medinexus.org", "Employee Alpha")
    emp_b = await _mk_user(db_session, Role.NURSE, "emp_b@medinexus.org", "Employee Beta")

    # Profile GET & PATCH strictly scoped to caller
    res_p = await client.patch(
        "/api/v1/employee/me/profile",
        headers=_headers(emp_a),
        json={"phone": "+1-555-7700"},
    )
    assert res_p.status_code == 200
    assert res_p.json()["phone"] == "+1-555-7700"

    # Create own HR request
    res_req = await client.post(
        "/api/v1/employee/me/requests",
        headers=_headers(emp_a),
        json={
            "requestType": "SHIFT_INQUIRY",
            "subject": "Night shift swap request",
            "description": "Requesting adjustment for Thursday night ICU coverage.",
            "priority": "NORMAL",
        },
    )
    assert res_req.status_code == 201
    req_id = res_req.json()["id"]

    # Emp B sees 0 of Emp A's requests and gets 403 on PATCH / DELETE
    list_b = await client.get("/api/v1/employee/me/requests", headers=_headers(emp_b))
    assert list_b.status_code == 200
    assert list_b.json()["meta"]["total"] == 0

    assert (
        await client.patch(
            f"/api/v1/employee/me/requests/{req_id}",
            headers=_headers(emp_b),
            json={"subject": "Hijack"},
        )
    ).status_code == 403
    assert (
        await client.delete(f"/api/v1/employee/me/requests/{req_id}", headers=_headers(emp_b))
    ).status_code == 403

    # Emp A can update & delete own request
    assert (
        await client.patch(
            f"/api/v1/employee/me/requests/{req_id}",
            headers=_headers(emp_a),
            json={"priority": "HIGH"},
        )
    ).status_code == 200
    assert (
        await client.delete(f"/api/v1/employee/me/requests/{req_id}", headers=_headers(emp_a))
    ).status_code == 204


@pytest.mark.asyncio
async def test_03_clinical_quality_audits_capa_indicators_crud(client: AsyncClient, db_session: AsyncSession):
    q_admin = await _mk_user(db_session, Role.QUALITY_ADMIN, "qual@medinexus.org", "Quality Officer")
    doc_user = await _mk_user(db_session, Role.DOCTOR, "doc_q@medinexus.org", "Non-Quality Doctor")

    assert (await client.get("/api/v1/quality/audits", headers=_headers(doc_user))).status_code == 403

    # Audit CRUD
    res_aud = await client.post(
        "/api/v1/quality/audits",
        headers=_headers(q_admin),
        json={
            "title": "Q4 ICU Medication Safety Review",
            "category": "Medication Safety",
            "department": "ICU",
            "auditDate": "2026-12-10",
            "findingsSummary": "Double verification documented across 100% of high-alert orders.",
            "correctiveActionRequired": False,
        },
    )
    assert res_aud.status_code == 201
    audit_id = res_aud.json()["id"]

    # CAPA CRUD
    res_capa = await client.post(
        "/api/v1/quality/corrective-actions",
        headers=_headers(q_admin),
        json={
            "auditId": audit_id,
            "title": "Calibrate bedside glucometers daily",
            "ownerName": "Charge Nurse ICU",
            "dueDate": "2026-12-31",
            "priority": "HIGH",
        },
    )
    assert res_capa.status_code == 201
    capa_id = res_capa.json()["id"]

    res_capa_u = await client.patch(
        f"/api/v1/quality/corrective-actions/{capa_id}",
        headers=_headers(q_admin),
        json={"status": "VERIFIED_CLOSED", "closureNotes": "QC log verified."},
    )
    assert res_capa_u.status_code == 200
    assert res_capa_u.json()["status"] == "VERIFIED_CLOSED"

    # Indicator CRUD
    res_ind = await client.post(
        "/api/v1/quality/indicators",
        headers=_headers(q_admin),
        json={
            "name": "Critical Lab Turnaround Under 45m",
            "category": "Diagnostics",
            "currentValue": "97.2%",
            "benchmarkTarget": ">= 95%",
            "status": "MEETING_TARGET",
        },
    )
    assert res_ind.status_code == 201
    ind_id = res_ind.json()["id"]

    assert (await client.delete(f"/api/v1/quality/indicators/{ind_id}", headers=_headers(q_admin))).status_code == 204
    assert (await client.delete(f"/api/v1/quality/corrective-actions/{capa_id}", headers=_headers(q_admin))).status_code == 204
    assert (await client.delete(f"/api/v1/quality/audits/{audit_id}", headers=_headers(q_admin))).status_code == 204


@pytest.mark.asyncio
async def test_04_super_admin_users_iam_crud_and_safety(client: AsyncClient, db_session: AsyncSession):
    sys_admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "sysadmin_iam@medinexus.org", "Super Admin")
    hosp_admin = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "non_sys@medinexus.org", "Hospital Admin")

    # Strictly SYSTEM_ADMIN only
    assert (await client.get("/api/v1/admin/users", headers=_headers(hosp_admin))).status_code == 403

    # Create new user via Super Admin IAM
    res_c = await client.post(
        "/api/v1/admin/users",
        headers=_headers(sys_admin),
        json={
            "email": "new.radiologist@medinexus.org",
            "password": "StrongRadPass1!",
            "fullName": "Dr. Rad Specialist",
            "role": "RADIOLOGIST",
        },
    )
    assert res_c.status_code == 201, res_c.text
    created = res_c.json()
    assert "hashed_password" not in created and "hashedPassword" not in created
    target_id = created["id"]

    # Update role & deactivate
    res_u = await client.patch(
        f"/api/v1/admin/users/{target_id}",
        headers=_headers(sys_admin),
        json={"isActive": False, "resetLockout": True},
    )
    assert res_u.status_code == 200
    assert res_u.json()["isActive"] is False

    # Self-deactivation prevented
    assert (
        await client.patch(
            f"/api/v1/admin/users/{sys_admin.id}",
            headers=_headers(sys_admin),
            json={"isActive": False},
        )
    ).status_code == 400

    # Soft-delete target
    assert (await client.delete(f"/api/v1/admin/users/{target_id}", headers=_headers(sys_admin))).status_code == 204
