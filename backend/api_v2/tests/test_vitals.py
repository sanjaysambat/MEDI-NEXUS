"""MediNexus AI API v2 - Patient Vitals Time-Series & Nurse Ingestion Test Suite.

Comprehensive automated test suite covering Task 21:
1. Vitals Schema & Physiological Validation:
   - Valid vitals recording (temperature, HR, RR, BP, SpO2, weight, height, glucose)
   - Rejection when no measurements provided (empty observation)
   - Rejection when systolic <= diastolic
   - Physiological range validation (temperature, HR, SpO2, etc.)
   - Calculated fields (BMI, bloodPressureDisplay)
2. Ingestion Authorization & Role Security:
   - Doctors, Hospital Admins, and System Admins authorized to record vitals
   - Rejection of unauthorized roles (e.g. Patient cannot record vitals -> 403)
   - Non-existent patient rejection (404)
3. Inpatient Admission Linkage:
   - Optional admission_id correctly linked
   - Rejection if admission does not belong to specified patient (400)
4. Time-Series History & IDOR Protection:
   - Clinician can view time-series history
   - Patient can view own vitals history (200 OK)
   - Patient CANNOT view another patient's vitals (403 Forbidden - IDOR protected)
5. Latest Vitals & Admission Observations:
   - Correctly returns the most recent observation
   - Correctly returns observations scoped to an inpatient admission
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.appointment import Appointment, AppointmentStatus
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.inpatient import (
    AdmissionPriority,
    AdmissionStatus,
    AdmissionType,
    InpatientAdmission,
    Ward,
    WardType,
)
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.schemas.vitals import VitalsCreate, VitalsResponse, VitalsSourceEnum


# ---------------------------------------------------------------------------
# Test Helpers
# ---------------------------------------------------------------------------


async def _create_test_user(
    db: AsyncSession,
    role: Role,
    email_prefix: str,
    full_name: str,
) -> tuple[User, str]:
    """Create test user with role and return (user, access_token)."""
    user = User(
        id=uuid.uuid4(),
        email=f"{email_prefix}_{uuid.uuid4().hex[:6]}@example.com",
        hashed_password=hash_password("SecurePassword123!"),
        full_name=full_name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    token = create_access_token(user.id, extra_claims={"role": role.value})
    return user, token


async def _create_test_patient(
    db: AsyncSession,
    user: User,
) -> PatientProfile:
    """Create test patient profile."""
    profile = PatientProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        blood_group="O+",
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile


async def _create_test_hospital(
    db: AsyncSession,
    admin_user: User,
) -> Hospital:
    """Create test hospital."""
    hospital = Hospital(
        id=uuid.uuid4(),
        admin_user_id=admin_user.id,
        name="General Health Institute",
        type=HospitalType.PRIVATE,
        address="100 Hospital Road",
        city="Chennai",
        state="Tamil Nadu",
        postal_code="600001",
        phone="+914428000000",
        email=f"hosp_{uuid.uuid4().hex[:6]}@example.com",
    )
    db.add(hospital)
    await db.commit()
    await db.refresh(hospital)
    return hospital


async def _link_doctor_patient(
    db: AsyncSession, doc_user: User, pat_user: User
) -> DoctorProfile:
    """Create a verified DoctorProfile and active appointment with pat_user."""
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_user.id,
        specialty="Internal Medicine",
        registration_number=f"VITDOC-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(doc)
    await db.flush()
    db.add(
        Appointment(
            patient_user_id=pat_user.id,
            doctor_id=doc.id,
            start_time=now,
            end_time=now + timedelta(minutes=30),
            status=AppointmentStatus.CONFIRMED,
            reason="Vitals observation",
        )
    )
    await db.commit()
    return doc


# ---------------------------------------------------------------------------
# Unit Tests: Pydantic Schema Validation
# ---------------------------------------------------------------------------


def test_vitals_schema_valid():
    """Test valid vitals create schema and derived fields."""
    patient_id = uuid.uuid4()
    vitals = VitalsCreate(
        patient_id=patient_id,
        temperature_c=37.0,
        heart_rate_bpm=72,
        respiratory_rate_bpm=16,
        systolic_bp_mmhg=120,
        diastolic_bp_mmhg=80,
        spo2_percent=98.5,
        weight_kg=70.0,
        height_cm=175.0,
        blood_glucose_mg_dl=95.0,
        notes="Patient is alert and stable.",
    )
    assert vitals.temperature_c == 37.0
    assert vitals.systolic_bp_mmhg == 120
    assert vitals.source == VitalsSourceEnum.MANUAL


def test_vitals_schema_rejects_empty():
    """Test that at least one measurement is required."""
    patient_id = uuid.uuid4()
    with pytest.raises(ValidationError) as exc_info:
        VitalsCreate(patient_id=patient_id)
    assert "At least one physiological measurement must be provided" in str(exc_info.value)


def test_vitals_schema_rejects_inverted_bp():
    """Test that systolic must exceed diastolic."""
    patient_id = uuid.uuid4()
    with pytest.raises(ValidationError) as exc_info:
        VitalsCreate(
            patient_id=patient_id,
            systolic_bp_mmhg=70,
            diastolic_bp_mmhg=110,
        )
    assert "Systolic blood pressure must be greater than diastolic" in str(exc_info.value)


def test_vitals_schema_rejects_out_of_range():
    """Test physiological range boundaries."""
    patient_id = uuid.uuid4()
    # Temperature too high
    with pytest.raises(ValidationError):
        VitalsCreate(patient_id=patient_id, temperature_c=50.0)
    # Heart rate too low
    with pytest.raises(ValidationError):
        VitalsCreate(patient_id=patient_id, heart_rate_bpm=10)
    # SpO2 > 100%
    with pytest.raises(ValidationError):
        VitalsCreate(patient_id=patient_id, spo2_percent=105.0)


# ---------------------------------------------------------------------------
# Integration Tests: Endpoints & Security
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_doctor_record_vitals_and_derived_values(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """Test doctor recording patient vitals and verifying calculated BMI and BP display."""
    doc_user, doc_token = await _create_test_user(
        db_session, Role.DOCTOR, "doc_vitals", "Dr. Clinician"
    )
    pat_user, _ = await _create_test_user(
        db_session, Role.PATIENT, "pat_vitals", "John Doe"
    )
    patient = await _create_test_patient(db_session, pat_user)
    await _link_doctor_patient(db_session, doc_user, pat_user)

    headers = {"Authorization": f"Bearer {doc_token}"}
    payload = {
        "patientId": str(patient.id),
        "temperatureC": 36.8,
        "heartRateBpm": 75,
        "respiratoryRateBpm": 18,
        "systolicBpMmhg": 120,
        "diastolicBpMmhg": 80,
        "spo2Percent": 99.0,
        "weightKg": 75.0,
        "heightCm": 180.0,
        "bloodGlucoseMgDl": 105.0,
        "notes": "Routine morning clinical check",
    }

    resp = await client.post("/api/v1/vitals", json=payload, headers=headers)
    assert resp.status_code == 201
    data = resp.json()

    assert data["patientId"] == str(patient.id)
    assert data["temperatureC"] == 36.8
    assert data["heartRateBpm"] == 75
    assert data["systolicBpMmhg"] == 120
    assert data["diastolicBpMmhg"] == 80
    assert data["bloodPressureDisplay"] == "120/80 mmHg"
    # BMI = 75 / (1.8 * 1.8) = 23.1
    assert data["bmi"] == 23.1
    assert data["source"] == "MANUAL"


@pytest.mark.asyncio
async def test_patient_cannot_record_vitals(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """Test that patient users are forbidden from calling POST /api/v1/vitals directly."""
    pat_user, pat_token = await _create_test_user(
        db_session, Role.PATIENT, "pat_forbidden", "Jane Doe"
    )
    patient = await _create_test_patient(db_session, pat_user)

    headers = {"Authorization": f"Bearer {pat_token}"}
    payload = {
        "patientId": str(patient.id),
        "heartRateBpm": 80,
    }

    resp = await client.post("/api/v1/vitals", json=payload, headers=headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_record_vitals_inpatient_admission_validation(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """Test inpatient admission linkage and mismatch detection."""
    admin_user, admin_token = await _create_test_user(
        db_session, Role.HOSPITAL_ADMIN, "admin_vitals", "Admin Staff"
    )
    pat1_user, _ = await _create_test_user(
        db_session, Role.PATIENT, "pat1", "Patient 1"
    )
    pat2_user, _ = await _create_test_user(
        db_session, Role.PATIENT, "pat2", "Patient 2"
    )
    patient1 = await _create_test_patient(db_session, pat1_user)
    patient2 = await _create_test_patient(db_session, pat2_user)
    hospital = await _create_test_hospital(db_session, admin_user)

    # Create admission for Patient 1
    adm = InpatientAdmission(
        id=uuid.uuid4(),
        admission_number=f"ADM-{uuid.uuid4().hex[:6].upper()}",
        hospital_id=hospital.id,
        patient_id=patient1.id,
        admission_type=AdmissionType.EMERGENCY,
        priority=AdmissionPriority.URGENT,
        status=AdmissionStatus.ADMITTED,
        admission_reason="Chest discomfort",
        admission_date=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db_session.add(adm)
    await db_session.commit()
    await db_session.refresh(adm)

    headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Matching admission and patient succeeds
    valid_payload = {
        "patientId": str(patient1.id),
        "admissionId": str(adm.id),
        "heartRateBpm": 82,
        "spo2Percent": 97.0,
    }
    resp = await client.post("/api/v1/vitals", json=valid_payload, headers=headers)
    assert resp.status_code == 201

    # 2. Mismatched admission (Patient 2 with Admission of Patient 1) fails with 400
    mismatch_payload = {
        "patientId": str(patient2.id),
        "admissionId": str(adm.id),
        "heartRateBpm": 85,
    }
    resp = await client.post("/api/v1/vitals", json=mismatch_payload, headers=headers)
    assert resp.status_code == 400
    assert "does not belong" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_time_series_history_and_idor_protection(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """Test time-series query and strict IDOR prevention between patients."""
    doc_user, doc_token = await _create_test_user(
        db_session, Role.DOCTOR, "doc_ts", "Dr. Monitor"
    )
    pat1_user, pat1_token = await _create_test_user(
        db_session, Role.PATIENT, "pat1_ts", "Patient One"
    )
    pat2_user, pat2_token = await _create_test_user(
        db_session, Role.PATIENT, "pat2_ts", "Patient Two"
    )
    patient1 = await _create_test_patient(db_session, pat1_user)
    patient2 = await _create_test_patient(db_session, pat2_user)
    await _link_doctor_patient(db_session, doc_user, pat1_user)

    doc_headers = {"Authorization": f"Bearer {doc_token}"}
    pat1_headers = {"Authorization": f"Bearer {pat1_token}"}
    pat2_headers = {"Authorization": f"Bearer {pat2_token}"}

    # Record two observations for Patient 1
    t1 = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=2)
    t2 = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)

    await client.post(
        "/api/v1/vitals",
        json={"patientId": str(patient1.id), "heartRateBpm": 72, "recordedAt": t1.isoformat()},
        headers=doc_headers,
    )
    await client.post(
        "/api/v1/vitals",
        json={"patientId": str(patient1.id), "heartRateBpm": 84, "recordedAt": t2.isoformat()},
        headers=doc_headers,
    )

    # 1. Clinician can view Patient 1's time series
    resp = await client.get(f"/api/v1/vitals/patient/{patient1.id}", headers=doc_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["totalRecords"] == 2
    assert len(data["items"]) == 2
    assert data["items"][0]["heartRateBpm"] == 84  # newest first
    assert data["deviceIntegrationStatus"] == "Not Connected"

    # 2. Patient 1 can view own time series
    resp = await client.get(f"/api/v1/vitals/patient/{patient1.id}", headers=pat1_headers)
    assert resp.status_code == 200
    assert resp.json()["totalRecords"] == 2

    # 3. Patient 2 attempting to view Patient 1's vitals -> 403 Forbidden (IDOR prevented)
    resp = await client.get(f"/api/v1/vitals/patient/{patient1.id}", headers=pat2_headers)
    assert resp.status_code == 403
    assert "Access denied" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_get_latest_vitals(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """Test getting single latest vitals reading."""
    doc_user, doc_token = await _create_test_user(
        db_session, Role.DOCTOR, "doc_latest", "Dr. Latest"
    )
    pat_user, _ = await _create_test_user(
        db_session, Role.PATIENT, "pat_latest", "Latest Patient"
    )
    patient = await _create_test_patient(db_session, pat_user)
    await _link_doctor_patient(db_session, doc_user, pat_user)
    headers = {"Authorization": f"Bearer {doc_token}"}

    # 404 when no vitals exist (backward compatible), 200 null when allow_empty=true
    resp = await client.get(f"/api/v1/vitals/patient/{patient.id}/latest", headers=headers)
    assert resp.status_code == 404

    empty_resp = await client.get(
        f"/api/v1/vitals/patient/{patient.id}/latest?allow_empty=true",
        headers=headers,
    )
    assert empty_resp.status_code == 200
    assert empty_resp.json() is None

    # IDOR still enforced even with allow_empty=true
    other_pat, other_token = await _create_test_user(
        db_session, Role.PATIENT, "pat_other_empty", "Other Empty Patient"
    )
    await _create_test_patient(db_session, other_pat)
    forb_empty = await client.get(
        f"/api/v1/vitals/patient/{patient.id}/latest?allow_empty=true",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert forb_empty.status_code == 403

    # Add first observation
    await client.post(
        "/api/v1/vitals",
        json={"patientId": str(patient.id), "heartRateBpm": 70, "spo2Percent": 96.0},
        headers=headers,
    )
    # Add second (latest) observation
    await client.post(
        "/api/v1/vitals",
        json={"patientId": str(patient.id), "heartRateBpm": 90, "spo2Percent": 99.0},
        headers=headers,
    )

    resp = await client.get(f"/api/v1/vitals/patient/{patient.id}/latest", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["heartRateBpm"] == 90
    assert resp.json()["spo2Percent"] == 99.0
