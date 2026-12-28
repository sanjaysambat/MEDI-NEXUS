"""MediNexus AI API v2 - Patient Domain API Test Suite.

Validates:
- Patient profile creation, duplicate prevention, and role gating
- Patient self-profile retrieval and updates
- Field modification restrictions (ownership, role, auth fields blocked)
- Doctor clinical read access by patient ID and 404 handling
- RBAC enforcement across PATIENT, DOCTOR, and other roles
- Strict IDOR and ownership protection
- Absence of sensitive security and PHI data in responses and tokens
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token
from app.models.appointment import Appointment, AppointmentStatus
from app.models.doctor import DoctorProfile, VerificationStatus


async def _get_token(client: AsyncClient, email: str, password: str) -> str:
    """Helper to authenticate and return access token."""
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, f"Login failed for {email}: {res.text}"
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_01_patient_can_create_own_profile(client: AsyncClient, seed_patient: dict):
    """1. Patient can create own patient profile with demographic data."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    payload = {
        "date_of_birth": "1990-05-15",
        "gender": "Female",
        "blood_group": "O+",
        "address": "42 Cyberdyne Blvd",
        "city": "Los Angeles",
        "state": "California",
        "country": "USA",
        "emergency_notes": "Allergic to penicillin",
    }
    response = await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["user_id"] == str(seed_patient["id"])
    assert data["full_name"] == "Sarah Connor"
    assert data["email"] == seed_patient["email"]
    assert data["date_of_birth"] == "1990-05-15"
    assert data["gender"] == "Female"
    assert data["blood_group"] == "O+"
    assert data["emergency_notes"] == "Allergic to penicillin"
    assert "id" in data
    assert "password" not in data
    assert "hashed_password" not in data


@pytest.mark.asyncio
async def test_02_patient_cannot_create_second_profile(client: AsyncClient, seed_patient: dict):
    """2. Patient cannot create duplicate patient profiles (409 Conflict)."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    payload = {"gender": "Female", "blood_group": "A+"}
    first_res = await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert first_res.status_code == 201

    second_res = await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert second_res.status_code == 409
    assert "already exists" in second_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_03_create_profile_unauthenticated_rejected(client: AsyncClient):
    """3. Unauthenticated requests to create patient profile are rejected with 401."""
    response = await client.post("/api/v1/patients/profile", json={"gender": "Male"})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_04_doctor_cannot_create_patient_profile(client: AsyncClient, seed_doctor: dict):
    """4. Doctor token attempting to create a patient profile returns 403 Forbidden."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    response = await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"gender": "Male"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_05_other_roles_cannot_create_patient_profile(client: AsyncClient, seed_admin: dict):
    """5. Non-patient roles (e.g. SYSTEM_ADMIN) return 403 Forbidden on patient profile creation."""
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    response = await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"gender": "Other"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_06_patient_can_retrieve_own_profile(client: AsyncClient, seed_patient: dict):
    """6. Patient can retrieve their own profile via GET /patients/profile."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Create profile first
    await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"blood_group": "B+", "city": "Los Angeles"},
    )

    response = await client.get(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["user_id"] == str(seed_patient["id"])
    assert data["blood_group"] == "B+"
    assert data["city"] == "Los Angeles"
    assert data["full_name"] == "Sarah Connor"


@pytest.mark.asyncio
async def test_07_unauthenticated_profile_retrieval_rejected(client: AsyncClient):
    """7. GET /patients/profile without credentials returns 401."""
    response = await client.get("/api/v1/patients/profile")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_08_doctor_cannot_use_patient_self_profile_endpoint(client: AsyncClient, seed_doctor: dict):
    """8. Doctor token accessing GET /patients/profile returns 403 Forbidden."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    response = await client.get(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_09_other_roles_cannot_use_patient_self_endpoint(client: AsyncClient, seed_admin: dict):
    """9. Non-patient roles return 403 on GET /patients/profile."""
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    response = await client.get(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_10_patient_can_update_allowed_profile_fields(client: AsyncClient, seed_patient: dict):
    """10. Patient can update safe demographic fields via PATCH /patients/profile."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Create initial profile
    await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"gender": "Female", "blood_group": "O-", "city": "Pasadena"},
    )

    # Update profile
    patch_payload = {
        "blood_group": "O+",
        "city": "San Francisco",
        "emergency_notes": "Updated contact: Dr. Silberman",
    }
    response = await client.patch(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json=patch_payload,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["blood_group"] == "O+"
    assert data["city"] == "San Francisco"
    assert data["emergency_notes"] == "Updated contact: Dr. Silberman"
    assert data["gender"] == "Female"  # Unchanged field retained


@pytest.mark.asyncio
async def test_11_patient_cannot_modify_user_ownership(client: AsyncClient, seed_patient: dict):
    """11. Patient cannot alter user_id ownership via PATCH (rejected with 422)."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"city": "Los Angeles"},
    )

    response = await client.patch(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_id": str(uuid.uuid4())},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_12_patient_cannot_modify_role(client: AsyncClient, seed_patient: dict):
    """12. Role modification is strictly forbidden in patient profile update."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"city": "Los Angeles"},
    )

    response = await client.patch(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"role": "DOCTOR"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_13_patient_cannot_modify_security_fields(client: AsyncClient, seed_patient: dict):
    """13. Security and internal authentication fields cannot be modified via patient API."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"city": "Los Angeles"},
    )

    for field, val in [
        ("is_active", False),
        ("password", "HackedPass123!"),
        ("hashed_password", "new-hash"),
        ("email_verified", True),
    ]:
        res = await client.patch(
            "/api/v1/patients/profile",
            headers={"Authorization": f"Bearer {token}"},
            json={field: val},
        )
        assert res.status_code == 422, f"Allowed forbidden field: {field}"


@pytest.mark.asyncio
async def test_14_unexpected_fields_rejected(client: AsyncClient, seed_patient: dict):
    """14. Extra unrecognized fields in payload return 422 Unprocessable Entity."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    response = await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"city": "Los Angeles", "malicious_injected_column": "exploit"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_15_doctor_can_retrieve_patient_profile_by_id(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_doctor: dict
):
    """15. Verified doctor with care relationship can retrieve patient profile by patient ID."""
    doc_prof = DoctorProfile(
        id=uuid.uuid4(),
        user_id=seed_doctor["id"],
        specialty="Internal Medicine",
        registration_number=f"PAT15-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db_session.add(doc_prof)
    await db_session.flush()
    db_session.add(
        Appointment(
            patient_user_id=seed_patient["id"],
            doctor_id=doc_prof.id,
            start_time=now,
            end_time=now + timedelta(minutes=30),
            status=AppointmentStatus.CONFIRMED,
            reason="Clinical consultation",
        )
    )
    await db_session.commit()

    patient_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doctor_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Create patient profile
    create_res = await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {patient_token}"},
        json={"gender": "Female", "blood_group": "AB+", "city": "Los Angeles"},
    )
    patient_profile_id = create_res.json()["id"]

    # Doctor requests patient profile
    doc_res = await client.get(
        f"/api/v1/patients/{patient_profile_id}",
        headers={"Authorization": f"Bearer {doctor_token}"},
    )
    assert doc_res.status_code == 200
    data = doc_res.json()
    assert data["id"] == patient_profile_id
    assert data["user_id"] == str(seed_patient["id"])
    assert data["full_name"] == "Sarah Connor"
    assert data["blood_group"] == "AB+"


@pytest.mark.asyncio
async def test_16_doctor_receives_404_for_nonexistent_patient(client: AsyncClient, seed_doctor: dict):
    """16. Doctor receives 404 Not Found when patient ID does not exist."""
    doctor_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    random_id = uuid.uuid4()

    response = await client.get(
        f"/api/v1/patients/{random_id}",
        headers={"Authorization": f"Bearer {doctor_token}"},
    )
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_17_patient_cannot_use_doctor_lookup_endpoint(
    client: AsyncClient, seed_patient: dict
):
    """17. Patient token accessing GET /patients/{id} returns 403 Forbidden."""
    patient_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    random_id = uuid.uuid4()

    response = await client.get(
        f"/api/v1/patients/{random_id}",
        headers={"Authorization": f"Bearer {patient_token}"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_18_other_roles_cannot_use_doctor_endpoint(client: AsyncClient, seed_admin: dict):
    """18. Non-doctor roles return 403 on GET /patients/{patient_id}."""
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    random_id = uuid.uuid4()

    response = await client.get(
        f"/api/v1/patients/{random_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_19_idor_patient_a_cannot_access_patient_b_profile(
    client: AsyncClient, seed_patient: dict, seed_patient_two: dict
):
    """19. Patient A calling GET /patients/profile always gets Patient A data, never Patient B."""
    token_a = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token_b = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    # Create profiles for both patients
    await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"city": "Los Angeles", "blood_group": "A+"},
    )
    await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"city": "New York", "blood_group": "B-"},
    )

    # Patient A gets own profile
    res_a = await client.get(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert res_a.status_code == 200
    assert res_a.json()["city"] == "Los Angeles"
    assert res_a.json()["blood_group"] == "A+"
    assert res_a.json()["user_id"] == str(seed_patient["id"])
    assert res_a.json()["user_id"] != str(seed_patient_two["id"])


@pytest.mark.asyncio
async def test_20_idor_patient_a_cannot_update_patient_b(
    client: AsyncClient, seed_patient: dict, seed_patient_two: dict
):
    """20. Patient A calling PATCH /patients/profile updates only Patient A's record."""
    token_a = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token_b = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"city": "Los Angeles"},
    )
    await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"city": "New York"},
    )

    # Patient A updates profile
    await client.patch(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"city": "San Diego"},
    )

    # Verify Patient B's profile was not affected
    res_b = await client.get(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert res_b.json()["city"] == "New York"


@pytest.mark.asyncio
async def test_21_client_supplied_user_id_ignored_or_rejected(
    client: AsyncClient, seed_patient: dict, seed_patient_two: dict
):
    """21. Passing user_id in body is rejected, preventing client ownership override."""
    token_a = await _get_token(client, seed_patient["email"], seed_patient["password"])

    response = await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"user_id": str(seed_patient_two["id"]), "city": "Los Angeles"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_22_password_hash_and_secrets_never_returned(
    client: AsyncClient, seed_patient: dict, seed_doctor: dict
):
    """22. Password hashes, salt, and security tokens are absent from all patient responses."""
    patient_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doctor_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    create_res = await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {patient_token}"},
        json={"city": "Los Angeles", "blood_group": "O+"},
    )
    patient_id = create_res.json()["id"]

    for res in [
        create_res,
        await client.get("/api/v1/patients/profile", headers={"Authorization": f"Bearer {patient_token}"}),
        await client.patch("/api/v1/patients/profile", headers={"Authorization": f"Bearer {patient_token}"}, json={"city": "Santa Monica"}),
        await client.get(f"/api/v1/patients/{patient_id}", headers={"Authorization": f"Bearer {doctor_token}"}),
    ]:
        body = res.text.lower()
        assert "password" not in body
        assert "hashed_password" not in body
        assert "argon2" not in body
        assert "token" not in body or "token_type" not in body


@pytest.mark.asyncio
async def test_23_jwt_remains_free_of_phi(client: AsyncClient, seed_patient: dict):
    """23. Validates that tokens used for patient API contain zero medical data or PHI."""
    patient_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = decode_token(patient_token, expected_type="access")

    assert set(payload.keys()) == {"sub", "type", "jti", "iat", "exp"}
    forbidden = ["patient", "blood", "medical", "doctor", "notes", "phi", "emergency", "address"]
    for k, v in payload.items():
        for term in forbidden:
            assert term not in k.lower()
            assert term not in str(v).lower()


@pytest.mark.asyncio
async def test_24_patient_profile_not_found_returns_404(client: AsyncClient, seed_patient: dict):
    """24. GET /patients/profile when profile has not been created yet returns 404."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    response = await client.get(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()
