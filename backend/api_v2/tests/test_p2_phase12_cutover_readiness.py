"""P2 Phase 12 Production Cutover Readiness & Regression Tests."""

import logging
from pathlib import Path

from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
import pytest

from app.core.config import Settings, get_settings
from app.core.logging import redact_sensitive_data
from app.core.middleware import SecurityHeadersMiddleware
from app.core.security import create_access_token, hash_password
from app.models.user import Role, User

API_V2_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = API_V2_DIR.parent
REPO_ROOT = BACKEND_DIR.parent
FRONTEND_DIR = REPO_ROOT / "frontend"


def test_phase12_production_secrets_fail_closed():
    """Verify production validation rejects missing/weak secrets and QA flags without printing secret values."""
    valid_key = Fernet.generate_key().decode("ascii")
    valid_cfg = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        QA_UNIFIED_AUTH_ENABLED=False,
        JWT_SECRET="prod-jwt-secret-strong-32chars-minimum-a",
        JWT_REFRESH_SECRET="prod-refresh-secret-strong-32chars-minimum-b",
        AUTH_SESSION_SECRET="prod-session-secret-strong-32chars-minimum-c",
        MEDICAL_DOCUMENT_ENCRYPTION_KEY=valid_key,
        RATE_LIMIT_BACKEND="redis",
        REDIS_URL="rediss://:pass@redis.internal:6380/0",
    )
    valid_cfg.validate_production_readiness()

    with pytest.raises(RuntimeError, match="JWT_REFRESH_SECRET"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            QA_UNIFIED_AUTH_ENABLED=False,
            JWT_SECRET="prod-jwt-secret-strong-32chars-minimum-a",
            JWT_REFRESH_SECRET="short",
            AUTH_SESSION_SECRET="prod-session-secret-strong-32chars-minimum-c",
            MEDICAL_DOCUMENT_ENCRYPTION_KEY=valid_key,
            RATE_LIMIT_BACKEND="redis",
            REDIS_URL="rediss://:pass@redis.internal:6380/0",
        ).validate_production_readiness()

    with pytest.raises(RuntimeError, match="QA_UNIFIED_AUTH_ENABLED"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            QA_UNIFIED_AUTH_ENABLED=True,
            JWT_SECRET="prod-jwt-secret-strong-32chars-minimum-a",
            JWT_REFRESH_SECRET="prod-refresh-secret-strong-32chars-minimum-b",
            AUTH_SESSION_SECRET="prod-session-secret-strong-32chars-minimum-c",
            MEDICAL_DOCUMENT_ENCRYPTION_KEY=valid_key,
            RATE_LIMIT_BACKEND="redis",
            REDIS_URL="rediss://:pass@redis.internal:6380/0",
        ).validate_production_readiness()


def test_phase12_log_redaction_masks_phi_and_secrets():
    """Verify structured logger redactor strips tokens, passwords, and sensitive clinical identifiers."""
    payload = {
        "email": "clinician@medinexus.test",
        "password": "SuperSecretPassword123!",
        "access_token": "eyJhbGciOiJIUzI1NiJ9.secret.sig",
        "refresh_token": "refresh-secret-value",
        "authorization": "Bearer abcdef123456",
        "ssn": "123-45-6789",
        "mrn": "MRN-998877",
        "nested": {"jwt_secret": "do-not-leak", "safe_code": "OK"},
    }
    redacted = redact_sensitive_data(payload)
    assert redacted["password"] == "***REDACTED***"
    assert redacted["access_token"] == "***REDACTED***"
    assert redacted["refresh_token"] == "***REDACTED***"
    assert redacted["authorization"] == "Bearer ***REDACTED***"
    assert redacted["ssn"] == "***REDACTED***"
    assert redacted["mrn"] == "***REDACTED***"
    assert redacted["nested"]["jwt_secret"] == "***REDACTED***"
    assert redacted["nested"]["safe_code"] == "OK"


@pytest.mark.asyncio
async def test_phase12_metrics_endpoint_rbac_enforced(client: AsyncClient, db_session):
    """Verify /api/v1/metrics requires SYSTEM_ADMIN or HOSPITAL_ADMIN and rejects PATIENT or anon."""
    anon_res = await client.get("/api/v1/metrics")
    assert anon_res.status_code in (401, 403)

    patient_user = User(
        email="p12.metrics.patient@medinexus.test",
        hashed_password=hash_password("P12MetricsPass!99"),
        full_name="Phase12 Metrics Patient",
        role=Role.PATIENT,
        is_active=True,
    )
    admin_user = User(
        email="p12.metrics.admin@medinexus.test",
        hashed_password=hash_password("P12MetricsPass!99"),
        full_name="Phase12 Metrics Admin",
        role=Role.SYSTEM_ADMIN,
        is_active=True,
    )
    db_session.add_all([patient_user, admin_user])
    await db_session.commit()
    await db_session.refresh(patient_user)
    await db_session.refresh(admin_user)

    pat_token = create_access_token(str(patient_user.id), {"role": Role.PATIENT.value})
    pat_res = await client.get(
        "/api/v1/metrics",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert pat_res.status_code == 403

    adm_token = create_access_token(str(admin_user.id), {"role": Role.SYSTEM_ADMIN.value})
    adm_res = await client.get(
        "/api/v1/metrics",
        headers={"Authorization": f"Bearer {adm_token}"},
    )
    assert adm_res.status_code == 200
    body = adm_res.json()
    assert body["provider"] == "in_process"
    assert body["external_integration"] == "DEFERRED"
    assert "requests_total" in body
    assert "status_code_distribution" in body


@pytest.mark.asyncio
async def test_phase12_hsts_gated_on_https_and_production(monkeypatch):
    """Verify SecurityHeadersMiddleware emits HSTS only when production + ENABLE_HSTS + HTTPS."""
    from fastapi import FastAPI
    from app.core import middleware as mw_mod

    sub_app = FastAPI()
    sub_app.add_middleware(SecurityHeadersMiddleware)

    @sub_app.get("/ping")
    async def _ping():
        return {"ok": True}

    orig_settings = mw_mod.settings
    prod_mock = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        QA_UNIFIED_AUTH_ENABLED=False,
        JWT_SECRET="prod-jwt-secret-strong-32chars-minimum-a",
        JWT_REFRESH_SECRET="prod-refresh-secret-strong-32chars-minimum-b",
        AUTH_SESSION_SECRET="prod-session-secret-strong-32chars-minimum-c",
        MEDICAL_DOCUMENT_ENCRYPTION_KEY=Fernet.generate_key().decode("ascii"),
        ENABLE_HSTS=True,
        ENABLE_SECURITY_HEADERS=True,
    )
    monkeypatch.setattr(mw_mod, "settings", prod_mock)
    try:
        async with AsyncClient(transport=ASGITransport(app=sub_app), base_url="http://api.medinexus.test") as ac:
            http_res = await ac.get("/ping")
            assert "strict-transport-security" not in {k.lower() for k in http_res.headers.keys()}

            https_res = await ac.get("/ping", headers={"X-Forwarded-Proto": "https"})
            assert https_res.headers.get("Strict-Transport-Security") == "max-age=31536000; includeSubDomains"
            assert https_res.headers.get("X-Content-Type-Options") == "nosniff"
            assert https_res.headers.get("X-Frame-Options") == "DENY"
    finally:
        monkeypatch.setattr(mw_mod, "settings", orig_settings)


def test_phase12_frontend_prod_env_template_and_observability_artifacts():
    """Verify frontend production template disables QA/demo bypasses and Phase 12 artifacts exist."""
    fe_env = (FRONTEND_DIR / ".env.production.example").read_text(encoding="utf-8")
    assert "DISABLE_DEV_DEMO=true" in fe_env
    assert "APP_ENV=production" in fe_env
    assert "ENABLE_STAGING_QA_ACCESS=false" in fe_env
    assert "NEXT_PUBLIC_STAGING_QA_ACCESS=false" in fe_env
    assert "<GENERATE_SECURE_RANDOM_SECRET_MIN_32_CHARS>" in fe_env

    alerts_file = API_V2_DIR / "deploy" / "observability" / "prometheus-alerts.example.yml"
    assert alerts_file.is_file()
    alerts_text = alerts_file.read_text(encoding="utf-8")
    assert "MediNexusApiReadinessDown" in alerts_text
    assert "MediNexusRedisSentinelQuorumLost" in alerts_text
    assert "MediNexusPostgresBackupStale" in alerts_text

    verified_dump = BACKEND_DIR / "backups" / "medinexus_staging_0017_verified.dump"
    assert verified_dump.is_file()
    assert verified_dump.stat().st_size > 100_000
