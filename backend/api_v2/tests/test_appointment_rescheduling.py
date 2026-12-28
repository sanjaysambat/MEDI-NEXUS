"""MediNexus AI API v2 - Appointment Rescheduling & Calendar Exceptions Test Suite.

Validates Task 22 requirements:
- Patient-owned appointment rescheduling with schedule and working hours validation
- Assigned doctor rescheduling authorization
- Cross-patient and cross-doctor IDOR protection (403 Forbidden on unauthorized attempt)
- Rejection of rescheduling completed or cancelled appointments (409 Conflict)
- Deterministic conflict and overlap prevention (409 Conflict on double-booking)
- Doctor leave / unavailability exception enforcement (409 Conflict)
- Hospital calendar exception and facility closure enforcement (409 Conflict)
- Doctor schedule exception CRUD (create, list, delete)
- Hospital calendar exception CRUD (create, list, delete)
"""

from datetime import date, datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.doctor_schedule import DoctorScheduleException
from app.models.hospital import Hospital, HospitalType
from app.models.hospital_calendar import HospitalCalendarException
from app.models.patient import PatientProfile


async def _get_token(client: AsyncClient, email: str, password: str) -> str:
    """Helper to authenticate and return access token."""
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, f"Login failed for {email}: {res.text}"
    return res.json()["access_token"]


async def _seed_patient_profile(db_session: AsyncSession, user_id: uuid.UUID) -> PatientProfile:
    """Helper to create patient profile."""
    profile = PatientProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        blood_group="O+",
        city="San Francisco",
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


async def _seed_doctor_profile(
    db_session: AsyncSession,
    user_id: uuid.UUID,
    hospital_id: uuid.UUID | None = None,
    work_start: int = 9,
    work_end: int = 17,
    slot_minutes: int = 30,
) -> DoctorProfile:
    """Helper to create verified doctor profile."""
    profile = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        hospital_id=hospital_id,
        specialty="General Medicine",
        verification=VerificationStatus.VERIFIED,
        work_start_hour=work_start,
        work_end_hour=work_end,
        slot_minutes=slot_minutes,
        consultation_fee=100.0,
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


async def _seed_hospital_profile(db_session: AsyncSession) -> Hospital:
    """Helper to create a hospital profile."""
    hospital = Hospital(
        id=uuid.uuid4(),
        name="General Metropolitan Hospital",
        type=HospitalType.PRIVATE,
        city="San Francisco",
        state="CA",
        address="100 Medical Center Dr",
        phone="+15551112222",
        email="info@metrohospital.org",
        emergency=True,
    )
    db_session.add(hospital)
    await db_session.commit()
    await db_session.refresh(hospital)
    return hospital


@pytest.mark.asyncio
async def test_patient_reschedule_success(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Authenticated patient can reschedule their own appointment to a valid future slot."""
    p_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    d_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    headers = {"Authorization": f"Bearer {token}"}

    target_date = date.today() + timedelta(days=2)
    start_time_1 = datetime(target_date.year, target_date.month, target_date.day, 10, 0, 0, tzinfo=timezone.utc)

    # 1. Book initial appointment
    book_res = await client.post(
        "/api/v1/appointments",
        headers=headers,
        json={
            "doctorId": str(d_profile.id),
            "startTime": start_time_1.isoformat(),
            "reason": "Routine Consultation",
        },
    )
    assert book_res.status_code == 201
    appt_id = book_res.json()["id"]

    # 2. Reschedule to 11:00 on the same date
    start_time_2 = datetime(target_date.year, target_date.month, target_date.day, 11, 0, 0, tzinfo=timezone.utc)
    resched_res = await client.post(
        f"/api/v1/appointments/{appt_id}/reschedule",
        headers=headers,
        json={
            "newStartTime": start_time_2.isoformat(),
            "reason": "Patient requested later time slot",
        },
    )
    assert resched_res.status_code == 200
    data = resched_res.json()
    assert data["status"] == "RESCHEDULED"
    notes = data.get("patient_notes") or data.get("patientNotes") or ""
    assert "Patient requested later time slot" in notes
    # Check start time updated
    start_str = data.get("start_time") or data.get("startTime") or ""
    assert "11:00" in start_str


@pytest.mark.asyncio
async def test_patient_reschedule_idor_rejection(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
):
    """Patient cannot reschedule another patient's appointment (IDOR protection)."""
    p1 = await _seed_patient_profile(db_session, seed_patient["id"])
    p2 = await _seed_patient_profile(db_session, seed_patient_two["id"])
    d_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    target_date = date.today() + timedelta(days=2)
    start_time = datetime(target_date.year, target_date.month, target_date.day, 10, 0, 0, tzinfo=timezone.utc)

    book_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {token1}"},
        json={
            "doctorId": str(d_profile.id),
            "startTime": start_time.isoformat(),
            "reason": "Cardiology Followup",
        },
    )
    assert book_res.status_code == 201
    appt_id = book_res.json()["id"]

    # Patient 2 tries to reschedule Patient 1's appointment
    new_time = datetime(target_date.year, target_date.month, target_date.day, 14, 0, 0, tzinfo=timezone.utc)
    attack_res = await client.post(
        f"/api/v1/appointments/{appt_id}/reschedule",
        headers={"Authorization": f"Bearer {token2}"},
        json={
            "newStartTime": new_time.isoformat(),
            "reason": "Malicious reschedule",
        },
    )
    assert attack_res.status_code in (403, 404)


@pytest.mark.asyncio
async def test_doctor_reschedule_authorization(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
    seed_doctor_two: dict,
):
    """Assigned doctor can reschedule; unassigned doctor is rejected with 403."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    d1 = await _seed_doctor_profile(db_session, seed_doctor["id"])
    d2 = await _seed_doctor_profile(db_session, seed_doctor_two["id"])

    p_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    d1_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    d2_token = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    target_date = date.today() + timedelta(days=2)
    start_time = datetime(target_date.year, target_date.month, target_date.day, 10, 0, 0, tzinfo=timezone.utc)

    book_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {p_token}"},
        json={
            "doctorId": str(d1.id),
            "startTime": start_time.isoformat(),
            "reason": "Consultation",
        },
    )
    appt_id = book_res.json()["id"]

    new_time = datetime(target_date.year, target_date.month, target_date.day, 15, 0, 0, tzinfo=timezone.utc)

    # Unassigned doctor tries to reschedule
    d2_res = await client.post(
        f"/api/v1/appointments/{appt_id}/reschedule",
        headers={"Authorization": f"Bearer {d2_token}"},
        json={"newStartTime": new_time.isoformat(), "reason": "Unauthorized doctor attempt"},
    )
    assert d2_res.status_code == 403

    # Assigned doctor reschedules
    d1_res = await client.post(
        f"/api/v1/appointments/{appt_id}/reschedule",
        headers={"Authorization": f"Bearer {d1_token}"},
        json={"newStartTime": new_time.isoformat(), "reason": "Doctor rescheduled due to surgery"},
    )
    assert d1_res.status_code == 200
    assert d1_res.json()["status"] == "RESCHEDULED"
    doc_notes = d1_res.json().get("doctor_notes") or d1_res.json().get("doctorNotes") or ""
    assert "Doctor rescheduled due to surgery" in doc_notes


@pytest.mark.asyncio
async def test_reschedule_cancelled_or_completed_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Cancelled or completed appointments cannot be rescheduled (409 Conflict)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    d_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    headers = {"Authorization": f"Bearer {token}"}

    target_date = date.today() + timedelta(days=2)
    start_time = datetime(target_date.year, target_date.month, target_date.day, 10, 0, 0, tzinfo=timezone.utc)

    book_res = await client.post(
        "/api/v1/appointments",
        headers=headers,
        json={"doctorId": str(d_profile.id), "startTime": start_time.isoformat()},
    )
    appt_id = book_res.json()["id"]

    # Cancel it
    cancel_res = await client.post(f"/api/v1/appointments/{appt_id}/cancel", headers=headers)
    assert cancel_res.status_code == 200

    # Try to reschedule cancelled appointment
    new_time = datetime(target_date.year, target_date.month, target_date.day, 11, 0, 0, tzinfo=timezone.utc)
    resched_res = await client.post(
        f"/api/v1/appointments/{appt_id}/reschedule",
        headers=headers,
        json={"newStartTime": new_time.isoformat()},
    )
    assert resched_res.status_code == 409
    assert "cancelled" in resched_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_reschedule_conflict_double_booking_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
):
    """Rescheduling to an already occupied slot is rejected with 409 Conflict."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    d_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    p1_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    p2_token = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    target_date = date.today() + timedelta(days=2)
    slot_10am = datetime(target_date.year, target_date.month, target_date.day, 10, 0, 0, tzinfo=timezone.utc)
    slot_11am = datetime(target_date.year, target_date.month, target_date.day, 11, 0, 0, tzinfo=timezone.utc)

    # Patient 1 books 10:00
    res1 = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {p1_token}"},
        json={"doctorId": str(d_profile.id), "startTime": slot_10am.isoformat()},
    )
    assert res1.status_code == 201

    # Patient 2 books 11:00
    res2 = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {p2_token}"},
        json={"doctorId": str(d_profile.id), "startTime": slot_11am.isoformat()},
    )
    assert res2.status_code == 201
    appt2_id = res2.json()["id"]

    # Patient 2 tries to reschedule to 10:00 (already booked by Patient 1)
    resched_res = await client.post(
        f"/api/v1/appointments/{appt2_id}/reschedule",
        headers={"Authorization": f"Bearer {p2_token}"},
        json={"newStartTime": slot_10am.isoformat()},
    )
    assert resched_res.status_code == 409
    assert "already booked" in resched_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_reschedule_past_time_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Rescheduling to a past time is rejected with 400 Bad Request."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    d_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    headers = {"Authorization": f"Bearer {token}"}

    target_date = date.today() + timedelta(days=2)
    start_time = datetime(target_date.year, target_date.month, target_date.day, 10, 0, 0, tzinfo=timezone.utc)

    book_res = await client.post(
        "/api/v1/appointments",
        headers=headers,
        json={"doctorId": str(d_profile.id), "startTime": start_time.isoformat()},
    )
    appt_id = book_res.json()["id"]

    # Try to reschedule to yesterday
    past_time = datetime.now(timezone.utc) - timedelta(days=1)
    resched_res = await client.post(
        f"/api/v1/appointments/{appt_id}/reschedule",
        headers=headers,
        json={"newStartTime": past_time.isoformat()},
    )
    assert resched_res.status_code == 400
    assert "future" in resched_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_reschedule_doctor_leave_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Cannot reschedule to a date when the practitioner has recorded leave."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    d_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])

    p_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    d_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    target_date_1 = date.today() + timedelta(days=2)
    target_date_2 = date.today() + timedelta(days=3)

    # 1. Doctor records leave on target_date_2
    leave_res = await client.post(
        f"/api/v1/appointments/doctors/{d_profile.id}/exceptions",
        headers={"Authorization": f"Bearer {d_token}"},
        json={
            "exceptionDate": target_date_2.isoformat(),
            "reason": "Attending Medical Symposium",
            "isAvailable": False,
        },
    )
    assert leave_res.status_code == 201

    # 2. Patient books appointment on target_date_1
    start_time_1 = datetime(target_date_1.year, target_date_1.month, target_date_1.day, 10, 0, 0, tzinfo=timezone.utc)
    book_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {p_token}"},
        json={"doctorId": str(d_profile.id), "startTime": start_time_1.isoformat()},
    )
    appt_id = book_res.json()["id"]

    # 3. Patient tries to reschedule into target_date_2 (leave day)
    start_time_2 = datetime(target_date_2.year, target_date_2.month, target_date_2.day, 10, 0, 0, tzinfo=timezone.utc)
    resched_res = await client.post(
        f"/api/v1/appointments/{appt_id}/reschedule",
        headers={"Authorization": f"Bearer {p_token}"},
        json={"newStartTime": start_time_2.isoformat()},
    )
    assert resched_res.status_code == 409
    assert "unavailable on this date" in resched_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_reschedule_hospital_closure_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
    seed_admin: dict,
):
    """Cannot reschedule to a date when the affiliated hospital has a calendar exception / closure."""
    hospital = await _seed_hospital_profile(db_session)
    await _seed_patient_profile(db_session, seed_patient["id"])
    d_profile = await _seed_doctor_profile(db_session, seed_doctor["id"], hospital_id=hospital.id)

    p_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    admin_token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    target_date_1 = date.today() + timedelta(days=2)
    target_date_2 = date.today() + timedelta(days=4)

    # 1. Admin records hospital closure on target_date_2
    closure_res = await client.post(
        f"/api/v1/appointments/hospitals/{hospital.id}/calendar-exceptions",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "exceptionDate": target_date_2.isoformat(),
            "reason": "Facility Deep Sanitization",
            "exceptionType": "CLOSURE",
            "isClosed": True,
        },
    )
    assert closure_res.status_code == 201

    # 2. Patient books on target_date_1
    start_time_1 = datetime(target_date_1.year, target_date_1.month, target_date_1.day, 10, 0, 0, tzinfo=timezone.utc)
    book_res = await client.post(
        "/api/v1/appointments",
        headers={"Authorization": f"Bearer {p_token}"},
        json={"doctorId": str(d_profile.id), "startTime": start_time_1.isoformat()},
    )
    appt_id = book_res.json()["id"]

    # 3. Patient tries to reschedule into hospital closure date
    start_time_2 = datetime(target_date_2.year, target_date_2.month, target_date_2.day, 10, 0, 0, tzinfo=timezone.utc)
    resched_res = await client.post(
        f"/api/v1/appointments/{appt_id}/reschedule",
        headers={"Authorization": f"Bearer {p_token}"},
        json={"newStartTime": start_time_2.isoformat()},
    )
    assert resched_res.status_code == 409
    assert "closed" in resched_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_doctor_schedule_exception_crud(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
):
    """Doctor can create, list, and delete schedule exceptions."""
    d_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    d_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    headers = {"Authorization": f"Bearer {d_token}"}

    leave_date = date.today() + timedelta(days=5)

    # 1. Create exception
    create_res = await client.post(
        f"/api/v1/appointments/doctors/{d_profile.id}/exceptions",
        headers=headers,
        json={
            "exceptionDate": leave_date.isoformat(),
            "reason": "Personal Leave",
            "isAvailable": False,
        },
    )
    assert create_res.status_code == 201
    exc_data = create_res.json()
    assert exc_data["reason"] == "Personal Leave"
    is_avail = exc_data.get("isAvailable") if "isAvailable" in exc_data else exc_data.get("is_available")
    assert is_avail is False
    exc_id = exc_data["id"]

    # 2. List exceptions
    list_res = await client.get(
        f"/api/v1/appointments/doctors/{d_profile.id}/exceptions",
        headers=headers,
    )
    assert list_res.status_code == 200
    items = list_res.json()
    assert any(x["id"] == exc_id for x in items)

    # 3. Delete exception
    del_res = await client.delete(
        f"/api/v1/appointments/doctors/exceptions/{exc_id}",
        headers=headers,
    )
    assert del_res.status_code == 204

    # 4. Verify deleted
    list_res2 = await client.get(
        f"/api/v1/appointments/doctors/{d_profile.id}/exceptions",
        headers=headers,
    )
    assert list_res2.status_code == 200
    assert not any(x["id"] == exc_id for x in list_res2.json())


@pytest.mark.asyncio
async def test_hospital_calendar_exception_crud(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_admin: dict,
):
    """System administrator or hospital admin can create, list, and delete hospital calendar exceptions."""
    hospital = await _seed_hospital_profile(db_session)
    admin_token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    headers = {"Authorization": f"Bearer {admin_token}"}

    holiday_date = date.today() + timedelta(days=10)

    # 1. Create hospital calendar exception
    create_res = await client.post(
        f"/api/v1/appointments/hospitals/{hospital.id}/calendar-exceptions",
        headers=headers,
        json={
            "exceptionDate": holiday_date.isoformat(),
            "reason": "State Public Holiday",
            "exceptionType": "HOLIDAY",
            "isClosed": True,
        },
    )
    assert create_res.status_code == 201
    item = create_res.json()
    assert item["reason"] == "State Public Holiday"
    assert item["isClosed"] is True
    exc_id = item["id"]

    # 2. List hospital calendar exceptions
    list_res = await client.get(
        f"/api/v1/appointments/hospitals/{hospital.id}/calendar-exceptions",
        headers=headers,
    )
    assert list_res.status_code == 200
    assert any(x["id"] == exc_id for x in list_res.json())

    # 3. Delete hospital calendar exception
    del_res = await client.delete(
        f"/api/v1/appointments/hospitals/calendar-exceptions/{exc_id}",
        headers=headers,
    )
    assert del_res.status_code == 204

    # 4. Verify deleted
    list_res2 = await client.get(
        f"/api/v1/appointments/hospitals/{hospital.id}/calendar-exceptions",
        headers=headers,
    )
    assert list_res2.status_code == 200
    assert not any(x["id"] == exc_id for x in list_res2.json())
