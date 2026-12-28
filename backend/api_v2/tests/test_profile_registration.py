"""MediNexus AI API v2 - User Registration & Profile Management Tests.

Validates:
- Public self-registration (PATIENT, DOCTOR)
- Role guardrails (privilege escalation prevention for SYSTEM_ADMIN, HOSPITAL_ADMIN, etc.)
- Strong password complexity validation
- Duplicate email prevention and case normalization
- Authenticated profile inspection and safe self-updates
- Disallowance of sensitive fields (ID, role, is_active, password) in profile updates
- Password change flow with credential verification and refresh token invalidation
- Prevention of IDOR vulnerabilities
"""

from httpx import AsyncClient
import pytest

from app.models.user import Role


@pytest.mark.asyncio
async def test_01_successful_patient_registration(client: AsyncClient):
    """Verify standard patient self-registration succeeds."""
    payload = {
        "email": "new.patient@medinexus.org",
        "password": "StrongPatientPass123!",
        "full_name": "Alexander Hamilton",
        "phone": "+15551234567",
        "role": "PATIENT",
    }
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "new.patient@medinexus.org"
    assert data["full_name"] == "Alexander Hamilton"
    assert data["role"] == "PATIENT"
    assert data["is_active"] is True
    assert data["email_verified"] is False
    assert "id" in data
    assert "password" not in data
    assert "hashed_password" not in data


@pytest.mark.asyncio
async def test_02_successful_doctor_registration(client: AsyncClient):
    """Verify doctor self-registration succeeds with appropriate public role."""
    payload = {
        "email": "new.doctor@medinexus.org",
        "password": "StrongDoctorPass123!",
        "full_name": "Dr. Allison Cameron",
        "phone": "+15559876543",
        "role": "DOCTOR",
    }
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "new.doctor@medinexus.org"
    assert data["role"] == "DOCTOR"


@pytest.mark.asyncio
async def test_03_duplicate_email_prevention(client: AsyncClient):
    """Verify attempting to register an existing email returns 409 Conflict."""
    payload = {
        "email": "duplicate.test@medinexus.org",
        "password": "StrongPassword123!",
        "full_name": "Original User",
        "role": "PATIENT",
    }
    first_res = await client.post("/api/v1/auth/register", json=payload)
    assert first_res.status_code == 201

    duplicate_res = await client.post("/api/v1/auth/register", json=payload)
    assert duplicate_res.status_code == 409
    assert "already exists" in duplicate_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_04_email_normalization(client: AsyncClient):
    """Verify email is normalized to lowercase and case-variant duplicates are rejected."""
    payload = {
        "email": "MixedCase.User@Medinexus.ORG",
        "password": "StrongPassword123!",
        "full_name": "Case User",
        "role": "PATIENT",
    }
    res = await client.post("/api/v1/auth/register", json=payload)
    assert res.status_code == 201
    assert res.json()["email"] == "mixedcase.user@medinexus.org"

    # Attempt registration with all lowercase or different casing
    dup_res = await client.post(
        "/api/v1/auth/register",
        json={**payload, "email": "MIXEDCASE.USER@medinexus.org"},
    )
    assert dup_res.status_code == 409

    # Verify user can log in with either casing
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "MIXEDCASE.USER@medinexus.org", "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "weak_password,reason",
    [
        ("Short1!", "Length < 8"),
        ("alllowercase123!", "No uppercase"),
        ("ALLUPPERCASE123!", "No lowercase"),
        ("NoNumbersHere!", "No numbers"),
        ("NoSpecialChar123", "No special character"),
    ],
)
async def test_05_weak_password_validation(client: AsyncClient, weak_password: str, reason: str):
    """Verify passwords failing complexity rules are rejected with 422."""
    payload = {
        "email": "weakpass.test@medinexus.org",
        "password": weak_password,
        "full_name": "Weak Pass User",
        "role": "PATIENT",
    }
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422, f"Failed for {reason}: {response.text}"


@pytest.mark.asyncio
async def test_06_missing_required_fields(client: AsyncClient):
    """Verify missing required fields return 422."""
    # Missing full_name
    res1 = await client.post(
        "/api/v1/auth/register",
        json={"email": "missing.name@medinexus.org", "password": "StrongPassword123!"},
    )
    assert res1.status_code == 422

    # Missing email
    res2 = await client.post(
        "/api/v1/auth/register",
        json={"full_name": "Missing Email", "password": "StrongPassword123!"},
    )
    assert res2.status_code == 422


@pytest.mark.asyncio
async def test_07_invalid_role_rejected(client: AsyncClient):
    """Verify non-existent role returns 422."""
    payload = {
        "email": "invalid.role@medinexus.org",
        "password": "StrongPassword123!",
        "full_name": "Invalid Role User",
        "role": "SUPER_ADMIN_CUSTOM",
    }
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "forbidden_role",
    [
        "SYSTEM_ADMIN",
        "HOSPITAL_ADMIN",
        "LAB_ADMIN",
        "PHARMACY_ADMIN",
        "INSURANCE_AGENT",
    ],
)
async def test_08_privileged_role_escalation_blocked(client: AsyncClient, forbidden_role: str):
    """Verify attempts to self-register with privileged roles are strictly blocked."""
    payload = {
        "email": f"hacker.{forbidden_role.lower()}@medinexus.org",
        "password": "HackerPassword123!",
        "full_name": "Malicious User",
        "role": forbidden_role,
    }
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422
    assert "privileged" in response.text.lower() or "cannot be self-registered" in response.text.lower()


@pytest.mark.asyncio
async def test_09_authenticated_profile_retrieval(client: AsyncClient, seed_patient: dict):
    """Verify GET /auth/profile returns authenticated user profile."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    token = login_res.json()["access_token"]

    response = await client.get(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(seed_patient["id"])
    assert data["email"] == seed_patient["email"]
    assert data["full_name"] == "Sarah Connor"
    assert data["role"] == "PATIENT"
    assert "PATIENT" in data["roles"]
    assert data["is_active"] is True
    assert data["email_verified"] is True
    assert "created_at" in data
    assert "password" not in data
    assert "hashed_password" not in data


@pytest.mark.asyncio
async def test_10_unauthenticated_profile_rejection(client: AsyncClient):
    """Verify GET /auth/profile without token returns 401 Unauthorized."""
    response = await client.get("/api/v1/auth/profile")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_11_profile_update_permitted_fields(client: AsyncClient, seed_patient: dict):
    """Verify authenticated user can update safe fields (full_name, phone)."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    token = login_res.json()["access_token"]

    update_res = await client.patch(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"full_name": "Sarah Connor Updated", "phone": "+19998887777"},
    )
    assert update_res.status_code == 200
    data = update_res.json()
    assert data["full_name"] == "Sarah Connor Updated"
    assert data["phone"] == "+19998887777"

    # Verify persistence
    profile_res = await client.get(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert profile_res.json()["full_name"] == "Sarah Connor Updated"
    assert profile_res.json()["phone"] == "+19998887777"


@pytest.mark.asyncio
async def test_12_cannot_escalate_role_via_profile_update(client: AsyncClient, seed_patient: dict):
    """Verify client cannot change role through profile update."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    token = login_res.json()["access_token"]

    # Attempt to elevate role to SYSTEM_ADMIN
    res = await client.patch(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"role": "SYSTEM_ADMIN"},
    )
    assert res.status_code == 422

    # Verify role remains unchanged
    profile_res = await client.get(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert profile_res.json()["role"] == "PATIENT"


@pytest.mark.asyncio
async def test_13_cannot_change_id_via_profile_update(client: AsyncClient, seed_patient: dict):
    """Verify client cannot alter their user UUID."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    token = login_res.json()["access_token"]

    res = await client.patch(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"id": "00000000-0000-0000-0000-000000000000"},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_14_cannot_modify_security_fields_via_profile_update(client: AsyncClient, seed_patient: dict):
    """Verify client cannot manipulate is_active, email_verified, or password via profile update."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    token = login_res.json()["access_token"]

    for forbidden_field, value in [
        ("is_active", False),
        ("email_verified", True),
        ("hashed_password", "fake-hash"),
        ("password", "new-password"),
        ("failed_logins", 0),
        ("email", "hijack@example.com"),
    ]:
        res = await client.patch(
            "/api/v1/auth/profile",
            headers={"Authorization": f"Bearer {token}"},
            json={forbidden_field: value},
        )
        assert res.status_code == 422, f"Allowed forbidden field {forbidden_field}"


@pytest.mark.asyncio
async def test_15_successful_password_change(client: AsyncClient, seed_patient: dict):
    """Verify authenticated password change flow."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    token = login_res.json()["access_token"]
    refresh_token = login_res.json()["refresh_token"]

    # Execute password change
    change_res = await client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "current_password": seed_patient["password"],
            "new_password": "BrandNewPassword456!",
        },
    )
    assert change_res.status_code == 200
    assert "successfully" in change_res.json()["message"].lower()

    # 1. Old password must no longer work
    old_login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    assert old_login_res.status_code == 401

    # 2. New password must work
    new_login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": "BrandNewPassword456!"},
    )
    assert new_login_res.status_code == 200
    assert "access_token" in new_login_res.json()

    # 3. Existing refresh tokens must be revoked
    revoked_refresh_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert revoked_refresh_res.status_code == 401
    assert "revoked" in revoked_refresh_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_16_password_change_wrong_current_password(client: AsyncClient, seed_patient: dict):
    """Verify password change with invalid current password returns 400."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    token = login_res.json()["access_token"]

    change_res = await client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "current_password": "CompletelyWrongPassword123!",
            "new_password": "BrandNewPassword456!",
        },
    )
    assert change_res.status_code == 400
    assert "incorrect" in change_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_17_password_change_weak_new_password(client: AsyncClient, seed_patient: dict):
    """Verify password change with weak new password returns 422."""
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    token = login_res.json()["access_token"]

    change_res = await client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "current_password": seed_patient["password"],
            "new_password": "short",
        },
    )
    assert change_res.status_code == 422


@pytest.mark.asyncio
async def test_18_idor_prevention(client: AsyncClient, seed_patient: dict, seed_doctor: dict):
    """Verify profile operations bind strictly to the authenticated token, making IDOR impossible."""
    # Patient token
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": seed_patient["email"], "password": seed_patient["password"]},
    )
    patient_token = login_res.json()["access_token"]

    # Patient fetching profile gets patient data, never doctor data
    res = await client.get(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {patient_token}"},
    )
    assert res.status_code == 200
    assert res.json()["id"] == str(seed_patient["id"])
    assert res.json()["email"] == seed_patient["email"]
    assert res.json()["id"] != str(seed_doctor["id"])
