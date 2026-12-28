"""MediNexus AI API v2 - Emergency & Critical Care Coordination Test Suite.

Comprehensive test suite verifying:
- Unauthenticated access returns HTTP 401 across all emergency endpoints
- Patient emergency clinical safety profile (allergies, medications, conditions, blood group, ranked contacts)
- Contact priority hierarchy validation (1-5 uniqueness, range checks, phone format)
- IDOR prevention (patient cannot view or update another patient's emergency profile)
- Break-glass emergency access protocol:
  * Only verified clinicians or emergency coordinators can request
  * Strict clinical justification validation (>= 10 characters)
  * Active duplicate grant prevention (HTTP 409 Conflict)
  * Rate-limiting enforcement (maximum 5 requests per hour, HTTP 429)
  * 15-minute time-to-live (TTL) expiration handling (HTTP 410 Gone)
  * Personal emergency notes masking in break-glass view
  * Grant revocation by patient, clinician, and admin
  * Revoked grant access returns HTTP 410 Gone
- Emergency hospital discovery with emergency capability validation and geospatial Haversine distance calculations
- Coordinate pair validation (HTTP 400 when lat or lon is missing)
- Ambulance service directory with verification status filtering, staleness tracking (> 1 hr), and CAD dispatch disclaimer
- Blood bank registry with component availability, freshness checks (> 1 hr), and admin inventory updates
- Mass-assignment vulnerability prevention (extra fields rejected with HTTP 422)
- HIPAA and regulatory audit trail generation for all emergency access and update events
- Emergency operational summary metrics
"""

from datetime import date, datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.emergency import (
    AmbulanceService,
    BloodAvailability,
    BloodBank,
    EmergencyAccessGrant,
    EmergencyContact,
    EmergencyPatientInfo,
)
from app.models.hospital import Hospital, HospitalType
from app.models.patient import PatientProfile
from app.models.user import Role, User


async def _get_token(client: AsyncClient, email: str, password: str) -> str:
    """Helper to authenticate and retrieve access token."""
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, f"Login failed for {email}: {response.text}"
    return response.json()["access_token"]


async def _seed_patient_profile(db_session: AsyncSession, user_id: uuid.UUID) -> PatientProfile:
    """Helper to seed a patient profile."""
    profile = PatientProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        blood_group="O+",
        date_of_birth=date(1990, 5, 20),
        emergency_notes="Primary patient notes",
        city="Metropolis",
        state="NY",
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


async def _seed_doctor_profile(
    db_session: AsyncSession,
    user_id: uuid.UUID,
    verified: bool = True,
) -> DoctorProfile:
    """Helper to seed a doctor profile."""
    profile = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        specialty="Emergency Medicine",
        registration_number=f"MD-{uuid.uuid4().hex[:8].upper()}",
        verification=VerificationStatus.VERIFIED if verified else VerificationStatus.PENDING,
        experience_years=10,
        consultation_fee=150.0,
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


async def _seed_hospital(
    db_session: AsyncSession,
    name: str = "Metropolis Emergency Hospital",
    emergency: bool = True,
    city: str = "Metropolis",
    state: str = "NY",
    lat: float | None = 40.7128,
    lon: float | None = -74.0060,
    departments: str = "Emergency,Trauma,Cardiology",
    admin_user_id: uuid.UUID | None = None,
) -> Hospital:
    """Helper to seed a healthcare facility profile."""
    hospital = Hospital(
        id=uuid.uuid4(),
        name=name,
        type=HospitalType.PRIVATE,
        address="100 Emergency Way",
        city=city,
        state=state,
        latitude=lat,
        longitude=lon,
        emergency=emergency,
        departments=departments,
        phone="+15551239999",
        admin_user_id=admin_user_id,
    )
    db_session.add(hospital)
    await db_session.commit()
    await db_session.refresh(hospital)
    return hospital


# ---------------------------------------------------------------------------
# 1. Unauthenticated Access Protection (401)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_01_unauthenticated_endpoints_return_401(client: AsyncClient):
    """Verify all emergency endpoints reject unauthenticated requests with HTTP 401."""
    random_id = uuid.uuid4()
    endpoints = [
        ("GET", "/api/v1/emergency/hospitals"),
        ("GET", "/api/v1/emergency/ambulances"),
        ("GET", "/api/v1/emergency/blood-banks"),
        ("GET", f"/api/v1/emergency/blood-banks/{random_id}/availability"),
        ("GET", "/api/v1/emergency/profile"),
        ("POST", "/api/v1/emergency/profile"),
        ("PATCH", "/api/v1/emergency/profile"),
        ("POST", "/api/v1/emergency/access"),
        ("GET", f"/api/v1/emergency/access/{random_id}/profile"),
        ("POST", f"/api/v1/emergency/access/{random_id}/revoke"),
        ("GET", "/api/v1/emergency/access/grants"),
        ("POST", "/api/v1/emergency/admin/ambulances"),
        ("GET", "/api/v1/emergency/admin/ambulances"),
        ("PATCH", f"/api/v1/emergency/admin/ambulances/{random_id}"),
        ("POST", "/api/v1/emergency/admin/blood-banks"),
        ("GET", "/api/v1/emergency/admin/blood-banks"),
        ("POST", f"/api/v1/emergency/admin/blood-banks/{random_id}/availability"),
        ("GET", "/api/v1/emergency/summary"),
    ]

    for method, path in endpoints:
        if method == "GET":
            response = await client.get(path)
        elif method == "POST":
            response = await client.post(path, json={})
        elif method == "PATCH":
            response = await client.patch(path, json={})
        assert response.status_code == 401, f"{method} {path} returned {response.status_code}, expected 401"


# ---------------------------------------------------------------------------
# 2. Patient Emergency Profile Management
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_02_patient_can_create_and_read_emergency_profile(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Patient registers emergency clinical profile with ranked contacts and reads it back."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    payload = {
        "blood_group": "AB+",
        "allergies": "Penicillin, Peanuts",
        "current_medications": "Lisinopril 10mg, Metformin 500mg",
        "major_conditions": "Type 2 Diabetes, Hypertension",
        "emergency_notes": "Do not administer sulfonamides. Living will on file.",
        "contacts": [
            {
                "name": "Sarah Connor",
                "relationship": "Spouse",
                "phone": "+15551234567",
                "priority": 1,
            },
            {
                "name": "Kyle Reese",
                "relationship": "Brother",
                "phone": "+15559876543",
                "priority": 2,
            },
        ],
    }

    create_res = await client.post(
        "/api/v1/emergency/profile",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert create_res.status_code == 200, create_res.text
    created = create_res.json()
    assert created["blood_group"] == "AB+"
    assert created["allergies"] == "Penicillin, Peanuts"
    assert created["emergency_notes"] == "Do not administer sulfonamides. Living will on file."
    assert len(created["contacts"]) == 2
    assert created["contacts"][0]["priority"] == 1
    assert created["contacts"][1]["priority"] == 2

    # Read back via GET /api/v1/emergency/profile
    get_res = await client.get(
        "/api/v1/emergency/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert get_res.status_code == 200
    read_profile = get_res.json()
    assert read_profile["allergies"] == "Penicillin, Peanuts"
    assert read_profile["emergency_notes"] == "Do not administer sulfonamides. Living will on file."
    assert read_profile["contacts"][0]["name"] == "Sarah Connor"


@pytest.mark.asyncio
async def test_03_patient_can_patch_emergency_profile(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Patient partially updates emergency clinical safety info."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Initial setup
    await client.post(
        "/api/v1/emergency/profile",
        json={"blood_group": "A+", "allergies": "Sulfa drugs"},
        headers={"Authorization": f"Bearer {token}"},
    )

    # Patch allergies
    patch_res = await client.patch(
        "/api/v1/emergency/profile",
        json={"allergies": "Sulfa drugs, Latex"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert patch_res.status_code == 200
    patched = patch_res.json()
    assert patched["allergies"] == "Sulfa drugs, Latex"
    assert patched["blood_group"] == "A+"


@pytest.mark.asyncio
async def test_04_duplicate_contact_priorities_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Submitting emergency contacts with duplicate priorities is rejected."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    payload = {
        "contacts": [
            {"name": "Contact One", "phone": "+15551112222", "priority": 1},
            {"name": "Contact Two", "phone": "+15553334444", "priority": 1},
        ]
    }

    res = await client.post(
        "/api/v1/emergency/profile",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code in (400, 422)


@pytest.mark.asyncio
async def test_05_invalid_contact_priority_range_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Contact priority outside 1-5 is rejected with HTTP 422."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    for invalid_priority in (0, 6, -1):
        res = await client.post(
            "/api/v1/emergency/profile",
            json={"contacts": [{"name": "Contact", "phone": "+15551112222", "priority": invalid_priority}]},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 422


@pytest.mark.asyncio
async def test_06_invalid_contact_phone_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Contact phone with fewer than 7 digits is rejected with HTTP 422."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.post(
        "/api/v1/emergency/profile",
        json={"contacts": [{"name": "Contact", "phone": "123", "priority": 1}]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_07_mass_assignment_extra_fields_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Payloads with undeclared fields are rejected under ConfigDict(extra='forbid')."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    payload = {
        "blood_group": "O+",
        "unauthorized_field": "injected_value",
        "is_admin": True,
    }

    res = await client.post(
        "/api/v1/emergency/profile",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_08_idor_patient_cannot_view_another_patient_emergency_profile(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_patient_two: dict,
):
    """Patient cannot access another patient's emergency safety profile."""
    pat1 = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])

    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    res = await client.get(
        f"/api/v1/emergency/profile?patient_id={pat1.id}",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_09_doctor_without_grant_cannot_view_patient_emergency_profile(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Doctor without an active break-glass grant cannot access patient profile directly."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.get(
        f"/api/v1/emergency/profile?patient_id={pat.id}",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# 3. Break-Glass Protocol
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_10_verified_doctor_can_create_break_glass_grant(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Verified clinician creates an audited break-glass emergency access grant with 15m TTL."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"], verified=True)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    payload = {
        "patient_id": str(pat.id),
        "reason": "Patient is unconscious in ER with acute anaphylactic distress and no family present.",
    }

    res = await client.post(
        "/api/v1/emergency/access",
        json=payload,
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert res.status_code == 201, res.text
    grant = res.json()
    assert grant["patient_id"] == str(pat.id)
    assert grant["active"] is True
    assert grant["scope"] == "MINIMAL_EMERGENCY_PROFILE"

    # Verify TTL is ~15 minutes
    created_at = datetime.fromisoformat(grant["created_at"])
    expires_at = datetime.fromisoformat(grant["expires_at"])
    diff_sec = (expires_at - created_at).total_seconds()
    assert 890 <= diff_sec <= 910


@pytest.mark.asyncio
async def test_11_unverified_doctor_cannot_create_break_glass_grant(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Unverified doctor cannot request break-glass access."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"], verified=False)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    payload = {
        "patient_id": str(pat.id),
        "reason": "Emergency situation in trauma bay requiring immediate access.",
    }

    res = await client.post(
        "/api/v1/emergency/access",
        json=payload,
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_12_patient_cannot_request_break_glass_access(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_patient_two: dict,
):
    """Patient cannot invoke the clinician break-glass endpoint."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    pat2 = await _seed_patient_profile(db_session, seed_patient_two["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.post(
        "/api/v1/emergency/access",
        json={"patient_id": str(pat2.id), "reason": "Patient trying to access another profile."},
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_13_break_glass_short_reason_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Break-glass reason with fewer than 10 characters is rejected with HTTP 422."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/emergency/access",
        json={"patient_id": str(pat.id), "reason": "Emergency"},
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_14_break_glass_duplicate_active_grant_rejected_409(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Duplicate break-glass request while an active unexpired grant exists returns HTTP 409 Conflict."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    payload = {
        "patient_id": str(pat.id),
        "reason": "Patient unresponsive in trauma bay with severe acute shock.",
    }

    # First request succeeds
    res1 = await client.post(
        "/api/v1/emergency/access",
        json=payload,
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert res1.status_code == 201

    # Second request returns 409
    res2 = await client.post(
        "/api/v1/emergency/access",
        json=payload,
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert res2.status_code == 409


@pytest.mark.asyncio
async def test_15_break_glass_rate_limit_exceeded_429(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
):
    """More than 5 break-glass grants within 1 hour returns HTTP 429 Too Many Requests."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    # Seed 5 patients and 5 grants
    for _ in range(5):
        u = User(
            id=uuid.uuid4(),
            email=f"patient_{uuid.uuid4().hex[:6]}@medinexus.org",
            hashed_password="pw",
            full_name="Patient Sample",
            role=Role.PATIENT,
            is_active=True,
        )
        db_session.add(u)
        await db_session.flush()

        p = PatientProfile(id=uuid.uuid4(), user_id=u.id)
        db_session.add(p)
        await db_session.flush()

        g = EmergencyAccessGrant(
            patient_id=p.id,
            actor_user_id=seed_doctor["id"],
            reason="Emergency access justification recorded.",
            scope="MINIMAL_EMERGENCY_PROFILE",
            expires_at=now + timedelta(minutes=15),
            created_at=now,
            updated_at=now,
        )
        db_session.add(g)

    await db_session.commit()

    # 6th patient
    u6 = User(
        id=uuid.uuid4(),
        email="patient6@medinexus.org",
        hashed_password="pw",
        full_name="Patient Six",
        role=Role.PATIENT,
        is_active=True,
    )
    db_session.add(u6)
    await db_session.flush()
    p6 = PatientProfile(id=uuid.uuid4(), user_id=u6.id)
    db_session.add(p6)
    await db_session.commit()

    # 6th grant request should be rate-limited
    res = await client.post(
        "/api/v1/emergency/access",
        json={"patient_id": str(p6.id), "reason": "Emergency bay acute intervention required."},
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert res.status_code == 429


@pytest.mark.asyncio
async def test_16_break_glass_profile_masks_personal_notes_and_records_audit(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Break-glass profile reveals allergies/meds/contacts but MASKS personal emergency notes."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    # Patient emergency info
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    info = EmergencyPatientInfo(
        patient_id=pat.id,
        allergies="Aspirin, Codeine",
        current_medications="Warfarin 5mg",
        major_conditions="Atrial Fibrillation",
        emergency_notes="SENSITIVE_CONFIDENTIAL_PERSONAL_NOTES",
        created_at=now,
        updated_at=now,
    )
    contact = EmergencyContact(
        patient_id=pat.id,
        name="Emergency Contact Person",
        phone="+15559998888",
        priority=1,
        created_at=now,
        updated_at=now,
    )
    db_session.add_all([info, contact])
    await db_session.commit()

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Create grant
    grant_res = await client.post(
        "/api/v1/emergency/access",
        json={
            "patient_id": str(pat.id),
            "reason": "Patient is in acute cardiac arrest in trauma bay 3.",
        },
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert grant_res.status_code == 201
    grant_id = grant_res.json()["id"]

    # View emergency profile via grant
    access_res = await client.get(
        f"/api/v1/emergency/access/{grant_id}/profile",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert access_res.status_code == 200
    data = access_res.json()
    profile = data["profile"]

    # Verified clinical facts are present
    assert profile["allergies"] == "Aspirin, Codeine"
    assert profile["current_medications"] == "Warfarin 5mg"
    assert len(profile["contacts"]) == 1

    # SENSITIVE PERSONAL NOTES ARE MASKED (None)
    assert profile["emergency_notes"] is None

    # Verify audit logs
    audit_q = select(AuditLog).where(AuditLog.action.in_(["EMERGENCY_ACCESS_USED", "EMERGENCY_PROFILE_VIEWED"]))
    audit_rows = (await db_session.execute(audit_q)).scalars().all()
    assert len(audit_rows) >= 2


@pytest.mark.asyncio
async def test_17_unauthorized_user_cannot_view_grant_profile(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
    seed_doctor_two: dict,
):
    """Doctor B cannot use a break-glass grant issued to Doctor A."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_doctor_profile(db_session, seed_doctor_two["id"])

    doc1_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    doc2_token = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    grant_res = await client.post(
        "/api/v1/emergency/access",
        json={"patient_id": str(pat.id), "reason": "Patient is in shock in bay 1."},
        headers={"Authorization": f"Bearer {doc1_token}"},
    )
    grant_id = grant_res.json()["id"]

    res = await client.get(
        f"/api/v1/emergency/access/{grant_id}/profile",
        headers={"Authorization": f"Bearer {doc2_token}"},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_18_expired_grant_returns_410_gone(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Accessing an expired break-glass grant returns HTTP 410 Gone."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    grant_res = await client.post(
        "/api/v1/emergency/access",
        json={"patient_id": str(pat.id), "reason": "Patient in acute anaphylaxis in bay 2."},
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    grant_id = uuid.UUID(grant_res.json()["id"])

    # Simulate grant expiration
    grant = await db_session.get(EmergencyAccessGrant, grant_id)
    assert grant is not None
    grant.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=5)
    await db_session.commit()

    res = await client.get(
        f"/api/v1/emergency/access/{grant_id}/profile",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert res.status_code == 410


@pytest.mark.asyncio
async def test_19_revoked_grant_returns_410_gone(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Accessing a revoked break-glass grant returns HTTP 410 Gone."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    grant_res = await client.post(
        "/api/v1/emergency/access",
        json={"patient_id": str(pat.id), "reason": "Patient requires immediate trauma surgery."},
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    grant_id = uuid.UUID(grant_res.json()["id"])

    # Revoke grant directly in DB
    grant = await db_session.get(EmergencyAccessGrant, grant_id)
    assert grant is not None
    grant.revoked_at = datetime.now(timezone.utc).replace(tzinfo=None)
    await db_session.commit()

    res = await client.get(
        f"/api/v1/emergency/access/{grant_id}/profile",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert res.status_code == 410


@pytest.mark.asyncio
async def test_20_patient_can_revoke_emergency_access_grant(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Patient can revoke an active break-glass grant on their own profile."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    grant_res = await client.post(
        "/api/v1/emergency/access",
        json={"patient_id": str(pat.id), "reason": "Emergency stabilization procedure in ER."},
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    grant_id = grant_res.json()["id"]

    # Patient revokes
    revoke_res = await client.post(
        f"/api/v1/emergency/access/{grant_id}/revoke",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert revoke_res.status_code == 200
    revoked = revoke_res.json()
    assert revoked["active"] is False
    assert revoked["revoked_at"] is not None


@pytest.mark.asyncio
async def test_21_requesting_doctor_can_revoke_grant(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Requesting clinician can revoke their own break-glass grant once stabilization is complete."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    grant_res = await client.post(
        "/api/v1/emergency/access",
        json={"patient_id": str(pat.id), "reason": "Emergency stabilization procedure in ER bay."},
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    grant_id = grant_res.json()["id"]

    revoke_res = await client.post(
        f"/api/v1/emergency/access/{grant_id}/revoke",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert revoke_res.status_code == 200
    assert revoke_res.json()["active"] is False


@pytest.mark.asyncio
async def test_22_unrelated_patient_cannot_revoke_grant(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
):
    """Unrelated patient cannot revoke a grant belonging to another patient."""
    pat1 = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pat2_token = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    grant_res = await client.post(
        "/api/v1/emergency/access",
        json={"patient_id": str(pat1.id), "reason": "Acute cardiac evaluation underway."},
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    grant_id = grant_res.json()["id"]

    res = await client.post(
        f"/api/v1/emergency/access/{grant_id}/revoke",
        headers={"Authorization": f"Bearer {pat2_token}"},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_23_list_grants_filtered_by_role(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Patient and doctor list their respective emergency access grants."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    await client.post(
        "/api/v1/emergency/access",
        json={"patient_id": str(pat.id), "reason": "Critical trauma triage in emergency room."},
        headers={"Authorization": f"Bearer {doc_token}"},
    )

    # Doctor lists grants
    doc_grants = await client.get(
        "/api/v1/emergency/access/grants",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert doc_grants.status_code == 200
    assert len(doc_grants.json()) == 1

    # Patient lists grants on their record
    pat_grants = await client.get(
        "/api/v1/emergency/access/grants",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert pat_grants.status_code == 200
    assert len(pat_grants.json()) == 1


# ---------------------------------------------------------------------------
# 4. Emergency Hospitals Discovery
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_24_emergency_hospital_discovery_verified_emergency_only(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Discovery endpoint returns only hospitals flagged with emergency=True."""
    await _seed_hospital(db_session, name="Metropolis ER Center", emergency=True)
    await _seed_hospital(db_session, name="Metropolis Dental Clinic", emergency=False)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get(
        "/api/v1/emergency/hospitals",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["name"] == "Metropolis ER Center"
    assert data["items"][0]["emergency_available"] is True


@pytest.mark.asyncio
async def test_25_emergency_hospital_coordinate_validation(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Providing only latitude or only longitude returns HTTP 400."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Latitude only
    res1 = await client.get(
        "/api/v1/emergency/hospitals?latitude=40.7128",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res1.status_code == 400

    # Longitude only
    res2 = await client.get(
        "/api/v1/emergency/hospitals?longitude=-74.0060",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res2.status_code == 400


@pytest.mark.asyncio
async def test_26_emergency_hospital_geospatial_proximity_sorting_and_radius(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Hospitals are distance-calculated and sorted by proximity, and filtered by radius."""
    # Near hospital (~1 km away)
    await _seed_hospital(db_session, name="Near ER", emergency=True, lat=40.7130, lon=-74.0060)
    # Far hospital (~100 km away)
    await _seed_hospital(db_session, name="Far ER", emergency=True, lat=41.5000, lon=-74.0060)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Query with client at (40.7128, -74.0060) and radius 50km
    res = await client.get(
        "/api/v1/emergency/hospitals?latitude=40.7128&longitude=-74.0060&radius_km=50",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["name"] == "Near ER"
    assert data["items"][0]["distance_km"] is not None
    assert data["items"][0]["distance_km"] < 5.0


@pytest.mark.asyncio
async def test_27_emergency_hospital_search_and_department_filter(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Filter emergency hospitals by search term and department specialty."""
    await _seed_hospital(db_session, name="Trauma Core Hospital", emergency=True, departments="Trauma,Burn Unit")
    await _seed_hospital(db_session, name="Pediatric ER Hospital", emergency=True, departments="Pediatrics,Neonatal")

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get(
        "/api/v1/emergency/hospitals?department=Trauma",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["name"] == "Trauma Core Hospital"


# ---------------------------------------------------------------------------
# 5. Ambulance Resource Directory
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_28_ambulance_directory_verified_and_active_only(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Ambulance discovery returns only VERIFIED and active services."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    amb_verified = AmbulanceService(
        provider_name="City ALS Paramedics",
        service_type="ALS",
        contact_phone="+15559110001",
        official_reference_url="https://ems.city.gov/als",
        verification_status="VERIFIED",
        active_status=True,
        availability_status="AVAILABLE",
        availability_updated_at=now,
        created_at=now,
        updated_at=now,
    )
    amb_unverified = AmbulanceService(
        provider_name="Unverified Private Med",
        service_type="BLS",
        contact_phone="+15559110002",
        verification_status="UNVERIFIED",
        active_status=True,
        created_at=now,
        updated_at=now,
    )
    amb_inactive = AmbulanceService(
        provider_name="Decommissioned EMS",
        service_type="ALS",
        contact_phone="+15559110003",
        verification_status="VERIFIED",
        active_status=False,
        created_at=now,
        updated_at=now,
    )
    db_session.add_all([amb_verified, amb_unverified, amb_inactive])
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get(
        "/api/v1/emergency/ambulances",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["provider_name"] == "City ALS Paramedics"


@pytest.mark.asyncio
async def test_29_ambulance_dispatch_disclaimer_and_flag(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Ambulance resource output carries dispatch_integration_available=False and disclaimer."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    amb = AmbulanceService(
        provider_name="Rapid Response BLS",
        service_type="BLS",
        contact_phone="+15559112233",
        official_reference_url="https://ems.gov/bls",
        verification_status="VERIFIED",
        active_status=True,
        availability_status="AVAILABLE",
        availability_updated_at=now,
        created_at=now,
        updated_at=now,
    )
    db_session.add(amb)
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get(
        "/api/v1/emergency/ambulances",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    item = res.json()["items"][0]
    assert item["dispatch_integration_available"] is False
    assert "Live CAD dispatch is deferred" in item["notice"]


@pytest.mark.asyncio
async def test_30_ambulance_staleness_tracking_over_1_hour(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Ambulance availability older than 1 hour is dynamically marked as STALE."""
    two_hours_ago = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=2)
    amb = AmbulanceService(
        provider_name="Stale Status Ambulance",
        service_type="ALS",
        contact_phone="+15559118899",
        official_reference_url="https://ems.gov/stale",
        verification_status="VERIFIED",
        active_status=True,
        availability_status="AVAILABLE",
        availability_updated_at=two_hours_ago,
        created_at=two_hours_ago,
        updated_at=two_hours_ago,
    )
    db_session.add(amb)
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get(
        "/api/v1/emergency/ambulances",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    item = res.json()["items"][0]
    assert item["availability_status"] == "STALE"


@pytest.mark.asyncio
async def test_31_ambulance_geospatial_proximity(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Ambulances calculate great-circle distance from client coordinates."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    amb = AmbulanceService(
        provider_name="Downtown Ambulance",
        service_type="ALS",
        contact_phone="+15559114455",
        official_reference_url="https://ems.gov/downtown",
        verification_status="VERIFIED",
        active_status=True,
        latitude=40.7128,
        longitude=-74.0060,
        availability_status="AVAILABLE",
        availability_updated_at=now,
        created_at=now,
        updated_at=now,
    )
    db_session.add(amb)
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get(
        "/api/v1/emergency/ambulances?latitude=40.7128&longitude=-74.0060",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    item = res.json()["items"][0]
    assert item["distance_km"] == 0.0


# ---------------------------------------------------------------------------
# 6. Admin Ambulance Operations
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_32_admin_ambulance_crud(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_admin: dict,
):
    """Admin registers an ambulance, lists all ambulances, and patches status."""
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    payload = {
        "provider_name": "Metro Trauma Transport",
        "service_type": "Critical Care Transport",
        "contact_phone": "+15559990000",
        "official_reference_url": "https://ems.metro.gov/transport",
        "coverage_area": "Metro County",
        "city": "Metropolis",
        "state": "NY",
        "availability_status": "AVAILABLE",
        "availability_updated_at": now.isoformat(),
        "verification_status": "VERIFIED",
        "active_status": True,
    }

    # Create
    create_res = await client.post(
        "/api/v1/emergency/admin/ambulances",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert create_res.status_code == 201, create_res.text
    amb = create_res.json()
    amb_id = amb["id"]

    # List
    list_res = await client.get(
        "/api/v1/emergency/admin/ambulances",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert list_res.status_code == 200
    assert list_res.json()["total"] >= 1

    # Patch
    patch_res = await client.patch(
        f"/api/v1/emergency/admin/ambulances/{amb_id}",
        json={"availability_status": "UNAVAILABLE"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["availability_status"] == "UNAVAILABLE"


@pytest.mark.asyncio
async def test_33_non_admin_cannot_access_admin_ambulance_endpoints(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Patients and doctors are forbidden from admin ambulance endpoints."""
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    for token in (pat_token, doc_token):
        res = await client.get(
            "/api/v1/emergency/admin/ambulances",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 403


@pytest.mark.asyncio
async def test_34_verified_ambulance_without_source_url_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_admin: dict,
):
    """Admin registering a VERIFIED ambulance without source URL or timestamp is rejected (422)."""
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    payload = {
        "provider_name": "Unverified Source EMS",
        "service_type": "ALS",
        "verification_status": "VERIFIED",
        # Missing official_reference_url and availability_updated_at
    }

    res = await client.post(
        "/api/v1/emergency/admin/ambulances",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# 7. Blood Bank Directory & Availability
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_35_blood_banks_discovery_verified_only(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Blood bank discovery returns only VERIFIED, active blood banks."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    bank_verified = BloodBank(
        name="Metropolis Red Cross Regional Blood Center",
        address="500 Blood Drive",
        city="Metropolis",
        state="NY",
        phone="+15557771111",
        official_reference_url="https://redcross.org/metropolis",
        verification_status="VERIFIED",
        active_status=True,
        created_at=now,
        updated_at=now,
    )
    bank_unverified = BloodBank(
        name="Unverified Blood Lab",
        address="501 Blood Drive",
        city="Metropolis",
        state="NY",
        verification_status="UNVERIFIED",
        active_status=True,
        created_at=now,
        updated_at=now,
    )
    db_session.add_all([bank_verified, bank_unverified])
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get(
        "/api/v1/emergency/blood-banks",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["bank"]["name"] == "Metropolis Red Cross Regional Blood Center"


@pytest.mark.asyncio
async def test_36_blood_bank_staleness_tracking_over_1_hour(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Blood component inventory older than 1 hour is dynamically marked as STALE."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    two_hours_ago = now - timedelta(hours=2)

    bank = BloodBank(
        name="Central Blood Reserve",
        city="Metropolis",
        official_reference_url="https://blood.gov/central",
        verification_status="VERIFIED",
        active_status=True,
        created_at=now,
        updated_at=now,
    )
    db_session.add(bank)
    await db_session.flush()

    avail = BloodAvailability(
        blood_bank_id=bank.id,
        blood_group="O-",
        component_type="Whole Blood",
        availability_status="AVAILABLE",
        availability_updated_at=two_hours_ago,
        verification_status="VERIFIED",
        created_at=two_hours_ago,
        updated_at=two_hours_ago,
    )
    db_session.add(avail)
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get(
        "/api/v1/emergency/blood-banks",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    avail_items = res.json()["items"][0]["availability"]
    assert len(avail_items) == 1
    assert avail_items[0]["availability_status"] == "STALE"


@pytest.mark.asyncio
async def test_37_blood_bank_component_filter(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Filter blood banks by specific blood group and component type."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    bank = BloodBank(
        name="Tri-County Blood Bank",
        city="Metropolis",
        official_reference_url="https://blood.gov/tricounty",
        verification_status="VERIFIED",
        active_status=True,
        created_at=now,
        updated_at=now,
    )
    db_session.add(bank)
    await db_session.flush()

    avail1 = BloodAvailability(
        blood_bank_id=bank.id,
        blood_group="O+",
        component_type="Packed Red Blood Cells",
        availability_status="AVAILABLE",
        availability_updated_at=now,
        verification_status="VERIFIED",
        created_at=now,
        updated_at=now,
    )
    avail2 = BloodAvailability(
        blood_bank_id=bank.id,
        blood_group="AB-",
        component_type="Platelets",
        availability_status="AVAILABLE",
        availability_updated_at=now,
        verification_status="VERIFIED",
        created_at=now,
        updated_at=now,
    )
    db_session.add_all([avail1, avail2])
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get(
        "/api/v1/emergency/blood-banks?blood_group=O+",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 1
    assert len(items[0]["availability"]) == 1
    assert items[0]["availability"][0]["blood_group"] == "O+"


@pytest.mark.asyncio
async def test_38_blood_bank_facility_availability_endpoint(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Specific blood bank availability endpoint returns its component inventory."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    bank = BloodBank(
        name="Regional Blood Hub",
        city="Metropolis",
        official_reference_url="https://blood.gov/hub",
        verification_status="VERIFIED",
        active_status=True,
        created_at=now,
        updated_at=now,
    )
    db_session.add(bank)
    await db_session.flush()

    avail = BloodAvailability(
        blood_bank_id=bank.id,
        blood_group="B+",
        component_type="Fresh Frozen Plasma",
        availability_status="AVAILABLE",
        availability_updated_at=now,
        verification_status="VERIFIED",
        created_at=now,
        updated_at=now,
    )
    db_session.add(avail)
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get(
        f"/api/v1/emergency/blood-banks/{bank.id}/availability",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    items = res.json()
    assert len(items) == 1
    assert items[0]["blood_group"] == "B+"
    assert items[0]["component_type"] == "Fresh Frozen Plasma"


# ---------------------------------------------------------------------------
# 8. Admin Blood Bank Operations & Inventory Upsert
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_39_admin_blood_bank_crud_and_inventory_upsert(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_admin: dict,
):
    """Admin registers a blood bank facility and upserts component inventory."""
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    bank_payload = {
        "name": "Northern Regional Blood Center",
        "city": "Metropolis",
        "state": "NY",
        "phone": "+15554445555",
        "official_reference_url": "https://blood.gov/northern",
        "verification_status": "VERIFIED",
        "active_status": True,
    }

    create_res = await client.post(
        "/api/v1/emergency/admin/blood-banks",
        json=bank_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert create_res.status_code == 201, create_res.text
    bank = create_res.json()
    bank_id = bank["id"]

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    # Initial component record
    avail_payload = {
        "blood_group": "O-",
        "component_type": "Packed RBC",
        "availability_status": "AVAILABLE",
        "availability_updated_at": now.isoformat(),
        "verification_status": "VERIFIED",
    }
    avail_res1 = await client.post(
        f"/api/v1/emergency/admin/blood-banks/{bank_id}/availability",
        json=avail_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert avail_res1.status_code == 200
    assert avail_res1.json()["availability_status"] == "AVAILABLE"

    # Upsert: update to UNAVAILABLE
    avail_payload["availability_status"] = "UNAVAILABLE"
    avail_res2 = await client.post(
        f"/api/v1/emergency/admin/blood-banks/{bank_id}/availability",
        json=avail_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert avail_res2.status_code == 200
    assert avail_res2.json()["availability_status"] == "UNAVAILABLE"


@pytest.mark.asyncio
async def test_40_non_admin_cannot_create_blood_bank(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Patients and doctors are forbidden from creating blood banks."""
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    for token in (pat_token, doc_token):
        res = await client.post(
            "/api/v1/emergency/admin/blood-banks",
            json={"name": "Unauthorized Bank"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 403


@pytest.mark.asyncio
async def test_41_hospital_admin_can_update_affiliated_blood_bank_inventory(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_hospital_admin: dict,
):
    """Hospital admin can update component inventory for their hospital's affiliated blood bank."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    # Seed hospital owned by hospital admin
    hosp = await _seed_hospital(db_session, admin_user_id=seed_hospital_admin["id"])

    # Seed blood bank affiliated with this hospital
    bank = BloodBank(
        name="Affiliated Hospital Blood Bank",
        hospital_id=hosp.id,
        city="Metropolis",
        official_reference_url="https://hosp.gov/blood",
        verification_status="VERIFIED",
        active_status=True,
        created_at=now,
        updated_at=now,
    )
    db_session.add(bank)
    await db_session.commit()

    token = await _get_token(client, seed_hospital_admin["email"], seed_hospital_admin["password"])

    avail_payload = {
        "blood_group": "A-",
        "component_type": "Platelets",
        "availability_status": "AVAILABLE",
        "availability_updated_at": now.isoformat(),
        "verification_status": "VERIFIED",
    }
    res = await client.post(
        f"/api/v1/emergency/admin/blood-banks/{bank.id}/availability",
        json=avail_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json()["blood_group"] == "A-"


# ---------------------------------------------------------------------------
# 9. Operational Summary Metrics & HIPAA Compliance
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_42_emergency_summary_metrics(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Operational summary endpoint aggregates counts and disclaimer notice."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_hospital(db_session, emergency=True)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get(
        "/api/v1/emergency/summary",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    summary = res.json()
    assert summary["emergency_hospitals_count"] >= 1
    assert "Live CAD dispatch and telematics are deferred" in summary["disclaimer"]


@pytest.mark.asyncio
async def test_43_hipaa_audit_trail_recorded_for_emergency_operations(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Verify that break-glass access, profile update, and revocation record audit trail logs."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # 1. Profile update
    await client.post(
        "/api/v1/emergency/profile",
        json={"blood_group": "O-", "allergies": "Iodine contrast"},
        headers={"Authorization": f"Bearer {pat_token}"},
    )

    # 2. Break-glass grant
    grant_res = await client.post(
        "/api/v1/emergency/access",
        json={"patient_id": str(pat.id), "reason": "Patient in severe anaphylactic shock in trauma room."},
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    grant_id = grant_res.json()["id"]

    # 3. View profile via grant
    await client.get(
        f"/api/v1/emergency/access/{grant_id}/profile",
        headers={"Authorization": f"Bearer {doc_token}"},
    )

    # 4. Revoke grant
    await client.post(
        f"/api/v1/emergency/access/{grant_id}/revoke",
        headers={"Authorization": f"Bearer {pat_token}"},
    )

    # Inspect audit_logs table
    audit_q = select(AuditLog.action).where(
        AuditLog.action.in_([
            "EMERGENCY_PROFILE_UPDATED",
            "EMERGENCY_ACCESS_GRANTED",
            "EMERGENCY_ACCESS_USED",
            "EMERGENCY_PROFILE_VIEWED",
            "EMERGENCY_ACCESS_REVOKED",
        ])
    )
    recorded_actions = set((await db_session.execute(audit_q)).scalars().all())

    expected_actions = {
        "EMERGENCY_PROFILE_UPDATED",
        "EMERGENCY_ACCESS_GRANTED",
        "EMERGENCY_ACCESS_USED",
        "EMERGENCY_PROFILE_VIEWED",
        "EMERGENCY_ACCESS_REVOKED",
    }
    assert expected_actions.issubset(recorded_actions), f"Missing audit actions: {expected_actions - recorded_actions}"
