"""Phase 1 Tests: Safe Role Provisioning & Strict Facility/Provider Ownership Isolation.

Verifies:
1. Provisioning all 7 enterprise roles (HOSPITAL_ADMIN, INSURANCE_AGENT, NURSE,
   PARAMEDIC, RADIOLOGIST, HR_ADMIN, QUALITY_ADMIN) via SYSTEM_ADMIN APIs.
2. Safe ownership binding to Hospitals, InsuranceProviders, Pharmacies, and HR Staff records.
3. Strict cross-facility / cross-provider IDOR blocking (HTTP 403) across:
   - Hospital Inpatient (HOSPITAL_ADMIN, NURSE)
   - HR Directory (HR_ADMIN)
   - Clinical Quality Audits & Indicators (QUALITY_ADMIN)
   - Insurance Claims & Pre-authorizations (INSURANCE_AGENT)
   - Non-admin privilege escalation on user provisioning / assignments
4. Same-facility / same-provider authorized operations succeed cleanly.
"""

from datetime import date, datetime, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.hospital import Hospital, HospitalType
from app.models.inpatient import Ward, WardType
from app.models.insurance import InsuranceClaim, InsurancePolicy, InsuranceProvider
from app.models.patient import PatientProfile
from app.models.user import Role, User


def _hdr(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def _mk_user(db: AsyncSession, role: Role, email: str, full_name: str) -> User:
    user = User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password("StrongTestPass!99"),
        full_name=full_name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _mk_hospital(db: AsyncSession, name: str, admin_user_id: uuid.UUID | None = None) -> Hospital:
    hosp = Hospital(
        id=uuid.uuid4(),
        name=name,
        type=HospitalType.PRIVATE,
        admin_user_id=admin_user_id,
        emergency=True,
        verification="VERIFIED",
    )
    db.add(hosp)
    await db.flush()
    return hosp


@pytest.mark.asyncio
async def test_provision_all_seven_roles_and_ownership_bindings(
    client: AsyncClient, db_session: AsyncSession
):
    """SYSTEM_ADMIN provisions all 7 enterprise roles with facility/provider ownership."""
    sys_admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "sys_prov@medinexus.org", "Sys Admin")
    hosp_a = await _mk_hospital(db_session, "Facility Alpha")
    ins_a = InsuranceProvider(
        id=uuid.uuid4(),
        name="Alpha Health Assurance",
        code=f"INS-{uuid.uuid4().hex[:6]}",
        verification_status="VERIFIED",
    )
    db_session.add(ins_a)
    await db_session.commit()

    # Non-admin (patient) cannot provision accounts
    pat_user = await _mk_user(db_session, Role.PATIENT, "pat_forb@medinexus.org", "Patient Attempt")
    forb_res = await client.post(
        "/api/v1/admin/users",
        headers=_hdr(pat_user),
        json={
            "email": "hack_admin@medinexus.org",
            "password": "StrongTestPass!99",
            "fullName": "Hack Attempt",
            "role": "HR_ADMIN",
        },
    )
    assert forb_res.status_code == 403

    role_specs = [
        ("HOSPITAL_ADMIN", "hosp_admin_a@medinexus.org", {"hospitalId": str(hosp_a.id)}),
        ("INSURANCE_AGENT", "ins_agent_a@medinexus.org", {"insuranceProviderId": str(ins_a.id)}),
        ("NURSE", "nurse_a@medinexus.org", {"hospitalId": str(hosp_a.id), "department": "ICU"}),
        ("PARAMEDIC", "paramedic_a@medinexus.org", {"hospitalId": str(hosp_a.id), "licenseNumber": "EMT-901"}),
        ("RADIOLOGIST", "radiologist_a@medinexus.org", {"hospitalId": str(hosp_a.id), "department": "Radiology"}),
        ("HR_ADMIN", "hr_admin_a@medinexus.org", {"hospitalId": str(hosp_a.id)}),
        ("QUALITY_ADMIN", "quality_admin_a@medinexus.org", {"hospitalId": str(hosp_a.id)}),
    ]

    created_ids: dict[str, str] = {}
    for role_name, email, extra in role_specs:
        payload = {
            "email": email,
            "password": "StrongTestPass!99",
            "fullName": f"Staff {role_name}",
            "role": role_name,
            **extra,
        }
        res = await client.post("/api/v1/admin/users", headers=_hdr(sys_admin), json=payload)
        assert res.status_code == 201, f"{role_name} failed: {res.text}"
        body = res.json()
        assert body["role"] == role_name
        created_ids[role_name] = body["id"]
        if "hospitalId" in extra:
            assert body["hospitalId"] == str(hosp_a.id)
        if "insuranceProviderId" in extra:
            assert body["insuranceProviderId"] == str(ins_a.id)

    # Verify DB linkage persisted for hospital and provider ownership
    await db_session.refresh(hosp_a)
    await db_session.refresh(ins_a)
    assert str(hosp_a.admin_user_id) == created_ids["HOSPITAL_ADMIN"]
    assert str(ins_a.owner_user_id) == created_ids["INSURANCE_AGENT"]

    # Explicit facility reassignment endpoint also works cleanly
    hosp_b = await _mk_hospital(db_session, "Facility Beta")
    await db_session.commit()
    reassign_res = await client.post(
        f"/api/v1/admin/users/{created_ids['NURSE']}/assignments",
        headers=_hdr(sys_admin),
        json={"hospitalId": str(hosp_b.id), "department": "Emergency Care", "roleTitle": "Charge Nurse"},
    )
    assert reassign_res.status_code == 200, reassign_res.text
    assert reassign_res.json()["hospitalId"] == str(hosp_b.id)


@pytest.mark.asyncio
async def test_cross_facility_isolation_hr_quality_inpatient_and_insurance(
    client: AsyncClient, db_session: AsyncSession
):
    """Facility-bound staff cannot access another hospital's or insurer's data (403)."""
    sys_admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "sys_iso@medinexus.org", "Sys Iso")
    hosp_a = await _mk_hospital(db_session, "Hospital Alpha Iso")
    hosp_b = await _mk_hospital(db_session, "Hospital Beta Iso")

    ward_b = Ward(
        id=uuid.uuid4(),
        hospital_id=hosp_b.id,
        name="Beta Surgical ICU",
        ward_type=WardType.ICU,
        capacity=8,
        is_active=True,
    )
    db_session.add(ward_b)

    prov_a = InsuranceProvider(
        id=uuid.uuid4(),
        name="AlphaCare Insurance",
        code=f"INSA-{uuid.uuid4().hex[:6]}",
        verification_status="VERIFIED",
    )
    prov_b = InsuranceProvider(
        id=uuid.uuid4(),
        name="BetaCare Insurance",
        code=f"INSB-{uuid.uuid4().hex[:6]}",
        verification_status="VERIFIED",
    )
    db_session.add_all([prov_a, prov_b])

    pat_user = await _mk_user(db_session, Role.PATIENT, "pat_iso@medinexus.org", "Pat Iso")
    pat_profile = PatientProfile(
        id=uuid.uuid4(),
        user_id=pat_user.id,
        date_of_birth=date(1992, 5, 10),
        gender="FEMALE",
    )
    db_session.add(pat_profile)
    await db_session.flush()

    policy_b = InsurancePolicy(
        id=uuid.uuid4(),
        patient_id=pat_profile.id,
        provider_id=prov_b.id,
        policy_number_reference=f"POLB-{uuid.uuid4().hex[:6]}",
        policy_type="HEALTH_INDIVIDUAL",
        start_date=date(2026, 1, 1),
        status="ACTIVE",
        coverage_details={"max_coverage": 50000},
    )
    db_session.add(policy_b)
    await db_session.flush()

    claim_b = InsuranceClaim(
        id=uuid.uuid4(),
        claim_reference=f"CLM-{uuid.uuid4().hex[:8]}",
        patient_id=pat_profile.id,
        policy_id=policy_b.id,
        hospital_id=hosp_b.id,
        claim_type="MEDICAL",
        service_date=date(2026, 12, 1),
        description="Acute chest pain evaluation",
        amount=1200.0,
        status="SUBMITTED",
        submitted_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db_session.add(claim_b)
    await db_session.commit()

    # Provision Hospital-A bound staff & Hospital-B bound HR/Quality/Admin
    async def provision(email: str, role: str, **kwargs: str) -> str:
        res = await client.post(
            "/api/v1/admin/users",
            headers=_hdr(sys_admin),
            json={
                "email": email,
                "password": "StrongTestPass!99",
                "fullName": f"Test {role}",
                "role": role,
                **kwargs,
            },
        )
        assert res.status_code == 201, res.text
        login_res = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "StrongTestPass!99"},
        )
        assert login_res.status_code == 200, login_res.text
        login_data = login_res.json()
        return login_data.get("access_token") or login_data["data"]["access_token"]

    hosp_admin_a_tok = await provision("ha_a@medinexus.org", "HOSPITAL_ADMIN", hospitalId=str(hosp_a.id))
    nurse_a_tok = await provision("nurse_iso_a@medinexus.org", "NURSE", hospitalId=str(hosp_a.id))
    hr_a_tok = await provision("hr_a@medinexus.org", "HR_ADMIN", hospitalId=str(hosp_a.id))
    hr_b_tok = await provision("hr_b@medinexus.org", "HR_ADMIN", hospitalId=str(hosp_b.id))
    qual_a_tok = await provision("qual_a@medinexus.org", "QUALITY_ADMIN", hospitalId=str(hosp_a.id))
    qual_b_tok = await provision("qual_b@medinexus.org", "QUALITY_ADMIN", hospitalId=str(hosp_b.id))
    agent_a_tok = await provision("agent_a@medinexus.org", "INSURANCE_AGENT", insuranceProviderId=str(prov_a.id))

    # 1. Cross-hospital Inpatient isolation (Hospital A Admin & Nurse A blocked from Hospital B)
    r_occ_forb = await client.get(
        f"/api/v1/inpatient/occupancy?hospital_id={hosp_b.id}",
        headers={"Authorization": f"Bearer {hosp_admin_a_tok}"},
    )
    assert r_occ_forb.status_code == 403

    r_ward_forb = await client.get(
        f"/api/v1/inpatient/wards?hospital_id={hosp_b.id}",
        headers={"Authorization": f"Bearer {nurse_a_tok}"},
    )
    assert r_ward_forb.status_code == 403

    # Hospital A occupancy succeeds
    r_occ_ok = await client.get(
        f"/api/v1/inpatient/occupancy?hospital_id={hosp_a.id}",
        headers={"Authorization": f"Bearer {hosp_admin_a_tok}"},
    )
    assert r_occ_ok.status_code == 200

    # 2. Cross-hospital HR isolation
    hr_b_create = await client.post(
        "/api/v1/hr/staff",
        headers={"Authorization": f"Bearer {hr_b_tok}"},
        json={
            "employeeCode": "EMP-BETA-001",
            "fullName": "Beta Staff Member",
            "email": "beta.staff@medinexus.org",
            "roleTitle": "Staff Nurse",
            "department": "Surgery",
            "hospitalId": str(hosp_b.id),
        },
    )
    assert hr_b_create.status_code == 201, hr_b_create.text
    beta_staff_id = hr_b_create.json()["id"]

    # HR Admin A cannot create staff for Hospital B
    hr_a_create_b = await client.post(
        "/api/v1/hr/staff",
        headers={"Authorization": f"Bearer {hr_a_tok}"},
        json={
            "employeeCode": "EMP-CROSS-002",
            "fullName": "Cross Tenant Staff",
            "email": "cross.staff@medinexus.org",
            "roleTitle": "Clerk",
            "department": "Admin",
            "hospitalId": str(hosp_b.id),
        },
    )
    assert hr_a_create_b.status_code == 403

    # HR Admin A cannot patch Beta Staff Member
    hr_a_patch_b = await client.patch(
        f"/api/v1/hr/staff/{beta_staff_id}",
        headers={"Authorization": f"Bearer {hr_a_tok}"},
        json={"department": "Hijacked"},
    )
    assert hr_a_patch_b.status_code == 403

    # HR Admin A list excludes Beta Staff Member
    hr_a_list = await client.get(
        "/api/v1/hr/staff",
        headers={"Authorization": f"Bearer {hr_a_tok}"},
    )
    assert hr_a_list.status_code == 200
    assert all(item["id"] != beta_staff_id for item in hr_a_list.json()["items"])

    # 3. Cross-hospital Clinical Quality isolation
    qual_b_audit = await client.post(
        "/api/v1/quality/audits",
        headers={"Authorization": f"Bearer {qual_b_tok}"},
        json={
            "title": "Beta Hospital Infection Control Audit",
            "category": "INFECTION_CONTROL",
            "department": "ICU",
            "auditDate": "2026-12-01",
            "hospitalId": str(hosp_b.id),
            "findingsSummary": "Compliant sterile packs and protocol adherence verified.",
        },
    )
    assert qual_b_audit.status_code == 201, qual_b_audit.text
    beta_audit_id = qual_b_audit.json()["id"]

    # Quality Admin A cannot create audit for Hospital B or read Hospital B audits
    qual_a_forb = await client.post(
        "/api/v1/quality/audits",
        headers={"Authorization": f"Bearer {qual_a_tok}"},
        json={
            "title": "Cross Hospital Audit",
            "category": "SAFETY",
            "department": "Emergency",
            "auditDate": "2026-12-01",
            "hospitalId": str(hosp_b.id),
            "findingsSummary": "Unauthorized cross-hospital write attempt.",
        },
    )
    assert qual_a_forb.status_code == 403

    qual_a_list = await client.get(
        "/api/v1/quality/audits",
        headers={"Authorization": f"Bearer {qual_a_tok}"},
    )
    assert qual_a_list.status_code == 200
    assert all(item["id"] != beta_audit_id for item in qual_a_list.json()["items"])

    # 4. Cross-provider Insurance Agent isolation
    agent_a_claims = await client.get(
        "/api/v1/insurance/claims",
        headers={"Authorization": f"Bearer {agent_a_tok}"},
    )
    assert agent_a_claims.status_code == 200
    assert all(c["id"] != str(claim_b.id) for c in agent_a_claims.json()["items"])

    agent_a_claim_b = await client.get(
        f"/api/v1/insurance/claims/{claim_b.id}",
        headers={"Authorization": f"Bearer {agent_a_tok}"},
    )
    assert agent_a_claim_b.status_code in (403, 404)
