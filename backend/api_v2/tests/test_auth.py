"""MediNexus AI API v2 - Authentication and RBAC Test Suite.

Validates all 16 required security, authentication, and authorization behaviors.
"""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi import Depends
import jwt
import pytest

from app.core.config import get_settings
from app.core.dependencies import require_roles
from app.core.security import decode_token
from app.main import app
from app.models.user import Role

# Attach test endpoints to verify require_roles dependency
@app.get("/api/v1/test/patient-only", dependencies=[Depends(require_roles(Role.PATIENT))])
async def patient_only_route():
    return {"message": "Patient access granted"}


@app.get("/api/v1/test/doctor-only", dependencies=[Depends(require_roles(Role.DOCTOR))])
async def doctor_only_route():
    return {"message": "Doctor access granted"}


@pytest.mark.asyncio
async def test_01_login_success(client, seed_patient):
    """1. Login success returns access_token, refresh_token, and token_type."""
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"
    assert len(data["access_token"]) > 20
    assert len(data["refresh_token"]) > 20


@pytest.mark.asyncio
async def test_02_invalid_password(client, seed_patient):
    """2. Invalid password returns 401 Unauthorized."""
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": "WrongPassword123!"},
    )
    assert response.status_code == 401
    data = response.json()
    assert data["detail"] == "Invalid email or password"


@pytest.mark.asyncio
async def test_03_unknown_user(client):
    """3. Unknown user returns 401 Unauthorized."""
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "nonexistent@medinexus.org", "password": "AnyPassword123!"},
    )
    assert response.status_code == 401
    data = response.json()
    assert data["detail"] == "Invalid email or password"


@pytest.mark.asyncio
async def test_04_inactive_user(client, seed_inactive_user):
    """4. Inactive user is rejected with 401 Unauthorized."""
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_inactive_user["email"], "password": seed_inactive_user["password"]},
    )
    assert response.status_code == 401
    data = response.json()
    assert "deactivated" in data["detail"].lower()


@pytest.mark.asyncio
async def test_05_access_token_validation(client, seed_patient):
    """5. Access token validation decodes valid claims and structure."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    access_token = login_res.json()["access_token"]
    payload = decode_token(access_token, expected_type="access")

    assert payload["sub"] == str(seed_patient["id"])
    assert payload["type"] == "access"
    assert "jti" in payload
    assert payload["exp"] > payload["iat"]


@pytest.mark.asyncio
async def test_06_auth_me_endpoint(client, seed_patient):
    """6. GET /auth/me returns safe profile information for the authenticated user."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    access_token = login_res.json()["access_token"]

    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(seed_patient["id"])
    assert data["email"] == seed_patient["email"]
    assert data["full_name"] == "Sarah Connor"
    assert data["roles"] == ["PATIENT"]
    assert data["is_active"] is True
    assert data["email_verified"] is True


@pytest.mark.asyncio
async def test_07_missing_token(client):
    """7. Missing token returns 401 Unauthorized."""
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert "WWW-Authenticate" in response.headers


@pytest.mark.asyncio
async def test_08_invalid_token(client):
    """8. Invalid token returns 401 Unauthorized."""
    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid.malformed.jwt.token"},
    )
    assert response.status_code == 401
    assert "invalid" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_09_expired_token(client, seed_patient):
    """9. Expired token returns 401 Unauthorized."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expired_payload = {
        "sub": str(seed_patient["id"]),
        "type": "access",
        "jti": "expired-jti-token",
        "iat": now - timedelta(hours=2),
        "exp": now - timedelta(hours=1),
    }
    expired_token = jwt.encode(
        expired_payload,
        settings.effective_jwt_secret,
        algorithm=settings.ALGORITHM,
    )

    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert response.status_code == 401
    assert "expired" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_10_refresh_token_success(client, seed_patient):
    """10. Refresh token rotation issues a new token pair and revokes the old refresh token."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    original_refresh = login_res.json()["refresh_token"]

    refresh_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": original_refresh},
    )
    assert refresh_res.status_code == 200
    refresh_data = refresh_res.json()
    assert "access_token" in refresh_data
    assert "refresh_token" in refresh_data
    assert refresh_data["refresh_token"] != original_refresh

    # Verify that the new access token is functional
    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {refresh_data['access_token']}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["email"] == seed_patient["email"]


@pytest.mark.asyncio
async def test_11_revoked_refresh_token_reuse(client, seed_patient):
    """11. Revoked refresh token cannot be reused and returns 401 Unauthorized."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    original_refresh = login_res.json()["refresh_token"]

    # First rotation succeeds
    first_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": original_refresh},
    )
    assert first_refresh.status_code == 200

    # Second attempt with the now-revoked token must fail
    second_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": original_refresh},
    )
    assert second_refresh.status_code == 401
    assert "revoked" in second_refresh.json()["detail"].lower()


@pytest.mark.asyncio
async def test_12_patient_role_authorization(client, seed_patient):
    """12. Patient role authorization succeeds for patient endpoints."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    token = login_res.json()["access_token"]

    response = await client.get(
        "/api/v1/test/patient-only",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json() == {"message": "Patient access granted"}


@pytest.mark.asyncio
async def test_13_doctor_role_authorization(client, seed_doctor):
    """13. Doctor role authorization succeeds for doctor endpoints."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_doctor["email"], "password": seed_doctor["password"]},
    )
    token = login_res.json()["access_token"]

    response = await client.get(
        "/api/v1/test/doctor-only",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json() == {"message": "Doctor access granted"}


@pytest.mark.asyncio
async def test_14_forbidden_role(client, seed_patient):
    """14. Authenticated user with insufficient role returns 403 Forbidden."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    patient_token = login_res.json()["access_token"]

    # Patient attempting to access doctor-only route
    response = await client.get(
        "/api/v1/test/doctor-only",
        headers={"Authorization": f"Bearer {patient_token}"},
    )
    assert response.status_code == 403
    assert "insufficient permissions" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_15_password_hash_not_returned(client, seed_patient):
    """15. Password hashes are never returned in any API responses."""
    # Check login response
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    login_text = login_res.text.lower()
    assert "password" not in login_text or "password123" not in login_text
    assert "argon2" not in login_text
    assert "hashed_password" not in login_text

    token = login_res.json()["access_token"]

    # Check /auth/me response
    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    me_text = me_res.text.lower()
    assert "password" not in me_text
    assert "hashed_password" not in me_text
    assert "argon2" not in me_text

    # Check /auth/protected-test response
    test_res = await client.get(
        "/api/v1/auth/protected-test",
        headers={"Authorization": f"Bearer {token}"},
    )
    test_text = test_res.text.lower()
    assert "password" not in test_text
    assert "hashed_password" not in test_text


@pytest.mark.asyncio
async def test_16_jwt_does_not_contain_phi(client, seed_patient):
    """16. JWT contains only minimal technical claims; zero PHI or sensitive data."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    tokens = login_res.json()

    for token_key, expected_type in [("access_token", "access"), ("refresh_token", "refresh")]:
        payload = decode_token(tokens[token_key], expected_type=expected_type)
        # Expected technical claims only
        allowed_keys = {"sub", "type", "jti", "iat", "exp"}
        assert set(payload.keys()) == allowed_keys, f"Found extra keys in {token_key}: {set(payload.keys()) - allowed_keys}"

        # Confirm absolute absence of medical / sensitive keys
        forbidden_substrings = [
            "medical", "phi", "diagnosis", "prescription", "condition",
            "treatment", "rx", "ehr", "clinical", "lab", "password"
        ]
        for key in payload:
            for forbidden in forbidden_substrings:
                assert forbidden not in key.lower()
                assert forbidden not in str(payload[key]).lower()


@pytest.mark.asyncio
async def test_17_protected_test_endpoint(client, seed_patient):
    """17. GET /api/v1/auth/protected-test returns expected verification payload."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    token = login_res.json()["access_token"]

    response = await client.get(
        "/api/v1/auth/protected-test",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Authentication successful"
    assert data["email"] == seed_patient["email"]
    assert "PATIENT" in data["roles"]


@pytest.mark.asyncio
async def test_18_logout_revokes_refresh_token(client, seed_patient):
    """18. POST /api/v1/auth/logout revokes the refresh token cleanly and blocks subsequent refresh."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    tokens = login_res.json()

    logout_res = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert logout_res.status_code == 200
    assert "logged out" in logout_res.json()["message"].lower()

    # Refresh attempt after logout MUST fail with 401
    refresh_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_res.status_code == 401


@pytest.mark.asyncio
async def test_19_auth_me_returns_primary_role_and_multi_roles(client, db_session, seed_patient):
    """19. GET /api/v1/auth/me exposes both authoritative primary role and assigned multi-role list."""
    from app.models.user import RoleCatalog, UserRoleAssociation

    role_cat = RoleCatalog(id=uuid.uuid4(), name=Role.DOCTOR, description="Doctor Role")
    db_session.add(role_cat)
    await db_session.flush()
    db_session.add(
        UserRoleAssociation(id=uuid.uuid4(), user_id=seed_patient["id"], role_id=role_cat.id)
    )
    await db_session.commit()

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    token = login_res.json()["access_token"]

    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_res.status_code == 200
    me_data = me_res.json()
    assert me_data["role"] == "PATIENT"
    assert sorted(me_data["roles"]) == ["DOCTOR", "PATIENT"]

    # Backend-authoritative role check allows DOCTOR route when multi-role assigned in DB
    doc_res = await client.get(
        "/api/v1/test/doctor-only",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert doc_res.status_code == 200


@pytest.mark.asyncio
async def test_20_demo_token_rejected_by_backend(client):
    """20. Forged or dev-demo Bearer tokens are strictly rejected by backend JWT auth."""
    res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer dev-demo-system_admin-token"},
    )
    assert res.status_code == 401
