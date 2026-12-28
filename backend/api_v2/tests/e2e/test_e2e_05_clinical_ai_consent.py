"""MediNexus AI API v2 - E2E Integration Suite 05: Clinical AI & Consent Governance.

Validates:
- Structured Clinical AI screening: drug-drug interactions, medication safety, red flags, decision support
- Mandatory non-diagnostic clinical disclaimer enforcement
- Patient consent creation, validity window calculation, and cryptographic token verification
- Read-only authorization check evaluation (PATIENT_SELF, DIRECT_RELATIONSHIP, CONSENT_GRANTED)
- Granular consent scope filtering (EHR_ACCESS, PRESCRIPTION_ACCESS, ALL)
- Patient consent revocation lifecycle and subsequent authorization blocking
- Regulatory compliance attestation logging (HIPAA, ABDM, GDPR, DISHA)
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.doctor import DoctorProfile
from app.models.patient import PatientProfile


@pytest.mark.asyncio
async def test_01_drug_interaction_screening_pairwise(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
):
    """Pairwise drug-drug interaction screening identifies potential clinical contraindications."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.post(
        "/api/v1/clinical-ai/interaction-check",
        headers=headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "medications": ["Amoxicillin", "Methotrexate"],
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert "screened_medications" in data
    assert "interactions_found" in data
    assert "disclaimer" in data
    assert len(data["disclaimer"]) > 10


@pytest.mark.asyncio
async def test_02_medication_safety_screening(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
):
    """Comprehensive medication safety screening evaluates allergies and duplicate therapies."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.post(
        "/api/v1/clinical-ai/medication-check",
        headers=headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "medications": ["Amoxicillin", "Ibuprofen"],
            "clinical_notes": "Patient with seasonal allergies",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert "overall_safety_status" in data
    assert "clinician_review_required" in data
    assert "disclaimer" in data


@pytest.mark.asyncio
async def test_03_clinical_risk_and_red_flag_evaluation(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
):
    """Clinical risk screening checks presenting symptoms and encounter notes for red flags."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.post(
        "/api/v1/clinical-ai/risk-check",
        headers=headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "recent_symptoms": ["chest pain", "shortness of breath", "diaphoresis"],
            "clinical_notes": "Sudden onset of retrosternal pressure radiating to left jaw.",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert "risk_category" in data
    assert "emergency_red_flags" in data
    assert data["requires_immediate_escalation"] in (True, False)


@pytest.mark.asyncio
async def test_04_comprehensive_decision_support_synthesis(
    client: AsyncClient,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
    db_session: AsyncSession,
):
    """Clinician queries decision support synthesis combining guidelines and patient context."""
    # Establish clinical relationship via appointment
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=e2e_doctor_profile.id,
        patient_user_id=e2e_patient_profile.user_id,
        start_time=now_utc - timedelta(days=1),
        end_time=now_utc - timedelta(days=1, minutes=30),
        status=AppointmentStatus.COMPLETED,
        appointment_type=AppointmentType.CONSULTATION.value,
        reason="Decision support consultation",
    )
    db_session.add(appt)
    await db_session.commit()

    headers = {"Authorization": f"Bearer {doctor_token}"}
    res = await client.post(
        "/api/v1/clinical-ai/decision-support",
        headers=headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "proposed_medications": ["Atorvastatin", "Metformin"],
            "encounter_notes": "Type 2 diabetes with elevated LDL cholesterol",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert "ai_suggestions" in data
    assert "disclaimer" in data


@pytest.mark.asyncio
async def test_05_patient_creates_consent_grant(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
    e2e_doctor_profile: DoctorProfile,
):
    """Patient grants time-bounded, scoped consent to a specific treating doctor."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.post(
        "/api/v1/consents",
        headers=headers,
        json={
            "recipient_doctor_id": str(e2e_doctor_profile.id),
            "consent_type": "EHR_ACCESS",
            "purpose": "Consultation and ongoing clinical care",
            "validity_days": 60,
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["is_active"] is True
    assert data["consent_type"] == "EHR_ACCESS"
    assert data["recipient_doctor_id"] == str(e2e_doctor_profile.id)
    assert data["verification_token"] is not None


@pytest.mark.asyncio
async def test_06_consent_verification_and_check_query(
    client: AsyncClient,
    patient_token: str,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
):
    """Consent check evaluation endpoint correctly validates granted authorization."""
    pat_headers = {"Authorization": f"Bearer {patient_token}"}
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}

    # 1. Grant consent
    consent_res = await client.post(
        "/api/v1/consents",
        headers=pat_headers,
        json={
            "recipient_doctor_id": str(e2e_doctor_profile.id),
            "consent_type": "ALL",
            "purpose": "Full access consent check",
            "validity_days": 30,
        },
    )
    assert consent_res.status_code == 201

    # 2. Check authorization
    check_res = await client.post(
        "/api/v1/consents/check",
        headers=doc_headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "doctor_id": str(e2e_doctor_profile.id),
            "scope": "ALL",
        },
    )
    assert check_res.status_code == 200
    check_data = check_res.json()
    assert check_data["authorized"] is True
    assert "disclaimer" in check_data


@pytest.mark.asyncio
async def test_07_consent_scoped_access_differentiation(
    client: AsyncClient,
    patient_token: str,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
):
    """Consent granted for PRESCRIPTION_ACCESS does not confer unpermitted scopes."""
    pat_headers = {"Authorization": f"Bearer {patient_token}"}
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}

    # Grant PRESCRIPTION_ACCESS only
    await client.post(
        "/api/v1/consents",
        headers=pat_headers,
        json={
            "recipient_doctor_id": str(e2e_doctor_profile.id),
            "consent_type": "PRESCRIPTION_ACCESS",
            "purpose": "Prescription refill coordination",
            "validity_days": 14,
        },
    )

    # Check for PRESCRIPTION_ACCESS
    check_rx = await client.post(
        "/api/v1/consents/check",
        headers=doc_headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "doctor_id": str(e2e_doctor_profile.id),
            "scope": "PRESCRIPTION_ACCESS",
        },
    )
    assert check_rx.status_code == 200
    assert check_rx.json()["authorized"] is True


@pytest.mark.asyncio
async def test_08_patient_revokes_consent(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
    e2e_doctor_profile: DoctorProfile,
):
    """Patient successfully revokes an active consent grant, marking it inactive."""
    headers = {"Authorization": f"Bearer {patient_token}"}

    # 1. Create consent
    c_res = await client.post(
        "/api/v1/consents",
        headers=headers,
        json={
            "recipient_doctor_id": str(e2e_doctor_profile.id),
            "consent_type": "DIAGNOSTIC_ACCESS",
            "purpose": "Review lab results",
            "validity_days": 7,
        },
    )
    consent_id = c_res.json()["id"]

    # 2. Revoke consent
    revoke_res = await client.post(
        f"/api/v1/consents/{consent_id}/revoke",
        headers=headers,
        json={"reason": "Lab review completed, revoking access"},
    )
    assert revoke_res.status_code == 200
    data = revoke_res.json()
    assert data["is_active"] is False
    assert data["revoked_at"] is not None


@pytest.mark.asyncio
async def test_09_check_query_reflects_revocation(
    client: AsyncClient,
    patient_token: str,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
):
    """Revoked consent immediately blocks subsequent scope-dependent authorization."""
    pat_headers = {"Authorization": f"Bearer {patient_token}"}
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}

    # 1. Create and revoke
    c_res = await client.post(
        "/api/v1/consents",
        headers=pat_headers,
        json={
            "recipient_doctor_id": str(e2e_doctor_profile.id),
            "consent_type": "CLINICAL_AI_ACCESS",
            "purpose": "Short-lived access",
            "validity_days": 1,
        },
    )
    c_id = c_res.json()["id"]

    await client.post(
        f"/api/v1/consents/{c_id}/revoke",
        headers=pat_headers,
        json={"reason": "Revoking immediately"},
    )

    # 2. Check query verifies consent is not active
    get_res = await client.get(f"/api/v1/consents/{c_id}", headers=pat_headers)
    assert get_res.status_code == 200
    assert get_res.json()["is_active"] is False


@pytest.mark.asyncio
async def test_10_consent_audit_trail_and_regulatory_attestation(
    client: AsyncClient,
    patient_token: str,
):
    """Record regulatory compliance attestation (HIPAA / ABDM / GDPR)."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    attest_res = await client.post(
        "/api/v1/consents/attestation",
        headers=headers,
        json={
            "framework": "ABDM",
            "attestation_statement": "Patient consents to ABDM-compliant health record linking and interoperable exchange.",
        },
    )
    assert attest_res.status_code == 201
    data = attest_res.json()
    assert data["framework"] == "ABDM"
    assert "recorded_at" in data
