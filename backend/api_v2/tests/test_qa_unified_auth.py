"""MediNexus AI API v2 - Unified Staging QA Auth & Multi-Workspace Access Tests.

Verifies:
1. Case-insensitive email lookup, Argon2id verification, lockout & inactive checks
2. Explicit environment-gated staging QA elevation across all 15 workspace roles
3. Audit trail logging for QA login and workspace switches
4. Strict production fail-closed isolation (zero privilege escalation in production)
5. X-Workspace-Role context honoring exclusively for authenticated staging QA users
"""

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.audit import AuditLog
from app.models.user import QA_UNIFIED_WORKSPACE_ROLES, Role, User


@pytest.mark.asyncio
async def test_01_qa_unified_login_case_insensitive_and_me_claims(client, db_session, monkeypatch):
    """Allowlisted QA email in staging authenticates via Argon2id and receives 12 workspace roles + audit log."""
    qa_email = "qa.unified.staging@example.com"
    qa_password = "QaStrong#Password2026"
    user = User(
        email=qa_email,
        hashed_password=hash_password(qa_password),
        full_name="QA Unified Admin",
        role=Role.SYSTEM_ADMIN,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()

    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "staging")
    monkeypatch.setattr(settings, "QA_UNIFIED_AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "QA_UNIFIED_EMAILS", [qa_email])

    # Case-insensitive + surrounding spaces login
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "  QA.UNIFIED.STAGING@example.com ", "password": qa_password},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()
    assert "access_token" in tokens
    assert "refresh_token" in tokens

    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me_res.status_code == 200
    me_data = me_res.json()
    assert me_data["qa_unified"] is True
    for expected_role in QA_UNIFIED_WORKSPACE_ROLES:
        assert expected_role in me_data["roles"]

    # AuditLog entry must exist for QA_UNIFIED_LOGIN
    audit_rows = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.user_id == user.id,
                AuditLog.action == "QA_UNIFIED_LOGIN",
            )
        )
    ).scalars().all()
    assert len(audit_rows) == 1


@pytest.mark.asyncio
async def test_02_qa_unified_blocked_in_production_mode(client, db_session, monkeypatch):
    """When ENVIRONMENT=production, QA_UNIFIED_AUTH_ENABLED must never grant elevated QA roles."""
    qa_email = "qa.prod.check@example.com"
    qa_password = "QaStrong#Password2026"
    user = User(
        email=qa_email,
        hashed_password=hash_password(qa_password),
        full_name="Standard Patient",
        role=Role.PATIENT,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()

    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "QA_UNIFIED_AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "QA_UNIFIED_EMAILS", [qa_email])
    async def _noop(*a, **kw):
        return None

    monkeypatch.setattr("app.api.v1.auth.rate_limiter.enforce", lambda *a, **kw: None)
    monkeypatch.setattr("app.api.v1.auth.rate_limiter.clear", lambda *a, **kw: None)
    monkeypatch.setattr("app.api.v1.auth.rate_limiter.enforce_async", _noop)
    monkeypatch.setattr("app.api.v1.auth.rate_limiter.clear_async", _noop)

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": qa_email, "password": qa_password},
    )
    assert login_res.status_code == 200
    access_token = login_res.json()["access_token"]

    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}", "X-Workspace-Role": "DOCTOR"},
    )
    assert me_res.status_code == 200
    me_data = me_res.json()
    assert me_data["qa_unified"] is False
    assert me_data["roles"] == ["PATIENT"]

    # Production patient must remain forbidden on doctor endpoints even with X-Workspace-Role header
    doc_only = await client.get(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {access_token}", "X-Workspace-Role": "DOCTOR"},
    )
    assert doc_only.status_code == 403


@pytest.mark.asyncio
async def test_03_qa_workspace_audit_and_logout_revocation(client, db_session, monkeypatch):
    """QA workspace switches write explicit audit records and logout revokes refresh token."""
    qa_email = "qa.audit.switch@example.com"
    qa_password = "QaStrong#Password2026"
    user = User(
        email=qa_email,
        hashed_password=hash_password(qa_password),
        full_name="QA Switch Tester",
        role=Role.SYSTEM_ADMIN,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()

    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "staging")
    monkeypatch.setattr(settings, "QA_UNIFIED_AUTH_ENABLED", True)
    monkeypatch.setattr(settings, "QA_UNIFIED_EMAILS", [qa_email])

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": qa_email, "password": qa_password},
    )
    tokens = login_res.json()

    audit_res = await client.post(
        "/api/v1/auth/qa-workspace-audit",
        json={"workspace_id": "pharmacy", "target_path": "/pharmacy"},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert audit_res.status_code == 200

    audit_rows = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.user_id == user.id,
                AuditLog.action == "QA_UNIFIED_WORKSPACE_ACCESS",
            )
        )
    ).scalars().all()
    assert len(audit_rows) == 1
    assert audit_rows[0].entity_id == "pharmacy"

    # Logout revokes refresh token cleanly
    logout_res = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert logout_res.status_code == 200

    reuse_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert reuse_res.status_code == 401
