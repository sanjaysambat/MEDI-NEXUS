"""MediNexus AI API v2 - Telemedicine & Secure Real-Time Communication Test Suite.

Comprehensive test suite verifying Step 13 domain foundation:
1. Authentication & RBAC enforcement across all control-plane endpoints (HTTP 401 / 403)
2. Platform WebRTC media configuration, STUN ICE server definitions, signaling disclaimers
3. Telemedicine-eligible appointment discovery with practitioner capability validation
4. Video consultation session creation, appointment linkage, and idempotency guarantees
5. Strict anti-IDOR authorization and patient / doctor dual ownership validation
6. Facility-scoped hospital admin access and system admin global oversight
7. 15-minute waiting room window enforcement (HTTP 409) and post-expiration access (HTTP 410)
8. Participant presence synchronization (WAITING -> PATIENT_JOINED / DOCTOR_JOINED -> IN_PROGRESS)
9. Consultation lifecycle transitions (start, leave, doctor-only end, cancel)
10. Clinician consultation notes authoring, updates, patient viewing, and terminal status restrictions
11. Consultation chat messaging, client message idempotency, and 30 msg/min rate limiting
12. Patient boundary validation for EHR evidence linkage (medical records, prescriptions, diagnostics)
13. In-session emergency escalation with EMS/911 guidance and HIPAA audit trail generation
14. Mass assignment protection (extra="forbid" -> HTTP 422) and privacy safeguards
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment, AppointmentStatus
from app.models.audit import AuditLog
from app.models.diagnostic_report import DiagnosticReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.prescription import Prescription, PrescriptionStatus
from app.models.telemedicine import (
    TelemedicineClinicalNote,
    TelemedicineConversation,
    TelemedicineMessage,
    TelemedicineSession,
)
from app.models.user import Role, User


# ============================================================================
# Test Helpers
# ============================================================================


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
    specialty: str = "Cardiology",
    consultation_modes: str = "In-person, Video",
    hospital_id: uuid.UUID | None = None,
) -> DoctorProfile:
    """Helper to seed a doctor profile with video consultation mode."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    profile = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        hospital_id=hospital_id,
        specialty=specialty,
        verification=VerificationStatus.VERIFIED if verified else VerificationStatus.PENDING,
        work_start_hour=8,
        work_end_hour=18,
        slot_minutes=30,
        consultation_fee=150.0,
        consultation_modes=consultation_modes,
        created_at=now,
        updated_at=now,
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


async def _seed_hospital(
    db_session: AsyncSession,
    admin_user_id: uuid.UUID,
    name: str = "Metropolis Central Hospital",
) -> Hospital:
    """Helper to seed a hospital facility."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    hospital = Hospital(
        id=uuid.uuid4(),
        admin_user_id=admin_user_id,
        name=name,
        type=HospitalType.PRIVATE,
        address="100 Metro Parkway",
        city="Metropolis",
        state="NY",
        phone="+15551234500",
        emergency=True,
        created_at=now,
        updated_at=now,
    )
    db_session.add(hospital)
    await db_session.commit()
    await db_session.refresh(hospital)
    return hospital


async def _seed_appointment(
    db_session: AsyncSession,
    patient_user_id: uuid.UUID,
    doctor_id: uuid.UUID,
    start_time: datetime,
    end_time: datetime,
    status: AppointmentStatus = AppointmentStatus.CONFIRMED,
    appointment_type: str = "TELEMEDICINE",
) -> Appointment:
    """Helper to seed an appointment."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=patient_user_id,
        doctor_id=doctor_id,
        start_time=start_time,
        end_time=end_time,
        status=status,
        appointment_type=appointment_type,
        reason="Clinical video consultation",
        created_at=now,
        updated_at=now,
    )
    db_session.add(appt)
    await db_session.commit()
    await db_session.refresh(appt)
    return appt


# ============================================================================
# 1. AUTHENTICATION & ACCESS CONTROL (401s)
# ============================================================================


@pytest.mark.asyncio
async def test_01_unauthenticated_requests_return_401(client: AsyncClient):
    """Unauthenticated access to any telemedicine endpoint returns HTTP 401."""
    random_id = uuid.uuid4()
    endpoints = [
        ("GET", "/api/v1/telemedicine/provider-status", None),
        ("GET", "/api/v1/telemedicine/appointments", None),
        ("POST", "/api/v1/telemedicine/sessions", {"appointment_id": str(random_id)}),
        ("GET", "/api/v1/telemedicine/sessions", None),
        ("GET", "/api/v1/telemedicine/my-sessions", None),
        ("GET", f"/api/v1/telemedicine/sessions/{random_id}", None),
        ("POST", f"/api/v1/telemedicine/sessions/{random_id}/start", None),
        ("POST", f"/api/v1/telemedicine/sessions/{random_id}/join", None),
        ("POST", f"/api/v1/telemedicine/sessions/{random_id}/leave", None),
        ("POST", f"/api/v1/telemedicine/sessions/{random_id}/end", None),
        ("POST", f"/api/v1/telemedicine/sessions/{random_id}/cancel", None),
        ("GET", f"/api/v1/telemedicine/sessions/{random_id}/clinical-note", None),
        ("GET", f"/api/v1/telemedicine/sessions/{random_id}/messages", None),
        ("POST", f"/api/v1/telemedicine/sessions/{random_id}/messages", {"client_message_id": str(random_id), "body": "test"}),
        ("POST", f"/api/v1/telemedicine/sessions/{random_id}/emergency", {"severity": "CRITICAL", "notes": "Chest pain"}),
        ("POST", f"/api/v1/telemedicine/sessions/{random_id}/ehr-link", {"medical_record_id": str(random_id)}),
        ("POST", "/api/v1/telemedicine/conversations", {"appointment_id": str(random_id)}),
        ("GET", "/api/v1/telemedicine/conversations", None),
        ("GET", f"/api/v1/telemedicine/conversations/{random_id}", None),
        ("GET", f"/api/v1/telemedicine/conversations/{random_id}/messages", None),
        ("POST", f"/api/v1/telemedicine/conversations/{random_id}/read", None),
    ]

    for method, path, payload in endpoints:
        if method == "GET":
            res = await client.get(path)
        else:
            res = await client.post(path, json=payload)
        assert res.status_code == 401, f"{method} {path} expected 401, got {res.status_code}"


# ============================================================================
# 2. PROVIDER STATUS & SIGNALING CAPABILITIES
# ============================================================================


@pytest.mark.asyncio
async def test_02_provider_status_returns_webrtc_configuration(
    client: AsyncClient,
    seed_patient: dict,
):
    """Authenticated user can query telemedicine provider status and ICE server configuration."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        "/api/v1/telemedicine/provider-status",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["provider"] == "WEBRTC"
    assert "WEBSOCKET" in data["realtime_transport"]
    assert len(data["ice_servers"]) >= 1
    assert "stun:stun.l.google.com:19302" in data["ice_servers"][0]["urls"]
    assert data["media_plane_status"] == "DEFERRED_MEDIA_LAYER"
    assert "WebRTC" in data["disclaimer"]


# ============================================================================
# 3. ELIGIBLE APPOINTMENTS DISCOVERY
# ============================================================================


@pytest.mark.asyncio
async def test_03_patient_discovers_only_their_telemedicine_appointments(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Patient only retrieves their own confirmed telemedicine appointments."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    # 1. Telemedicine appointment for patient 1 (future)
    appt1 = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )
    # 2. In-person appointment for patient 1 (should be excluded)
    await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=4), now + timedelta(hours=5),
        appointment_type="CONSULTATION",
    )
    # 3. Telemedicine appointment for patient 2 (should not appear for patient 1)
    await _seed_appointment(
        db_session, seed_patient_two["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        "/api/v1/telemedicine/appointments",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["appointment_id"] == str(appt1.id)
    assert data["items"][0]["doctor_name"] == "Dr. Gregory House"
    assert data["items"][0]["appointment_type"] == "TELEMEDICINE"


@pytest.mark.asyncio
async def test_04_doctor_discovers_their_assigned_telemedicine_appointments(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    seed_doctor_two: dict,
    db_session: AsyncSession,
):
    """Doctor discovers only their assigned telemedicine appointments."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc1 = await _seed_doctor_profile(db_session, seed_doctor["id"])
    doc2 = await _seed_doctor_profile(db_session, seed_doctor_two["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt1 = await _seed_appointment(
        db_session, seed_patient["id"], doc1.id,
        now + timedelta(hours=1), now + timedelta(hours=2),
    )
    await _seed_appointment(
        db_session, seed_patient["id"], doc2.id,
        now + timedelta(hours=1), now + timedelta(hours=2),
    )

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.get(
        "/api/v1/telemedicine/appointments",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["appointment_id"] == str(appt1.id)
    assert data["items"][0]["patient_name"] == "Sarah Connor"


# ============================================================================
# 4. SESSION CREATION & VALIDATION
# ============================================================================


@pytest.mark.asyncio
async def test_05_patient_creates_telemedicine_session(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Patient successfully initializes a telemedicine session for a confirmed appointment."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"appointment_id": str(appt.id)},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["appointment_id"] == str(appt.id)
    assert data["patient_user_id"] == str(seed_patient["id"])
    assert data["doctor_id"] == str(doc.id)
    assert data["status"] == "SCHEDULED"
    assert data["provider"] == "WEBRTC"
    assert data["provider_session_id"].startswith("medinexus-room-")
    assert data["conversation_id"] is not None

    # Verify HIPAA audit log entry created
    audit_q = select(AuditLog).where(
        AuditLog.action == "TELEMEDICINE_SESSION_CREATED",
        AuditLog.user_id == seed_patient["id"],
    )
    audit = (await db_session.execute(audit_q)).scalar_one_or_none()
    assert audit is not None


@pytest.mark.asyncio
async def test_06_session_creation_is_idempotent(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Calling session creation multiple times returns the same session without duplicating rooms."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res1 = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"appointment_id": str(appt.id)},
    )
    assert res1.status_code == 201
    s1 = res1.json()

    # Second call returns identical session ID
    res2 = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"appointment_id": str(appt.id)},
    )
    assert res2.status_code == 201
    s2 = res2.json()
    assert s1["id"] == s2["id"]
    assert s1["provider_session_id"] == s2["provider_session_id"]


@pytest.mark.asyncio
async def test_07_non_telemedicine_appointment_rejected(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Attempting to create a video session for an in-person appointment returns HTTP 400."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
        appointment_type="CONSULTATION",
    )

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"appointment_id": str(appt.id)},
    )
    assert res.status_code == 400
    assert "telemedicine appointment is required" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_08_unverified_doctor_appointment_rejected(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Attempting to create a session with an unverified practitioner returns HTTP 409 Conflict."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"], verified=False)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"appointment_id": str(appt.id)},
    )
    assert res.status_code == 409
    assert "not verified" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_09_ineligible_doctor_mode_rejected(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Attempting to create a session where practitioner mode is strictly In-person returns HTTP 409 Conflict."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"], consultation_modes="In-person")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"appointment_id": str(appt.id)},
    )
    assert res.status_code == 409
    assert "does not list telemedicine" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_10_cancelled_appointment_session_creation_rejected(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Cancelled appointment cannot be converted into a consultation session."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
        status=AppointmentStatus.CANCELLED,
    )

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"appointment_id": str(appt.id)},
    )
    assert res.status_code == 409
    assert "no longer active" in res.json()["detail"].lower()


# ============================================================================
# 5. ANTI-IDOR & PARTICIPANT AUTHORIZATION
# ============================================================================


@pytest.mark.asyncio
async def test_11_foreign_patient_cannot_create_session(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Foreign patient cannot create a session for another patient's appointment (anti-enumeration 404)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )

    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])
    res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token2}"},
        json={"appointment_id": str(appt.id)},
    )
    assert res.status_code == 404
    assert res.json()["detail"] == "Appointment not found"


@pytest.mark.asyncio
async def test_12_unrelated_patient_cannot_view_session(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Unrelated patient attempting to view session receives HTTP 404 Not Found."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )

    # Patient 1 creates session
    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token1}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    # Patient 2 tries to view session
    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])
    res = await client.get(
        f"/api/v1/telemedicine/sessions/{session_id}",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert res.status_code == 404
    assert res.json()["detail"] == "Telemedicine session not found"


@pytest.mark.asyncio
async def test_13_unrelated_doctor_cannot_view_session(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    seed_doctor_two: dict,
    db_session: AsyncSession,
):
    """Unrelated doctor attempting to view session receives HTTP 404 Not Found."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc1 = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_doctor_profile(db_session, seed_doctor_two["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc1.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token1}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    # Doctor 2 tries to access
    token_doc2 = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])
    res = await client.get(
        f"/api/v1/telemedicine/sessions/{session_id}",
        headers={"Authorization": f"Bearer {token_doc2}"},
    )
    assert res.status_code == 404
    assert res.json()["detail"] == "Telemedicine session not found"


@pytest.mark.asyncio
async def test_14_facility_scoped_hospital_admin_access(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    seed_hospital_admin: dict,
    db_session: AsyncSession,
):
    """Hospital admin can view session if doctor is affiliated with their hospital."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    hosp = await _seed_hospital(db_session, seed_hospital_admin["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"], hospital_id=hosp.id)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    # Hospital admin views session
    token_hosp = await _get_token(client, seed_hospital_admin["email"], seed_hospital_admin["password"])
    res = await client.get(
        f"/api/v1/telemedicine/sessions/{session_id}",
        headers={"Authorization": f"Bearer {token_hosp}"},
    )
    assert res.status_code == 200
    assert res.json()["id"] == session_id


@pytest.mark.asyncio
async def test_15_system_admin_has_global_session_access(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    seed_admin: dict,
    db_session: AsyncSession,
):
    """System administrator can view any consultation session."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    token_admin = await _get_token(client, seed_admin["email"], seed_admin["password"])
    res = await client.get(
        f"/api/v1/telemedicine/sessions/{session_id}",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert res.status_code == 200
    assert res.json()["id"] == session_id


# ============================================================================
# 6. WAITING ROOM & JOIN FLOW TIMING RULES
# ============================================================================


@pytest.mark.asyncio
async def test_16_join_too_early_returns_409_conflict(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Attempting to join consultation > 15 minutes before scheduled start returns HTTP 409 Conflict."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    # Scheduled 2 hours in the future (outside 15-minute window)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    join_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/join",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert join_res.status_code == 409
    assert "waiting room opens 15 minutes" in join_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_17_join_within_window_succeeds_and_updates_status(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Joining within the 15-minute window returns WebRTC config and transitions status to PATIENT_JOINED."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    # Scheduled 5 minutes from now (inside 15-min window)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    join_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/join",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert join_res.status_code == 200
    join_data = join_res.json()
    assert join_data["authorized"] is True
    assert join_data["role"] == "patient"
    assert join_data["media_provider"] == "WEBRTC"
    assert len(join_data["ice_servers"]) >= 1
    assert len(join_data["ice_servers"][0]["urls"]) >= 2

    # Verify session status is PATIENT_JOINED
    session_res = await client.get(
        f"/api/v1/telemedicine/sessions/{session_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert session_res.json()["status"] == "PATIENT_JOINED"


@pytest.mark.asyncio
async def test_18_both_participants_joining_transitions_to_in_progress(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """When both patient and doctor join, session status transitions to IN_PROGRESS and sets actual_start."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    # 1. Patient joins
    await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/join",
        headers={"Authorization": f"Bearer {token_pat}"},
    )

    # 2. Doctor joins
    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    doc_join_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/join",
        headers={"Authorization": f"Bearer {token_doc}"},
    )
    assert doc_join_res.status_code == 200
    assert doc_join_res.json()["role"] == "doctor"

    # Verify status is IN_PROGRESS and actual_start is set
    session_res = await client.get(
        f"/api/v1/telemedicine/sessions/{session_id}",
        headers={"Authorization": f"Bearer {token_doc}"},
    )
    sdata = session_res.json()
    assert sdata["status"] == "IN_PROGRESS"
    assert sdata["actual_start"] is not None


@pytest.mark.asyncio
async def test_19_join_expired_session_returns_410_gone(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Attempting to join a consultation session whose scheduled end has passed returns HTTP 410 Gone."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    # Scheduled in the past
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now - timedelta(hours=2), now - timedelta(hours=1),
    )

    # Directly create session in DB
    session = TelemedicineSession(
        appointment_id=appt.id,
        patient_user_id=seed_patient["id"],
        doctor_id=doc.id,
        provider="WEBRTC",
        status="SCHEDULED",
        scheduled_start=appt.start_time,
        scheduled_end=appt.end_time,
        created_at=now - timedelta(hours=2),
        updated_at=now - timedelta(hours=2),
    )
    db_session.add(session)
    await db_session.commit()
    await db_session.refresh(session)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.post(
        f"/api/v1/telemedicine/sessions/{session.id}/join",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 410
    assert "window has ended" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_20_hospital_admin_cannot_join_video_room(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    seed_hospital_admin: dict,
    db_session: AsyncSession,
):
    """Hospital admin is forbidden from joining confidential video rooms."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    hosp = await _seed_hospital(db_session, seed_hospital_admin["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"], hospital_id=hosp.id)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    token_hosp = await _get_token(client, seed_hospital_admin["email"], seed_hospital_admin["password"])
    res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/join",
        headers={"Authorization": f"Bearer {token_hosp}"},
    )
    assert res.status_code == 404


# ============================================================================
# 7. SESSION LIFECYCLE TRANSITIONS (START, LEAVE, END, CANCEL)
# ============================================================================


@pytest.mark.asyncio
async def test_21_explicit_start_transitions_to_in_progress(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Explicitly starting a session transitions status to IN_PROGRESS."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    start_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/start",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    assert start_res.status_code == 200
    assert start_res.json()["status"] == "IN_PROGRESS"
    assert start_res.json()["actual_start"] is not None


@pytest.mark.asyncio
async def test_22_participant_leave_updates_status_to_disconnected(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Participant leaving an IN_PROGRESS session updates status to DISCONNECTED."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/start",
        headers={"Authorization": f"Bearer {token_pat}"},
    )

    leave_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/leave",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    assert leave_res.status_code == 200
    assert leave_res.json()["status"] == "DISCONNECTED"


@pytest.mark.asyncio
async def test_23_doctor_ends_session_successfully(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Assigned doctor concludes consultation: sets COMPLETED status, actual_end, and duration."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/start",
        headers={"Authorization": f"Bearer {token_doc}"},
    )

    end_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/end",
        headers={"Authorization": f"Bearer {token_doc}"},
    )
    assert end_res.status_code == 200
    data = end_res.json()
    assert data["status"] == "COMPLETED"
    assert data["actual_end"] is not None
    assert data["duration_seconds"] is not None


@pytest.mark.asyncio
async def test_24_patient_cannot_end_session(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Patient cannot conclude a consultation (HTTP 403 Forbidden)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    end_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/end",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    assert end_res.status_code == 403


@pytest.mark.asyncio
async def test_25_cancel_session_transitions_to_cancelled(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Participant cancels scheduled session: status becomes CANCELLED."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    cancel_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/cancel",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_26_completed_session_cannot_be_cancelled(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """A completed session cannot be cancelled (HTTP 409 Conflict)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/end",
        headers={"Authorization": f"Bearer {token_doc}"},
    )

    cancel_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/cancel",
        headers={"Authorization": f"Bearer {token_doc}"},
    )
    assert cancel_res.status_code == 409
    assert "completed consultations cannot be cancelled" in cancel_res.json()["detail"].lower()


# ============================================================================
# 8. CLINICAL CONSULTATION NOTES
# ============================================================================


@pytest.mark.asyncio
async def test_27_doctor_authors_and_updates_clinical_note(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Assigned doctor authors and later updates consultation clinical notes."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    note_payload = {
        "chief_complaint": "Persistent migraines with aura",
        "symptoms": "Photophobia, unilateral throbbing pain",
        "observations": "Patient alert, oriented, cranial nerves intact on video exam",
        "assessment": "Episodic migraine without intractable headache",
        "plan": "Start sumatriptan 50mg PRN. Maintain headache diary.",
        "follow_up": "Follow-up in 4 weeks or sooner if red-flag symptoms develop",
    }

    # 1. Author note via POST
    res1 = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/clinical-note",
        headers={"Authorization": f"Bearer {token_doc}"},
        json=note_payload,
    )
    assert res1.status_code == 200
    data1 = res1.json()
    assert data1["session_id"] == session_id
    assert data1["chief_complaint"] == note_payload["chief_complaint"]
    assert data1["assessment"] == note_payload["assessment"]
    assert data1["authored_by_user_id"] == str(seed_doctor["id"])

    # 2. Update note via PUT
    update_payload = dict(note_payload)
    update_payload["plan"] = "Adjusted plan: Start sumatriptan 100mg PRN."
    res2 = await client.put(
        f"/api/v1/telemedicine/sessions/{session_id}/clinical-note",
        headers={"Authorization": f"Bearer {token_doc}"},
        json=update_payload,
    )
    assert res2.status_code == 200
    assert res2.json()["plan"] == update_payload["plan"]


@pytest.mark.asyncio
async def test_28_patient_can_view_clinical_note_but_cannot_author(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Patient can view consultation clinical notes but is forbidden from authoring them (403)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])

    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    # Doctor writes note
    await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/clinical-note",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={
            "chief_complaint": "Seasonal allergy consultation",
            "assessment": "Allergic rhinitis",
            "plan": "Cetirizine 10mg daily",
        },
    )

    # Patient views note -> 200 OK
    view_res = await client.get(
        f"/api/v1/telemedicine/sessions/{session_id}/clinical-note",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    assert view_res.status_code == 200
    assert view_res.json()["chief_complaint"] == "Seasonal allergy consultation"

    # Patient attempts to author/overwrite note -> 403 Forbidden
    hack_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/clinical-note",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"chief_complaint": "Hacked note"},
    )
    assert hack_res.status_code == 403


@pytest.mark.asyncio
async def test_29_clinical_note_on_cancelled_session_rejected(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Clinical notes cannot be added to a cancelled consultation (HTTP 409 Conflict)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(hours=2), now + timedelta(hours=3),
    )

    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/cancel",
        headers={"Authorization": f"Bearer {token_doc}"},
    )

    note_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/clinical-note",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={"chief_complaint": "Valid complaint", "assessment": "Test"},
    )
    assert note_res.status_code == 409
    assert "cannot add clinical notes" in note_res.json()["detail"].lower()


# ============================================================================
# 9. SECURE CHAT MESSAGING & RATE LIMITING
# ============================================================================


@pytest.mark.asyncio
async def test_30_participant_sends_and_reads_chat_messages(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Participants send messages and retrieve conversation history."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    # Patient sends message
    msg1_id = uuid.uuid4()
    send1 = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/messages",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"client_message_id": str(msg1_id), "body": "Hello Doctor, I can see you clearly."},
    )
    assert send1.status_code == 201
    assert send1.json()["body"] == "Hello Doctor, I can see you clearly."
    assert send1.json()["sender_user_id"] == str(seed_patient["id"])

    # Doctor sends reply
    msg2_id = uuid.uuid4()
    send2 = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/messages",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={"client_message_id": str(msg2_id), "body": "Good morning Sarah, glad the audio is working."},
    )
    assert send2.status_code == 201

    # Patient retrieves messages
    history = await client.get(
        f"/api/v1/telemedicine/sessions/{session_id}/messages",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    assert history.status_code == 200
    data = history.json()
    assert len(data["items"]) == 2
    assert data["items"][0]["body"] == "Hello Doctor, I can see you clearly."
    assert data["items"][1]["body"] == "Good morning Sarah, glad the audio is working."


@pytest.mark.asyncio
async def test_31_chat_message_idempotency_enforced(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Resending a message with the same client_message_id returns the existing message without duplicate row creation."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    client_msg_id = uuid.uuid4()
    payload = {"client_message_id": str(client_msg_id), "body": "Network test message"}

    # First send
    res1 = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/messages",
        headers={"Authorization": f"Bearer {token_pat}"},
        json=payload,
    )
    assert res1.status_code == 201
    id1 = res1.json()["id"]

    # Duplicate send
    res2 = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/messages",
        headers={"Authorization": f"Bearer {token_pat}"},
        json=payload,
    )
    assert res2.status_code == 201
    id2 = res2.json()["id"]
    assert id1 == id2

    # Verify only 1 row exists in DB
    msg_q = select(TelemedicineMessage).where(TelemedicineMessage.client_message_id == str(client_msg_id))
    rows = (await db_session.execute(msg_q)).scalars().all()
    assert len(rows) == 1


@pytest.mark.asyncio
async def test_32_chat_rate_limiting_enforced(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Exceeding 30 messages in 1 minute triggers HTTP 429 Too Many Requests."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    # Seed 30 messages directly into the DB within the past minute
    conv_q = select(TelemedicineConversation).where(TelemedicineConversation.session_id == uuid.UUID(session_id))
    conv = (await db_session.execute(conv_q)).scalar_one()

    for i in range(30):
        db_session.add(
            TelemedicineMessage(
                conversation_id=conv.id,
                sender_user_id=seed_patient["id"],
                client_message_id=str(uuid.uuid4()),
                message_type="TEXT",
                body=f"Fast message {i}",
                created_at=now,
                updated_at=now,
            )
        )
    await db_session.commit()

    # The 31st message should be blocked by rate limiting
    res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/messages",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"client_message_id": str(uuid.uuid4()), "body": "Over the limit message"},
    )
    assert res.status_code == 429
    assert "rate limit exceeded" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_33_raw_chat_body_never_logged_to_audit_logs(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """HIPAA Security & Privacy: Raw consultation chat body is NEVER recorded in audit log records."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    secret_phrase = "EXTREMELY_CONFIDENTIAL_MEDICAL_CHAT_TEXT_98765"
    await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/messages",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"client_message_id": str(uuid.uuid4()), "body": secret_phrase},
    )

    # Check all audit logs: secret_phrase must NOT exist anywhere in details
    audits_q = select(AuditLog).where(AuditLog.action == "TELEMEDICINE_MESSAGE_SENT")
    audits = (await db_session.execute(audits_q)).scalars().all()
    assert len(audits) >= 1
    for a in audits:
        details_str = str(a.log_metadata or "")
        assert secret_phrase not in details_str


@pytest.mark.asyncio
async def test_34_hospital_admin_cannot_read_chat_messages(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    seed_hospital_admin: dict,
    db_session: AsyncSession,
):
    """Hospital admin is forbidden from reading patient-doctor confidential chat messages (HTTP 404)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    hosp = await _seed_hospital(db_session, seed_hospital_admin["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"], hospital_id=hosp.id)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    token_hosp = await _get_token(client, seed_hospital_admin["email"], seed_hospital_admin["password"])
    res = await client.get(
        f"/api/v1/telemedicine/sessions/{session_id}/messages",
        headers={"Authorization": f"Bearer {token_hosp}"},
    )
    assert res.status_code == 404


# ============================================================================
# 10. DIRECT CONVERSATION ENDPOINTS
# ============================================================================


@pytest.mark.asyncio
async def test_35_direct_conversation_endpoints(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Test direct conversation lifecycle: create, get, send message, mark read."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # 1. POST /conversations
    c_res = await client.post(
        "/api/v1/telemedicine/conversations",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    assert c_res.status_code == 201
    conv_id = c_res.json()["id"]

    # 2. GET /conversations
    list_res = await client.get(
        "/api/v1/telemedicine/conversations",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    assert list_res.status_code == 200
    assert list_res.json()["total"] >= 1

    # 3. GET /conversations/{id}
    get_res = await client.get(
        f"/api/v1/telemedicine/conversations/{conv_id}",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    assert get_res.status_code == 200
    assert get_res.json()["id"] == conv_id

    # 4. POST /conversations/{id}/messages
    msg_res = await client.post(
        f"/api/v1/telemedicine/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"client_message_id": str(uuid.uuid4()), "body": "Direct message via conv endpoint"},
    )
    assert msg_res.status_code == 201

    # 5. GET /conversations/{id}/messages
    m_list = await client.get(
        f"/api/v1/telemedicine/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    assert m_list.status_code == 200
    assert len(m_list.json()["items"]) >= 1

    # 6. POST /conversations/{id}/read
    read_res = await client.post(
        f"/api/v1/telemedicine/conversations/{conv_id}/read",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    assert read_res.status_code == 200
    assert "read_at" in read_res.json()


# ============================================================================
# 11. IN-SESSION EMERGENCY ESCALATION
# ============================================================================


@pytest.mark.asyncio
async def test_36_in_session_emergency_escalation_records_event(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """In-session emergency escalation records alert, returns 911 EMS guidance, and logs audit."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    esc_payload = {
        "severity": "CRITICAL",
        "notes": "Patient experiencing severe dyspnea and cyanosis during video consultation",
    }
    res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/emergency",
        headers={"Authorization": f"Bearer {token_doc}"},
        json=esc_payload,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["session_id"] == session_id
    assert data["status"] == "ESCALATED"
    assert data["severity"] == "CRITICAL"
    assert data["cad_dispatch_available"] is False
    assert "dial 911" in data["emergency_instructions"].lower()

    # Check audit log
    audit_q = select(AuditLog).where(AuditLog.action == "TELEMEDICINE_EMERGENCY_ESCALATED")
    audit = (await db_session.execute(audit_q)).scalar_one_or_none()
    assert audit is not None


@pytest.mark.asyncio
async def test_37_unrelated_user_cannot_escalate_emergency(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Unrelated user cannot escalate emergency for a foreign session (HTTP 404)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    token_pat2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])
    res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/emergency",
        headers={"Authorization": f"Bearer {token_pat2}"},
        json={"severity": "CRITICAL", "notes": "Hacked escalation"},
    )
    assert res.status_code == 404


# ============================================================================
# 12. EHR EVIDENCE LINKAGE & BOUNDARY ENFORCEMENT
# ============================================================================


@pytest.mark.asyncio
async def test_38_link_valid_ehr_evidence_succeeds(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor successfully links patient's medical record, prescription, and report to consultation session."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    # Seed patient clinical evidence
    record = MedicalRecord(
        id=uuid.uuid4(),
        patient_id=pat_profile.id,
        doctor_id=doc.id,
        record_type="CONSULTATION",
        title="Telemedicine Follow-up Record",
        clinical_notes="Hypertension managed",
        created_at=now,
        updated_at=now,
    )
    db_session.add(record)

    rx = Prescription(
        id=uuid.uuid4(),
        patient_id=pat_profile.id,
        doctor_id=doc.id,
        status=PrescriptionStatus.ACTIVE,
        notes="Primary Hypertension",
        created_at=now,
        updated_at=now,
    )
    db_session.add(rx)

    report = DiagnosticReport(
        id=uuid.uuid4(),
        patient_id=pat_profile.id,
        doctor_id=doc.id,
        report_type="LIPID_PANEL",
        report_text="Lipid profile within normal limits",
        created_at=now,
        updated_at=now,
    )
    db_session.add(report)
    await db_session.commit()

    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    link_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/ehr-link",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={
            "medical_record_id": str(record.id),
            "prescription_id": str(rx.id),
            "diagnostic_report_id": str(report.id),
        },
    )
    assert link_res.status_code == 200
    data = link_res.json()
    assert data["session_id"] == session_id
    assert data["medical_record_id"] == str(record.id)
    assert data["prescription_id"] == str(rx.id)
    assert data["diagnostic_report_id"] == str(report.id)


@pytest.mark.asyncio
async def test_39_foreign_patient_ehr_linkage_rejected(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Attempting to link clinical evidence belonging to another patient returns HTTP 400 Bad Request."""
    pat_profile1 = await _seed_patient_profile(db_session, seed_patient["id"])
    pat_profile2 = await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    # Record belongs to patient 2!
    foreign_record = MedicalRecord(
        id=uuid.uuid4(),
        patient_id=pat_profile2.id,
        doctor_id=doc.id,
        record_type="CONSULTATION",
        title="Foreign Record",
        clinical_notes="Confidential",
        created_at=now,
        updated_at=now,
    )
    db_session.add(foreign_record)
    await db_session.commit()

    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    link_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/ehr-link",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={"medical_record_id": str(foreign_record.id)},
    )
    assert link_res.status_code == 400
    assert "foreign patient clinical evidence" in link_res.json()["detail"].lower()


# ============================================================================
# 13. MASS ASSIGNMENT & STRICT VALIDATION
# ============================================================================


@pytest.mark.asyncio
async def test_40_mass_assignment_extra_fields_forbidden(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Payloads containing unrecognized extra fields are strictly rejected with HTTP 422 (extra='forbid')."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # 1. Extra field on session creation
    res1 = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id), "injected_role": "SYSTEM_ADMIN"},
    )
    assert res1.status_code == 422

    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    # 2. Extra field on chat message
    res2 = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/messages",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={
            "client_message_id": str(uuid.uuid4()),
            "body": "Normal text",
            "is_admin": True,
        },
    )
    assert res2.status_code == 422

    # 3. Extra field on clinical note
    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res3 = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/clinical-note",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={
            "chief_complaint": "Valid complaint",
            "fake_field": "injected",
        },
    )
    assert res3.status_code == 422


@pytest.mark.asyncio
async def test_41_empty_chat_message_rejected(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Sending an empty or whitespace-only chat message is rejected with HTTP 422."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/messages",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"client_message_id": str(uuid.uuid4()), "body": "   "},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_42_invalid_uuid_rejected(client: AsyncClient, seed_patient: dict):
    """Submitting an invalid UUID format returns HTTP 422 Unprocessable Entity."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        "/api/v1/telemedicine/sessions/not-a-valid-uuid",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_43_my_sessions_endpoint_returns_user_consultations(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """GET /my-sessions alias returns user's consultation sessions."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )

    res = await client.get(
        "/api/v1/telemedicine/my-sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    assert res.status_code == 200
    assert res.json()["total"] == 1


@pytest.mark.asyncio
async def test_44_clinical_note_not_found_returns_404(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Querying clinical note for a session where none was written returns HTTP 404."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])
    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_pat}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    res = await client.get(
        f"/api/v1/telemedicine/sessions/{session_id}/clinical-note",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    assert res.status_code == 404
    assert "clinical note not found" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_45_doctor_first_join_flow(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """When doctor joins before patient, status transitions to DOCTOR_JOINED, then IN_PROGRESS on patient join."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = await _seed_appointment(
        db_session, seed_patient["id"], doc.id,
        now + timedelta(minutes=5), now + timedelta(minutes=35),
    )

    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    token_pat = await _get_token(client, seed_patient["email"], seed_patient["password"])

    create_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={"appointment_id": str(appt.id)},
    )
    session_id = create_res.json()["id"]

    # 1. Doctor joins first
    await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/join",
        headers={"Authorization": f"Bearer {token_doc}"},
    )
    check1 = await client.get(
        f"/api/v1/telemedicine/sessions/{session_id}",
        headers={"Authorization": f"Bearer {token_doc}"},
    )
    assert check1.json()["status"] == "DOCTOR_JOINED"

    # 2. Patient joins second -> transitions to IN_PROGRESS
    await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/join",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    check2 = await client.get(
        f"/api/v1/telemedicine/sessions/{session_id}",
        headers={"Authorization": f"Bearer {token_pat}"},
    )
    assert check2.json()["status"] == "IN_PROGRESS"
    assert check2.json()["actual_start"] is not None
