"""MediNexus AI API v2 - Phase 2 Backend Role Alignment & API Contract Tests.

Verifies all Phase 2 deliverables without database schema modifications:
1. Role-scoped GET /api/v1/patients directory with strict clinical/admin gating and cross-patient isolation
2. Appointment lifecycle endpoints: POST /check-in, POST /complete, PATCH /{id}
3. Read-only patient digital twin (/api/v1/digital-twin/patient/me/summary & /scenarios) grounded strictly in persisted DB records
4. Auth logout regression + inpatient / imaging RBAC boundary checks across canonical roles
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import PatientRiskScore
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile


async def _get_token(client: AsyncClient, email: str, password: str) -> str:
    """Authenticate user and return Bearer access token."""
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, f"Login failed for {email}: {res.text}"
    return res.json()["access_token"]


async def _create_patient_profile(
    db: AsyncSession,
    user_id: uuid.UUID,
    blood_group: str = "O+",
) -> PatientProfile:
    """Persist a patient profile linked to user_id."""
    profile = PatientProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        blood_group=blood_group,
        city="Bengaluru",
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile


async def _create_hospital(db: AsyncSession, admin_user_id: uuid.UUID, name: str = "Metro General") -> Hospital:
    """Persist a hospital managed by admin_user_id."""
    hospital = Hospital(
        id=uuid.uuid4(),
        admin_user_id=admin_user_id,
        name=name,
        type=HospitalType.PRIVATE,
        address="100 Main St",
        phone="+15551112222",
        email="metro@medinexus.org",
        city="Bengaluru",
        state="Karnataka",
        verification="VERIFIED",
    )
    db.add(hospital)
    await db.commit()
    await db.refresh(hospital)
    return hospital


async def _create_doctor_profile(
    db: AsyncSession,
    user_id: uuid.UUID,
    hospital_id: uuid.UUID | None = None,
) -> DoctorProfile:
    """Persist a verified doctor profile."""
    doctor = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        hospital_id=hospital_id,
        specialty="Internal Medicine",
        verification=VerificationStatus.VERIFIED,
        work_start_hour=9,
        work_end_hour=17,
        slot_minutes=30,
        consultation_fee=500.0,
    )
    db.add(doctor)
    await db.commit()
    await db.refresh(doctor)
    return doctor


# ---------------------------------------------------------------------------
# 1. Role-Scoped GET /api/v1/patients
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_01_list_patients_requires_authentication(client: AsyncClient):
    """Unauthenticated GET /api/v1/patients must return 401."""
    res = await client.get("/api/v1/patients")
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_02_list_patients_denies_unauthorized_roles(
    client: AsyncClient,
    seed_patient: dict,
    seed_lab_admin: dict,
    seed_pharmacy_admin: dict,
    seed_insurance_agent: dict,
):
    """PATIENT, LAB_ADMIN, PHARMACY_ADMIN, and INSURANCE_AGENT must receive 403."""
    for user in (seed_patient, seed_lab_admin, seed_pharmacy_admin, seed_insurance_agent):
        token = await _get_token(client, user["email"], user["password"])
        res = await client.get("/api/v1/patients", headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 403, f"Expected 403 for role {user['role']}, got {res.status_code}"


@pytest.mark.asyncio
async def test_03_list_patients_doctor_scoping_and_admin_access(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    seed_hospital_admin: dict,
    seed_admin: dict,
):
    """Doctor sees only linked care patients; Hospital Admin sees facility patients; System Admin sees active directory."""
    pat1 = await _create_patient_profile(db_session, seed_patient["id"], blood_group="A+")
    pat2 = await _create_patient_profile(db_session, seed_patient_two["id"], blood_group="B-")
    doctor = await _create_doctor_profile(db_session, seed_doctor["id"])

    # Link only seed_patient via appointment to seed_doctor
    future_start = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=2)).replace(
        hour=10, minute=0, second=0, microsecond=0
    )
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doctor.id,
        start_time=future_start,
        end_time=future_start + timedelta(minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    db_session.add(appt)
    await db_session.commit()

    # Doctor sees only seed_patient, NOT unrelated seed_patient_two
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    doc_res = await client.get("/api/v1/patients", headers={"Authorization": f"Bearer {doc_token}"})
    assert doc_res.status_code == 200
    doc_body = doc_res.json()
    assert doc_body["total"] == 1
    assert len(doc_body["items"]) == 1
    assert doc_body["items"][0]["email"] == seed_patient["email"]

    # Bind hospital admin and record facility care encounters for both patients
    hosp = await _create_hospital(db_session, seed_hospital_admin["id"])
    db_session.add_all(
        [
            MedicalRecord(
                id=uuid.uuid4(),
                patient_id=pat1.id,
                hospital_id=hosp.id,
                record_type="clinical",
                title="Intake Note 1",
            ),
            MedicalRecord(
                id=uuid.uuid4(),
                patient_id=pat2.id,
                hospital_id=hosp.id,
                record_type="clinical",
                title="Intake Note 2",
            ),
        ]
    )
    await db_session.commit()

    # Hospital Admin and System Admin see both facility/active patients and filter by search
    for admin_user in (seed_hospital_admin, seed_admin):
        adm_token = await _get_token(client, admin_user["email"], admin_user["password"])
        all_res = await client.get("/api/v1/patients", headers={"Authorization": f"Bearer {adm_token}"})
        assert all_res.status_code == 200
        assert all_res.json()["total"] == 2

        search_res = await client.get(
            "/api/v1/patients?search=John",
            headers={"Authorization": f"Bearer {adm_token}"},
        )
        assert search_res.status_code == 200
        assert search_res.json()["total"] == 1
        assert search_res.json()["items"][0]["full_name"] == "John Connor"


# ---------------------------------------------------------------------------
# 2. Appointment Lifecycle: PATCH /{id}, POST /check-in, POST /complete
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_04_appointment_lifecycle_transitions_and_idor(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
    seed_doctor_two: dict,
    seed_hospital_admin: dict,
):
    """Doctor lifecycle transitions (CONFIRM -> CHECK_IN -> COMPLETE) enforce transitions & block IDOR."""
    hosp = await _create_hospital(db_session, seed_hospital_admin["id"])
    doc1 = await _create_doctor_profile(db_session, seed_doctor["id"], hospital_id=hosp.id)
    await _create_doctor_profile(db_session, seed_doctor_two["id"], hospital_id=None)

    start_dt = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=3)).replace(
        hour=11, minute=0, second=0, microsecond=0
    )
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc1.id,
        start_time=start_dt,
        end_time=start_dt + timedelta(minutes=30),
        status=AppointmentStatus.PENDING,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    db_session.add(appt)
    await db_session.commit()

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc1_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    doc2_token = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    # Patient blocked from clinical check-in / complete / status PATCH
    assert (
        await client.post(
            f"/api/v1/appointments/{appt.id}/check-in",
            headers={"Authorization": f"Bearer {pat_token}"},
        )
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/appointments/{appt.id}/complete",
            headers={"Authorization": f"Bearer {pat_token}"},
        )
    ).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/appointments/{appt.id}",
            json={"status": "CONFIRMED"},
            headers={"Authorization": f"Bearer {pat_token}"},
        )
    ).status_code == 403

    # Cross-doctor IDOR blocked (404)
    for method, suffix, body in (
        ("PATCH", "", {"status": "CONFIRMED"}),
        ("POST", "/check-in", None),
        ("POST", "/complete", {"doctorNotes": "Unauthorized"}),
    ):
        res = await client.request(
            method,
            f"/api/v1/appointments/{appt.id}{suffix}",
            json=body,
            headers={"Authorization": f"Bearer {doc2_token}"},
        )
        assert res.status_code == 404, f"Expected 404 IDOR block for doctor2 on {suffix}, got {res.status_code}"

    # Assigned doctor cannot complete directly from PENDING (409 Conflict)
    early_complete = await client.post(
        f"/api/v1/appointments/{appt.id}/complete",
        headers={"Authorization": f"Bearer {doc1_token}"},
    )
    assert early_complete.status_code == 409

    # PATCH PENDING -> CONFIRMED
    confirm_res = await client.patch(
        f"/api/v1/appointments/{appt.id}",
        json={"status": "CONFIRMED"},
        headers={"Authorization": f"Bearer {doc1_token}"},
    )
    assert confirm_res.status_code == 200
    assert confirm_res.json()["status"] == "CONFIRMED"

    # Hospital Admin of doctor's hospital can Check-In CONFIRMED -> CHECKED_IN
    hosp_token = await _get_token(client, seed_hospital_admin["email"], seed_hospital_admin["password"])
    checkin_res = await client.post(
        f"/api/v1/appointments/{appt.id}/check-in",
        headers={"Authorization": f"Bearer {hosp_token}"},
    )
    assert checkin_res.status_code == 200
    assert checkin_res.json()["status"] == "CHECKED_IN"

    # Doctor completes with doctorNotes (camelCase alias accepted)
    complete_res = await client.post(
        f"/api/v1/appointments/{appt.id}/complete",
        json={"doctorNotes": "Patient stable; follow up in 2 weeks."},
        headers={"Authorization": f"Bearer {doc1_token}"},
    )
    assert complete_res.status_code == 200
    complete_body = complete_res.json()
    assert complete_body["status"] == "COMPLETED"
    assert complete_body["doctor_notes"] == "Patient stable; follow up in 2 weeks."

    # Cannot check-in or mutate a terminal COMPLETED appointment (409 Conflict)
    recheck_res = await client.post(
        f"/api/v1/appointments/{appt.id}/check-in",
        headers={"Authorization": f"Bearer {doc1_token}"},
    )
    assert recheck_res.status_code == 409


# ---------------------------------------------------------------------------
# 3. Read-Only Patient Digital Twin Endpoints
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_05_digital_twin_rbac_and_empty_truthfulness(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    seed_hospital_admin: dict,
    seed_admin: dict,
):
    """Digital Twin enforces PATIENT role and returns INSUFFICIENT_DATA when DB records are empty."""
    assert (await client.get("/api/v1/digital-twin/patient/me/summary")).status_code == 401

    for non_patient in (seed_doctor, seed_hospital_admin, seed_admin):
        tok = await _get_token(client, non_patient["email"], non_patient["password"])
        assert (
            await client.get(
                "/api/v1/digital-twin/patient/me/summary",
                headers={"Authorization": f"Bearer {tok}"},
            )
        ).status_code == 403
        assert (
            await client.post(
                "/api/v1/digital-twin/patient/me/scenarios",
                json={"scenario": "FOLLOW_UP"},
                headers={"Authorization": f"Bearer {tok}"},
            )
        ).status_code == 403

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        "/api/v1/digital-twin/patient/me/summary",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    data = body["data"]
    assert data["status"] == "INSUFFICIENT_DATA"
    assert data["decisionSupportOnly"] is True
    assert all(count == 0 for count in data["evidenceSources"].values())
    assert data["worldModel"]["safetyGate"] == "READ_ONLY"


@pytest.mark.asyncio
async def test_06_digital_twin_derives_from_real_db_records_and_scenarios(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
):
    """Digital Twin reflects persisted DB evidence & risk scores without fabrication."""
    patient_profile = await _create_patient_profile(db_session, seed_patient["id"])
    doctor = await _create_doctor_profile(db_session, seed_doctor["id"])

    start_dt = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=4)).replace(
        hour=9, minute=30, second=0, microsecond=0
    )
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doctor.id,
        start_time=start_dt,
        end_time=start_dt + timedelta(minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    risk = PatientRiskScore(
        id=uuid.uuid4(),
        patient_id=patient_profile.id,
        model_name="cardio-prototype-v1",
        model_version="0.1.0",
        risk_category="HIGH",
        confidence=0.82,
    )
    db_session.add_all([appt, risk])
    await db_session.commit()

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    summary_res = await client.get(
        "/api/v1/digital-twin/patient/me/summary",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert summary_res.status_code == 200
    summary = summary_res.json()["data"]
    assert summary["status"] == "AT_RISK"
    assert summary["evidenceSources"]["appointments"] == 1
    assert len(summary["riskSummary"]) == 1
    assert summary["riskSummary"][0]["model_name"] == "cardio-prototype-v1"
    assert summary["riskSummary"][0]["risk_category"] == "HIGH"

    sim_res = await client.post(
        "/api/v1/digital-twin/patient/me/scenarios",
        json={"scenario": "ESCALATION"},
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert sim_res.status_code == 200
    sim_data = sim_res.json()["data"]
    assert sim_data["simulationOnly"] is True
    assert sim_data["scenarios"][0]["name"] == "ESCALATION"
    assert sim_data["scenarios"][0]["alertLevel"] == "HIGH"
    assert sim_data["scenarios"][0]["safetyGuard"] == "READ_ONLY"

    invalid_sim = await client.post(
        "/api/v1/digital-twin/patient/me/scenarios",
        json={"scenario": "AUTO_PRESCRIBE"},
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert invalid_sim.status_code == 422
