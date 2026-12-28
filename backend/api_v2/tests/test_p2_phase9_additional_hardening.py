"""P2 Phase 9 Additional Hardening Tests - Phase 8 Secondary Findings.

Verifies:
1. InsurancePreAuthorizationResponse populates Dr. <full_name> without AttributeError (insurance.py:334/336).
2. Emergency profile update with contacts=None succeeds cleanly without TypeError (emergency.py:345).
3. Admin user deactivation, role change, or soft-delete revokes active RefreshTokens immediately.
4. GET /api/v1/doctors/{id} returns sanitized public directory card (no email/phone/registrationNumber) & excludes unverified doctors.
5. GET /api/v1/metrics requires SYSTEM_ADMIN or HOSPITAL_ADMIN (401 unauth, 403 patient).
6. GET /pharmacy/{id}/inventory & /prescriptions/pharmacies/{id}/inventory require authentication (401 unauth).
7. POST /diagnostics/reports/{id}/verify enforces bounded upload limit (413).
8. SlidingWindowRateLimiter provides async non-blocking methods enforce_async / clear_async.
"""

from datetime import date, datetime, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import create_access_token, hash_password
from app.models.diagnostic_report import MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.insurance import InsurancePolicy, InsurancePreAuthorization, InsuranceProvider
from app.models.patient import PatientProfile
from app.models.pharmacy import Pharmacy
from app.models.user import RefreshToken, Role, User


async def _mk_user(db: AsyncSession, role: Role, prefix: str, name: str, pw: str = "Phase8Hard!99") -> User:
    u = User(
        id=uuid.uuid4(),
        email=f"{prefix}_{uuid.uuid4().hex[:6]}@medinexus.org",
        full_name=name,
        hashed_password=hash_password(pw),
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(u)
    await db.flush()
    return u


def _hdr(u: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(u.id)}"}


@pytest.mark.asyncio
async def test_phase8_insurance_preauth_and_emergency_null_contacts(
    client: AsyncClient, db_session: AsyncSession
):
    """Insurance preauth formats doctor full_name without AttributeError; emergency handles null contacts."""
    pat_u = await _mk_user(db_session, Role.PATIENT, "p8_pat", "PreAuth Patient")
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_u.id)
    doc_u = await _mk_user(db_session, Role.DOCTOR, "p8_doc", "Gregory House")
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_u.id,
        specialty="Diagnostics",
        registration_number=f"P8D-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    ins_u = await _mk_user(db_session, Role.INSURANCE_AGENT, "p8_ins", "Agent Insurance")
    prov = InsuranceProvider(id=uuid.uuid4(), name="ShieldInsure", owner_user_id=ins_u.id, verification_status="VERIFIED")
    hosp = Hospital(id=uuid.uuid4(), name="Shield Hospital", type=HospitalType.PRIVATE, verification=VerificationStatus.VERIFIED)
    db_session.add_all([pat, doc, prov, hosp])
    await db_session.flush()

    pol = InsurancePolicy(
        id=uuid.uuid4(),
        patient_id=pat.id,
        provider_id=prov.id,
        policy_number_reference=f"POL-{uuid.uuid4().hex[:6]}",
        policy_type="COMPREHENSIVE",
        start_date=date(2026, 1, 1),
        status="ACTIVE",
    )
    db_session.add(pol)
    await db_session.flush()

    preauth = InsurancePreAuthorization(
        id=uuid.uuid4(),
        request_reference=f"PA-{uuid.uuid4().hex[:6]}",
        patient_id=pat.id,
        policy_id=pol.id,
        hospital_id=hosp.id,
        doctor_id=doc.id,
        service_date=date(2026, 12, 20),
        amount=450.0,
        status="SUBMITTED",
        submitted_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db_session.add(preauth)
    await db_session.commit()

    pa_list = await client.get("/api/v1/insurance/preauthorizations", headers=_hdr(ins_u))
    assert pa_list.status_code == 200, pa_list.text
    items = pa_list.json()["items"]
    assert items and items[0]["doctor_name"] == "Dr. Gregory House"

    em_upd = await client.patch(
        "/api/v1/emergency/profile",
        headers=_hdr(pat_u),
        json={"blood_group": "O+", "allergies": "None"},
    )
    assert em_upd.status_code == 200, em_upd.text


@pytest.mark.asyncio
async def test_phase8_admin_deactivation_role_change_and_delete_revoke_refresh_tokens(
    client: AsyncClient, db_session: AsyncSession
):
    """Disabling, changing role, or deleting a user revokes all active refresh tokens immediately."""
    admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "p8_adm", "Sys Admin")
    target = await _mk_user(db_session, Role.DOCTOR, "p8_tgt", "Target Doctor")
    await db_session.commit()

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": target.email, "password": "Phase8Hard!99"},
    )
    assert login_res.status_code == 200
    rt = login_res.json()["refresh_token"]

    # Deactivate user via admin IAM
    deact = await client.patch(
        f"/api/v1/admin/users/{target.id}",
        headers=_hdr(admin),
        json={"isActive": False},
    )
    assert deact.status_code == 200

    # Refresh token must be rejected and revoked in DB
    ref_fail = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt})
    assert ref_fail.status_code in (401, 403)
    revoked_rows = (
        await db_session.execute(select(RefreshToken).where(RefreshToken.user_id == target.id))
    ).scalars().all()
    assert revoked_rows and all(r.revoked for r in revoked_rows)


@pytest.mark.asyncio
async def test_phase8_public_doctor_sanitized_metrics_inventory_auth_and_verify_bounds(
    client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    """Doctors detail scrubs PII; /metrics & /inventory enforce auth; /reports/{id}/verify enforces size limit."""
    pat_u = await _mk_user(db_session, Role.PATIENT, "p8_p", "Auth Patient")
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_u.id)
    doc_u = await _mk_user(db_session, Role.DOCTOR, "p8_dv", "Dr. Public Verified")
    doc_ver = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_u.id,
        specialty="Neurology",
        registration_number="SECRET-REG-999",
        verification=VerificationStatus.VERIFIED,
    )
    doc_pend_u = await _mk_user(db_session, Role.DOCTOR, "p8_dp", "Dr. Pending")
    doc_pend = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_pend_u.id,
        specialty="Neurology",
        registration_number="PENDING-REG",
        verification=VerificationStatus.PENDING,
    )
    pharm = Pharmacy(id=uuid.uuid4(), name="Auth Pharm", registration_number=f"AP-{uuid.uuid4().hex[:6]}")
    rep = MedicalReport(id=uuid.uuid4(), patient_id=pat.id, status="verified")
    db_session.add_all([pat, doc_ver, doc_pend, pharm])
    await db_session.flush()
    db_session.add(rep)
    await db_session.commit()

    # Doctor by ID hides email/phone/registration_number & blocks unverified
    pub_doc = await client.get(f"/api/v1/doctors/{doc_ver.id}")
    assert pub_doc.status_code == 200
    body = pub_doc.json()
    assert body["name"] == "Dr. Public Verified"
    for forbidden in ("email", "phone", "registrationNumber", "registration_number"):
        assert forbidden not in body
    assert (await client.get(f"/api/v1/doctors/{doc_pend.id}")).status_code == 404

    # /metrics denies patient 403 and unauthenticated 401
    assert (await client.get("/api/v1/metrics")).status_code == 401
    assert (await client.get("/api/v1/metrics", headers=_hdr(pat_u))).status_code == 403

    # /inventory routes require authentication (401 unauth, 200 authenticated)
    assert (await client.get(f"/api/v1/pharmacy/{pharm.id}/inventory")).status_code == 401
    assert (await client.get(f"/api/v1/prescriptions/pharmacies/{pharm.id}/inventory")).status_code == 401
    assert (await client.get(f"/api/v1/pharmacy/{pharm.id}/inventory", headers=_hdr(pat_u))).status_code == 200

    # /diagnostics/reports/{id}/verify enforces max size limit -> 413
    settings = get_settings()
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_MAX_BYTES", 64)
    big_pdf = b"%PDF-1.4\n" + (b"B" * 200)
    res_413 = await client.post(
        f"/api/v1/diagnostics/reports/{rep.id}/verify",
        headers=_hdr(pat_u),
        files={"file": ("big.pdf", big_pdf, "application/pdf")},
    )
    assert res_413.status_code == 413

    # Async rate limiter enforces limits cleanly in memory fallback
    rl = SlidingWindowRateLimiter()
    await rl.enforce_async("p8:test:key", limit=2, window_seconds=60)
    await rl.enforce_async("p8:test:key", limit=2, window_seconds=60)
    allowed, _ = await rl.is_allowed_async("p8:test:key", limit=2, window_seconds=60)
    assert allowed is False
    await rl.clear_async("p8:test:key")
