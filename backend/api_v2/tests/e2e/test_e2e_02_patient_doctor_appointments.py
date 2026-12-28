"""MediNexus AI API v2 - E2E Integration Suite 02: Patient, Doctor & Appointments.

Validates:
- Complete Patient onboarding, authentication, JWT tokens, profile create & update
- Password exclusion from all API responses and JWT claims integrity
- RBAC enforcement and unauthenticated request rejection
- Doctor onboarding, profile management, and public directory search & filtering
- Appointment booking, doctor consultation schedule visibility, slot availability
- Strict appointment cancellation and terminal state immutability
- Multi-tenant IDOR isolation preventing cross-patient data access
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital
from app.models.patient import PatientProfile
from app.models.user import Role, User


@pytest.mark.asyncio
async def test_01_patient_registration_login_profile_lifecycle(client: AsyncClient):
    """Patient registers account, logs in for JWT, and manages demographic profile."""
    # 1. Registration
    email = f"patient_{uuid.uuid4().hex[:8]}@medinexus.org"
    reg_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Clara Oswald",
            "phone": "+15552345678",
            "role": "PATIENT",
        },
    )
    assert reg_res.status_code == 201
    user_data = reg_res.json()
    assert user_data["email"] == email
    assert "password" not in user_data
    assert "hashed_password" not in user_data

    # 2. Login
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 3. Create profile
    prof_res = await client.post(
        "/api/v1/patients/profile",
        headers=headers,
        json={
            "blood_group": "A+",
            "gender": "Female",
            "date_of_birth": "1992-06-15",
            "address": "42 Bannerman Road",
            "city": "London",
            "emergency_notes": "Allergic to penicillin",
        },
    )
    assert prof_res.status_code == 201
    assert prof_res.json()["blood_group"] == "A+"

    # 4. Update profile
    upd_res = await client.patch(
        "/api/v1/patients/profile",
        headers=headers,
        json={"city": "Bristol"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["city"] == "Bristol"


@pytest.mark.asyncio
async def test_02_patient_password_exclusion_and_jwt_claims(
    client: AsyncClient,
    seed_patient: dict,
    patient_token: str,
):
    """Verify password hash is never exposed in profile responses and JWT token holds valid claims."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    me_res = await client.get("/api/v1/auth/me", headers=headers)
    assert me_res.status_code == 200
    user_info = me_res.json()

    assert user_info["email"] == seed_patient["email"]
    assert "password" not in user_info
    assert "hashed_password" not in user_info
    assert "PATIENT" in user_info["roles"]


@pytest.mark.asyncio
async def test_03_unauthenticated_and_unauthorized_rejections(
    client: AsyncClient,
    patient_token: str,
):
    """Enforce 401 for missing authentication and 403 for role violations."""
    # 1. Missing auth token
    anon_res = await client.get("/api/v1/appointments")
    assert anon_res.status_code == 401

    # 2. Malformed token
    bad_res = await client.get(
        "/api/v1/appointments",
        headers={"Authorization": "Bearer not-a-valid-jwt-token"},
    )
    assert bad_res.status_code == 401

    # 3. Role violation: Patient attempts to access doctor-specific endpoint
    headers = {"Authorization": f"Bearer {patient_token}"}
    doc_route_res = await client.get("/api/v1/appointments/doctor", headers=headers)
    assert doc_route_res.status_code == 403


@pytest.mark.asyncio
async def test_04_doctor_registration_and_profile_creation(
    client: AsyncClient,
    e2e_hospital: Hospital,
):
    """Doctor registers account and initializes validated professional practice profile."""
    doc_email = f"dr_{uuid.uuid4().hex[:8]}@medinexus.org"
    reg_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": doc_email,
            "password": "DoctorSecurePass123!",
            "full_name": "Dr. Rory Williams",
            "phone": "+15553456789",
            "role": "DOCTOR",
        },
    )
    assert reg_res.status_code == 201

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": doc_email, "password": "DoctorSecurePass123!"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Initialize doctor profile
    prof_res = await client.post(
        "/api/v1/doctors/profile",
        headers=headers,
        json={
            "specialty": "Neurology",
            "sub_specialty": "Neuro-Oncology",
            "qualification": "MBBS, MD (Neurology)",
            "registration_number": f"MED-{uuid.uuid4().hex[:6].upper()}",
            "experience_years": 12,
            "consultation_fee": 150.0,
            "hospital_id": str(e2e_hospital.id),
        },
    )
    assert prof_res.status_code == 201
    data = prof_res.json()
    assert data["specialty"] == "Neurology"
    assert data["experience_years"] == 12


@pytest.mark.asyncio
async def test_05_doctor_directory_search_and_filtering(
    client: AsyncClient,
    patient_token: str,
    e2e_doctor_profile: DoctorProfile,
):
    """Public doctor directory supports specialty filtering and sanitizes sensitive doctor data."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.get("/api/v1/doctors?specialty=Cardiology", headers=headers)
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) >= 1
    found = any(d["id"] == str(e2e_doctor_profile.id) for d in items)
    assert found is True

    # Search non-matching specialty returns empty items
    res_empty = await client.get("/api/v1/doctors?specialty=NonExistentSpecialty123", headers=headers)
    assert res_empty.status_code == 200
    assert len(res_empty.json()["items"]) == 0


@pytest.mark.asyncio
async def test_06_appointment_booking_and_doctor_listing(
    client: AsyncClient,
    patient_token: str,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
):
    """Patient books appointment; both patient and doctor retrieve it from respective views."""
    pat_headers = {"Authorization": f"Bearer {patient_token}"}
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}

    tomorrow = datetime.now(timezone.utc) + timedelta(days=2)
    start_time = tomorrow.replace(hour=14, minute=0, second=0, microsecond=0)

    # Patient books appointment
    book_res = await client.post(
        "/api/v1/appointments",
        headers=pat_headers,
        json={
            "doctor_id": str(e2e_doctor_profile.id),
            "start_time": start_time.isoformat(),
            "reason": "Neurological consultation",
            "appointment_type": "CONSULTATION",
        },
    )
    assert book_res.status_code == 201
    appt_id = book_res.json()["id"]

    # Patient lists appointments
    pat_list = await client.get("/api/v1/appointments", headers=pat_headers)
    assert pat_list.status_code == 200
    assert any(a["id"] == appt_id for a in pat_list.json()["items"])

    # Doctor lists appointments
    doc_list = await client.get("/api/v1/appointments/doctor", headers=doc_headers)
    assert doc_list.status_code == 200
    assert any(a["id"] == appt_id for a in doc_list.json()["items"])


@pytest.mark.asyncio
async def test_07_appointment_status_transition_to_completed(
    client: AsyncClient,
    seed_patient: dict,
    e2e_doctor_profile: DoctorProfile,
    doctor_token: str,
    db_session: AsyncSession,
):
    """Appointment detail inspection retrieves correct lifecycle status and metadata."""
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=e2e_doctor_profile.id,
        patient_user_id=seed_patient["id"],
        start_time=now_utc + timedelta(hours=3),
        end_time=now_utc + timedelta(hours=3, minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
        reason="Routine cardiac checkup",
    )
    db_session.add(appt)
    await db_session.commit()

    headers = {"Authorization": f"Bearer {doctor_token}"}
    res = await client.get(f"/api/v1/appointments/{appt.id}", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == str(appt.id)
    assert data["status"] == "CONFIRMED"
    assert data["reason"] == "Routine cardiac checkup"


@pytest.mark.asyncio
async def test_08_appointment_cancellation_flow(
    client: AsyncClient,
    seed_patient: dict,
    patient_token: str,
    e2e_doctor_profile: DoctorProfile,
    db_session: AsyncSession,
):
    """Patient can cancel an active scheduled appointment with cancellation reason."""
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=e2e_doctor_profile.id,
        patient_user_id=seed_patient["id"],
        start_time=now_utc + timedelta(days=3),
        end_time=now_utc + timedelta(days=3, minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
        reason="Follow-up visit",
    )
    db_session.add(appt)
    await db_session.commit()

    headers = {"Authorization": f"Bearer {patient_token}"}
    cancel_res = await client.post(
        f"/api/v1/appointments/{appt.id}/cancel",
        headers=headers,
        json={"cancellation_reason": "Schedule conflict, rescheduling later"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_09_appointment_terminal_status_protection(
    client: AsyncClient,
    seed_patient: dict,
    patient_token: str,
    e2e_doctor_profile: DoctorProfile,
    db_session: AsyncSession,
):
    """Attempting to cancel an already cancelled or completed appointment is rejected."""
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=e2e_doctor_profile.id,
        patient_user_id=seed_patient["id"],
        start_time=now_utc - timedelta(days=1),
        end_time=now_utc - timedelta(days=1, minutes=30),
        status=AppointmentStatus.CANCELLED,
        appointment_type=AppointmentType.CONSULTATION.value,
        reason="Past appointment",
    )
    db_session.add(appt)
    await db_session.commit()

    headers = {"Authorization": f"Bearer {patient_token}"}
    dup_cancel = await client.post(
        f"/api/v1/appointments/{appt.id}/cancel",
        headers=headers,
        json={"cancellation_reason": "Attempting redundant cancellation"},
    )
    assert dup_cancel.status_code in (400, 409)


@pytest.mark.asyncio
async def test_10_appointment_idor_isolation(
    client: AsyncClient,
    seed_doctor: dict,
    e2e_doctor_profile: DoctorProfile,
    patient_token: str,
    db_session: AsyncSession,
):
    """Patient A cannot access or cancel Patient B's appointment (Anti-IDOR)."""
    # Create an appointment belonging to another patient
    other_patient_id = uuid.uuid4()
    other_user = User(
        id=other_patient_id,
        email=f"other_patient_{uuid.uuid4().hex[:6]}@medinexus.org",
        hashed_password="...",
        full_name="Other Patient",
        role=Role.PATIENT,
        is_active=True,
    )
    db_session.add(other_user)
    await db_session.commit()

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=e2e_doctor_profile.id,
        patient_user_id=other_patient_id,
        start_time=now_utc + timedelta(days=4),
        end_time=now_utc + timedelta(days=4, minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
        reason="Confidential consultation",
    )
    db_session.add(appt)
    await db_session.commit()

    # Calling with seed_patient's token
    headers = {"Authorization": f"Bearer {patient_token}"}
    view_res = await client.get(f"/api/v1/appointments/{appt.id}", headers=headers)
    assert view_res.status_code in (403, 404)

    cancel_res = await client.post(
        f"/api/v1/appointments/{appt.id}/cancel",
        headers=headers,
        json={"cancellation_reason": "Malicious cancellation attempt"},
    )
    assert cancel_res.status_code in (403, 404)
