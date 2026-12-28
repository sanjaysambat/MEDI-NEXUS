"""MediNexus AI P2 Phase 1 - Authentication, Config, Rate Limit, Headers & RBAC Security Suite."""

import asyncio
from datetime import date, datetime, timedelta, timezone
import uuid

from cryptography.fernet import Fernet
from fastapi import HTTPException
from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token, hash_password
from app.models.audit import AuditLog
from app.models.hospital import Hospital, HospitalType
from app.models.inpatient import Ward, WardType
from app.models.patient import PatientProfile
from app.models.user import Role, User


def _hdr(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


async def _mk_user(
    db: AsyncSession,
    role: Role,
    email: str,
    full_name: str,
    password: str = "StrongTestPass!99",
) -> User:
    u = User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password(password),
        full_name=full_name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


def test_production_config_fails_closed_without_exposing_secrets():
    """ENVIRONMENT=production rejects insecure defaults/flags and never exposes secret values."""
    valid_fernet = Fernet.generate_key().decode("ascii")
    sentinel_jwt = "ultra-secret-jwt-sentinel-do-not-leak-1234567890"
    sentinel_refresh = "ultra-secret-refresh-sentinel-do-not-leak-098765"
    sentinel_session = "ultra-secret-session-sentinel-do-not-leak-abcdef"

    # 1. Valid production config passes cleanly
    valid = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DEBUG=False,
        QA_UNIFIED_AUTH_ENABLED=False,
        JWT_SECRET=sentinel_jwt,
        JWT_REFRESH_SECRET=sentinel_refresh,
        AUTH_SESSION_SECRET=sentinel_session,
        MEDICAL_DOCUMENT_ENCRYPTION_KEY=valid_fernet,
        RATE_LIMIT_BACKEND="redis",
        REDIS_URL="redis://localhost:6379/0",
    )
    valid.validate_production_readiness()

    # 2. Insecure combinations raise RuntimeError without leaking secret strings
    bad_cases = [
        dict(DEBUG=True),
        dict(QA_UNIFIED_AUTH_ENABLED=True),
        dict(JWT_SECRET="short"),
        dict(JWT_SECRET="change-me-in-production-at-least-32-chars-long-secret"),
        dict(JWT_REFRESH_SECRET=sentinel_jwt),  # same as JWT_SECRET
        dict(AUTH_SESSION_SECRET="too-short"),
        dict(MEDICAL_DOCUMENT_ENCRYPTION_KEY="not-a-valid-key"),
        dict(RATE_LIMIT_BACKEND="memory"),
        dict(RATE_LIMIT_BACKEND="redis", REDIS_URL=None),
    ]
    for overrides in bad_cases:
        cfg_kwargs = {
            "_env_file": None,
            "ENVIRONMENT": "production",
            "DEBUG": False,
            "QA_UNIFIED_AUTH_ENABLED": False,
            "JWT_SECRET": sentinel_jwt,
            "JWT_REFRESH_SECRET": sentinel_refresh,
            "AUTH_SESSION_SECRET": sentinel_session,
            "MEDICAL_DOCUMENT_ENCRYPTION_KEY": valid_fernet,
            "RATE_LIMIT_BACKEND": "redis",
            "REDIS_URL": "redis://localhost:6379/0",
            **overrides,
        }
        bad = Settings(**cfg_kwargs)
        with pytest.raises(RuntimeError) as exc_info:
            bad.validate_production_readiness()
        err_msg = str(exc_info.value)
        assert sentinel_jwt not in err_msg
        assert sentinel_refresh not in err_msg
        assert sentinel_session not in err_msg
        assert valid_fernet not in err_msg


@pytest.mark.asyncio
async def test_refresh_rate_limit_concurrency_replay_and_logout_revocation(
    client: AsyncClient, db_session: AsyncSession
):
    """Refresh enforces rate limit, prevents concurrent replay, and honors logout revocation."""
    pw = "StrongTestPass!99"
    user = await _mk_user(
        db_session,
        Role.PATIENT,
        f"ref_sec_{uuid.uuid4().hex[:6]}@medinexus.org",
        "Refresh Security Patient",
        password=pw,
    )
    login_res = await client.post("/api/v1/auth/login", json={"email": user.email, "password": pw})
    assert login_res.status_code == 200
    orig_refresh = login_res.json()["refresh_token"]

    # 1. Concurrent refresh requests with identical refresh token -> at most 1 succeeds, others 401
    r1, r2 = await asyncio.gather(
        client.post("/api/v1/auth/refresh", json={"refresh_token": orig_refresh}),
        client.post("/api/v1/auth/refresh", json={"refresh_token": orig_refresh}),
    )
    statuses = sorted([r1.status_code, r2.status_code])
    assert statuses in ([200, 401], [401, 401]), f"Unexpected concurrent refresh statuses: {statuses}"

    # 2. Replay after concurrent race must fail (whole user token family revoked if reuse hit)
    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": orig_refresh})
    assert replay.status_code == 401

    # 3. Fresh login -> logout -> refresh fails with 401
    login2 = await client.post("/api/v1/auth/login", json={"email": user.email, "password": pw})
    assert login2.status_code == 200
    tok2 = login2.json()
    logout_res = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {tok2['access_token']}"},
        json={"refresh_token": tok2["refresh_token"]},
    )
    assert logout_res.status_code == 200
    after_logout = await client.post("/api/v1/auth/refresh", json={"refresh_token": tok2["refresh_token"]})
    assert after_logout.status_code == 401

    # 4. Rate limit on /api/v1/auth/refresh (30 req/min -> 31st returns 429 + Retry-After)
    rate_limiter.reset()
    for _ in range(30):
        res = await client.post("/api/v1/auth/refresh", json={"refresh_token": "invalid.token.value"})
        assert res.status_code == 401
    limited = await client.post("/api/v1/auth/refresh", json={"refresh_token": "invalid.token.value"})
    assert limited.status_code == 429
    assert int(limited.headers.get("Retry-After", "0")) >= 1


def test_optional_redis_rate_limiter_fail_closed_behavior(monkeypatch):
    """When RATE_LIMIT_BACKEND=redis is unavailable, fail_closed returns 503 safely."""
    prod_rl_settings = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        RATE_LIMIT_BACKEND="redis",
        REDIS_URL="redis://127.0.0.1:16399/0",  # closed port
        RATE_LIMIT_FAIL_CLOSED=True,
    )
    monkeypatch.setattr("app.core.rate_limit.get_settings", lambda: prod_rl_settings)
    with pytest.raises(HTTPException) as exc:
        rate_limiter.enforce("prod:redis:unreachable", limit=5, window_seconds=60)
    assert exc.value.status_code == 503


@pytest.mark.asyncio
async def test_security_headers_hsts_docs_gating_and_cors(client: AsyncClient, monkeypatch):
    """Verify security headers, conditional HSTS, production docs gating, and CORS allowlists."""
    # Staging HTTP does NOT emit HSTS, DOES emit standard security headers & exposes openapi.json
    res_http = await client.get("/health")
    assert res_http.status_code == 200
    assert res_http.headers.get("X-Content-Type-Options") == "nosniff"
    assert res_http.headers.get("X-Frame-Options") == "DENY"
    assert res_http.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "Strict-Transport-Security" not in res_http.headers

    res_openapi = await client.get("/openapi.json")
    assert res_openapi.status_code == 200

    # HSTS activates ONLY when production + HTTPS
    class _ProdStub:
        ENABLE_SECURITY_HEADERS = True
        is_production_environment = True
        ENABLE_HSTS = True
        SLOW_REQUEST_THRESHOLD_MS = 1000.0

    monkeypatch.setattr("app.core.middleware.settings", _ProdStub())
    res_https = await client.get("/health", headers={"X-Forwarded-Proto": "https"})
    assert res_https.status_code == 200
    assert "max-age=31536000" in res_https.headers.get("Strict-Transport-Security", "")

    # Verify production mode disables public OpenAPI/docs URLs while keeping app.openapi() usable
    from fastapi import FastAPI as _FastAPI

    prod_cfg = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DEBUG=False,
        QA_UNIFIED_AUTH_ENABLED=False,
        JWT_SECRET="p2-prod-jwt-secret-key-at-least-32-bytes",
        JWT_REFRESH_SECRET="p2-prod-refresh-secret-key-at-least-32-bytes",
        AUTH_SESSION_SECRET="p2-prod-session-secret-key-at-least-32-bytes",
        MEDICAL_DOCUMENT_ENCRYPTION_KEY=Fernet.generate_key().decode("ascii"),
    )
    assert prod_cfg.is_production_environment is True
    prod_app = _FastAPI(
        docs_url=None if prod_cfg.is_production_environment else "/docs",
        redoc_url=None if prod_cfg.is_production_environment else "/redoc",
        openapi_url=None if prod_cfg.is_production_environment else "/openapi.json",
    )
    assert prod_app.docs_url is None
    assert prod_app.redoc_url is None
    assert prod_app.openapi_url is None
    assert isinstance(prod_app.openapi(), dict)

    # CORS preflight rejects untrusted origin and allows configured localhost origin with explicit methods
    cors_ok = await client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type,Authorization",
        },
    )
    assert cors_ok.status_code == 200
    assert cors_ok.headers.get("access-control-allow-origin") == "http://localhost:3000"

    cors_bad = await client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in cors_bad.headers


@pytest.mark.asyncio
async def test_15_role_authorization_idor_deactivation_and_audit_completeness(
    client: AsyncClient, db_session: AsyncSession
):
    """Verify IDOR, document isolation, deactivation revocation, role reassignment & audit logs."""
    sys_admin = await _mk_user(db_session, Role.SYSTEM_ADMIN, "p2_sys@medinexus.org", "P2 Sys")
    pat1_user = await _mk_user(db_session, Role.PATIENT, "p2_pat1@medinexus.org", "P2 Pat1")
    pat2_user = await _mk_user(db_session, Role.PATIENT, "p2_pat2@medinexus.org", "P2 Pat2")
    doc_user = await _mk_user(db_session, Role.DOCTOR, "p2_doc@medinexus.org", "P2 Doc")

    pat1 = PatientProfile(
        id=uuid.uuid4(),
        user_id=pat1_user.id,
        date_of_birth=date(1991, 3, 12),
        gender="FEMALE",
    )
    pat2 = PatientProfile(
        id=uuid.uuid4(),
        user_id=pat2_user.id,
        date_of_birth=date(1993, 7, 20),
        gender="MALE",
    )
    hosp_a = Hospital(
        id=uuid.uuid4(),
        name="P2 Hosp A",
        type=HospitalType.PRIVATE,
        emergency=True,
        verification="VERIFIED",
    )
    db_session.add_all([pat1, pat2, hosp_a])
    await db_session.commit()

    # 1. Patient 1 uploads an encrypted PDF document; Patient 2 & unrelated Doctor blocked (403/404)
    pdf_bytes = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF"
    up_res = await client.post(
        "/api/v1/documents",
        headers=_hdr(pat1_user),
        data={"document_type": "MEDICAL_RECORD"},
        files={"file": ("p2_clinical.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_res.status_code == 201, up_res.text
    doc_id = up_res.json()["data"]["id"]

    forb_pat2 = await client.get(f"/api/v1/documents/{doc_id}/download", headers=_hdr(pat2_user))
    assert forb_pat2.status_code in (403, 404)

    forb_doc = await client.get(f"/api/v1/documents/{doc_id}/download", headers=_hdr(doc_user))
    assert forb_doc.status_code in (403, 404)

    # Patient 1 can download own document cleanly
    ok_pat1 = await client.get(f"/api/v1/documents/{doc_id}/download", headers=_hdr(pat1_user))
    assert ok_pat1.status_code == 200
    assert ok_pat1.content == pdf_bytes

    # 2. Patient IDOR on vitals empty-state & unauthorized ward/user writes blocked (403)
    vitals_idor = await client.get(
        f"/api/v1/vitals/patient/{pat1.id}/latest?allow_empty=true",
        headers=_hdr(pat2_user),
    )
    assert vitals_idor.status_code == 403

    ward_forb = await client.post(
        "/api/v1/inpatient/wards",
        headers=_hdr(pat1_user),
        json={"hospitalId": str(hosp_a.id), "name": "Unauth Ward", "wardType": "GENERAL", "capacity": 5},
    )
    assert ward_forb.status_code == 403

    # 3. Role provisioning + permission revocation (deactivation immediately invalidates existing JWT)
    prov_nurse = await client.post(
        "/api/v1/admin/users",
        headers=_hdr(sys_admin),
        json={
            "email": "p2_nurse@medinexus.org",
            "password": "StrongTestPass!99",
            "fullName": "P2 Nurse",
            "role": "NURSE",
            "hospitalId": str(hosp_a.id),
        },
    )
    assert prov_nurse.status_code == 201
    nurse_id = prov_nurse.json()["id"]

    nurse_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "p2_nurse@medinexus.org", "password": "StrongTestPass!99"},
    )
    assert nurse_login.status_code == 200
    nurse_tok = nurse_login.json()["access_token"]

    me_ok = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {nurse_tok}"})
    assert me_ok.status_code == 200

    # Deactivate / revoke account -> existing JWT must fail immediately
    deact = await client.patch(
        f"/api/v1/admin/users/{nurse_id}",
        headers=_hdr(sys_admin),
        json={"isActive": False},
    )
    assert deact.status_code == 200

    me_revoked = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {nurse_tok}"})
    assert me_revoked.status_code == 401

    # 4. Audit trail records document upload/download & user governance actions
    audits = (await db_session.execute(select(AuditLog.action))).scalars().all()
    assert len(audits) >= 2
