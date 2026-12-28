"""MediNexus AI API v2 - Doctor Domain API Test Suite.

Validates:
- Doctor profile creation, duplicate prevention, and role gating
- Doctor self-profile retrieval and updates
- Field modification restrictions (ownership, role, auth fields, self-verification blocked)
- Public directory discovery with verification filtering and sanitized outputs
- Search and filtering by specialty, alias, and name
- RBAC enforcement across DOCTOR, PATIENT, and SYSTEM_ADMIN roles
- Strict IDOR and ownership protection
- Absence of sensitive security and private credentials in public outputs and JWTs
- Regression safety with existing Auth and Patient domains
"""

import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType


async def _get_token(client: AsyncClient, email: str, password: str) -> str:
    """Helper to authenticate and return access token."""
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, f"Login failed for {email}: {res.text}"
    return res.json()["access_token"]


# ============================================================================
# 1. DOCTOR PROFILE CREATION TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_01_doctor_can_create_own_profile(client: AsyncClient, seed_doctor: dict):
    """1. Doctor can initialize their own professional profile (verification starts as PENDING)."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    payload = {
        "specialty": "Cardiology",
        "sub_specialty": "Electrophysiology",
        "qualification": "MD, DM Cardiology",
        "registration_number": "MED-REG-1001",
        "experience_years": 15,
        "languages": "English, German",
        "bio": "Experienced clinical electrophysiologist specializing in arrhythmias.",
        "consultation_fee": 150.0,
        "consultation_modes": "In-person, Video",
        "work_start_hour": 8,
        "work_end_hour": 16,
        "slot_minutes": 30,
    }
    response = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["user_id"] == str(seed_doctor["id"])
    assert data["name"] == "Dr. Gregory House"
    assert data["email"] == seed_doctor["email"]
    assert data["specialty"] == "Cardiology"
    assert data["sub_specialty"] == "Electrophysiology"
    assert data["qualification"] == "MD, DM Cardiology"
    assert data["registration_number"] == "MED-REG-1001"
    assert data["experience_years"] == 15
    assert data["consultation_fee"] == 150.0
    assert data["verification"] == "PENDING"
    assert "id" in data
    assert "password" not in data
    assert "hashed_password" not in data


@pytest.mark.asyncio
async def test_02_doctor_cannot_create_second_profile(client: AsyncClient, seed_doctor: dict):
    """2. A doctor cannot create more than one profile (409 Conflict)."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    payload = {"specialty": "Cardiology"}
    res1 = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res1.status_code == 201

    res2 = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res2.status_code == 409
    assert "already exists" in res2.json()["detail"].lower()


@pytest.mark.asyncio
async def test_03_create_doctor_profile_unauthenticated_rejected(client: AsyncClient):
    """3. Unauthenticated request to create doctor profile returns 401."""
    response = await client.post(
        "/api/v1/doctors/profile",
        json={"specialty": "Neurology"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_04_patient_cannot_create_doctor_profile(client: AsyncClient, seed_patient: dict):
    """4. A patient cannot create a doctor profile (403 Forbidden)."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    response = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "Dermatology"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_05_admin_cannot_create_doctor_profile(client: AsyncClient, seed_admin: dict):
    """5. An administrator cannot create a doctor profile (403 Forbidden)."""
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    response = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "Oncology"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_06_duplicate_registration_number_rejected(
    client: AsyncClient,
    seed_doctor: dict,
    seed_doctor_two: dict,
):
    """6. Prevent two doctors from registering with the exact same medical license number (409)."""
    token1 = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    token2 = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    # Doctor 1 claims registration number
    res1 = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token1}"},
        json={"specialty": "Cardiology", "registration_number": "MED-REG-UNIQUE-999"},
    )
    assert res1.status_code == 201

    # Doctor 2 attempts duplicate registration number
    res2 = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token2}"},
        json={"specialty": "Oncology", "registration_number": "MED-REG-UNIQUE-999"},
    )
    assert res2.status_code == 409
    assert "registration number already exists" in res2.json()["detail"].lower()


@pytest.mark.asyncio
async def test_07_invalid_hospital_id_rejected(client: AsyncClient, seed_doctor: dict):
    """7. Referencing a non-existent hospital profile returns 404."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    fake_hospital_id = str(uuid.uuid4())

    response = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "Pediatrics", "hospital_id": fake_hospital_id},
    )
    assert response.status_code == 404
    assert "hospital" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_08_create_with_valid_hospital_affiliation(
    client: AsyncClient,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """8. Doctor profile successfully affiliates with a valid seeded hospital."""
    hospital = Hospital(
        id=uuid.uuid4(),
        name="Princeton-Plainsboro Teaching Hospital",
        type=HospitalType.PRIVATE,
        emergency=True,
        departments="Diagnostics, Cardiology, Oncology",
    )
    db_session.add(hospital)
    await db_session.commit()
    await db_session.refresh(hospital)

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    response = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "Nephrology", "hospital_id": str(hospital.id)},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["hospital_id"] == str(hospital.id)
    assert data["hospital_name"] == "Princeton-Plainsboro Teaching Hospital"


# ============================================================================
# 2. DOCTOR SELF-PROFILE RETRIEVAL & UPDATE TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_09_doctor_can_retrieve_own_profile(client: AsyncClient, seed_doctor: dict):
    """9. Authenticated doctor can retrieve their own profile including verification status."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Create profile
    await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "Internal Medicine", "experience_years": 10},
    )

    response = await client.get(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["user_id"] == str(seed_doctor["id"])
    assert data["name"] == "Dr. Gregory House"
    assert data["specialty"] == "Internal Medicine"
    assert data["experience_years"] == 10
    assert data["verification"] == "PENDING"


@pytest.mark.asyncio
async def test_10_unauthenticated_profile_retrieval_rejected(client: AsyncClient):
    """10. Unauthenticated doctor self-profile lookup returns 401."""
    response = await client.get("/api/v1/doctors/profile")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_11_patient_cannot_access_doctor_profile_endpoint(client: AsyncClient, seed_patient: dict):
    """11. Patient role is denied access to /doctors/profile (403 Forbidden)."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    response = await client.get(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_12_admin_cannot_access_doctor_profile_endpoint(client: AsyncClient, seed_admin: dict):
    """12. Administrator role is denied access to /doctors/profile (403 Forbidden)."""
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    response = await client.get(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_13_doctor_profile_not_found_returns_404(client: AsyncClient, seed_doctor: dict):
    """13. Profile retrieval before creation returns 404."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    response = await client.get(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_14_doctor_can_update_permitted_profile_fields(client: AsyncClient, seed_doctor: dict):
    """14. Doctor can update self-editable clinical and scheduling fields."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "General Medicine", "consultation_fee": 100.0},
    )

    update_payload = {
        "specialty": "Pulmonology",
        "sub_specialty": "Critical Care",
        "consultation_fee": 175.0,
        "languages": "English, French, Spanish",
        "bio": "Specialist in respiratory and lung disorders.",
        "work_start_hour": 10,
        "work_end_hour": 18,
        "slot_minutes": 45,
    }
    response = await client.patch(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json=update_payload,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["specialty"] == "Pulmonology"
    assert data["sub_specialty"] == "Critical Care"
    assert data["consultation_fee"] == 175.0
    assert data["languages"] == "English, French, Spanish"
    assert data["bio"] == "Specialist in respiratory and lung disorders."
    assert data["work_start_hour"] == 10
    assert data["work_end_hour"] == 18
    assert data["slot_minutes"] == 45


@pytest.mark.asyncio
async def test_15_update_nonexistent_doctor_profile_returns_404(client: AsyncClient, seed_doctor: dict):
    """15. Updating doctor profile before creation returns 404."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    response = await client.patch(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "Cardiology"},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_16_cannot_steal_registration_number_via_patch(
    client: AsyncClient,
    seed_doctor: dict,
    seed_doctor_two: dict,
):
    """16. Doctor B cannot update their registration number to match Doctor A's (409 Conflict)."""
    token1 = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    token2 = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    # Doctor 1 has registration number
    await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token1}"},
        json={"specialty": "Cardiology", "registration_number": "REG-ORIGINAL-1"},
    )

    # Doctor 2 creates initial profile with a different number
    await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token2}"},
        json={"specialty": "Oncology", "registration_number": "REG-ORIGINAL-2"},
    )

    # Doctor 2 attempts PATCH with Doctor 1's registration number
    response = await client.patch(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token2}"},
        json={"registration_number": "REG-ORIGINAL-1"},
    )
    assert response.status_code == 409
    assert "registration number already exists" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_17_cannot_modify_user_id_via_profile_patch(client: AsyncClient, seed_doctor: dict):
    """17. Client cannot alter user_id via PATCH (strict schema rejection)."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "Cardiology"},
    )

    response = await client.patch(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"user_id": str(uuid.uuid4())},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_18_cannot_modify_id_via_profile_patch(client: AsyncClient, seed_doctor: dict):
    """18. Client cannot alter primary key id via PATCH."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "Cardiology"},
    )

    response = await client.patch(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"id": str(uuid.uuid4())},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_19_cannot_modify_role_via_profile_patch(client: AsyncClient, seed_doctor: dict):
    """19. Client cannot alter security role via PATCH."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "Cardiology"},
    )

    response = await client.patch(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"role": "SYSTEM_ADMIN"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_20_cannot_self_verify_via_profile_patch(client: AsyncClient, seed_doctor: dict):
    """20. Doctor cannot self-approve their verification status via PATCH."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "Cardiology"},
    )

    response = await client.patch(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"verification": "VERIFIED"},
    )
    assert response.status_code == 422

    # Verification must remain PENDING
    check = await client.get(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert check.json()["verification"] == "PENDING"


@pytest.mark.asyncio
async def test_21_cannot_modify_security_fields_via_profile_patch(client: AsyncClient, seed_doctor: dict):
    """21. Security-critical fields are rejected by strict schema validation."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "Cardiology"},
    )

    response = await client.patch(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"is_active": True, "password": "MaliciousPassword123!"},
    )
    assert response.status_code == 422


# ============================================================================
# 3. IDOR AND MULTI-TENANCY ISOLATION TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_22_idor_doctor_a_cannot_view_or_update_doctor_b(
    client: AsyncClient,
    seed_doctor: dict,
    seed_doctor_two: dict,
):
    """22. Strict ownership isolation: Doctor A and Doctor B operate solely on their own profiles."""
    token_a = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    token_b = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    # Doctor A initializes profile
    await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"specialty": "Cardiology", "bio": "Doctor A Profile"},
    )

    # Doctor B initializes profile
    await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"specialty": "Oncology", "bio": "Doctor B Profile"},
    )

    # Doctor A fetches self profile -> receives Doctor A's details
    res_a = await client.get("/api/v1/doctors/profile", headers={"Authorization": f"Bearer {token_a}"})
    assert res_a.json()["specialty"] == "Cardiology"
    assert res_a.json()["user_id"] == str(seed_doctor["id"])

    # Doctor B fetches self profile -> receives Doctor B's details
    res_b = await client.get("/api/v1/doctors/profile", headers={"Authorization": f"Bearer {token_b}"})
    assert res_b.json()["specialty"] == "Oncology"
    assert res_b.json()["user_id"] == str(seed_doctor_two["id"])

    # Doctor A updates profile
    await client.patch(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"specialty": "Pediatric Cardiology"},
    )

    # Doctor B's profile remains completely untouched
    res_b_verify = await client.get("/api/v1/doctors/profile", headers={"Authorization": f"Bearer {token_b}"})
    assert res_b_verify.json()["specialty"] == "Oncology"


# ============================================================================
# 4. PUBLIC DOCTOR DIRECTORY & DISCOVERY TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_23_public_directory_unauthenticated_accessible(client: AsyncClient):
    """23. Unauthenticated public visitors can access the doctor directory."""
    response = await client.get("/api/v1/doctors")
    assert response.status_code == 200
    data = response.json()
    assert "items" in data
    assert "total" in data
    assert "page" in data
    assert "page_size" in data


@pytest.mark.asyncio
async def test_24_public_directory_accessible_to_patient_and_doctor(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
):
    """24. Both patients and doctors can browse the public doctor directory."""
    token_p = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token_d = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res_p = await client.get("/api/v1/doctors", headers={"Authorization": f"Bearer {token_p}"})
    assert res_p.status_code == 200

    res_d = await client.get("/api/v1/doctors", headers={"Authorization": f"Bearer {token_d}"})
    assert res_d.status_code == 200


@pytest.mark.asyncio
async def test_25_unverified_doctors_excluded_from_public_directory(client: AsyncClient, seed_doctor: dict):
    """25. Doctors with PENDING or REJECTED verification status are excluded from directory."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Create unverified profile (default is PENDING)
    await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "Cardiology"},
    )

    response = await client.get("/api/v1/doctors")
    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert len(response.json()["items"]) == 0


@pytest.mark.asyncio
async def test_26_verified_doctors_appear_in_public_directory(
    client: AsyncClient,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """26. Verified doctors appear in public directory search results."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Create profile
    res = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "specialty": "Cardiology",
            "experience_years": 15,
            "consultation_fee": 120.0,
        },
    )
    profile_id = uuid.UUID(res.json()["id"])

    # Simulate administrator verification
    profile = await db_session.get(DoctorProfile, profile_id)
    profile.verification = VerificationStatus.VERIFIED
    await db_session.commit()

    # Query public directory
    response = await client.get("/api/v1/doctors")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    doctor = data["items"][0]
    assert doctor["name"] == "Dr. Gregory House"
    assert doctor["specialty"] == "Cardiology"
    assert doctor["experience_years"] == 15
    assert doctor["consultation_fee"] == 120.0


@pytest.mark.asyncio
async def test_27_public_directory_data_sanitization(
    client: AsyncClient,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """27. Public directory output is strictly sanitized (no user_id, email, phone, or secrets)."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"specialty": "Neurology", "registration_number": "MED-PRIVATE-123"},
    )
    profile = await db_session.get(DoctorProfile, uuid.UUID(res.json()["id"]))
    profile.verification = VerificationStatus.VERIFIED
    await db_session.commit()

    response = await client.get("/api/v1/doctors")
    assert response.status_code == 200
    item = response.json()["items"][0]

    # Allowed public fields
    assert "id" in item
    assert "name" in item
    assert "specialty" in item
    assert "experience_years" in item
    assert "languages" in item

    # Redacted private fields
    assert "user_id" not in item
    assert "email" not in item
    assert "phone" not in item
    assert "registration_number" not in item
    assert "verification" not in item
    assert "password" not in item
    assert "hashed_password" not in item


@pytest.mark.asyncio
async def test_28_public_directory_filtering_by_specialty_and_alias(
    client: AsyncClient,
    seed_doctor: dict,
    seed_doctor_two: dict,
    db_session: AsyncSession,
):
    """28. Public directory can filter by specialty and specialization query param alias."""
    token1 = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    token2 = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    # Doctor 1: Cardiology
    res1 = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token1}"},
        json={"specialty": "Cardiology"},
    )
    p1 = await db_session.get(DoctorProfile, uuid.UUID(res1.json()["id"]))
    p1.verification = VerificationStatus.VERIFIED

    # Doctor 2: Dermatology
    res2 = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token2}"},
        json={"specialty": "Dermatology"},
    )
    p2 = await db_session.get(DoctorProfile, uuid.UUID(res2.json()["id"]))
    p2.verification = VerificationStatus.VERIFIED

    await db_session.commit()

    # Filter by ?specialty=Cardiology
    res_spec = await client.get("/api/v1/doctors?specialty=Cardiology")
    assert res_spec.status_code == 200
    assert res_spec.json()["total"] == 1
    assert res_spec.json()["items"][0]["specialty"] == "Cardiology"

    # Filter by alias ?specialization=Dermatology
    res_alias = await client.get("/api/v1/doctors?specialization=Dermatology")
    assert res_alias.status_code == 200
    assert res_alias.json()["total"] == 1
    assert res_alias.json()["items"][0]["specialty"] == "Dermatology"

    # Non-matching filter
    res_none = await client.get("/api/v1/doctors?specialty=Pediatrics")
    assert res_none.status_code == 200
    assert res_none.json()["total"] == 0


@pytest.mark.asyncio
async def test_29_public_directory_search_by_name_and_specialty(
    client: AsyncClient,
    seed_doctor: dict,
    seed_doctor_two: dict,
    db_session: AsyncSession,
):
    """29. Search query matches doctor name, specialty, or sub-specialty case-insensitively."""
    token1 = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    token2 = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    # Doctor 1: Gregory House - Diagnostics / Nephrology
    r1 = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token1}"},
        json={"specialty": "Diagnostic Medicine", "sub_specialty": "Nephrology"},
    )
    p1 = await db_session.get(DoctorProfile, uuid.UUID(r1.json()["id"]))
    p1.verification = VerificationStatus.VERIFIED

    # Doctor 2: James Wilson - Oncology
    r2 = await client.post(
        "/api/v1/doctors/profile",
        headers={"Authorization": f"Bearer {token2}"},
        json={"specialty": "Oncology", "sub_specialty": "Radiation Oncology"},
    )
    p2 = await db_session.get(DoctorProfile, uuid.UUID(r2.json()["id"]))
    p2.verification = VerificationStatus.VERIFIED

    await db_session.commit()

    # Search by partial name "house"
    res_house = await client.get("/api/v1/doctors?search=house")
    assert res_house.status_code == 200
    assert res_house.json()["total"] == 1
    assert "House" in res_house.json()["items"][0]["name"]

    # Search by partial sub-specialty "radiat"
    res_rad = await client.get("/api/v1/doctors?search=radiat")
    assert res_rad.status_code == 200
    assert res_rad.json()["total"] == 1
    assert "Wilson" in res_rad.json()["items"][0]["name"]


@pytest.mark.asyncio
async def test_30_public_directory_pagination_boundaries(client: AsyncClient):
    """30. Directory enforces bounded pagination (page >= 1, 1 <= page_size <= 100)."""
    # Valid pagination
    valid_res = await client.get("/api/v1/doctors?page=1&page_size=10")
    assert valid_res.status_code == 200

    # Invalid page (page=0)
    page_zero = await client.get("/api/v1/doctors?page=0")
    assert page_zero.status_code == 422

    # Invalid page_size (> 100)
    size_overflow = await client.get("/api/v1/doctors?page_size=101")
    assert size_overflow.status_code == 422


# ============================================================================
# 5. REGRESSION & SECURITY AUDIT TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_31_doctor_jwt_remains_free_of_phi_and_pii(client: AsyncClient, seed_doctor: dict):
    """31. Doctor access JWT contains only standard technical authentication claims (sub, type, jti, iat, exp)."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    payload = decode_token(token)

    assert "sub" in payload
    assert payload["sub"] == str(seed_doctor["id"])
    assert payload["type"] == "access"

    allowed_keys = {"sub", "type", "jti", "iat", "exp"}
    assert set(payload.keys()) == allowed_keys, f"Found extra keys: {set(payload.keys()) - allowed_keys}"

    # Absolute absence of sensitive or clinical attributes in token
    for forbidden in ["specialty", "bio", "consultation_fee", "registration_number", "hospital_id", "medical", "phi"]:
        assert forbidden not in payload


@pytest.mark.asyncio
async def test_32_regression_patient_endpoints_unaffected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """32. Verifies Patient Domain API continues to operate with verified clinical relationship."""
    from datetime import datetime, timedelta, timezone
    from app.models.appointment import Appointment, AppointmentStatus

    p_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    d_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Establish verified doctor profile and scheduled appointment for patient lookup
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=seed_doctor["id"],
        specialty="Internal Medicine",
        registration_number=f"DOC-REG-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    db_session.add(doc)
    await db_session.flush()

    # Patient creates profile
    p_res = await client.post(
        "/api/v1/patients/profile",
        headers={"Authorization": f"Bearer {p_token}"},
        json={"blood_group": "A+", "city": "Seattle"},
    )
    assert p_res.status_code == 201

    patient_id = uuid.UUID(p_res.json()["id"])
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc.id,
        start_time=now_utc,
        end_time=now_utc + timedelta(minutes=30),
        status=AppointmentStatus.CONFIRMED,
    )
    db_session.add(appt)
    await db_session.commit()

    # Doctor views patient profile via clinical lookup
    doc_view = await client.get(
        f"/api/v1/patients/{patient_id}",
        headers={"Authorization": f"Bearer {d_token}"},
    )
    assert doc_view.status_code == 200
    assert doc_view.json()["blood_group"] == "A+"
