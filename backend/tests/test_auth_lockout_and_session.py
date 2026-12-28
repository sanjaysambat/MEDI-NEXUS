from datetime import timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.audit import AuditLog
from app.models.base import utcnow
from app.models.profiles import DoctorProfile, PatientProfile, Verification
from app.models.user import Role, User
from tests.conftest import auth, signup


async def test_auth_me_valid_invalid_unknown_inactive(client):
    tok = await signup(client, "Patient.Case@Example.com", role="PATIENT", name="Case Patient")

    me_res = await client.get("/api/v1/auth/me", headers=auth(tok))
    assert me_res.status_code == 200, me_res.text
    me = me_res.json()["data"]
    assert me["email"] == "patient.case@example.com"
    assert me["role"] == "PATIENT"
    assert me["roles"] == ["PATIENT"]
    assert me["isActive"] is True

    wrong_pw = await client.post(
        "/api/v1/auth/login",
        json={"email": "patient.case@example.com", "password": "WrongPassword123!"},
    )
    assert wrong_pw.status_code == 401

    unknown = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "StrongPass123!"},
    )
    assert unknown.status_code == 401

    async with SessionLocal() as s:
        user = (await s.execute(select(User).where(User.email == "patient.case@example.com"))).scalar_one()
        user.is_active = False
        await s.commit()

    inactive_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "patient.case@example.com", "password": "StrongPass123!"},
    )
    assert inactive_login.status_code == 401

    inactive_me = await client.get("/api/v1/auth/me", headers=auth(tok))
    assert inactive_me.status_code == 401


async def test_failed_login_counter_resets_on_success_and_expires_after_lockout(client):
    await signup(client, "locktest@example.com", role="DOCTOR", name="Dr Lock")

    # 3 failed attempts should increment failed_logins without locking
    for _ in range(3):
        r = await client.post(
            "/api/v1/auth/login",
            json={"email": "locktest@example.com", "password": "WrongPassword123!"},
        )
        assert r.status_code == 401

    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(User.email == "locktest@example.com"))).scalar_one()
        assert u.failed_logins == 3
        assert u.locked_until is None

    # Successful login must reset failed_logins back to 0
    ok_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "locktest@example.com", "password": "StrongPass123!"},
    )
    assert ok_res.status_code == 200, ok_res.text

    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(User.email == "locktest@example.com"))).scalar_one()
        assert u.failed_logins == 0
        assert u.locked_until is None

    # 5 failed attempts trigger 423 lockout
    for _ in range(5):
        r = await client.post(
            "/api/v1/auth/login",
            json={"email": "locktest@example.com", "password": "WrongPassword123!"},
        )
        assert r.status_code == 401

    locked_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "locktest@example.com", "password": "StrongPass123!"},
    )
    assert locked_res.status_code == 423
    assert "Too many failed attempts" in locked_res.json()["error"]["message"]

    # Simulate lockout cooldown expiry: expired locked_until clears cleanly
    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(User.email == "locktest@example.com"))).scalar_one()
        u.locked_until = utcnow() - timedelta(seconds=1)
        await s.commit()

    # One wrong attempt after expiry clears stale locked_until and counts as 1
    post_expiry_fail = await client.post(
        "/api/v1/auth/login",
        json={"email": "locktest@example.com", "password": "WrongPassword123!"},
    )
    assert post_expiry_fail.status_code == 401

    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(User.email == "locktest@example.com"))).scalar_one()
        assert u.locked_until is None
        assert u.failed_logins == 1

    # Valid login succeeds after cooldown
    recovered = await client.post(
        "/api/v1/auth/login",
        json={"email": "locktest@example.com", "password": "StrongPass123!"},
    )
    assert recovered.status_code == 200


async def test_admin_unlock_procedure_and_logout_revocation(client):
    pat_tok = await signup(client, "locked.user@example.com", role="PATIENT", name="Locked User")
    pat_id = pat_tok["user"]["id"]

    async with SessionLocal() as s:
        admin = User(
            email="secadmin@example.com",
            full_name="Sec Admin",
            hashed_password=hash_password("AdminPass123!"),
            role=Role.SYSTEM_ADMIN,
            is_active=True,
            email_verified=True,
        )
        s.add(admin)
        await s.commit()

    for _ in range(5):
        await client.post(
            "/api/v1/auth/login",
            json={"email": "locked.user@example.com", "password": "WrongPassword123!"},
        )

    assert (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "locked.user@example.com", "password": "StrongPass123!"},
        )
    ).status_code == 423

    # Non-admin cannot unlock accounts
    forbidden = await client.post(f"/api/v1/security/users/{pat_id}/unlock", headers=auth(pat_tok))
    assert forbidden.status_code == 403

    # System admin unlocks account with audit log
    admin_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "secadmin@example.com", "password": "AdminPass123!"},
    )
    assert admin_login.status_code == 200
    admin_tok = admin_login.json()["data"]

    unlocked = await client.post(
        f"/api/v1/security/users/{pat_id}/unlock",
        headers=auth(admin_tok),
    )
    assert unlocked.status_code == 200, unlocked.text
    assert unlocked.json()["data"]["unlocked"] is True

    # User can now sign in and log out (revoking refresh token)
    rel = await client.post(
        "/api/v1/auth/login",
        json={"email": "locked.user@example.com", "password": "StrongPass123!"},
    )
    assert rel.status_code == 200
    refresh_tok = rel.json()["data"]["refreshToken"]

    out = await client.post("/api/v1/auth/logout", json={"refreshToken": refresh_tok})
    assert out.status_code == 200
    reuse = await client.post("/api/v1/auth/refresh", json={"refreshToken": refresh_tok})
    assert reuse.status_code == 401

    async with SessionLocal() as s:
        audit = (
            await s.execute(
                select(AuditLog).where(
                    AuditLog.action == "USER_ACCOUNT_UNLOCKED",
                    AuditLog.entity_id == str(pat_id),
                )
            )
        ).scalar_one_or_none()
        assert audit is not None


async def test_staging_qa_unified_workspace_scoping_and_prod_isolation(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("ENABLE_STAGING_QA_ACCESS", "true")
    monkeypatch.setenv("STAGING_QA_EMAILS", "qa.unified@example.com")
    get_settings.cache_clear()

    try:
        async with SessionLocal() as s:
            qa_user = User(
                email="qa.unified@example.com",
                full_name="QA Unified User",
                hashed_password=hash_password("QaPass12345!"),
                role=Role.SYSTEM_ADMIN,
                is_active=True,
                email_verified=True,
            )
            s.add(qa_user)
            await s.flush()
            s.add(PatientProfile(user_id=qa_user.id, gender="M", blood_group="O+"))
            s.add(
                DoctorProfile(
                    user_id=qa_user.id,
                    registration_number="QA-TEST-1",
                    specialty="General Medicine",
                    verification=Verification.VERIFIED,
                )
            )
            await s.commit()

        pat_tok = await signup(client, "regular.patient@example.com", role="PATIENT", name="Regular Patient")

        login_res = await client.post(
            "/api/v1/auth/login",
            json={"email": "qa.unified@example.com", "password": "QaPass12345!"},
        )
        assert login_res.status_code == 200, login_res.text
        qa_data = login_res.json()["data"]
        assert qa_data["user"]["qaUnified"] is True
        assert "DOCTOR" in qa_data["user"]["roles"]
        assert "PATIENT" in qa_data["user"]["roles"]

        # Without X-Workspace-Role -> remains SYSTEM_ADMIN
        me_res = await client.get("/api/v1/auth/me", headers=auth(qa_data))
        assert me_res.status_code == 200
        assert me_res.json()["data"]["role"] == "SYSTEM_ADMIN"

        # With X-Workspace-Role: PATIENT -> accesses /patients/me without mutating DB role
        pat_me = await client.get(
            "/api/v1/patients/me",
            headers={**auth(qa_data), "X-Workspace-Role": "PATIENT"},
        )
        assert pat_me.status_code == 200, pat_me.text

        # With X-Workspace-Role: DOCTOR -> accesses /doctors/profile without mutating DB role
        doc_me = await client.get(
            "/api/v1/doctors/profile",
            headers={**auth(qa_data), "X-Workspace-Role": "DOCTOR"},
        )
        assert doc_me.status_code == 200, doc_me.text

        # DB row remains SYSTEM_ADMIN after scoped requests
        async with SessionLocal() as s:
            db_u = (await s.execute(select(User).where(User.email == "qa.unified@example.com"))).scalar_one()
            assert db_u.role == Role.SYSTEM_ADMIN

        # Regular patient cannot escalate using X-Workspace-Role
        esc = await client.get(
            "/api/v1/doctors/profile",
            headers={**auth(pat_tok), "X-Workspace-Role": "DOCTOR"},
        )
        assert esc.status_code == 403

        # Audit endpoint works for QA user and denies regular user
        audit_ok = await client.post(
            "/api/v1/auth/qa-workspace-audit",
            json={"workspaceId": "doctor", "targetPath": "/doctor/dashboard"},
            headers=auth(qa_data),
        )
        assert audit_ok.status_code == 200
        audit_deny = await client.post(
            "/api/v1/auth/qa-workspace-audit",
            json={"workspaceId": "doctor", "targetPath": "/doctor/dashboard"},
            headers=auth(pat_tok),
        )
        assert audit_deny.status_code == 403

        # Production fails closed immediately
        monkeypatch.setenv("APP_ENV", "production")
        get_settings.cache_clear()
        prod_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "qa.unified@example.com", "password": "QaPass12345!"},
        )
        assert prod_login.status_code == 200
        assert prod_login.json()["data"]["user"]["qaUnified"] is False
        assert prod_login.json()["data"]["user"]["roles"] == ["SYSTEM_ADMIN"]

        prod_blocked = await client.get(
            "/api/v1/patients/me",
            headers={**auth(qa_data), "X-Workspace-Role": "PATIENT"},
        )
        assert prod_blocked.status_code == 403
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
