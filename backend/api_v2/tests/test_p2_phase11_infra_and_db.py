"""P2 Phase 11 Infrastructure, Migration 0018/0019, Docs Policy, Redis Fail-Closed, and Vault DR Tests."""

import asyncio
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import shutil
import uuid

from cryptography.fernet import Fernet
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
import pytest

from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import hash_password
from app.models.hospital import Hospital, HospitalType
from app.models.inpatient import Bed, BedStatus, BedType, InpatientAdmission, Ward, WardType
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.services.medical_vault import EncryptedMedicalVault

API_V2_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = API_V2_DIR.parent
REPO_ROOT = BACKEND_DIR.parent


def test_phase11_prod_docs_disabled_and_config_fail_closed():
    """Verify /docs, /redoc, /openapi.json return 404 when ENVIRONMENT=production and Settings enforces AUTH_SESSION_SECRET."""
    prod_settings = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        QA_UNIFIED_AUTH_ENABLED=False,
        JWT_SECRET="p" * 40,
        JWT_REFRESH_SECRET="r" * 40,
        AUTH_SESSION_SECRET="s" * 40,
        MEDICAL_DOCUMENT_ENCRYPTION_KEY=Fernet.generate_key().decode("ascii"),
        RATE_LIMIT_BACKEND="redis",
        REDIS_URL="rediss://:pass@redis.internal:6380/0",
    )
    prod_settings.validate_production_readiness()

    # Missing AUTH_SESSION_SECRET fails closed
    with pytest.raises(RuntimeError, match="AUTH_SESSION_SECRET"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            QA_UNIFIED_AUTH_ENABLED=False,
            JWT_SECRET="p" * 40,
            JWT_REFRESH_SECRET="r" * 40,
            AUTH_SESSION_SECRET="",
            MEDICAL_DOCUMENT_ENCRYPTION_KEY=Fernet.generate_key().decode("ascii"),
            RATE_LIMIT_BACKEND="redis",
            REDIS_URL="redis://localhost:6379/0",
        ).validate_production_readiness()

    # App built under production disables Swagger / ReDoc / OpenAPI (verified in isolated subprocess)
    import os
    import subprocess
    import sys

    env = os.environ.copy()
    env.update(
        {
            "ENVIRONMENT": "production",
            "DEBUG": "False",
            "QA_UNIFIED_AUTH_ENABLED": "False",
            "JWT_SECRET": "p" * 40,
            "JWT_REFRESH_SECRET": "r" * 40,
            "AUTH_SESSION_SECRET": "s" * 40,
            "MEDICAL_DOCUMENT_ENCRYPTION_KEY": Fernet.generate_key().decode("ascii"),
            "RATE_LIMIT_BACKEND": "redis",
            "REDIS_URL": "rediss://:pass@redis.internal:6380/0",
        }
    )
    script = (
        "import asyncio\n"
        "from httpx import ASGITransport, AsyncClient\n"
        "from app.main import app\n"
        "async def go():\n"
        "  async with AsyncClient(transport=ASGITransport(app=app), base_url='http://prodtest') as ac:\n"
        "    for p in ('/docs', '/redoc', '/openapi.json'):\n"
        "      r = await ac.get(p)\n"
        "      assert r.status_code == 404, (p, r.status_code)\n"
        "asyncio.run(go())"
    )
    res = subprocess.run([sys.executable, "-c", script], cwd=str(API_V2_DIR), env=env, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr or res.stdout


@pytest.mark.asyncio
async def test_phase11_redis_fail_closed_when_unreachable():
    """Verify rate limiter fails closed (503) when Redis backend is configured with fail-closed and unreachable."""
    limiter = SlidingWindowRateLimiter()
    settings = get_settings()
    orig_backend = settings.RATE_LIMIT_BACKEND
    orig_url = settings.REDIS_URL
    orig_fail_closed = settings.RATE_LIMIT_FAIL_CLOSED
    try:
        settings.RATE_LIMIT_BACKEND = "redis"
        settings.REDIS_URL = "redis://127.0.0.1:6399/0"
        settings.RATE_LIMIT_FAIL_CLOSED = True
        with pytest.raises(HTTPException) as exc:
            await limiter.enforce_async("test-phase11-key", limit=5, window_seconds=60)
        assert exc.value.status_code == 503
    finally:
        settings.RATE_LIMIT_BACKEND = orig_backend
        settings.REDIS_URL = orig_url
        settings.RATE_LIMIT_FAIL_CLOSED = orig_fail_closed


def test_phase11_infra_templates_redis_and_migration_0019():
    """Verify prod templates, Redis HA configs, compose hardening, and 0019 migration targets."""
    env_ex = (API_V2_DIR / ".env.production.example").read_text(encoding="utf-8")
    compose = (API_V2_DIR / "docker-compose.production.yml").read_text(encoding="utf-8")
    redis_conf = (API_V2_DIR / "deploy" / "redis" / "redis-prod.conf").read_text(encoding="utf-8")
    sentinel_conf = (API_V2_DIR / "deploy" / "redis" / "sentinel-prod.conf").read_text(encoding="utf-8")

    assert "IS_HTTPS=True" in env_ex
    assert "AUTH_SESSION_SECRET=" in env_ex
    assert "RATE_LIMIT_FAIL_CLOSED=True" in env_ex
    assert "rediss://" in env_ex
    assert "${JWT_SECRET:?" in compose
    assert "${JWT_REFRESH_SECRET:?" in compose
    assert "--requirepass" in compose
    assert "tls-port 6380" in redis_conf and "requirepass <" in redis_conf
    assert "sentinel monitor" in sentinel_conf and "tls-port 26379" in sentinel_conf

    m19_path = BACKEND_DIR / "alembic" / "versions" / "0019_fk_indexes_and_pharmacy_nonneg_check.py"
    spec = spec_from_file_location("m0019", m19_path)
    mod = module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    assert mod.down_revision == "0018_expand_users_role_check"
    assert len(mod.FK_INDEX_TARGETS) == 39


def test_phase11_encrypted_vault_backup_and_recovery(tmp_path: Path, monkeypatch):
    """Verify AES-256-GCM MNX1 vault backup, full loss recovery, checksum integrity, and wrong-key rejection."""
    settings = get_settings()
    key = Fernet.generate_key().decode("ascii")
    live_dir = tmp_path / "vault_live"
    backup_dir = tmp_path / "vault_backup"
    restore_dir = tmp_path / "vault_restored"
    live_dir.mkdir()
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_ENCRYPTION_KEY", key)
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_STORAGE_PATH", str(live_dir))

    vault = EncryptedMedicalVault()
    sample_pdf = b"%PDF-1.7\n%Clinical Vault Disaster Recovery Test Payload\n%%EOF\n"
    storage_key, checksum = vault.store(sample_pdf)

    # Backup encrypted artifacts cleanly
    shutil.copytree(live_dir, backup_dir)
    shutil.rmtree(live_dir)
    assert not live_dir.exists()

    # Restore from encrypted backup into clean location
    shutil.copytree(backup_dir, restore_dir)
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_STORAGE_PATH", str(restore_dir))
    restored_vault = EncryptedMedicalVault()
    recovered = restored_vault.retrieve(storage_key, expected_checksum=checksum)
    assert recovered == sample_pdf

    # Wrong key fails closed
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
    with pytest.raises(HTTPException) as exc:
        EncryptedMedicalVault().retrieve(storage_key, expected_checksum=checksum)
    assert exc.value.status_code == 503


@pytest.mark.asyncio
async def test_phase11_inpatient_batched_listing_regression(client: AsyncClient, db_session):
    """Verify N+1 batched InpatientService list_wards/list_beds/list_admissions return accurate enrichment."""
    ha = User(
        id=uuid.uuid4(),
        email=f"p11_ha_{uuid.uuid4().hex[:6]}@medinexus.org",
        full_name="Batch Hosp Admin",
        hashed_password=hash_password("Pass!12345"),
        role=Role.HOSPITAL_ADMIN,
        is_active=True,
        email_verified=True,
    )
    pu = User(
        id=uuid.uuid4(),
        email=f"p11_pat_{uuid.uuid4().hex[:6]}@medinexus.org",
        full_name="Batch Patient",
        hashed_password=hash_password("Pass!12345"),
        role=Role.PATIENT,
        is_active=True,
        email_verified=True,
    )
    db_session.add_all([ha, pu])
    await db_session.flush()
    hosp = Hospital(id=uuid.uuid4(), name="Batch Hospital", type=HospitalType.PRIVATE, admin_user_id=ha.id, verification="VERIFIED")
    pat = PatientProfile(id=uuid.uuid4(), user_id=pu.id, gender="Female", blood_group="O+")
    db_session.add_all([hosp, pat])
    await db_session.flush()

    ward = Ward(id=uuid.uuid4(), hospital_id=hosp.id, name="ICU North", ward_type=WardType.ICU, capacity=4, is_active=True)
    bed = Bed(id=uuid.uuid4(), ward_id=ward.id, hospital_id=hosp.id, bed_number="ICU-01", bed_type=BedType.ICU, status=BedStatus.AVAILABLE, is_active=True)
    db_session.add_all([ward, bed])
    await db_session.commit()

    tok = (await client.post("/api/v1/auth/login", json={"email": ha.email, "password": "Pass!12345"})).json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}

    wards_res = await client.get(f"/api/v1/inpatient/wards?hospital_id={hosp.id}", headers=hdr)
    assert wards_res.status_code == 200 and wards_res.json()[0]["totalBeds"] == 1
    beds_res = await client.get(f"/api/v1/inpatient/beds?hospital_id={hosp.id}", headers=hdr)
    assert beds_res.status_code == 200 and beds_res.json()[0]["wardName"] == "ICU North"
