"""MediNexus AI API v2 - Clinical AI & Decision Support Tests.

Comprehensive test suite verifying:
- Clinician-supervised decision support and clinical safety boundaries
- Patient, Doctor, and Admin role-based access control with doctor-patient clinical relationship
- Strict IDOR prevention across Patient and Doctor profiles
- Deterministic drug-allergy contraindication checks
- Deterministic duplicate active therapy checks
- Pairwise drug-drug interaction screening with explicit deferred-data handling
- Emergency red-flag detection and emergency escalation alerts
- Pediatric and geriatric age precaution rules
- Persistent clinical alert storage and retrieval from analytics_alerts
- Mass-assignment protection, audit logging, and PHI privacy
"""

from datetime import date, datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token
from app.models.appointment import Appointment, AppointmentStatus
from app.models.audit import AuditLog
from app.models.clinical_alert import ClinicalAlert
from app.models.consent import Consent
from app.models.diagnostic_report import MedicalRecord, MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.emergency import EmergencyPatientInfo
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine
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


async def _seed_patient_profile(
    db_session: AsyncSession,
    user_id: uuid.UUID,
    dob: date | None = None,
    emergency_notes: str | None = None,
) -> PatientProfile:
    """Helper to seed a patient profile."""
    profile = PatientProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        blood_group="B+",
        date_of_birth=dob or date(1985, 6, 15),
        city="Star City",
        emergency_notes=emergency_notes or "Documented penicillin allergy",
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
        specialty="General Medicine",
        registration_number=f"DOC-REG-{uuid.uuid4().hex[:6]}",
        experience_years=10,
        consultation_fee=120.0,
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
    """Helper to seed a consultation appointment."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=doctor_profile_id,
        patient_user_id=patient_user_id,
        start_time=now - timedelta(days=1),
        end_time=now - timedelta(days=1) + timedelta(minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type="in_person",
        reason="Clinical Checkup",
    )
    db_session.add(appt)
    await db_session.commit()
    await db_session.refresh(appt)
    return appt


async def _seed_active_prescription(
    db_session: AsyncSession,
    patient_id: uuid.UUID,
    doctor_id: uuid.UUID,
    medicine_name: str = "Lisinopril 10mg",
) -> tuple[Prescription, Medicine]:
    """Helper to seed an active prescription with medication."""
    med = Medicine(
        id=uuid.uuid4(),
        name=medicine_name,
        generic_name=medicine_name.split()[0].lower(),
        prescription_required=True,
    )
    db_session.add(med)
    await db_session.flush()

    rx = Prescription(
        id=uuid.uuid4(),
        patient_id=patient_id,
        doctor_id=doctor_id,
        status="active",
        issued_at=datetime.now(timezone.utc),
    )
    db_session.add(rx)
    await db_session.flush()

    item = PrescriptionItem(
        id=uuid.uuid4(),
        prescription_id=rx.id,
        medicine_id=med.id,
        dosage="10mg",
        frequency="Once daily",
    )
    db_session.add(item)
    await db_session.commit()
    return rx, med


# ---------------------------------------------------------------------------
# 1. AUTHENTICATION & ACCESS CONTROL TESTS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_clinical_ai_endpoints_unauthenticated(client: AsyncClient):
    """All Clinical AI endpoints reject unauthenticated requests with 401."""
    dummy_id = str(uuid.uuid4())
    resp1 = await client.post("/api/v1/clinical-ai/medication-check", json={"patient_id": dummy_id, "medications": ["Aspirin"]})
    assert resp1.status_code == 401

    resp2 = await client.post("/api/v1/clinical-ai/interaction-check", json={"medications": ["Warfarin", "Aspirin"]})
    assert resp2.status_code == 401

    resp3 = await client.post("/api/v1/clinical-ai/risk-check", json={"patient_id": dummy_id})
    assert resp3.status_code == 401

    resp4 = await client.get(f"/api/v1/clinical-ai/alerts/{dummy_id}")
    assert resp4.status_code == 401

    resp5 = await client.post("/api/v1/clinical-ai/decision-support", json={"patient_id": dummy_id})
    assert resp5.status_code == 401


@pytest.mark.asyncio
async def test_patient_can_request_own_decision_support(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Patient can request clinical decision support against their own profile."""
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.post(
        "/api/v1/clinical-ai/decision-support",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat_prof.id), "encounter_notes": "Mild seasonal allergies"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["patient_id"] == str(pat_prof.id)
    assert "disclaimer" in data
    assert "MediNexus AI Decision Support is a clinical advisory aid" in data["disclaimer"]


@pytest.mark.asyncio
async def test_patient_idor_protection_decision_support(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_patient_two: dict,
):
    """Patient cannot request decision support for another patient (403 Forbidden)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    pat2_prof = await _seed_patient_profile(db_session, seed_patient_two["id"])

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.post(
        "/api/v1/clinical-ai/decision-support",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat2_prof.id)},
    )
    assert resp.status_code == 403
    assert "only query clinical decision support for your own profile" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_doctor_with_appointment_authorized(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Doctor with consultation appointment is authorized to run decision support for patient."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/clinical-ai/decision-support",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat_prof.id), "proposed_medications": ["Amoxicillin 500mg"]},
    )
    assert resp.status_code == 200
    assert resp.json()["patient_id"] == str(pat_prof.id)


@pytest.mark.asyncio
async def test_doctor_with_active_consent_authorized(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Doctor with active patient consent is authorized even without appointment."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])

    consent = Consent(
        id=uuid.uuid4(),
        user_id=seed_patient["id"],
        patient_id=pat_prof.id,
        consent_type="medical_data_use",
        granted=True,
        source=f"doctor:{doc_prof.id}",
        granted_at=datetime.now(timezone.utc),
    )
    db_session.add(consent)
    await db_session.commit()

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/clinical-ai/decision-support",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat_prof.id)},
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_unauthorized_doctor_forbidden(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Doctor without appointment or active consent cannot query patient clinical AI (403)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/clinical-ai/decision-support",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat_prof.id)},
    )
    assert resp.status_code == 403
    assert "relationship or active consent" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_invalid_patient_id_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
):
    """Querying decision support with non-existent patient UUID returns 404."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    resp = await client.post(
        "/api/v1/clinical-ai/decision-support",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(uuid.uuid4())},
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# 2. MEDICATION SAFETY & ALLERGY SCREENING TESTS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_medication_check_allergy_contraindication(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Medication check triggers HIGH contraindication alert when drug matches patient allergy."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(
        db_session, seed_patient["id"], emergency_notes="Severe allergy to penicillin"
    )
    await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/clinical-ai/medication-check",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "patient_id": str(pat_prof.id),
            "medications": ["Amoxicillin 500mg Capsule"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["overall_safety_status"] == "CONTRAINDICATED"
    assert data["clinician_review_required"] is True
    assert len(data["allergy_alerts"]) >= 1
    alert = data["allergy_alerts"][0]
    assert alert["severity"] == "HIGH"
    assert alert["recommendation_type"] == "CONTRAINDICATION_WARNING"
    assert "conflicts with documented allergy" in alert["message"]


@pytest.mark.asyncio
async def test_medication_check_safe_medication(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Medication check returns SAFE when proposed drug has no allergy or duplicate conflict."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(
        db_session, seed_patient["id"], emergency_notes="Allergic to sulfa only"
    )
    await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/clinical-ai/medication-check",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "patient_id": str(pat_prof.id),
            "medications": ["Paracetamol 500mg"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["overall_safety_status"] == "SAFE"
    assert data["clinician_review_required"] is False
    assert len(data["allergy_alerts"]) == 0


@pytest.mark.asyncio
async def test_medication_check_duplicate_active_therapy(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Medication check detects active duplicate therapy from current prescriptions."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])
    await _seed_active_prescription(db_session, pat_prof.id, doc_prof.id, medicine_name="Lisinopril 10mg")

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/clinical-ai/medication-check",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "patient_id": str(pat_prof.id),
            "medications": ["Lisinopril 20mg Tablet"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["duplicate_therapy_alerts"]) >= 1
    dup = data["duplicate_therapy_alerts"][0]
    assert dup["recommendation_type"] == "DUPLICATE_THERAPY"
    assert data["clinician_review_required"] is True


@pytest.mark.asyncio
async def test_medication_check_emergency_patient_info_table_allergies(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Allergies stored in emergency_patient_info table are recognized and evaluated."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"], emergency_notes="None")
    await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])

    # Seed emergency_patient_info row
    info = EmergencyPatientInfo(
        id=uuid.uuid4(),
        patient_id=pat_prof.id,
        allergies="Aspirin, Ibuprofen, NSAID hypersensitivity",
    )
    db_session.add(info)
    await db_session.commit()

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/clinical-ai/medication-check",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "patient_id": str(pat_prof.id),
            "medications": ["Naproxen 500mg"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["overall_safety_status"] == "CONTRAINDICATED"
    assert any("nsaid" in a["message"].lower() or "aspirin" in a["message"].lower() for a in data["allergy_alerts"])


# ---------------------------------------------------------------------------
# 3. DRUG-DRUG INTERACTION SCREENING TESTS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_interaction_check_known_high_risk_pair(
    client: AsyncClient,
    seed_patient: dict,
):
    """Drug interaction screening identifies established high-risk combination (Warfarin + Aspirin)."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.post(
        "/api/v1/clinical-ai/interaction-check",
        headers={"Authorization": f"Bearer {token}"},
        json={"medications": ["Warfarin 5mg", "Aspirin 81mg"]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["has_critical_interaction"] is True
    assert len(data["interactions_found"]) >= 1
    interaction = data["interactions_found"][0]
    assert interaction["severity"] == "HIGH"
    assert "bleeding" in interaction["description"].lower()
    assert interaction["evidence_level"] == "ESTABLISHED"


@pytest.mark.asyncio
async def test_interaction_check_unknown_pair_deferred_data(
    client: AsyncClient,
    seed_patient: dict,
):
    """Unknown drug pairs are handled safely without fabricating rules and notice is returned."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.post(
        "/api/v1/clinical-ai/interaction-check",
        headers={"Authorization": f"Bearer {token}"},
        json={"medications": ["Vitamin C 500mg", "Biotin 1000mcg"]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["has_critical_interaction"] is False
    assert data["has_insufficient_data"] is True
    assert data["deferred_data_notice"] is not None
    assert "deferred" in data["deferred_data_notice"].lower()


@pytest.mark.asyncio
async def test_interaction_check_requires_minimum_two_medications(
    client: AsyncClient,
    seed_patient: dict,
):
    """Interaction check with less than 2 medications is rejected with 422."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.post(
        "/api/v1/clinical-ai/interaction-check",
        headers={"Authorization": f"Bearer {token}"},
        json={"medications": ["OnlyOneMedication"]},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# 4. CLINICAL RISK & RED FLAG SCREENING TESTS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_risk_check_emergency_red_flag_critical(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Screening encounter with emergency symptoms triggers CRITICAL risk and escalation."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/clinical-ai/risk-check",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "patient_id": str(pat_prof.id),
            "recent_symptoms": ["Acute chest pain", "difficulty breathing"],
            "clinical_notes": "Patient diaphoresis and radiating jaw pain",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["risk_category"] == "CRITICAL"
    assert data["requires_immediate_escalation"] is True
    assert len(data["emergency_red_flags"]) >= 1
    flag = data["emergency_red_flags"][0]
    assert flag["severity"] == "CRITICAL"
    assert flag["recommendation_type"] == "EMERGENCY_ESCALATION"


@pytest.mark.asyncio
async def test_risk_check_benign_symptoms_low_risk(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Screening benign symptoms produces LOW risk without emergency escalation."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/clinical-ai/risk-check",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "patient_id": str(pat_prof.id),
            "recent_symptoms": ["Mild runny nose", "occasional sneeze"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["risk_category"] == "LOW"
    assert data["requires_immediate_escalation"] is False
    assert len(data["emergency_red_flags"]) == 0


@pytest.mark.asyncio
async def test_age_guideline_pediatric_aspirin_contraindication(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Patients under 18 receive pediatric contraindication alert when aspirin is proposed."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    # Seed pediatric patient (10 years old)
    pediatric_dob = date.today() - timedelta(days=365 * 10)
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"], dob=pediatric_dob)
    await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/clinical-ai/medication-check",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "patient_id": str(pat_prof.id),
            "medications": ["Aspirin 81mg Chewable"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["overall_safety_status"] == "CONTRAINDICATED"
    assert any("reye" in a["rationale"].lower() for a in data["allergy_alerts"])


# ---------------------------------------------------------------------------
# 5. PERSISTENT CLINICAL ALERTS TESTS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_clinical_alerts_persisted_and_retrieved(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Critical risk triggers persistent alert in analytics_alerts, retrievable via GET /alerts."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # 1. Trigger risk check with critical symptoms
    resp_risk = await client.post(
        "/api/v1/clinical-ai/risk-check",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat_prof.id), "recent_symptoms": ["chest pain", "loss of consciousness"]},
    )
    assert resp_risk.status_code == 200

    # 2. Retrieve alerts via GET /api/v1/clinical-ai/alerts/{patient_id}
    resp_alerts = await client.get(
        f"/api/v1/clinical-ai/alerts/{pat_prof.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp_alerts.status_code == 200
    alerts = resp_alerts.json()
    assert len(alerts) >= 1
    assert alerts[0]["patient_id"] == str(pat_prof.id)
    assert alerts[0]["severity"] == "CRITICAL"


@pytest.mark.asyncio
async def test_patient_idor_protection_alerts_endpoint(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_patient_two: dict,
):
    """Patient cannot query /alerts for another patient (403 Forbidden)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    pat2_prof = await _seed_patient_profile(db_session, seed_patient_two["id"])

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/clinical-ai/alerts/{pat2_prof.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# 6. MASS-ASSIGNMENT & SECURITY TESTS
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mass_assignment_extra_fields_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Extra disallowed fields are rejected with 422 Unprocessable Content."""
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Injected extra field on medication-check
    resp = await client.post(
        "/api/v1/clinical-ai/medication-check",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "patient_id": str(pat_prof.id),
            "medications": ["Amoxicillin"],
            "ai_generated": True,
            "is_admin": True,
        },
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_audit_logging_clinical_decision_support(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """Decision support operations write audit records into audit_logs table."""
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Run decision support
    resp = await client.post(
        "/api/v1/clinical-ai/decision-support",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat_prof.id)},
    )
    assert resp.status_code == 200

    # Ensure transaction isolation refresh
    await db_session.commit()

    logs = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.user_id == seed_patient["id"],
                AuditLog.action == "CLINICAL_DECISION_SUPPORT_REQUEST",
            )
        )
    ).scalars().all()
    assert len(logs) >= 1
    assert logs[0].entity_type == "clinical_ai"


@pytest.mark.asyncio
async def test_no_phi_in_jwt_claims(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    """JWT tokens must not contain patient clinical notes, diagnoses, or allergies."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    claims = decode_token(token)

    forbidden = ["allergies", "diagnosis", "clinical_ai", "prescriptions", "blood_group"]
    for f in forbidden:
        assert f not in claims, f"Forbidden clinical claim '{f}' leaked in JWT"


@pytest.mark.asyncio
async def test_medication_check_empty_list_rejected(
    client: AsyncClient,
    seed_patient: dict,
):
    """Empty medication list on medication-check is rejected with 422."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.post(
        "/api/v1/clinical-ai/medication-check",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(uuid.uuid4()), "medications": []},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_admin_can_access_any_patient_decision_support(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_admin: dict,
    seed_patient: dict,
):
    """System Administrator has administrative access to decision support."""
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    resp = await client.post(
        "/api/v1/clinical-ai/decision-support",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat_prof.id)},
    )
    assert resp.status_code == 200
    assert resp.json()["patient_id"] == str(pat_prof.id)


@pytest.mark.asyncio
async def test_decision_support_comprehensive_synthesis(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Decision support cleanly synthesizes factual clinical data, deterministic rules, interactions, and suggestions."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"], emergency_notes="Penicillin allergy")
    await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])
    await _seed_active_prescription(db_session, pat_prof.id, doc_prof.id, medicine_name="Warfarin 5mg")

    # Seed verified medical report
    rep = MedicalReport(
        id=uuid.uuid4(),
        patient_id=pat_prof.id,
        doctor_id=doc_prof.id,
        report_type="Coagulation Panel",
        report_text="INR 2.8, within target range.",
        status="verified",
    )
    db_session.add(rep)
    await db_session.commit()

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/clinical-ai/decision-support",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "patient_id": str(pat_prof.id),
            "proposed_medications": ["Aspirin 81mg", "Amoxicillin 250mg"],
            "encounter_notes": "Routine anticoagulation checkup, patient complains of mild knee joint pain.",
        },
    )
    assert resp.status_code == 200
    data = resp.json()

    # Factual data
    assert data["factual_clinical_data"]["active_prescriptions_count"] >= 1
    assert data["factual_clinical_data"]["total_verified_reports"] >= 1

    # Deterministic rules (Penicillin allergy triggered by Amoxicillin)
    assert any("allergy" in r["message"].lower() for r in data["deterministic_rules"])

    # Drug interaction (Warfarin + Aspirin)
    assert len(data["drug_interactions"]) >= 1
    assert any("warfarin" in i["drug_a"] or "warfarin" in i["drug_b"] for i in data["drug_interactions"])

    # Review required
    assert data["clinician_review_required"] is True

    # Disclaimer attached
    assert "MediNexus AI Decision Support is a clinical advisory aid" in data["disclaimer"]


@pytest.mark.asyncio
async def test_clinical_ai_preserves_existing_ehr_data(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Clinical AI screening never alters, updates, or deletes existing prescriptions or medical records."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_appointment(db_session, doc_prof.id, seed_patient["id"])
    rx, _ = await _seed_active_prescription(db_session, pat_prof.id, doc_prof.id, medicine_name="Metoprolol 50mg")

    initial_rx_status = rx.status
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Run medication check and decision support
    await client.post(
        "/api/v1/clinical-ai/medication-check",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat_prof.id), "medications": ["Metoprolol 100mg"]},
    )
    await client.post(
        "/api/v1/clinical-ai/decision-support",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat_prof.id)},
    )

    # Re-query prescription from DB
    await db_session.commit()
    refreshed_rx = await db_session.get(Prescription, rx.id)
    assert refreshed_rx.status == initial_rx_status, "Clinical AI mutated prescription status!"
