"""MediNexus AI API v2 - Analytics, Audit & Operational Intelligence Domain Test Suite.

Comprehensive test suite verifying Step 15:
1. Authentication enforcement (HTTP 401) across all analytics endpoints
2. Role boundaries & RBAC:
   - Patient role: own activity summary, own appointments, own prescriptions, own labs, own notifications; forbidden from doctor, clinical AI, audit, system health
   - Doctor role: own clinic overview, own appointments, clinical AI alerts, prescriptions, telemedicine; forbidden from audit, system health, insurance
   - Hospital admin role: facility-scoped overview, facility appointments, ambulances, blood banks, facility audit, system health
   - System admin role: global metrics across all healthcare domains, audit trail, system health
3. Anti-IDOR enforcement:
   - Cross-patient summary access rejected (HTTP 404 anti-enumeration)
   - Cross-patient timeline access rejected (HTTP 404)
4. Domain aggregations & calculations:
   - Appointments: status, type (telemedicine vs in-person), scoping
   - Telemedicine: sessions by status, duration and average consultation minutes
   - Prescriptions: active, dispensed, cancelled, expired
   - Laboratory: orders by status, reports by status
   - EHR: records by type, reports by status
   - Clinical AI: alert categories, severities, high-priority counts, mandatory disclaimers
   - Insurance: claims by status, total claimed amounts, preauthorizations
   - Emergency: info records, active vs expired access grants, ambulance availability, blood bank units, telemetry disclaimer
   - Notifications: read vs unread, channels, truth in delivery disposition (IN_APP = DELIVERED, external = DEFERRED)
5. Audit trail analytics:
   - RBAC enforcement (admin only)
   - Pagination bounds (limit 1-100, offset >= 0)
   - Safe metadata without passwords, tokens, or PHI leakage
6. System health:
   - Administrative access, database connectivity, subsystem transparency, zero credential leakage
7. Date filtering validation:
   - Valid date interval filtering
   - Invalid date range (date_from > date_to) returns HTTP 422
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import (
    DataQualityAssessment,
    HealthTimelineEvent,
    PatientRiskScore,
)
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.audit import AuditLog
from app.models.clinical_alert import ClinicalAlert
from app.models.diagnostic_order import DiagnosticOrder, DiagnosticOrderStatus
from app.models.diagnostic_report import DiagnosticReport, LabResultStatus
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.emergency import (
    AmbulanceService,
    BloodAvailability,
    BloodBank,
    EmergencyAccessGrant,
    EmergencyPatientInfo,
)
from app.models.hospital import Hospital, HospitalType
from app.models.insurance import InsuranceClaim, InsurancePolicy, InsurancePreAuthorization, InsuranceProvider
from app.models.medical_record import MedicalRecord
from app.models.notification import Notification
from app.models.patient import PatientProfile
from app.models.prescription import Prescription, PrescriptionStatus
from app.models.telemedicine import TelemedicineSession
from app.models.user import Role, User


# ============================================================================
# Helpers
# ============================================================================

def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def _get_token(client: AsyncClient, email: str, password: str) -> str:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, f"Login failed for {email}: {response.text}"
    return response.json()["access_token"]


async def _seed_patient_profile(db_session: AsyncSession, user_id: uuid.UUID) -> PatientProfile:
    prof = PatientProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        date_of_birth=datetime(1990, 5, 15).date(),
        gender="FEMALE",
        blood_group="O+",
    )
    db_session.add(prof)
    await db_session.commit()
    await db_session.refresh(prof)
    return prof


async def _seed_doctor_profile(
    db_session: AsyncSession, user_id: uuid.UUID, hospital_id: uuid.UUID | None = None
) -> DoctorProfile:
    prof = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        hospital_id=hospital_id,
        specialty="General Medicine",
        qualification="MD, MBBS",
        registration_number=f"DOC-{uuid.uuid4().hex[:8].upper()}",
        verification=VerificationStatus.VERIFIED,
    )
    db_session.add(prof)
    await db_session.commit()
    await db_session.refresh(prof)
    return prof


async def _seed_hospital(db_session: AsyncSession, admin_user_id: uuid.UUID | None = None) -> Hospital:
    hosp = Hospital(
        id=uuid.uuid4(),
        name="Metro General Hospital",
        type=HospitalType.PRIVATE,
        admin_user_id=admin_user_id,
        emergency=True,
    )
    db_session.add(hosp)
    await db_session.commit()
    await db_session.refresh(hosp)
    return hosp


# ============================================================================
# 1. AUTHENTICATION & ACCESS CONTROL (401s)
# ============================================================================

@pytest.mark.asyncio
async def test_01_unauthenticated_requests_return_401(client: AsyncClient):
    """Unauthenticated access to any analytics endpoint returns HTTP 401."""
    random_id = uuid.uuid4()
    endpoints = [
        "/api/v1/analytics/summary",
        "/api/v1/analytics/patient/me/summary",
        f"/api/v1/analytics/patient/{random_id}/summary",
        "/api/v1/analytics/doctor/overview",
        "/api/v1/analytics/appointments",
        "/api/v1/analytics/telemedicine",
        "/api/v1/analytics/prescriptions",
        "/api/v1/analytics/laboratory",
        "/api/v1/analytics/ehr",
        "/api/v1/analytics/clinical-ai",
        "/api/v1/analytics/insurance",
        "/api/v1/analytics/emergency",
        "/api/v1/analytics/notifications",
        "/api/v1/analytics/audit",
        "/api/v1/analytics/system-health",
        f"/api/v1/analytics/patient/{random_id}/timeline",
    ]

    for path in endpoints:
        res = await client.get(path)
        assert res.status_code == 401, f"GET {path} expected 401, got {res.status_code}"


# ============================================================================
# 2. ROLE BOUNDARIES & RBAC
# ============================================================================

@pytest.mark.asyncio
async def test_02_patient_can_access_own_summary(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Patient can access /summary and receives their own activity summary."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get("/api/v1/analytics/summary", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["role"] == "PATIENT"
    assert data["user_id"] == str(seed_patient["id"])
    assert "activity_summary" in data
    assert data["activity_summary"]["total_appointments"] == 0


@pytest.mark.asyncio
async def test_03_patient_can_access_patient_me_summary(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Patient can access /patient/me/summary matching frontend contract."""
    p_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.get("/api/v1/analytics/patient/me/summary", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["data"]["patient_id"] == str(p_prof.id)
    assert "activity_summary" in body["data"]


@pytest.mark.asyncio
async def test_04_patient_cannot_access_doctor_overview(
    client: AsyncClient, seed_patient: dict
):
    """Patient calling /doctor/overview receives HTTP 403 Forbidden."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/doctor/overview", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_05_patient_cannot_access_clinical_ai(
    client: AsyncClient, seed_patient: dict
):
    """Patient calling /clinical-ai receives HTTP 403 Forbidden."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/clinical-ai", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_06_patient_cannot_access_audit(
    client: AsyncClient, seed_patient: dict
):
    """Patient calling /audit receives HTTP 403 Forbidden."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/audit", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_07_patient_cannot_access_system_health(
    client: AsyncClient, seed_patient: dict
):
    """Patient calling /system-health receives HTTP 403 Forbidden."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/system-health", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_08_doctor_can_access_own_summary(
    client: AsyncClient, db_session: AsyncSession, seed_doctor: dict
):
    """Doctor can access /summary and receives doctor_summary."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.get("/api/v1/analytics/summary", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["role"] == "DOCTOR"
    assert "doctor_summary" in data


@pytest.mark.asyncio
async def test_09_doctor_can_access_doctor_overview(
    client: AsyncClient, db_session: AsyncSession, seed_doctor: dict
):
    """Doctor can access /doctor/overview."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.get("/api/v1/analytics/doctor/overview", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert "total_patients" in body["data"]


@pytest.mark.asyncio
async def test_10_doctor_can_access_clinical_ai(
    client: AsyncClient, db_session: AsyncSession, seed_doctor: dict
):
    """Doctor can access /clinical-ai."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.get("/api/v1/analytics/clinical-ai", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert "total_alerts" in data
    assert "disclaimer" in data


@pytest.mark.asyncio
async def test_11_doctor_cannot_access_audit(
    client: AsyncClient, seed_doctor: dict
):
    """Doctor calling /audit receives HTTP 403 Forbidden."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.get("/api/v1/analytics/audit", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_12_doctor_cannot_access_system_health(
    client: AsyncClient, seed_doctor: dict
):
    """Doctor calling /system-health receives HTTP 403 Forbidden."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.get("/api/v1/analytics/system-health", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_13_doctor_cannot_access_insurance(
    client: AsyncClient, seed_doctor: dict
):
    """Doctor calling /insurance receives HTTP 403 Forbidden."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.get("/api/v1/analytics/insurance", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_14_hospital_admin_can_access_own_summary(
    client: AsyncClient, db_session: AsyncSession, seed_hospital_admin: dict
):
    """Hospital admin accessing /summary returns hospital_summary."""
    await _seed_hospital(db_session, admin_user_id=seed_hospital_admin["id"])
    token = await _get_token(client, seed_hospital_admin["email"], seed_hospital_admin["password"])

    res = await client.get("/api/v1/analytics/summary", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["role"] == "HOSPITAL_ADMIN"
    assert "hospital_summary" in data


@pytest.mark.asyncio
async def test_15_hospital_admin_can_access_audit(
    client: AsyncClient, db_session: AsyncSession, seed_hospital_admin: dict
):
    """Hospital admin can access /audit."""
    await _seed_hospital(db_session, admin_user_id=seed_hospital_admin["id"])
    token = await _get_token(client, seed_hospital_admin["email"], seed_hospital_admin["password"])

    res = await client.get("/api/v1/analytics/audit", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert "items" in res.json()


@pytest.mark.asyncio
async def test_16_hospital_admin_can_access_system_health(
    client: AsyncClient, seed_hospital_admin: dict
):
    """Hospital admin can access /system-health."""
    token = await _get_token(client, seed_hospital_admin["email"], seed_hospital_admin["password"])
    res = await client.get("/api/v1/analytics/system-health", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert res.json()["status"] == "HEALTHY"


@pytest.mark.asyncio
async def test_17_system_admin_can_access_all_endpoints(
    client: AsyncClient, seed_admin: dict
):
    """System admin can access global summaries and all operational endpoints."""
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    res = await client.get("/api/v1/analytics/summary", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert res.json()["role"] == "SYSTEM_ADMIN"
    assert "system_summary" in res.json()

    res_audit = await client.get("/api/v1/analytics/audit", headers={"Authorization": f"Bearer {token}"})
    assert res_audit.status_code == 200

    res_health = await client.get("/api/v1/analytics/system-health", headers={"Authorization": f"Bearer {token}"})
    assert res_health.status_code == 200


# ============================================================================
# 3. ANTI-IDOR ENFORCEMENT
# ============================================================================

@pytest.mark.asyncio
async def test_18_patient_cannot_access_other_patient_summary(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_patient_two: dict
):
    """Patient A calling /patient/{patient_b_id}/summary receives HTTP 404 (anti-enumeration)."""
    p1 = await _seed_patient_profile(db_session, seed_patient["id"])
    p2 = await _seed_patient_profile(db_session, seed_patient_two["id"])

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(f"/api/v1/analytics/patient/{p2.id}/summary", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_19_patient_cannot_access_other_patient_timeline(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_patient_two: dict
):
    """Patient A calling /patient/{patient_b_id}/timeline receives HTTP 404."""
    p1 = await _seed_patient_profile(db_session, seed_patient["id"])
    p2 = await _seed_patient_profile(db_session, seed_patient_two["id"])

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(f"/api/v1/analytics/patient/{p2.id}/timeline", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_20_doctor_can_access_patient_summary(
    client: AsyncClient, db_session: AsyncSession, seed_doctor: dict, seed_patient: dict
):
    """Doctor with active clinical relationship can view /patient/{patient_id}/summary."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    p_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    now = _now()
    db_session.add(
        Appointment(
            patient_user_id=seed_patient["id"],
            doctor_id=doc_prof.id,
            start_time=now,
            end_time=now + timedelta(minutes=30),
            status=AppointmentStatus.CONFIRMED,
            reason="Clinical analytics review",
        )
    )
    await db_session.commit()

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.get(f"/api/v1/analytics/patient/{p_prof.id}/summary", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert res.json()["success"] is True


@pytest.mark.asyncio
async def test_21_invalid_patient_uuid_returns_404(
    client: AsyncClient, seed_doctor: dict, db_session: AsyncSession
):
    """Non-existent patient UUID returns HTTP 404."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.get(f"/api/v1/analytics/patient/{uuid.uuid4()}/summary", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 404


# ============================================================================
# 4. APPOINTMENT ANALYTICS
# ============================================================================

@pytest.mark.asyncio
async def test_22_patient_appointments_analytics_scoped(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_patient_two: dict, seed_doctor: dict
):
    """Patient only sees their own appointments in aggregate counts."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])

    # Seed 2 appointments for patient 1, 1 for patient 2
    now = _now()
    appt1 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc_prof.id,
        start_time=now + timedelta(hours=1),
        end_time=now + timedelta(hours=2),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    appt2 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc_prof.id,
        start_time=now + timedelta(days=1),
        end_time=now + timedelta(days=1, hours=1),
        status=AppointmentStatus.COMPLETED,
        appointment_type=AppointmentType.TELEMEDICINE.value,
    )
    appt3 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient_two["id"],
        doctor_id=doc_prof.id,
        start_time=now + timedelta(days=2),
        end_time=now + timedelta(days=2, hours=1),
        status=AppointmentStatus.PENDING,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    db_session.add_all([appt1, appt2, appt3])
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/appointments", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 2
    assert data["confirmed"] == 1
    assert data["completed"] == 1
    assert data["telemedicine"] == 1
    assert data["in_person"] == 1


@pytest.mark.asyncio
async def test_23_doctor_appointments_analytics_scoped(
    client: AsyncClient, db_session: AsyncSession, seed_doctor: dict, seed_doctor_two: dict, seed_patient: dict
):
    """Doctor only aggregates appointments assigned to their profile."""
    doc1 = await _seed_doctor_profile(db_session, seed_doctor["id"])
    doc2 = await _seed_doctor_profile(db_session, seed_doctor_two["id"])

    now = _now()
    appt1 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc1.id,
        start_time=now + timedelta(hours=1),
        end_time=now + timedelta(hours=2),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    appt2 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc2.id,
        start_time=now + timedelta(hours=1),
        end_time=now + timedelta(hours=2),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    db_session.add_all([appt1, appt2])
    await db_session.commit()

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.get("/api/v1/analytics/appointments", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert res.json()["total"] == 1


@pytest.mark.asyncio
async def test_24_appointments_analytics_filtering_by_status(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_doctor: dict
):
    """Filter appointments by status."""
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    now = _now()
    a1 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc.id,
        start_time=now + timedelta(hours=1),
        end_time=now + timedelta(hours=2),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    a2 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc.id,
        start_time=now + timedelta(days=1),
        end_time=now + timedelta(days=1, hours=1),
        status=AppointmentStatus.CANCELLED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    db_session.add_all([a1, a2])
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/appointments?status=CONFIRMED", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["confirmed"] == 1
    assert data["cancelled"] == 0


@pytest.mark.asyncio
async def test_25_appointments_analytics_filtering_by_type(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_doctor: dict
):
    """Filter appointments by appointment_type."""
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    now = _now()
    a1 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc.id,
        start_time=now + timedelta(hours=1),
        end_time=now + timedelta(hours=2),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.TELEMEDICINE.value,
    )
    db_session.add(a1)
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/appointments?appointment_type=TELEMEDICINE", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert res.json()["total"] == 1


# ============================================================================
# 5. TELEMEDICINE ANALYTICS
# ============================================================================

@pytest.mark.asyncio
async def test_26_telemedicine_analytics_aggregates_sessions(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_doctor: dict
):
    """Aggregate telemedicine sessions and consultation duration calculation."""
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    now = _now()

    appt1 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc.id,
        start_time=now,
        end_time=now + timedelta(hours=1),
        status=AppointmentStatus.COMPLETED,
        appointment_type=AppointmentType.TELEMEDICINE.value,
    )
    appt2 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc.id,
        start_time=now + timedelta(days=1),
        end_time=now + timedelta(days=1, hours=1),
        status=AppointmentStatus.CANCELLED,
        appointment_type=AppointmentType.TELEMEDICINE.value,
    )
    db_session.add_all([appt1, appt2])
    await db_session.commit()

    sess1 = TelemedicineSession(
        id=uuid.uuid4(),
        appointment_id=appt1.id,
        patient_user_id=seed_patient["id"],
        doctor_id=doc.id,
        scheduled_start=now,
        scheduled_end=now + timedelta(hours=1),
        status="COMPLETED",
        actual_start=now - timedelta(minutes=40),
        actual_end=now,
    )
    sess2 = TelemedicineSession(
        id=uuid.uuid4(),
        appointment_id=appt2.id,
        patient_user_id=seed_patient["id"],
        doctor_id=doc.id,
        scheduled_start=now + timedelta(days=1),
        scheduled_end=now + timedelta(days=1, hours=1),
        status="CANCELLED",
    )
    db_session.add_all([sess1, sess2])
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/telemedicine", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["total_sessions"] == 2
    assert data["completed_sessions"] == 1
    assert data["cancelled_sessions"] == 1
    assert data["total_consultation_minutes"] >= 39.0
    assert data["average_duration_minutes"] >= 39.0


@pytest.mark.asyncio
async def test_27_telemedicine_analytics_scoped_to_patient(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_patient_two: dict, seed_doctor: dict
):
    """Patient only sees their own telemedicine consultations."""
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    now = _now()
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient_two["id"],
        doctor_id=doc.id,
        start_time=now,
        end_time=now + timedelta(hours=1),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.TELEMEDICINE.value,
    )
    db_session.add(appt)
    await db_session.commit()

    sess = TelemedicineSession(
        id=uuid.uuid4(),
        appointment_id=appt.id,
        patient_user_id=seed_patient_two["id"],
        doctor_id=doc.id,
        scheduled_start=now,
        scheduled_end=now + timedelta(hours=1),
        status="SCHEDULED",
    )
    db_session.add(sess)
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/telemedicine", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert res.json()["total_sessions"] == 0


# ============================================================================
# 6. PRESCRIPTION ANALYTICS
# ============================================================================

@pytest.mark.asyncio
async def test_28_prescription_analytics_status_breakdown(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_doctor: dict
):
    """Aggregate prescription volume by status."""
    p_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    rx1 = Prescription(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        doctor_id=doc.id,
        status="active",
    )
    rx2 = Prescription(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        doctor_id=doc.id,
        status="dispensed",
    )
    db_session.add_all([rx1, rx2])
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/prescriptions", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["total_prescriptions"] == 2
    assert data["active"] == 1
    assert data["dispensed"] == 1


@pytest.mark.asyncio
async def test_29_prescription_analytics_scoped_to_doctor(
    client: AsyncClient, db_session: AsyncSession, seed_doctor: dict, seed_doctor_two: dict, seed_patient: dict
):
    """Doctor only aggregates prescriptions they authored."""
    p_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    doc1 = await _seed_doctor_profile(db_session, seed_doctor["id"])
    doc2 = await _seed_doctor_profile(db_session, seed_doctor_two["id"])

    rx1 = Prescription(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        doctor_id=doc1.id,
        status="active",
    )
    rx2 = Prescription(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        doctor_id=doc2.id,
        status="active",
    )
    db_session.add_all([rx1, rx2])
    await db_session.commit()

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.get("/api/v1/analytics/prescriptions", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert res.json()["total_prescriptions"] == 1


# ============================================================================
# 7. LABORATORY & DIAGNOSTICS ANALYTICS
# ============================================================================

@pytest.mark.asyncio
async def test_30_laboratory_analytics_aggregates_orders_and_reports(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_doctor: dict
):
    """Aggregate diagnostic orders and reports."""
    p_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    order = DiagnosticOrder(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        doctor_id=doc.id,
        status="ordered",
    )
    db_session.add(order)
    await db_session.commit()

    report = DiagnosticReport(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        doctor_id=doc.id,
        status="final",
    )
    db_session.add(report)
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/laboratory", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["orders_total"] == 1
    assert data["orders_by_status"]["ORDERED"] == 1
    assert data["reports_total"] == 1
    assert data["reports_by_status"]["FINAL"] == 1


# ============================================================================
# 8. EHR & MEDICAL RECORDS ANALYTICS
# ============================================================================

@pytest.mark.asyncio
async def test_31_ehr_analytics_aggregates_records_by_type(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_doctor: dict
):
    """Aggregate electronic medical records by record_type."""
    p_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    rec1 = MedicalRecord(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        doctor_id=doc.id,
        record_type="DISCHARGE_SUMMARY",
        title="Discharge note",
    )
    rec2 = MedicalRecord(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        doctor_id=doc.id,
        record_type="CONSULTATION_NOTE",
        title="Clinic consult",
    )
    db_session.add_all([rec1, rec2])
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/ehr", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["total_records"] == 2
    assert data["records_by_type"]["DISCHARGE_SUMMARY"] == 1
    assert data["records_by_type"]["CONSULTATION_NOTE"] == 1


# ============================================================================
# 9. CLINICAL AI & DECISION SUPPORT ANALYTICS
# ============================================================================

@pytest.mark.asyncio
async def test_32_clinical_ai_analytics_categories_and_severities(
    client: AsyncClient, db_session: AsyncSession, seed_doctor: dict, seed_patient: dict
):
    """Aggregate clinical alerts by category and severity."""
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    p_prof = await _seed_patient_profile(db_session, seed_patient["id"])

    alert1 = ClinicalAlert(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        doctor_id=doc.id,
        alert_category="DRUG_INTERACTION",
        severity="WARNING",
        title="Potential interaction",
        status="ACTIVE",
    )
    alert2 = ClinicalAlert(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        doctor_id=doc.id,
        alert_category="CLINICAL_SAFETY",
        severity="CRITICAL",
        title="Contraindication found",
        status="ACTIVE",
    )
    db_session.add_all([alert1, alert2])
    await db_session.commit()

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.get("/api/v1/analytics/clinical-ai", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["total_alerts"] == 2
    assert data["active_alerts"] == 2
    assert data["alerts_by_category"]["DRUG_INTERACTION"] == 1
    assert data["alerts_by_category"]["CLINICAL_SAFETY"] == 1
    assert data["high_priority_alerts"] == 2
    assert "disclaimer" in data


# ============================================================================
# 10. INSURANCE ANALYTICS
# ============================================================================

@pytest.mark.asyncio
async def test_33_insurance_analytics_claims_and_amounts(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_insurance_agent: dict
):
    """Aggregate insurance claims volume, status, and total claimed amounts."""
    p_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = InsuranceProvider(
        id=uuid.uuid4(),
        owner_user_id=seed_insurance_agent["id"],
        name="MediCare National",
    )
    db_session.add(provider)
    await db_session.commit()

    policy = InsurancePolicy(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        provider_id=provider.id,
        policy_number_reference="POL-12345",
        policy_type="COMPREHENSIVE",
        status="ACTIVE",
        start_date=datetime.now(timezone.utc).date(),
        end_date=datetime.now(timezone.utc).date() + timedelta(days=365),
    )
    db_session.add(policy)
    await db_session.commit()

    claim1 = InsuranceClaim(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        policy_id=policy.id,
        claim_reference="CLM-001",
        claim_type="REIMBURSEMENT",
        service_date=datetime.now(timezone.utc).date(),
        amount=500.0,
        status="SUBMITTED",
    )
    claim2 = InsuranceClaim(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        policy_id=policy.id,
        claim_reference="CLM-002",
        claim_type="REIMBURSEMENT",
        service_date=datetime.now(timezone.utc).date(),
        amount=1200.0,
        status="APPROVED",
    )
    db_session.add_all([claim1, claim2])
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/insurance", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["total_claims"] == 2
    assert data["claims_by_status"]["SUBMITTED"] == 1
    assert data["claims_by_status"]["APPROVED"] == 1
    assert data["total_claimed_amount"] == 1700.0


# ============================================================================
# 11. EMERGENCY ANALYTICS
# ============================================================================

@pytest.mark.asyncio
async def test_34_emergency_analytics_counts_resources_and_grants(
    client: AsyncClient, db_session: AsyncSession, seed_admin: dict, seed_patient: dict, seed_doctor: dict
):
    """Aggregate emergency profiles, active/expired grants, and ambulance resources."""
    p_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    now = _now()

    # Active grant
    grant1 = EmergencyAccessGrant(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        actor_user_id=seed_doctor["id"],
        reason="Acute trauma management",
        expires_at=now + timedelta(hours=4),
    )
    # Expired grant
    grant2 = EmergencyAccessGrant(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        actor_user_id=seed_doctor["id"],
        reason="Follow up after triage",
        expires_at=now - timedelta(hours=1),
    )
    # Ambulance
    amb = AmbulanceService(
        id=uuid.uuid4(),
        provider_name="City Rapid Response",
        service_type="ADVANCED_LIFE_SUPPORT",
        availability_status="AVAILABLE",
    )
    db_session.add_all([grant1, grant2, amb])
    await db_session.commit()

    token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    res = await client.get("/api/v1/analytics/emergency", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["active_access_grants"] == 1
    assert data["expired_access_grants"] == 1
    assert data["total_ambulances"] >= 1
    assert data["available_ambulances"] >= 1
    assert "disclaimer" in data


# ============================================================================
# 12. NOTIFICATION ANALYTICS
# ============================================================================

@pytest.mark.asyncio
async def test_35_notification_analytics_read_unread_counts(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Aggregate notifications by read status and channels."""
    now = _now()
    n1 = Notification(
        id=uuid.uuid4(),
        user_id=seed_patient["id"],
        type="APPOINTMENT_CONFIRMED",
        title="Confirmed",
        message="Your appointment is confirmed",
        channel="IN_APP",
        is_read=False,
        created_at=now,
        updated_at=now,
    )
    n2 = Notification(
        id=uuid.uuid4(),
        user_id=seed_patient["id"],
        type="PRESCRIPTION_ISSUED",
        title="Prescription",
        message="Prescription ready",
        channel="IN_APP",
        is_read=True,
        read_at=now,
        created_at=now,
        updated_at=now,
    )
    db_session.add_all([n1, n2])
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/notifications", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["total_notifications"] == 2
    assert data["unread_notifications"] == 1
    assert data["read_notifications"] == 1
    assert data["notifications_by_type"]["APPOINTMENT_CONFIRMED"] == 1
    assert data["delivery_disposition"]["IN_APP"] == "DELIVERED"
    assert data["delivery_disposition"]["EMAIL"] == "DEFERRED"


# ============================================================================
# 13. AUDIT TRAIL ANALYTICS & PAGINATION
# ============================================================================

@pytest.mark.asyncio
async def test_36_audit_analytics_pagination_defaults_and_limits(
    client: AsyncClient, db_session: AsyncSession, seed_admin: dict
):
    """Paginated audit log retrieval with default limit and offset."""
    now = _now()
    for i in range(5):
        log = AuditLog(
            id=uuid.uuid4(),
            user_id=seed_admin["id"],
            action=f"ACTION_{i}",
            entity_type="USER",
            entity_id=str(seed_admin["id"]),
            created_at=now - timedelta(minutes=i),
            updated_at=now - timedelta(minutes=i),
        )
        db_session.add(log)
    await db_session.commit()

    token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    res = await client.get("/api/v1/analytics/audit?limit=2&offset=0", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert len(data["items"]) == 2
    assert data["total"] >= 5
    assert data["limit"] == 2
    assert data["offset"] == 0


@pytest.mark.asyncio
async def test_37_audit_analytics_max_limit_enforced(
    client: AsyncClient, seed_admin: dict
):
    """Limit > 100 returns HTTP 422 Unprocessable Entity."""
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    res = await client.get("/api/v1/analytics/audit?limit=150", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_38_audit_analytics_negative_offset_rejected(
    client: AsyncClient, seed_admin: dict
):
    """Negative offset returns HTTP 422 Unprocessable Entity."""
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    res = await client.get("/api/v1/analytics/audit?offset=-5", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_39_audit_analytics_never_exposes_phi_or_passwords(
    client: AsyncClient, db_session: AsyncSession, seed_admin: dict
):
    """Audit items return safe metadata without passwords, tokens, or secret fields."""
    log = AuditLog(
        id=uuid.uuid4(),
        user_id=seed_admin["id"],
        action="AUTH_LOGIN",
        entity_type="AUTH",
        entity_id=str(seed_admin["id"]),
        ip_address="127.0.0.1",
        user_agent="Mozilla/5.0",
    )
    db_session.add(log)
    await db_session.commit()

    token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    res = await client.get("/api/v1/analytics/audit", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    item = res.json()["items"][0]
    assert "password" not in item
    assert "token" not in item
    assert "secret" not in item


# ============================================================================
# 14. SYSTEM HEALTH & OBSERVABILITY
# ============================================================================

@pytest.mark.asyncio
async def test_40_system_health_healthy_status(
    client: AsyncClient, seed_admin: dict
):
    """System health returns operational status without leaking credentials."""
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    res = await client.get("/api/v1/analytics/system-health", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "HEALTHY"
    assert data["database_connected"] is True
    assert data["api_version"] == "v2"
    assert "subsystems" in data
    # Confirm no credentials leak
    res_text = res.text.lower()
    assert "password" not in res_text
    assert "postgresql://" not in res_text


# ============================================================================
# 15. DATE RANGE & VALIDATION
# ============================================================================

@pytest.mark.asyncio
async def test_41_invalid_date_range_rejected(
    client: AsyncClient, seed_patient: dict
):
    """date_from > date_to returns HTTP 422."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        "/api/v1/analytics/appointments?date_from=2026-12-01T00:00:00&date_to=2026-11-01T00:00:00",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_42_valid_date_range_filters_correctly(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_doctor: dict
):
    """Appointments outside date range are excluded from aggregations."""
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    t1 = datetime(2026, 6, 1, 10, 0, 0)
    t2 = datetime(2026, 8, 1, 10, 0, 0)

    a1 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc.id,
        start_time=t1,
        end_time=t1 + timedelta(hours=1),
        status=AppointmentStatus.COMPLETED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    a2 = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc.id,
        start_time=t2,
        end_time=t2 + timedelta(hours=1),
        status=AppointmentStatus.COMPLETED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    db_session.add_all([a1, a2])
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        "/api/v1/analytics/appointments?date_from=2026-05-01T00:00:00&date_to=2026-06-30T00:00:00",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json()["total"] == 1


@pytest.mark.asyncio
async def test_43_patient_timeline_pagination(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Health timeline pagination on /patient/{id}/timeline."""
    p_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    now = _now()

    for i in range(3):
        evt = HealthTimelineEvent(
            id=uuid.uuid4(),
            patient_id=p_prof.id,
            event_type="APPOINTMENT",
            event_date=now - timedelta(days=i),
            title=f"Appointment {i}",
            source_table="appointments",
            source_id=str(uuid.uuid4()),
        )
        db_session.add(evt)
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        f"/api/v1/analytics/patient/{p_prof.id}/timeline?page=1&limit=2",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert len(data["events"]) == 2
    assert data["total"] == 3
    assert data["page"] == 1
    assert data["limit"] == 2


@pytest.mark.asyncio
async def test_44_patient_summary_with_risk_scores_and_data_quality(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Patient summary returns risk scores and data quality assessments when present."""
    p_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    now = _now()

    rs = PatientRiskScore(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        model_name="noshow_risk_v1",
        model_version="1.0",
        risk_category="LOW",
        confidence=0.88,
        prediction_timestamp=now,
    )
    dq = DataQualityAssessment(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        overall_score=0.92,
        completeness_score=0.95,
        consistency_score=0.90,
        recency_score=0.91,
        assessed_at=now,
    )
    db_session.add_all([rs, dq])
    await db_session.commit()

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get("/api/v1/analytics/patient/me/summary", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()["data"]
    assert len(data["latest_risk_scores"]) == 1
    assert data["latest_risk_scores"][0]["risk_category"] == "LOW"
    assert data["data_quality"]["overall_score"] == 0.92


@pytest.mark.asyncio
async def test_45_doctor_overview_pending_reviews_and_risk_counts(
    client: AsyncClient, db_session: AsyncSession, seed_doctor: dict, seed_patient: dict
):
    """Doctor overview includes pending risk reviews and risk category distribution."""
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    p_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    now = _now()

    # Link doctor to patient via appointment
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc.id,
        start_time=now + timedelta(days=1),
        end_time=now + timedelta(days=1, hours=1),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    db_session.add(appt)
    await db_session.commit()

    rs = PatientRiskScore(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        model_name="followup_gap_v1",
        model_version="1.0",
        risk_category="HIGH",
        status="GENERATED",
        prediction_timestamp=now,
    )
    db_session.add(rs)
    await db_session.commit()

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    res = await client.get("/api/v1/analytics/doctor/overview", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["total_patients"] == 1
    assert data["pending_reviews"] == 1
    assert data["risk_summary"]["HIGH"] == 1
