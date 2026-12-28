"""P2 Phase 13 External Infrastructure Integration, PG SSL, Docker, Backup & Runbook Tests."""

import os
from pathlib import Path
import ssl

from cryptography.fernet import Fernet
from cryptography.exceptions import InvalidTag
import pytest

from app.core.config import Settings
from scripts.encrypted_backup_verify import decrypt_file_aes256_gcm, encrypt_file_aes256_gcm

API_V2_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = API_V2_DIR.parent
REPO_ROOT = BACKEND_DIR.parent
FRONTEND_DIR = REPO_ROOT / "frontend"


def test_phase13_managed_postgres_ssl_normalization_and_validation():
    """Verify DB_SSL_MODE SSL context construction, sslmode->ssl URL normalization, and prod TLS check."""
    valid_key = Fernet.generate_key().decode("ascii")
    cfg = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        QA_UNIFIED_AUTH_ENABLED=False,
        JWT_SECRET="p13-jwt-secret-strong-32chars-minimum-1",
        JWT_REFRESH_SECRET="p13-refresh-secret-strong-32chars-minimum-2",
        AUTH_SESSION_SECRET="p13-session-secret-strong-32chars-minimum-3",
        MEDICAL_DOCUMENT_ENCRYPTION_KEY=valid_key,
        RATE_LIMIT_BACKEND="redis",
        REDIS_URL="rediss://:pass@redis.internal:6380/0",
        DATABASE_URL="postgresql://appuser:strongpass@db.internal:5432/medinexus?sslmode=require",
        DB_SSL_MODE="verify-full",
    )
    cfg.validate_production_readiness()
    assert cfg.async_database_url.startswith("postgresql+asyncpg://")
    assert "?ssl=require" in cfg.async_database_url
    connect_args = cfg.db_ssl_connect_args
    assert isinstance(connect_args.get("ssl"), ssl.SSLContext)
    assert connect_args["ssl"].verify_mode == ssl.CERT_REQUIRED
    assert connect_args["ssl"].check_hostname is True

    with pytest.raises(RuntimeError, match="PostgreSQL TLS"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            QA_UNIFIED_AUTH_ENABLED=False,
            JWT_SECRET="p13-jwt-secret-strong-32chars-minimum-1",
            JWT_REFRESH_SECRET="p13-refresh-secret-strong-32chars-minimum-2",
            AUTH_SESSION_SECRET="p13-session-secret-strong-32chars-minimum-3",
            MEDICAL_DOCUMENT_ENCRYPTION_KEY=valid_key,
            RATE_LIMIT_BACKEND="redis",
            REDIS_URL="rediss://:pass@redis.internal:6380/0",
            DATABASE_URL="postgresql://appuser:strongpass@db.internal:5432/medinexus?sslmode=disable",
        ).validate_production_readiness()


def test_phase13_frontend_dockerfile_standalone_and_ci_security_scans():
    """Verify frontend Dockerfile, .dockerignore, standalone output, and CI CVE/Trivy checks."""
    fe_dockerfile = (FRONTEND_DIR / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM node:20-alpine" in fe_dockerfile
    assert "USER nextjs" in fe_dockerfile
    assert ".next/standalone" in fe_dockerfile
    assert "http://127.0.0.1:3000/login" in fe_dockerfile

    assert (FRONTEND_DIR / ".dockerignore").is_file()
    next_cfg = (FRONTEND_DIR / "next.config.mjs").read_text(encoding="utf-8")
    assert 'output: "standalone"' in next_cfg

    ci_yml = (REPO_ROOT / ".github" / "workflows" / "api-v2-ci.yml").read_text(encoding="utf-8")
    assert "pip-audit" in ci_yml
    assert "npm audit" in ci_yml
    assert "aquasecurity/trivy-action" in ci_yml
    assert "frontend/Dockerfile" in ci_yml

    rel_yml = (REPO_ROOT / ".github" / "workflows" / "api-v2-release.yml").read_text(encoding="utf-8")
    assert "medinexus-frontend:" in rel_yml


def test_phase13_encrypted_backup_aes256gcm_roundtrip_and_tamper_rejection(tmp_path: Path):
    """Verify MNXB1 AES-256-GCM backup encryption detects tampering and preserves SHA-256 on decrypt."""
    src = tmp_path / "sample.dump"
    enc = tmp_path / "sample.dump.enc"
    restored = tmp_path / "sample.restored.dump"
    src.write_bytes(b"PGDMP-SYNTHETIC-BACKUP-PAYLOAD-PHASE13" * 25)

    key = os.urandom(32)
    sha_orig = encrypt_file_aes256_gcm(src, enc, key)
    assert enc.read_bytes().startswith(b"MNXB1")

    sha_rest = decrypt_file_aes256_gcm(enc, restored, key)
    assert sha_rest == sha_orig
    assert restored.read_bytes() == src.read_bytes()

    # Tamper one ciphertext byte -> must fail authentication tag
    tampered = bytearray(enc.read_bytes())
    tampered[-1] ^= 0xFF
    enc.write_bytes(bytes(tampered))
    with pytest.raises(InvalidTag):
        decrypt_file_aes256_gcm(enc, restored, key)


def test_phase13_observability_templates_and_seven_operational_runbooks_present():
    """Verify Prometheus/Alertmanager templates and all 7 operational runbooks exist."""
    obs_dir = API_V2_DIR / "deploy" / "observability"
    assert (obs_dir / "prometheus.yml.example").is_file()
    assert (obs_dir / "alertmanager.yml.example").is_file()
    assert (obs_dir / "prometheus-alerts.example.yml").is_file()

    runbook_dir = REPO_ROOT / "docs" / "runbooks"
    expected_runbooks = (
        "01-deployment-preparation-runbook.md",
        "02-database-migration-runbook.md",
        "03-rollback-runbook.md",
        "04-redis-failover-runbook.md",
        "05-backup-and-restore-runbook.md",
        "06-security-incident-response-runbook.md",
        "07-service-outage-recovery-runbook.md",
    )
    for fname in expected_runbooks:
        fpath = runbook_dir / fname
        assert fpath.is_file(), f"Missing runbook {fname}"
        assert len(fpath.read_text(encoding="utf-8")) > 200
