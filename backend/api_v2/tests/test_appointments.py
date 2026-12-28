"""MediNexus AI API v2 - Appointments Domain Test Suite.

Validates:
- Patient booking of practitioner slots (role gating, time bounds, schedule validation)
- Dual ownership access control (Patient + Assigned Doctor allowed; other patients/doctors denied)
- Strict IDOR and ownership protection (cross-patient and cross-doctor isolation)
- Doctor availability calculation, slot generation, and leave exception filtering
- Overlap and conflict prevention (409 Conflict on collision)
- Appointment cancellation workflow and state transition protections
- Pagination and query filtering by status and date
- Prevention of client-manipulated status / privilege escalation
- Zero secrets or PHI exposed in responses or tokens
- Full regression safety with Auth, Profile, Patient, and Doctor domains
"""

from datetime import date, datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.doctor_schedule import DoctorScheduleException, DoctorScheduleSlot
from app.models.patient import PatientProfile


async def _get_token(client: AsyncClient, email: str, password: str) -> str:
    """Helper to authenticate and return access token."""
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, f"Login failed for {email}: {res.text}"
    return res.json()["access_token"]


async def _seed_patient_profile(db_session: AsyncSession, user_id: uuid.UUID) -> PatientProfile:
    """Helper to ensure a patient profile exists in test database."""
    profile = PatientProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        blood_group="O+",
        city="Los Angeles",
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
    work_start: int = 9,
    work_end: int = 17,
    slot_minutes: int = 30,
) -> DoctorProfile:
    """Helper to ensure a doctor profile exists in test database."""
    profile = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        specialty=specialty,
        verification=VerificationStatus.VERIFIED if verified else VerificationStatus.PENDING,
        work_start_hour=work_start,
        work_end_hour=work_end,
        slot_minutes=slot_minutes,
        consultation_fee=150.0,
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


# ============================================================================
# 1. BOOKING & VALIDATION TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_01_patient_can_book_available_doctor_slot(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """1. Authenticated patient can book an available future slot with a verified practitioner."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    future_dt = (datetime.now(timezone.utc) + timedelta(days=2)).replace(
        hour=10, minute=0, second=0, microsecond=0
    )

    payload = {
        "doctor_id": str(doc_profile.id),
        "start_time": future_dt.isoformat(),
        "reason": "Annual cardiac consultation",
        "appointment_type": "CONSULTATION",
        "patient_notes": "Mild palpitations during cardio exercise",
    }
    response = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["patient_user_id"] == str(seed_patient["id"])
    assert data["doctor_id"] == str(doc_profile.id)
    assert data["doctor_name"] == "Dr. Gregory House"
    assert data["doctor_specialty"] == "Cardiology"
    assert data["status"] == "PENDING"
    assert data["reason"] == "Annual cardiac consultation"
    assert data["appointment_type"] == "CONSULTATION"
    assert data["patient_notes"] == "Mild palpitations during cardio exercise"
    assert "id" in data
    assert "password" not in data


@pytest.mark.asyncio
async def test_02_unauthenticated_booking_is_rejected(client: AsyncClient):
    """2. Unauthenticated request to book appointment is rejected with 401."""
    future_dt = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0)
    response = await client.post(
        "/api/v1/appointments",
        json={
            "doctor_id": str(uuid.uuid4()),
            "start_time": future_dt.isoformat(),
        },
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_03_doctor_cannot_create_patient_appointment(
    client: AsyncClient,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """3. Doctor cannot book an appointment via patient booking route (403 Forbidden)."""
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    future_dt = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=11, minute=0)
    response = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "doctor_id": str(doc_profile.id),
            "start_time": future_dt.isoformat(),
        },
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_04_admin_cannot_create_patient_appointment(
    client: AsyncClient,
    seed_admin: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """4. Administrator cannot book an appointment via patient booking route (403 Forbidden)."""
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    future_dt = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=11, minute=0)
    response = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "doctor_id": str(doc_profile.id),
            "start_time": future_dt.isoformat(),
        },
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_05_invalid_doctor_id_returns_404(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """5. Booking against a non-existent doctor UUID returns 404 Not Found."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    future_dt = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0)
    response = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "doctor_id": str(uuid.uuid4()),
            "start_time": future_dt.isoformat(),
        },
    )
    assert response.status_code == 404
    assert "doctor" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_06_unverified_doctor_returns_404(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """6. Doctors with PENDING verification cannot receive bookings (404 Not Found)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"], verified=False)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    future_dt = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0)
    response = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "doctor_id": str(doc_profile.id),
            "start_time": future_dt.isoformat(),
        },
    )
    assert response.status_code == 404
    assert "not verified" in response.json()["detail"].lower() or "not found" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_07_missing_patient_profile_handled_safely(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """7. Patient user without an initialized patient profile cannot book (400 Bad Request)."""
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    future_dt = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0)
    response = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "doctor_id": str(doc_profile.id),
            "start_time": future_dt.isoformat(),
        },
    )
    assert response.status_code == 400
    assert "patient profile" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_08_patient_cannot_submit_arbitrary_patient_id(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """8. Client cannot override patient identity in booking payload (schema extra forbidden)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    future_dt = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0)
    response = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "doctor_id": str(doc_profile.id),
            "start_time": future_dt.isoformat(),
            "patient_user_id": str(uuid.uuid4()),
        },
    )
    assert response.status_code == 422


# ============================================================================
# 2. DUAL OWNERSHIP & IDOR ISOLATION TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_09_patient_sees_only_own_appointments(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """9. Patient listing returns only bookings belonging to the requesting patient."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    # Patient 1 books appointment
    dt1 = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token1}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt1.isoformat()},
    )

    # Patient 2 books appointment
    dt2 = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=11, minute=0, second=0, microsecond=0)
    await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token2}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt2.isoformat()},
    )

    # Patient 1 queries appointment list -> receives only 1 appointment
    res1 = await client.get("/api/v1/appointments", headers={"Authorization": f"Bearer {token1}"})
    assert res1.status_code == 200
    assert res1.json()["total"] == 1
    assert res1.json()["items"][0]["patient_user_id"] == str(seed_patient["id"])

    # Patient 2 queries appointment list -> receives only 1 appointment
    res2 = await client.get("/api/v1/appointments", headers={"Authorization": f"Bearer {token2}"})
    assert res2.status_code == 200
    assert res2.json()["total"] == 1
    assert res2.json()["items"][0]["patient_user_id"] == str(seed_patient_two["id"])


@pytest.mark.asyncio
async def test_10_doctor_sees_only_assigned_appointments(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    seed_doctor_two: dict,
    db_session: AsyncSession,
):
    """10. Doctor listing returns only clinical bookings assigned to the authenticated doctor."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc1 = await _seed_doctor_profile(db_session, seed_doctor["id"], specialty="Cardiology")
    doc2 = await _seed_doctor_profile(db_session, seed_doctor_two["id"], specialty="Oncology")

    p_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    d1_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    d2_token = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    # Patient books with Doctor 1
    dt = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {p_token}"},
        json={"doctor_id": str(doc1.id), "start_time": dt.isoformat()},
    )

    # Doctor 1 sees appointment
    res_d1 = await client.get("/api/v1/appointments/doctor", headers={"Authorization": f"Bearer {d1_token}"})
    assert res_d1.status_code == 200
    assert res_d1.json()["total"] == 1
    assert res_d1.json()["items"][0]["doctor_id"] == str(doc1.id)

    # Doctor 2 sees zero appointments
    res_d2 = await client.get("/api/v1/appointments/doctor", headers={"Authorization": f"Bearer {d2_token}"})
    assert res_d2.status_code == 200
    assert res_d2.json()["total"] == 0


@pytest.mark.asyncio
async def test_11_patient_cannot_access_another_patient_appointment(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """11. Patient B attempting to access Patient A's appointment receives 404 (IDOR protection)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    dt = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    create_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token1}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt.isoformat()},
    )
    appt_id = create_res.json()["id"]

    # Patient 2 tries to GET Patient 1's appointment
    response = await client.get(
        f"/api/v1/appointments/{appt_id}",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_12_doctor_cannot_access_unassigned_appointment(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    seed_doctor_two: dict,
    db_session: AsyncSession,
):
    """12. Doctor B attempting to access Doctor A's assigned appointment receives 404 (IDOR protection)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc1 = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_doctor_profile(db_session, seed_doctor_two["id"])

    p_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    d2_token = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    dt = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    create_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {p_token}"},
        json={"doctor_id": str(doc1.id), "start_time": dt.isoformat()},
    )
    appt_id = create_res.json()["id"]

    # Doctor 2 tries to GET Doctor 1's appointment
    response = await client.get(
        f"/api/v1/appointments/{appt_id}",
        headers={"Authorization": f"Bearer {d2_token}"},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_13_patient_cannot_cancel_another_patient_appointment(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """13. Patient B attempting to cancel Patient A's appointment receives 404 (IDOR protection)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    dt = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    create_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token1}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt.isoformat()},
    )
    appt_id = create_res.json()["id"]

    # Patient 2 tries to cancel Patient 1's appointment
    cancel_res = await client.post(
        f"/api/v1/appointments/{appt_id}/cancel",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert cancel_res.status_code == 404


@pytest.mark.asyncio
async def test_14_doctor_cannot_cancel_unassigned_appointment(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    seed_doctor_two: dict,
    db_session: AsyncSession,
):
    """14. Doctor B attempting to cancel Doctor A's assigned appointment receives 404."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc1 = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_doctor_profile(db_session, seed_doctor_two["id"])

    p_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    d2_token = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    dt = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    create_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {p_token}"},
        json={"doctor_id": str(doc1.id), "start_time": dt.isoformat()},
    )
    appt_id = create_res.json()["id"]

    cancel_res = await client.post(
        f"/api/v1/appointments/{appt_id}/cancel",
        headers={"Authorization": f"Bearer {d2_token}"},
    )
    assert cancel_res.status_code == 404


# ============================================================================
# 3. DOCTOR SCHEDULE AVAILABILITY & EXCEPTION TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_15_doctor_availability_returns_valid_slots(
    client: AsyncClient,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """15. Public schedule endpoint generates valid time slots for practitioner's working hours."""
    doc_profile = await _seed_doctor_profile(
        db_session,
        seed_doctor["id"],
        work_start=9,
        work_end=12,
        slot_minutes=30,
    )

    test_date = (datetime.now().date() + timedelta(days=2)).isoformat()
    response = await client.get(f"/api/v1/appointments/doctors/{doc_profile.id}/availability?date={test_date}")
    assert response.status_code == 200
    data = response.json()
    assert data["doctor_id"] == str(doc_profile.id)
    assert data["doctor_name"] == "Dr. Gregory House"
    assert data["date"] == test_date
    slots = data["available_slots"]
    # 9:00-9:30, 9:30-10:00, 10:00-10:30, 10:30-11:00, 11:00-11:30, 11:30-12:00 -> 6 slots
    assert len(slots) == 6
    assert slots[0] == {"start_time": "09:00", "end_time": "09:30", "available": True}
    assert slots[-1] == {"start_time": "11:30", "end_time": "12:00", "available": True}


@pytest.mark.asyncio
async def test_16_doctor_schedule_exception_marks_slots_unavailable(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """16. Practitioner leave exception marks date unavailable and blocks booking (409 Conflict)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    leave_date = datetime.now().date() + timedelta(days=3)
    exception = DoctorScheduleException(
        id=uuid.uuid4(),
        doctor_id=doc_profile.id,
        exception_date=leave_date,
        reason="Medical Conference",
        exception_type="leave",
        is_available=False,
    )
    db_session.add(exception)
    await db_session.commit()

    # Availability check on leave date returns 0 available slots
    avail_res = await client.get(
        f"/api/v1/appointments/doctors/{doc_profile.id}/availability?date={leave_date.isoformat()}"
    )
    assert avail_res.status_code == 200
    assert len(avail_res.json()["available_slots"]) == 0

    # Attempting to book on leave date is rejected with 409
    p_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    target_dt = datetime.combine(leave_date, datetime.min.time()).replace(
        hour=10, minute=0, tzinfo=timezone.utc
    )
    book_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {p_token}"},
        json={"doctor_id": str(doc_profile.id), "start_time": target_dt.isoformat()},
    )
    assert book_res.status_code == 409
    assert "leave" in book_res.json()["detail"].lower() or "unavailable" in book_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_17_booked_slot_is_marked_unavailable_in_schedule(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """17. A booked slot has available=False in the availability response."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"], work_start=9, work_end=12)

    p_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    target_date = datetime.now().date() + timedelta(days=2)
    book_dt = datetime.combine(target_date, datetime.min.time()).replace(
        hour=10, minute=0, tzinfo=timezone.utc
    )

    # Book 10:00 - 10:30
    await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {p_token}"},
        json={"doctor_id": str(doc_profile.id), "start_time": book_dt.isoformat()},
    )

    # Fetch availability for that date
    avail_res = await client.get(
        f"/api/v1/appointments/doctors/{doc_profile.id}/availability?date={target_date.isoformat()}"
    )
    assert avail_res.status_code == 200
    slots = avail_res.json()["available_slots"]

    slot_10_00 = next(s for s in slots if s["start_time"] == "10:00")
    assert slot_10_00["available"] is False

    slot_09_30 = next(s for s in slots if s["start_time"] == "09:30")
    assert slot_09_30["available"] is True


# ============================================================================
# 4. CONFLICT & OVERLAP PREVENTION TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_18_conflict_two_patients_cannot_book_same_slot(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """18. Two patients attempting to book the identical time slot are rejected with 409 Conflict."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    dt = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)

    # Patient 1 books 10:00
    res1 = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token1}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt.isoformat()},
    )
    assert res1.status_code == 201

    # Patient 2 attempts same slot 10:00
    res2 = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token2}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt.isoformat()},
    )
    assert res2.status_code == 409
    assert "already booked" in res2.json()["detail"].lower()


@pytest.mark.asyncio
async def test_19_conflict_overlapping_appointment_rejected(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """19. An appointment overlapping an existing booking (e.g. 10:15 - 10:45 over 10:00 - 10:30) returns 409."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    start1 = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    end1 = start1 + timedelta(minutes=30)

    await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token1}"},
        json={"doctor_id": str(doc_profile.id), "start_time": start1.isoformat(), "end_time": end1.isoformat()},
    )

    # Overlapping requested slot: 10:15 - 10:45
    start2 = start1 + timedelta(minutes=15)
    end2 = start2 + timedelta(minutes=30)
    res2 = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token2}"},
        json={"doctor_id": str(doc_profile.id), "start_time": start2.isoformat(), "end_time": end2.isoformat()},
    )
    assert res2.status_code == 409
    assert "already booked" in res2.json()["detail"].lower()


@pytest.mark.asyncio
async def test_20_non_overlapping_appointments_allowed(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """20. Adjacent non-overlapping appointments (10:00 - 10:30 and 10:30 - 11:00) are both allowed."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    start1 = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    start2 = start1 + timedelta(minutes=30)

    res1 = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token1}"},
        json={"doctor_id": str(doc_profile.id), "start_time": start1.isoformat()},
    )
    assert res1.status_code == 201

    res2 = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token2}"},
        json={"doctor_id": str(doc_profile.id), "start_time": start2.isoformat()},
    )
    assert res2.status_code == 201


# ============================================================================
# 5. CANCELLATION & STATE TRANSITION TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_21_patient_can_cancel_own_appointment(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """21. Patient can cancel their own active appointment with a reason."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    dt = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    create_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt.isoformat()},
    )
    appt_id = create_res.json()["id"]

    cancel_res = await client.post(
        f"/api/v1/appointments/{appt_id}/cancel",
        headers={"Authorization": f"Bearer {token}"},
        json={"cancellation_reason": "Schedule conflict with work"},
    )
    assert cancel_res.status_code == 200
    data = cancel_res.json()
    assert data["status"] == "CANCELLED"
    assert "Schedule conflict with work" in data["patient_notes"]


@pytest.mark.asyncio
async def test_22_doctor_can_cancel_assigned_appointment(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """22. Assigned doctor can cancel an appointment."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    p_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    d_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    dt = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    create_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {p_token}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt.isoformat()},
    )
    appt_id = create_res.json()["id"]

    cancel_res = await client.post(
        f"/api/v1/appointments/{appt_id}/cancel",
        headers={"Authorization": f"Bearer {d_token}"},
        json={"cancellation_reason": "Emergency surgery called in"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_23_already_cancelled_appointment_cannot_be_cancelled_again(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """23. Redundant cancellation of already cancelled appointment returns 409 Conflict."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    dt = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    create_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt.isoformat()},
    )
    appt_id = create_res.json()["id"]

    # First cancel
    await client.post(f"/api/v1/appointments/{appt_id}/cancel", headers={"Authorization": f"Bearer {token}"})

    # Second cancel attempt
    repeat_res = await client.post(
        f"/api/v1/appointments/{appt_id}/cancel",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert repeat_res.status_code == 409
    assert "already cancelled" in repeat_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_24_completed_appointment_cannot_be_cancelled(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """24. Completed appointment cannot be cancelled (409 Conflict)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    dt = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    create_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt.isoformat()},
    )
    appt_id = uuid.UUID(create_res.json()["id"])

    # Manually transition to COMPLETED in database
    appt = await db_session.get(Appointment, appt_id)
    appt.status = AppointmentStatus.COMPLETED
    await db_session.commit()

    # Attempt cancellation
    cancel_res = await client.post(
        f"/api/v1/appointments/{appt_id}/cancel",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert cancel_res.status_code == 409
    assert "completed" in cancel_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_25_client_cannot_manipulate_status_in_payload(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """25. Client cannot supply 'status' in booking payload (forbidden extra field)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    dt = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    response = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "doctor_id": str(doc_profile.id),
            "start_time": dt.isoformat(),
            "status": "CONFIRMED",
        },
    )
    assert response.status_code == 422


# ============================================================================
# 6. PAGINATION & FILTERING TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_26_patient_appointment_pagination(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """26. Patient appointment listing supports bounded pagination."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Create 3 bookings on consecutive days
    for day_offset in range(1, 4):
        dt = (datetime.now(timezone.utc) + timedelta(days=day_offset)).replace(
            hour=10, minute=0, second=0, microsecond=0
        )
        await client.post(
            "/api/v1/appointments",
            headers={"Authorization": f"Bearer {token}"},
            json={"doctor_id": str(doc_profile.id), "start_time": dt.isoformat()},
        )

    # Page 1, page_size 2
    res_p1 = await client.get("/api/v1/appointments?page=1&page_size=2", headers={"Authorization": f"Bearer {token}"})
    assert res_p1.status_code == 200
    d1 = res_p1.json()
    assert d1["total"] == 3
    assert len(d1["items"]) == 2
    assert d1["page"] == 1
    assert d1["page_size"] == 2

    # Page 2, page_size 2
    res_p2 = await client.get("/api/v1/appointments?page=2&page_size=2", headers={"Authorization": f"Bearer {token}"})
    assert res_p2.status_code == 200
    d2 = res_p2.json()
    assert len(d2["items"]) == 1
    assert d2["page"] == 2


@pytest.mark.asyncio
async def test_27_doctor_appointment_pagination(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """27. Doctor appointment listing supports bounded pagination."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    p_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    d_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Create 2 bookings
    for day_offset in range(1, 3):
        dt = (datetime.now(timezone.utc) + timedelta(days=day_offset)).replace(
            hour=10, minute=0, second=0, microsecond=0
        )
        await client.post(
            "/api/v1/appointments",
            headers={"Authorization": f"Bearer {p_token}"},
            json={"doctor_id": str(doc_profile.id), "start_time": dt.isoformat()},
        )

    res = await client.get("/api/v1/appointments/doctor?page=1&page_size=1", headers={"Authorization": f"Bearer {d_token}"})
    assert res.status_code == 200
    assert res.json()["total"] == 2
    assert len(res.json()["items"]) == 1


@pytest.mark.asyncio
async def test_28_filtering_by_status_and_date(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """28. Patient can filter appointments by status and specific date."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    target_date = datetime.now().date() + timedelta(days=2)
    dt1 = datetime.combine(target_date, datetime.min.time()).replace(hour=10, minute=0, tzinfo=timezone.utc)
    dt2 = datetime.combine(target_date + timedelta(days=1), datetime.min.time()).replace(
        hour=10, minute=0, tzinfo=timezone.utc
    )

    r1 = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt1.isoformat()},
    )
    appt1_id = r1.json()["id"]

    await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt2.isoformat()},
    )

    # Cancel appt 1
    await client.post(f"/api/v1/appointments/{appt1_id}/cancel", headers={"Authorization": f"Bearer {token}"})

    # Filter by ?status=CANCELLED
    res_canc = await client.get("/api/v1/appointments?status=CANCELLED", headers={"Authorization": f"Bearer {token}"})
    assert res_canc.status_code == 200
    assert res_canc.json()["total"] == 1
    assert res_canc.json()["items"][0]["status"] == "CANCELLED"

    # Filter by ?date=target_date
    res_date = await client.get(
        f"/api/v1/appointments?date={target_date.isoformat()}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_date.status_code == 200
    assert res_date.json()["total"] == 1


@pytest.mark.asyncio
async def test_29_pagination_bounds_enforced(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """29. Invalid pagination parameters are rejected with 422."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # page < 1
    p_zero = await client.get("/api/v1/appointments?page=0", headers={"Authorization": f"Bearer {token}"})
    assert p_zero.status_code == 422

    # page_size > 100
    p_large = await client.get("/api/v1/appointments?page_size=101", headers={"Authorization": f"Bearer {token}"})
    assert p_large.status_code == 422


# ============================================================================
# 7. TIME CONSTRAINTS & SECURITY TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_30_appointment_in_the_past_rejected(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """30. Booking an appointment time in the past is rejected with 400 Bad Request."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    past_dt = (datetime.now(timezone.utc) - timedelta(days=1)).replace(hour=10, minute=0)
    response = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={"doctor_id": str(doc_profile.id), "start_time": past_dt.isoformat()},
    )
    assert response.status_code == 400
    assert "future" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_31_appointment_outside_working_hours_rejected(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """31. Booking outside doctor working hours (e.g. 23:00) is rejected with 400."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"], work_start=9, work_end=17)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    late_dt = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=23, minute=0)
    response = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={"doctor_id": str(doc_profile.id), "start_time": late_dt.isoformat()},
    )
    assert response.status_code == 400
    assert "working hours" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_32_dual_ownership_both_patient_and_doctor_can_get_single_appointment(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """32. Both the patient and the assigned doctor can access GET /appointments/{id}."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    p_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    d_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    dt = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    create_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {p_token}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt.isoformat()},
    )
    appt_id = create_res.json()["id"]

    # Patient can fetch
    p_get = await client.get(f"/api/v1/appointments/{appt_id}", headers={"Authorization": f"Bearer {p_token}"})
    assert p_get.status_code == 200
    assert p_get.json()["id"] == appt_id

    # Doctor can fetch
    d_get = await client.get(f"/api/v1/appointments/{appt_id}", headers={"Authorization": f"Bearer {d_token}"})
    assert d_get.status_code == 200
    assert d_get.json()["id"] == appt_id


@pytest.mark.asyncio
async def test_33_security_responses_do_not_expose_secrets(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """33. Appointment endpoints never expose password hashes, tokens, or security credentials."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    dt = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token}"},
        json={"doctor_id": str(doc_profile.id), "start_time": dt.isoformat()},
    )
    assert res.status_code == 201
    text = res.text.lower()
    assert "password" not in text
    assert "argon2" not in text
    assert "hashed_password" not in text


@pytest.mark.asyncio
async def test_34_jwt_remains_free_of_phi(
    client: AsyncClient,
    seed_patient: dict,
):
    """34. JWT authentication tokens contain zero appointment or clinical data."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = decode_token(token)

    allowed_keys = {"sub", "type", "jti", "iat", "exp"}
    assert set(payload.keys()) == allowed_keys
    for forbidden in ["appointment", "doctor", "notes", "medical", "phi", "reason"]:
        assert forbidden not in payload
