"""MediNexus AI API v2 - Electronic Health Records (EHR) & Medical Records Tests.

Comprehensive test suite verifying:
- Patient EHR overview summary and consolidated health profile
- Chronological timeline synthesis across medical records, reports, prescriptions, appointments
- Doctor-patient clinical relationship & active consent access control
- Strict IDOR prevention across Patient, Doctor, and unauthorized third parties
- Clinician-authored medical record creation, appointment validation, and patch updates
- Medical records REST aliases (/api/v1/medical-records)
- EHR diagnostic report listings and secure individual document retrieval
- Mass-assignment protection, audit logging, and PHI privacy
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token
from app.models.appointment import Appointment, AppointmentStatus
from app.models.audit import AuditLog
from app.models.consent import Consent
from app.models.diagnostic_order import LabOrder, LabOrderStatus
from app.models.diagnostic_report import LabResult, MedicalRecord, MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.patient import PatientProfile
from app.models.prescription import Prescription, PrescriptionItem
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
        blood_group="A+",
        city="Gotham",
        emergency_notes="Penicillin allergy noted",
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
        specialty="Cardiology",
        registration_number=f"DOC-REG-{uuid.uuid4().hex[:6]}",
        experience_years=15,
        consultation_fee=200.0,
        verification=VerificationStatus.VERIFIED if verified else VerificationStatus.PENDING,
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


async def _seed_appointment(
    db_session: AsyncSession,
    doctor_profile_id: uuid.UUID,
    patient_user_id: uuid.UUID,
) -> Appointment:
    """Helper to seed a clinical consultation appointment."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=doctor_profile_id,
        patient_user_id=patient_user_id,
        start_time=now - timedelta(days=2),
        end_time=now - timedelta(days=2) + timedelta(minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type="in_person",
        reason="Follow-up consultation",
    )
    db_session.add(appt)
    await db_session.commit()
    await db_session.refresh(appt)
    return appt


async def _seed_medical_record(
    db_session: AsyncSession,
    patient_id: uuid.UUID,
    doctor_id: uuid.UUID | None = None,
    appointment_id: uuid.UUID | None = None,
    title: str = "Cardiology Consultation Summary",
    record_type: str = "consultation_note",
) -> MedicalRecord:
    """Helper to seed a clinical medical record."""
    rec = MedicalRecord(
        id=uuid.uuid4(),
        patient_id=patient_id,
        doctor_id=doctor_id,
        appointment_id=appointment_id,
        record_type=record_type,
        title=title,
        description="Patient presents with occasional palpitations after exertion.",
        diagnosis_notes="Sinus tachycardia, likely stress-induced. Normal ECG.",
        clinical_notes="Prescribed lifestyle adjustments and low-dose beta blocker.",
        ai_generated=False,
        authored_by_clinician=True,
    )
    db_session.add(rec)
    await db_session.commit()
    await db_session.refresh(rec)
    return rec


# ---------------------------------------------------------------------------
# 1. EHR OVERVIEW TESTS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ehr_overview_unauthenticated(client: AsyncClient):
    """Unauthenticated request to EHR overview is rejected with 401."""
    resp = await client.get("/api/v1/ehr")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_ehr_overview_patient_success(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Authenticated patient retrieves personal EHR overview with summary metrics."""
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    appt = await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])
    rec = await _seed_medical_record(db_session, pat_prof.id, doc_prof.id, appt.id)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        "/api/v1/ehr",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["patient"]["id"] == str(pat_prof.id)
    assert data["patient"]["blood_group"] == "A+"
    assert data["summary"]["total_records"] >= 1
    assert data["summary"]["total_appointments"] >= 1
    assert len(data["latest_records"]) >= 1
    assert data["latest_records"][0]["title"] == rec.title
    assert data["latest_records"][0]["doctor_name"] == seed_doctor["user"].full_name


@pytest.mark.asyncio
async def test_ehr_overview_alias(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """GET /api/v1/ehr/overview behaves identically to /api/v1/ehr."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp1 = await client.get("/api/v1/ehr", headers={"Authorization": f"Bearer {token}"})
    resp2 = await client.get("/api/v1/ehr/overview", headers={"Authorization": f"Bearer {token}"})
    assert resp1.status_code == 200
    assert resp2.status_code == 200
    assert resp1.json() == resp2.json()


@pytest.mark.asyncio
async def test_ehr_overview_forbidden_for_clinician(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
):
    """Doctor role cannot access personal patient overview endpoint directly."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    resp = await client.get("/api/v1/ehr", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# 2. TIMELINE SYNTHESIS & AGGREGATION TESTS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_timeline_unauthenticated(client: AsyncClient):
    """Unauthenticated request to EHR timeline is rejected with 401."""
    resp = await client.get("/api/v1/ehr/timeline")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_timeline_patient_own_events(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Patient timeline synthesizes clinical records, appointments, prescriptions, and reports."""
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    appt = await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])
    rec = await _seed_medical_record(db_session, pat_prof.id, doc_prof.id, appt.id)

    # Seed a verified diagnostic report
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    rep = MedicalReport(
        id=uuid.uuid4(),
        patient_id=pat_prof.id,
        doctor_id=doc_prof.id,
        report_type="cardiac_panel",
        report_text="Troponin levels normal; ECG indicates sinus rhythm.",
        status="verified",
        created_at=now,
    )
    db_session.add(rep)

    # Seed a prescription
    rx = Prescription(
        id=uuid.uuid4(),
        patient_id=pat_prof.id,
        doctor_id=doc_prof.id,
        appointment_id=appt.id,
        status="active",
        notes="Metoprolol 25mg daily",
        issued_at=now,
    )
    db_session.add(rx)
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        "/api/v1/ehr/timeline",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["total"] >= 4
    event_types = [item["event_type"] for item in data["items"]]
    assert "CLINICAL_RECORD" in event_types
    assert "APPOINTMENT" in event_types
    assert "LAB_REPORT" in event_types
    assert "PRESCRIPTION" in event_types


@pytest.mark.asyncio
async def test_timeline_patient_idor_prevention(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_patient_two: dict,
):
    """Patient cannot request another patient's timeline via query parameter."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    pat2_prof = await _seed_patient_profile(db_session, seed_patient_two["id"])

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/ehr/timeline?patient_id={pat2_prof.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert "only view your own" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_timeline_doctor_unauthorized_relationship(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Doctor without appointment or active consent cannot view patient timeline."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.get(
        f"/api/v1/ehr/timeline?patient_id={pat_prof.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert "relationship or active consent" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_timeline_doctor_with_appointment(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Doctor with direct appointment relationship can view patient timeline."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])
    await _seed_medical_record(db_session, pat_prof.id, doc_prof.id)

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.get(
        f"/api/v1/ehr/timeline?patient_id={pat_prof.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1


@pytest.mark.asyncio
async def test_timeline_doctor_with_active_consent(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Doctor with active consent grant can view patient timeline even without appointment."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])

    # Seed active consent for this doctor
    consent = Consent(
        id=uuid.uuid4(),
        user_id=seed_patient["id"],
        patient_id=pat_prof.id,
        consent_type="medical_records_access",
        granted=True,
        source=f"doctor:{doc_prof.id}",
        granted_at=datetime.now(timezone.utc),
    )
    db_session.add(consent)
    await db_session.commit()

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.get(
        f"/api/v1/ehr/timeline?patient_id={pat_prof.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_timeline_doctor_with_expired_consent_forbidden(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Doctor with expired consent grant is rejected with 403."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])

    # Expired timestamp (1 hour ago)
    past_timestamp = int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp())
    consent = Consent(
        id=uuid.uuid4(),
        user_id=seed_patient["id"],
        patient_id=pat_prof.id,
        consent_type="medical_records_access",
        granted=True,
        version=f"exp:{past_timestamp}|v1",
        source=f"doctor:{doc_prof.id}",
        granted_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    db_session.add(consent)
    await db_session.commit()

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.get(
        f"/api/v1/ehr/timeline?patient_id={pat_prof.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_timeline_admin_access(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_admin: dict,
    seed_patient: dict,
):
    """System Administrator can view any patient's timeline specifying patient_id."""
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_medical_record(db_session, pat_prof.id)

    token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    resp = await client.get(
        f"/api/v1/ehr/timeline?patient_id={pat_prof.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["total"] >= 1


@pytest.mark.asyncio
async def test_timeline_doctor_missing_patient_id_fails(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
):
    """Doctor requesting timeline without specifying target patient_id receives 422."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    resp = await client.get("/api/v1/ehr/timeline", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_timeline_event_type_filter(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Query parameter event_type filters the aggregated events correctly."""
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    appt = await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])
    await _seed_medical_record(db_session, pat_prof.id, doc_prof.id, appt.id)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Filter for CLINICAL_RECORD
    resp = await client.get(
        "/api/v1/ehr/timeline?event_type=CLINICAL_RECORD",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert all(e["event_type"] == "CLINICAL_RECORD" for e in data["items"])

    # Filter for APPOINTMENT
    resp_appt = await client.get(
        "/api/v1/ehr/timeline?event_type=APPOINTMENT",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp_appt.status_code == 200
    assert all(e["event_type"] == "APPOINTMENT" for e in resp_appt.json()["items"])


# ---------------------------------------------------------------------------
# 3. MEDICAL RECORDS LISTING & IDOR TESTS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_records_patient_own(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Patient retrieves list of their own clinical medical records."""
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    rec1 = await _seed_medical_record(db_session, pat_prof.id, doc_prof.id, title="Visit 1")
    rec2 = await _seed_medical_record(db_session, pat_prof.id, doc_prof.id, title="Visit 2")

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get("/api/v1/ehr/records", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    ids = [item["id"] for item in data["items"]]
    assert str(rec1.id) in ids
    assert str(rec2.id) in ids


@pytest.mark.asyncio
async def test_list_records_patient_idor_forbidden(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_patient_two: dict,
):
    """Patient cannot list medical records belonging to another patient."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    pat2_prof = await _seed_patient_profile(db_session, seed_patient_two["id"])

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/ehr/records?patient_id={pat2_prof.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_list_records_doctor_scoped(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Doctor listing without patient_id sees records authored by themselves."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    rec = await _seed_medical_record(db_session, pat_prof.id, doc_prof.id)

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.get("/api/v1/ehr/records", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    assert data["items"][0]["id"] == str(rec.id)


@pytest.mark.asyncio
async def test_ehr_patients_records_endpoint_doctor(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_doctor_two: dict,
    seed_patient: dict,
):
    """GET /api/v1/ehr/patients/{patient_id}/records allows authorized clinician, blocks unauthorized."""
    doc1_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    doc2_prof = await _seed_doctor_profile(db_session, seed_doctor_two["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])

    # Doctor 1 has appointment
    await _seed_appointment(db_session, doc1_prof.id, seed_patient["id"])
    await _seed_medical_record(db_session, pat_prof.id, doc1_prof.id)

    # Doctor 1 authorized
    token1 = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp1 = await client.get(
        f"/api/v1/ehr/patients/{pat_prof.id}/records",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert resp1.status_code == 200

    # Doctor 2 unauthorized (no appointment or consent)
    token2 = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])
    resp2 = await client.get(
        f"/api/v1/ehr/patients/{pat_prof.id}/records",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert resp2.status_code == 403


# ---------------------------------------------------------------------------
# 4. SINGLE MEDICAL RECORD RETRIEVAL & IDOR
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_medical_record_patient_own(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Patient retrieves own medical record by ID."""
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    rec = await _seed_medical_record(db_session, pat_prof.id, doc_prof.id)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/ehr/records/{rec.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == str(rec.id)


@pytest.mark.asyncio
async def test_get_medical_record_patient_idor_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
):
    """Patient cannot access another patient's medical record (returns 404 for IDOR security)."""
    pat1_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    pat2_prof = await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    rec2 = await _seed_medical_record(db_session, pat2_prof.id, doc_prof.id)

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/ehr/records/{rec2.id}",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_medical_record_unauthorized_doctor(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_doctor_two: dict,
    seed_patient: dict,
):
    """Doctor without authoring status or clinical relationship gets 404 on medical record."""
    doc1_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_doctor_profile(db_session, seed_doctor_two["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    rec = await _seed_medical_record(db_session, pat_prof.id, doc1_prof.id)

    token2 = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])
    resp = await client.get(
        f"/api/v1/ehr/records/{rec.id}",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# 5. RECORD CREATION (POST) TESTS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_record_patient_forbidden(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Patient role cannot create clinical medical records (Forbidden 403)."""
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.post(
        "/api/v1/ehr/records",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "patient_id": str(pat_prof.id),
            "record_type": "consultation_note",
            "title": "Patient Self Report",
        },
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_create_record_doctor_success(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Clinician creates clinical medical record for patient with existing appointment."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    appt = await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    payload = {
        "patient_id": str(pat_prof.id),
        "appointment_id": str(appt.id),
        "record_type": "consultation_note",
        "title": "Post-Op Follow-up",
        "description": "Incision healing normally without signs of infection.",
        "diagnosis_notes": "Surgical recovery progressing as expected.",
        "clinical_notes": "Continue wound dressing. Follow-up in 2 weeks.",
    }
    resp = await client.post(
        "/api/v1/ehr/records",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == payload["title"]
    assert data["doctor_id"] == str(doc_prof.id)
    assert data["authored_by_clinician"] is True
    assert data["ai_generated"] is False


@pytest.mark.asyncio
async def test_create_record_doctor_unauthorized_relationship_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Clinician cannot create record for a patient without relationship or consent."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/ehr/records",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "patient_id": str(pat_prof.id),
            "record_type": "consultation_note",
            "title": "Unsolicited Record",
        },
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_create_record_invalid_appointment_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_doctor_two: dict,
    seed_patient: dict,
):
    """Referencing an appointment belonging to another clinician is rejected with 400."""
    doc1_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    doc2_prof = await _seed_doctor_profile(db_session, seed_doctor_two["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])

    # Appointment with doctor 2
    appt2 = await _seed_appointment(db_session, doc2_prof.id, seed_patient["id"])

    # Doctor 1 attempts to create record citing Doctor 2's appointment
    token1 = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/ehr/records",
        headers={"Authorization": f"Bearer {token1}"},
        json={
            "patient_id": str(pat_prof.id),
            "appointment_id": str(appt2.id),
            "record_type": "consultation_note",
            "title": "Invalid Encounter Reference",
        },
    )
    # Doctor 1 has no relationship, or appointment belongs to another doctor
    assert resp.status_code in (400, 403)


# ---------------------------------------------------------------------------
# 6. RECORD UPDATES (PATCH) TESTS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_update_record_authoring_doctor_success(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Authoring clinician can patch diagnosis notes and clinical notes."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    rec = await _seed_medical_record(db_session, pat_prof.id, doc_prof.id)

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    patch_payload = {
        "title": "Updated Cardiology Consultation",
        "diagnosis_notes": "Supraventricular tachycardia confirmed via Holter monitor.",
    }
    resp = await client.patch(
        f"/api/v1/ehr/records/{rec.id}",
        headers={"Authorization": f"Bearer {token}"},
        json=patch_payload,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["title"] == patch_payload["title"]
    assert data["diagnosis_notes"] == patch_payload["diagnosis_notes"]


@pytest.mark.asyncio
async def test_update_record_non_authoring_doctor_forbidden(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_doctor_two: dict,
    seed_patient: dict,
):
    """A non-authoring clinician cannot modify another doctor's clinical record."""
    doc1_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_doctor_profile(db_session, seed_doctor_two["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    rec = await _seed_medical_record(db_session, pat_prof.id, doc1_prof.id)

    token2 = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])
    resp = await client.patch(
        f"/api/v1/ehr/records/{rec.id}",
        headers={"Authorization": f"Bearer {token2}"},
        json={"title": "Tampered Title"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_update_record_patient_forbidden(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Patient cannot modify clinician clinical notes on medical records."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    rec = await _seed_medical_record(db_session, pat_prof.id, doc_prof.id)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.patch(
        f"/api/v1/ehr/records/{rec.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"diagnosis_notes": "Altered Diagnosis"},
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# 7. DIAGNOSTIC REPORTS VIA EHR TESTS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ehr_reports_patient_access(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
):
    """Patient can list and view their own verified reports, but not other patients' reports."""
    pat1_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    pat2_prof = await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])

    # Report 1 for patient 1
    rep1 = MedicalReport(
        id=uuid.uuid4(),
        patient_id=pat1_prof.id,
        doctor_id=doc_prof.id,
        report_type="blood_count",
        report_text="WBC and Platelets normal.",
        status="verified",
    )
    # Report 2 for patient 2
    rep2 = MedicalReport(
        id=uuid.uuid4(),
        patient_id=pat2_prof.id,
        doctor_id=doc_prof.id,
        report_type="lipid_panel",
        report_text="Cholesterol slightly elevated.",
        status="verified",
    )
    db_session.add_all([rep1, rep2])
    await db_session.commit()

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Patient 1 lists reports
    resp_list = await client.get("/api/v1/ehr/reports", headers={"Authorization": f"Bearer {token1}"})
    assert resp_list.status_code == 200
    report_ids = [r["id"] for r in resp_list.json()]
    assert str(rep1.id) in report_ids
    assert str(rep2.id) not in report_ids

    # Patient 1 views own report
    resp_get1 = await client.get(
        f"/api/v1/ehr/reports/{rep1.id}",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert resp_get1.status_code == 200
    assert resp_get1.json()["id"] == str(rep1.id)

    # Patient 1 views Patient 2's report -> 404 (IDOR safe)
    resp_get2 = await client.get(
        f"/api/v1/ehr/reports/{rep2.id}",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert resp_get2.status_code == 404


# ---------------------------------------------------------------------------
# 8. REST ALIASES (/api/v1/medical-records) TESTS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_medical_records_rest_aliases(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Verify REST endpoints on /api/v1/medical-records."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    appt = await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])

    token_doc = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # 1. POST /api/v1/medical-records
    resp_create = await client.post(
        "/api/v1/medical-records",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={
            "patient_id": str(pat_prof.id),
            "appointment_id": str(appt.id),
            "record_type": "progress_note",
            "title": "Hypertension Progress",
            "description": "Blood pressure stabilized at 122/80.",
        },
    )
    assert resp_create.status_code == 201
    rec_id = resp_create.json()["id"]

    # 2. GET /api/v1/medical-records
    resp_list = await client.get(
        f"/api/v1/medical-records?patient_id={pat_prof.id}",
        headers={"Authorization": f"Bearer {token_doc}"},
    )
    assert resp_list.status_code == 200
    assert resp_list.json()["total"] >= 1

    # 3. GET /api/v1/medical-records/{id}
    resp_get = await client.get(
        f"/api/v1/medical-records/{rec_id}",
        headers={"Authorization": f"Bearer {token_doc}"},
    )
    assert resp_get.status_code == 200
    assert resp_get.json()["title"] == "Hypertension Progress"

    # 4. PATCH /api/v1/medical-records/{id}
    resp_patch = await client.patch(
        f"/api/v1/medical-records/{rec_id}",
        headers={"Authorization": f"Bearer {token_doc}"},
        json={"title": "Hypertension Progress - Controlled"},
    )
    assert resp_patch.status_code == 200
    assert resp_patch.json()["title"] == "Hypertension Progress - Controlled"


# ---------------------------------------------------------------------------
# 9. SECURITY, MASS-ASSIGNMENT & AUDIT LOGGING
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mass_assignment_protection(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Extra disallowed fields are rejected with 422 Unprocessable Entity."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Disallowed extra field in POST
    resp_post = await client.post(
        "/api/v1/ehr/records",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "patient_id": str(pat_prof.id),
            "record_type": "consultation_note",
            "title": "Valid Title",
            "malicious_field": "injected_value",
        },
    )
    assert resp_post.status_code == 422

    # Disallowed extra field in PATCH
    rec = await _seed_medical_record(db_session, pat_prof.id, doc_prof.id)
    resp_patch = await client.patch(
        f"/api/v1/ehr/records/{rec.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"is_admin": True},
    )
    assert resp_patch.status_code == 422


@pytest.mark.asyncio
async def test_audit_logging_on_ehr_access(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """EHR access actions write structured records into audit_logs table."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Access timeline
    resp = await client.get("/api/v1/ehr/timeline", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200

    # Ensure transaction isolation refresh
    await db_session.commit()

    # Verify audit log recorded
    logs = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.user_id == seed_patient["id"],
                AuditLog.action == "VIEW_EHR_TIMELINE",
            )
        )
    ).scalars().all()
    assert len(logs) >= 1
    assert logs[0].entity_type == "ehr_timeline"


@pytest.mark.asyncio
async def test_phi_privacy_in_jwt(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """JWT tokens must never leak clinical notes, diagnoses, or PHI."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = decode_token(token)

    forbidden_phi_keys = [
        "diagnosis",
        "notes",
        "medical_record",
        "blood_group",
        "prescription",
        "password",
        "hashed_password",
    ]
    for key in forbidden_phi_keys:
        assert key not in payload, f"PHI key '{key}' leaked into JWT payload"
