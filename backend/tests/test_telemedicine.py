from datetime import timedelta
import uuid

from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.audit import AuditLog
from app.models.base import utcnow
from app.models.profiles import DoctorProfile, Verification
from app.models.telemedicine import (
    TelemedicineClinicalNote,
    TelemedicineMessage,
    TelemedicineSession,
)
from app.models.user import Role, User
from tests.conftest import auth, signup


async def _telemedicine_setup(client):
    patient_tokens = await signup(
        client, f"telemedicine-patient-{uuid.uuid4()}@example.com", "PATIENT", "Test Patient"
    )
    doctor_tokens = await signup(
        client, f"telemedicine-doctor-{uuid.uuid4()}@example.com", "DOCTOR", "Dr Test"
    )
    async with SessionLocal() as db:
        patient = await db.scalar(
            select(User).where(User.email == patient_tokens["user"]["email"])
        )
        doctor_user = await db.scalar(
            select(User).where(User.email == doctor_tokens["user"]["email"])
        )
        doctor = await db.scalar(
            select(DoctorProfile).where(DoctorProfile.user_id == doctor_user.id)
        )
        doctor.verification = Verification.VERIFIED
        doctor.consultation_modes = "In-person,Video"
        appointment = Appointment(
            patient_user_id=patient.id,
            doctor_id=doctor.id,
            start_time=utcnow() + timedelta(minutes=5),
            end_time=utcnow() + timedelta(minutes=35),
            status=AppointmentStatus.CONFIRMED,
            appointment_type=AppointmentType.TELEMEDICINE,
        )
        db.add(appointment)
        await db.commit()
        return (
            str(appointment.id),
            auth(patient_tokens),
            auth(doctor_tokens),
        )


async def test_telemedicine_session_creation_is_idempotent_and_scoped(client):
    appointment_id, patient_headers, doctor_headers = await _telemedicine_setup(client)

    created = await client.post(
        "/api/v1/telemedicine/sessions",
        headers=patient_headers,
        json={"appointmentId": appointment_id},
    )
    assert created.status_code == 201, created.text
    session = created.json()["data"]
    assert session["mediaAvailable"] is False
    assert session["provider"] == "UNCONFIGURED"

    scheduled = await client.get(
        "/api/v1/telemedicine/appointments", headers=patient_headers
    )
    assert scheduled.status_code == 200, scheduled.text
    assert scheduled.json()["data"][0]["sessionId"] == session["id"]
    listed_sessions = await client.get(
        "/api/v1/telemedicine/my-sessions", headers=patient_headers
    )
    assert listed_sessions.status_code == 200, listed_sessions.text
    assert listed_sessions.json()["data"][0]["id"] == session["id"]

    duplicate = await client.post(
        "/api/v1/telemedicine/sessions",
        headers=doctor_headers,
        json={"appointmentId": appointment_id},
    )
    assert duplicate.status_code == 201
    assert duplicate.json()["data"]["id"] == session["id"]

    denied = await client.get(
        f"/api/v1/telemedicine/sessions/{session['id']}",
        headers=auth(await signup(client, f"other-{uuid.uuid4()}@example.com")),
    )
    assert denied.status_code == 404

    join = await client.post(
        f"/api/v1/telemedicine/sessions/{session['id']}/join",
        headers=patient_headers,
    )
    assert join.status_code == 503
    assert "not configured" in join.text.lower()

    cancelled = await client.delete(
        f"/api/v1/appointments/{appointment_id}",
        headers=patient_headers,
    )
    assert cancelled.status_code == 200, cancelled.text
    invalidated = await client.get(
        f"/api/v1/telemedicine/sessions/{session['id']}",
        headers=patient_headers,
    )
    assert invalidated.status_code == 200
    assert invalidated.json()["data"]["status"] == "CANCELLED"
    refused_join = await client.post(
        f"/api/v1/telemedicine/sessions/{session['id']}/join",
        headers=patient_headers,
    )
    assert refused_join.status_code == 409

    async with SessionLocal() as db:
        rows = list((await db.scalars(select(TelemedicineSession))).all())
        assert len(rows) == 1


async def test_non_video_and_wrong_patient_cannot_create_sessions(client):
    appointment_id, patient_headers, doctor_headers = await _telemedicine_setup(client)
    outsider = auth(await signup(client, f"outsider-{uuid.uuid4()}@example.com"))

    denied_patient = await client.post(
        "/api/v1/telemedicine/sessions",
        headers=outsider,
        json={"appointmentId": appointment_id},
    )
    assert denied_patient.status_code == 404

    async with SessionLocal() as db:
        appointment = await db.get(Appointment, uuid.UUID(appointment_id))
        appointment.appointment_type = AppointmentType.CONSULTATION
        await db.commit()
    denied_type = await client.post(
        "/api/v1/telemedicine/sessions",
        headers=patient_headers,
        json={"appointmentId": appointment_id},
    )
    assert denied_type.status_code == 400


async def test_secure_conversation_is_idempotent_paginated_and_private(client):
    appointment_id, patient_headers, doctor_headers = await _telemedicine_setup(client)
    created = await client.post(
        "/api/v1/conversations",
        headers=patient_headers,
        json={"appointmentId": appointment_id},
    )
    assert created.status_code == 201, created.text
    conversation = created.json()["data"]
    repeated = await client.post(
        "/api/v1/conversations",
        headers=doctor_headers,
        json={"appointmentId": appointment_id},
    )
    assert repeated.status_code == 201
    assert repeated.json()["data"]["id"] == conversation["id"]

    message_key = str(uuid.uuid4())
    payload = {"clientMessageId": message_key, "body": "Please confirm the appointment time."}
    sent = await client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        headers=patient_headers,
        json=payload,
    )
    assert sent.status_code == 201, sent.text
    retried = await client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        headers=patient_headers,
        json=payload,
    )
    assert retried.status_code == 201
    assert retried.json()["data"]["id"] == sent.json()["data"]["id"]

    second_payload = {
        "clientMessageId": str(uuid.uuid4()),
        "body": "I will join from the scheduled workspace.",
    }
    second_sent = await client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        headers=doctor_headers,
        json=second_payload,
    )
    assert second_sent.status_code == 201, second_sent.text

    received = await client.get(
        f"/api/v1/conversations/{conversation['id']}/messages?limit=1",
        headers=doctor_headers,
    )
    assert received.status_code == 200
    assert received.json()["data"]["items"][0]["body"] == second_payload["body"]
    assert received.json()["data"]["items"][0]["readByRecipient"] is False

    listed = await client.get("/api/v1/conversations", headers=doctor_headers)
    assert listed.status_code == 200, listed.text
    assert listed.json()["data"][0]["unreadCount"] == 1

    older = await client.get(
        f"/api/v1/conversations/{conversation['id']}/messages",
        params={"limit": 1, "before": received.json()["data"]["nextBefore"]},
        headers=doctor_headers,
    )
    assert older.status_code == 200
    assert older.json()["data"]["items"][0]["body"] == payload["body"]

    marked = await client.post(
        f"/api/v1/conversations/{conversation['id']}/read",
        headers=doctor_headers,
    )
    assert marked.status_code == 200

    outsider = auth(await signup(client, f"chat-outsider-{uuid.uuid4()}@example.com"))
    denied = await client.get(
        f"/api/v1/conversations/{conversation['id']}/messages",
        headers=outsider,
    )
    assert denied.status_code == 404

    async with SessionLocal() as db:
        message_count = await db.scalar(
            select(func.count()).select_from(TelemedicineMessage)
        )
        assert message_count == 2


async def test_clinical_note_is_doctor_authored_audited_and_patient_scoped(client):
    appointment_id, patient_headers, doctor_headers = await _telemedicine_setup(client)
    created = await client.post(
        "/api/v1/telemedicine/sessions",
        headers=patient_headers,
        json={"appointmentId": appointment_id},
    )
    session_id = created.json()["data"]["id"]

    forbidden = await client.put(
        f"/api/v1/telemedicine/sessions/{session_id}/clinical-note",
        headers=patient_headers,
        json={"assessment": "Patient cannot author a clinician note"},
    )
    assert forbidden.status_code == 403

    saved = await client.put(
        f"/api/v1/telemedicine/sessions/{session_id}/clinical-note",
        headers=doctor_headers,
        json={"chiefComplaint": "Headache", "assessment": "Clinician-entered assessment"},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["data"]["authoredByUserId"]

    note_id = saved.json()["data"]["id"]
    updated = await client.put(
        f"/api/v1/telemedicine/sessions/{session_id}/clinical-note",
        headers=doctor_headers,
        json={"assessment": "Updated clinician assessment"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["id"] == note_id

    patient_view = await client.get(
        f"/api/v1/telemedicine/sessions/{session_id}/clinical-note",
        headers=patient_headers,
    )
    assert patient_view.status_code == 200
    assert patient_view.json()["data"]["assessment"] == "Updated clinician assessment"

    async with SessionLocal() as db:
        notes = list((await db.scalars(select(TelemedicineClinicalNote))).all())
        event = await db.scalar(
            select(AuditLog).where(
                AuditLog.action == "TELEMEDICINE_CLINICAL_NOTE_CREATED"
            )
        )
        assert len(notes) == 1
        assert event is not None
        assert "assessment" not in str(event.log_metadata)
