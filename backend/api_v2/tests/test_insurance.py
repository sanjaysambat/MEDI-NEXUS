"""MediNexus AI API v2 - Insurance & Claims Processing Test Suite.

Comprehensive test suite verifying:
- Unauthenticated access returns HTTP 401
- Role-based access control (Patient, Insurance Agent, Doctor, Hospital Admin, System Admin)
- Multi-tenant IDOR protection (patients isolated from other patients, agents isolated to their providers)
- Insurance provider registration, verification status updates, and public directory discovery
- Insurance policy registration with masked policy numbers, coverage details, and date checks
- Coverage and benefit eligibility checking with local rules and deferred external EDI 270/271 clearinghouse notice
- Claims lifecycle state machine (DRAFT -> SUBMITTED -> UNDER_REVIEW -> APPROVED/REJECTED -> SETTLED / CANCELLED)
- Invalid state transition handling returning HTTP 409 Conflict
- Prior authorization workflow with future service date validation
- Clinical evidence linkage (appointment, EHR medical record, diagnostic report, prescription)
- Mass-assignment vulnerability protection (extra fields rejected with HTTP 422)
- HIPAA and regulatory audit trail generation for all insurance operations
- Operational summary metrics scoped to caller roles
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.audit import AuditLog
from app.models.diagnostic_report import MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.insurance import (
    InsuranceClaim,
    InsurancePolicy,
    InsurancePreAuthorization,
    InsuranceProvider,
    InsuranceWorkflowEvent,
)
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.prescription import Prescription, PrescriptionStatus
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
        blood_group="O+",
        date_of_birth=date(1990, 5, 20),
        emergency_notes="Contact Sarah Connor at +15551234567",
        city="Metroville",
        state="CA",
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


async def _seed_doctor_profile(db_session: AsyncSession, user_id: uuid.UUID) -> DoctorProfile:
    """Helper to seed a verified doctor profile."""
    profile = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        specialty="Cardiology",
        registration_number=f"MD-{uuid.uuid4().hex[:8].upper()}",
        verification=VerificationStatus.VERIFIED,
        experience_years=12,
        consultation_fee=150.0,
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


async def _seed_hospital(db_session: AsyncSession, admin_user_id: uuid.UUID | None = None) -> Hospital:
    """Helper to seed a healthcare facility profile."""
    hospital = Hospital(
        id=uuid.uuid4(),
        name="Metro General Hospital",
        type=HospitalType.PRIVATE,
        address="100 Health Way",
        admin_user_id=admin_user_id,
        departments="Cardiology,Surgery,Emergency",
        city="Metroville",
        state="CA",
    )
    db_session.add(hospital)
    await db_session.commit()
    await db_session.refresh(hospital)
    return hospital


async def _seed_provider(
    db_session: AsyncSession,
    owner_user_id: uuid.UUID | None = None,
    name: str = "Aetna Premier Health",
    status: str = "VERIFIED",
) -> InsuranceProvider:
    """Helper to seed an insurance provider organization."""
    provider = InsuranceProvider(
        id=uuid.uuid4(),
        owner_user_id=owner_user_id,
        name=name,
        code=f"INS-{uuid.uuid4().hex[:6].upper()}",
        address="500 Insurance Plaza, Suite 400",
        phone="+18005550199",
        email="claims@aetnapremier.com",
        verification_status=status,
    )
    db_session.add(provider)
    await db_session.commit()
    await db_session.refresh(provider)
    return provider


# ===========================================================================
# 1. Authentication & RBAC Core Security
# ===========================================================================


@pytest.mark.asyncio
async def test_01_unauthenticated_requests_fail_with_401(client: AsyncClient):
    """Verify that unauthenticated requests to insurance endpoints fail with HTTP 401."""
    endpoints = [
        ("GET", "/api/v1/insurance/providers"),
        ("GET", "/api/v1/insurance/summary"),
        ("GET", "/api/v1/insurance/policies"),
        ("GET", "/api/v1/insurance/claims"),
        ("GET", "/api/v1/insurance/preauthorizations"),
        ("POST", "/api/v1/insurance/eligibility-check"),
    ]
    for method, path in endpoints:
        if method == "GET":
            res = await client.get(path)
        else:
            res = await client.post(path, json={})
        assert res.status_code == 401, f"{method} {path} expected 401, got {res.status_code}"


@pytest.mark.asyncio
async def test_02_admin_creates_insurance_provider(
    client: AsyncClient, db_session: AsyncSession, seed_admin: dict, seed_insurance_agent: dict
):
    """Admin can register an accredited insurance provider linked to an agent account."""
    admin_token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    payload = {
        "name": "BlueCross Health Horizon",
        "code": "BC-HORIZON-01",
        "address": "1200 Blue Shield Way, Boston, MA",
        "phone": "+18005551212",
        "email": "inquiries@bc-horizon.com",
        "website": "https://www.bc-horizon.com",
        "support_information": "24/7 Policyholder Helpline: 1-800-555-1212",
        "owner_user_id": str(seed_insurance_agent["id"]),
    }
    res = await client.post(
        "/api/v1/insurance/providers",
        json=payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["name"] == "BlueCross Health Horizon"
    assert data["verification_status"] == "PENDING"
    assert "id" in data


@pytest.mark.asyncio
async def test_03_non_admin_cannot_create_provider(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Non-admin roles cannot create an insurance provider."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = {
        "name": "Unauthorized Insurer",
        "code": "UNAUTH-01",
    }
    res = await client.post(
        "/api/v1/insurance/providers",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_04_admin_updates_provider_status(
    client: AsyncClient, db_session: AsyncSession, seed_admin: dict
):
    """Admin can advance provider verification status from PENDING to VERIFIED."""
    admin_token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    provider = await _seed_provider(db_session, name="Pending Insurer", status="PENDING")

    res = await client.patch(
        f"/api/v1/insurance/providers/{provider.id}/status",
        json={"verification_status": "VERIFIED"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200
    assert res.json()["verification_status"] == "VERIFIED"


@pytest.mark.asyncio
async def test_05_provider_discovery_filtering(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_admin: dict
):
    """Patients see only VERIFIED providers, whereas administrators see all providers."""
    await _seed_provider(db_session, name="Verified Alpha", status="VERIFIED")
    await _seed_provider(db_session, name="Pending Beta", status="PENDING")

    patient_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res_pat = await client.get(
        "/api/v1/insurance/providers",
        headers={"Authorization": f"Bearer {patient_token}"},
    )
    assert res_pat.status_code == 200
    pat_providers = res_pat.json()
    assert all(p["verification_status"] == "VERIFIED" for p in pat_providers)
    assert any(p["name"] == "Verified Alpha" for p in pat_providers)
    assert not any(p["name"] == "Pending Beta" for p in pat_providers)

    admin_token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    res_adm = await client.get(
        "/api/v1/insurance/providers",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res_adm.status_code == 200
    adm_providers = res_adm.json()
    assert any(p["name"] == "Pending Beta" for p in adm_providers)


# ===========================================================================
# 2. Insurance Policies & Coverage Management
# ===========================================================================


@pytest.mark.asyncio
async def test_06_patient_registers_insurance_policy(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Patient registers a valid insurance policy; policy number reference is masked."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    payload = {
        "provider_id": str(provider.id),
        "policy_number": "POL-9876543210",
        "policy_type": "Comprehensive Health Plan",
        "start_date": str(date.today() - timedelta(days=30)),
        "end_date": str(date.today() + timedelta(days=335)),
        "coverage_summary": "Inpatient, surgical, and diagnostics covered up to $500,000",
        "coverage_details": {
            "hospitalization": True,
            "surgery": True,
            "diagnostics": True,
            "emergency_care": True,
            "pharmacy": True,
            "room_coverage": "Semi-private room included",
            "exclusions": ["Cosmetic surgery", "Experimental therapies"],
            "waiting_periods": ["30-day initial waiting period"],
        },
    }
    res = await client.post(
        "/api/v1/insurance/policies",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["policy_number_reference"] == "****3210"
    assert data["status"] == "ACTIVE"
    assert data["eligibility_status"] == "ACTIVE"
    assert data["patient_id"] == str(pat_profile.id)


@pytest.mark.asyncio
async def test_07_policy_invalid_dates_rejected(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Policy with end_date prior to start_date must be rejected with HTTP 422."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    payload = {
        "provider_id": str(provider.id),
        "policy_number": "POL-INVALID-DATES",
        "policy_type": "Standard",
        "start_date": "2026-06-01",
        "end_date": "2026-01-01",
    }
    res = await client.post(
        "/api/v1/insurance/policies",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_08_patient_lists_and_gets_own_policy(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Patient can list their policies and fetch a specific policy by ID."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****8888",
        policy_type="Gold HMO",
        start_date=date.today() - timedelta(days=60),
        end_date=date.today() + timedelta(days=300),
        status="ACTIVE",
    )
    db_session.add(policy)
    await db_session.commit()

    # List policies
    res_list = await client.get(
        "/api/v1/insurance/policies",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_list.status_code == 200
    list_data = res_list.json()
    assert list_data["total"] >= 1
    assert any(p["id"] == str(policy.id) for p in list_data["items"])

    # Get single policy
    res_get = await client.get(
        f"/api/v1/insurance/policies/{policy.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_get.status_code == 200
    assert res_get.json()["id"] == str(policy.id)


@pytest.mark.asyncio
async def test_09_patient_cannot_view_other_patient_policy_idor(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_patient_two: dict
):
    """Attempting to access another patient's insurance policy returns HTTP 404 (IDOR prevention)."""
    pat1_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    provider = await _seed_provider(db_session)

    policy = InsurancePolicy(
        patient_id=pat1_profile.id,
        provider_id=provider.id,
        policy_number_reference="****1111",
        policy_type="Silver PPO",
        start_date=date.today() - timedelta(days=10),
        status="ACTIVE",
    )
    db_session.add(policy)
    await db_session.commit()

    token_two = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])
    res = await client.get(
        f"/api/v1/insurance/policies/{policy.id}",
        headers={"Authorization": f"Bearer {token_two}"},
    )
    assert res.status_code == 404


# ===========================================================================
# 3. Eligibility & Benefit Adjudication Verification
# ===========================================================================


@pytest.mark.asyncio
async def test_10_eligibility_check_active_policy(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Eligibility check evaluates active policy and confirms coverage with deferred clearinghouse notice."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****7777",
        policy_type="Comprehensive Plus",
        start_date=date.today() - timedelta(days=100),
        end_date=date.today() + timedelta(days=265),
        status="ACTIVE",
        coverage_details={
            "hospitalization": True,
            "surgery": True,
            "diagnostics": True,
        },
    )
    db_session.add(policy)
    await db_session.commit()

    payload = {
        "patient_id": str(pat_profile.id),
        "policy_id": str(policy.id),
        "service_type": "hospitalization",
        "service_amount": "2500.00",
    }
    res = await client.post(
        "/api/v1/insurance/eligibility-check",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ELIGIBLE"
    assert data["coverage_confirmed"] is True
    assert "deferred" in data["notice"].lower()
    assert data["disclaimer"]


@pytest.mark.asyncio
async def test_11_eligibility_check_excluded_service(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Eligibility check reflects explicit policy category exclusions."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****3333",
        policy_type="Outpatient Only",
        start_date=date.today() - timedelta(days=50),
        end_date=date.today() + timedelta(days=300),
        status="ACTIVE",
        coverage_details={
            "surgery": False,
            "hospitalization": False,
        },
    )
    db_session.add(policy)
    await db_session.commit()

    payload = {
        "patient_id": str(pat_profile.id),
        "policy_id": str(policy.id),
        "service_type": "surgery",
    }
    res = await client.post(
        "/api/v1/insurance/eligibility-check",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "INELIGIBLE"
    assert data["coverage_confirmed"] is False
    assert any("excluded" in lim.lower() for lim in data["limitations"])


@pytest.mark.asyncio
async def test_12_eligibility_check_unauthorized_patient_idor(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_patient_two: dict
):
    """Patient cannot run eligibility check for a different patient profile."""
    pat1_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])

    token_two = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])
    payload = {
        "patient_id": str(pat1_profile.id),
        "service_type": "hospitalization",
    }
    res = await client.post(
        "/api/v1/insurance/eligibility-check",
        json=payload,
        headers={"Authorization": f"Bearer {token_two}"},
    )
    assert res.status_code == 404


# ===========================================================================
# 4. Claims Lifecycle & State Machine
# ===========================================================================


@pytest.mark.asyncio
async def test_13_patient_drafts_claim(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Patient can draft an insurance claim; generates unique reference prefixed with MNX-."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    hospital = await _seed_hospital(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****5555",
        policy_type="Comprehensive",
        start_date=date.today() - timedelta(days=60),
        status="ACTIVE",
    )
    db_session.add(policy)
    await db_session.commit()

    payload = {
        "policy_id": str(policy.id),
        "hospital_id": str(hospital.id),
        "claim_type": "CASHLESS",
        "service_date": str(date.today() - timedelta(days=2)),
        "amount": "1450.50",
        "description": "Emergency appendectomy post-op claim",
    }
    res = await client.post(
        "/api/v1/insurance/claims",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["claim_reference"].startswith("MNX-")
    assert data["status"] == "DRAFT"
    assert Decimal(str(data["amount"])) == Decimal("1450.50")
    assert data["provider_name"] == provider.name


@pytest.mark.asyncio
async def test_14_claim_future_service_date_rejected(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Claim with a future service date is rejected; instructed to use prior authorization."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****5555",
        policy_type="Standard",
        start_date=date.today() - timedelta(days=60),
        status="ACTIVE",
    )
    db_session.add(policy)
    await db_session.commit()

    payload = {
        "policy_id": str(policy.id),
        "claim_type": "CASHLESS",
        "service_date": str(date.today() + timedelta(days=5)),
        "amount": "800.00",
    }
    res = await client.post(
        "/api/v1/insurance/claims",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_15_claim_with_clinical_evidence_linked(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_doctor: dict
):
    """Claim links consultation appointment and medical record evidence without duplicating clinical data."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****4444",
        policy_type="Comprehensive",
        start_date=date.today() - timedelta(days=90),
        status="ACTIVE",
    )
    db_session.add(policy)

    # Seed appointment for patient
    appointment = Appointment(
        patient_user_id=seed_patient["id"],
        doctor_id=doc_profile.id,
        start_time=datetime.now(timezone.utc) - timedelta(days=3),
        end_time=datetime.now(timezone.utc) - timedelta(days=3, hours=-1),
        status=AppointmentStatus.COMPLETED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    db_session.add(appointment)

    # Seed medical record for patient
    record = MedicalRecord(
        patient_id=pat_profile.id,
        doctor_id=doc_profile.id,
        title="Cardiology Assessment",
        description="ECG indicates sinus rhythm.",
    )
    db_session.add(record)
    await db_session.commit()

    payload = {
        "policy_id": str(policy.id),
        "claim_type": "REIMBURSEMENT",
        "service_date": str(date.today() - timedelta(days=3)),
        "amount": "320.00",
        "description": "Routine cardiology consultation reimbursement",
        "appointment_id": str(appointment.id),
        "medical_record_id": str(record.id),
    }
    res = await client.post(
        "/api/v1/insurance/claims",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["clinical_evidence"] is not None
    assert data["clinical_evidence"]["appointment_id"] == str(appointment.id)
    assert data["clinical_evidence"]["medical_record_id"] == str(record.id)


@pytest.mark.asyncio
async def test_16_claim_foreign_clinical_evidence_rejected(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_patient_two: dict, seed_doctor: dict
):
    """Attempting to link another patient's appointment as evidence is rejected with HTTP 422."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    doc_profile = await _seed_doctor_profile(db_session, seed_doctor["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****4444",
        policy_type="Standard",
        start_date=date.today() - timedelta(days=30),
        status="ACTIVE",
    )
    db_session.add(policy)

    # Appointment belongs to Patient Two
    appointment_two = Appointment(
        patient_user_id=seed_patient_two["id"],
        doctor_id=doc_profile.id,
        start_time=datetime.now(timezone.utc) - timedelta(days=1),
        end_time=datetime.now(timezone.utc) - timedelta(days=1, hours=-1),
        status=AppointmentStatus.COMPLETED,
    )
    db_session.add(appointment_two)
    await db_session.commit()

    payload = {
        "policy_id": str(policy.id),
        "claim_type": "REIMBURSEMENT",
        "service_date": str(date.today() - timedelta(days=1)),
        "amount": "100.00",
        "appointment_id": str(appointment_two.id),
    }
    res = await client.post(
        "/api/v1/insurance/claims",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_17_patient_updates_draft_claim(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Patient can update amount and description of their draft claim."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****9999",
        policy_type="Gold",
        start_date=date.today() - timedelta(days=30),
        status="ACTIVE",
    )
    claim = InsuranceClaim(
        patient_id=pat_profile.id,
        policy=policy,
        claim_reference="MNX-DRAFT001",
        claim_type="REIMBURSEMENT",
        service_date=date.today() - timedelta(days=2),
        amount=50.0,
        status="DRAFT",
        description="Initial description",
    )
    db_session.add_all([policy, claim])
    await db_session.commit()

    res = await client.patch(
        f"/api/v1/insurance/claims/{claim.id}",
        json={"amount": "125.75", "description": "Updated medical expense details"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert Decimal(str(res.json()["amount"])) == Decimal("125.75")
    assert res.json()["description"] == "Updated medical expense details"


@pytest.mark.asyncio
async def test_18_patient_submits_draft_claim(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Patient can submit a draft claim, transitioning status to SUBMITTED."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****9999",
        policy_type="Gold",
        start_date=date.today() - timedelta(days=30),
        status="ACTIVE",
    )
    claim = InsuranceClaim(
        patient_id=pat_profile.id,
        policy=policy,
        claim_reference="MNX-SUBMIT01",
        claim_type="CASHLESS",
        service_date=date.today() - timedelta(days=2),
        amount=250.0,
        status="DRAFT",
    )
    db_session.add_all([policy, claim])
    await db_session.commit()

    res = await client.post(
        f"/api/v1/insurance/claims/{claim.id}/submit",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "SUBMITTED"
    assert res.json()["submitted_at"] is not None


@pytest.mark.asyncio
async def test_19_submitted_claim_cannot_be_edited_conflict(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Editing a claim that has already been submitted returns HTTP 409 Conflict."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****9999",
        policy_type="Gold",
        start_date=date.today() - timedelta(days=30),
        status="ACTIVE",
    )
    claim = InsuranceClaim(
        patient_id=pat_profile.id,
        policy=policy,
        claim_reference="MNX-LOCKED01",
        claim_type="CASHLESS",
        service_date=date.today() - timedelta(days=2),
        amount=250.0,
        status="SUBMITTED",
    )
    db_session.add_all([policy, claim])
    await db_session.commit()

    res = await client.patch(
        f"/api/v1/insurance/claims/{claim.id}",
        json={"amount": "300.00"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 409


@pytest.mark.asyncio
async def test_20_patient_cancels_draft_claim(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Patient can cancel an unsubmitted draft claim."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****9999",
        policy_type="Gold",
        start_date=date.today() - timedelta(days=30),
        status="ACTIVE",
    )
    claim = InsuranceClaim(
        patient_id=pat_profile.id,
        policy=policy,
        claim_reference="MNX-CANCEL01",
        claim_type="REIMBURSEMENT",
        service_date=date.today() - timedelta(days=2),
        status="DRAFT",
    )
    db_session.add_all([policy, claim])
    await db_session.commit()

    res = await client.post(
        f"/api/v1/insurance/claims/{claim.id}/cancel",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "CANCELLED"


# ===========================================================================
# 5. Adjudication & Insurance Agent Scoping
# ===========================================================================


@pytest.mark.asyncio
async def test_21_insurance_agent_status_transitions(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_insurance_agent: dict
):
    """Insurance agent advances claim through SUBMITTED -> UNDER_REVIEW -> APPROVED -> SETTLED."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session, owner_user_id=seed_insurance_agent["id"], status="VERIFIED")
    agent_token = await _get_token(client, seed_insurance_agent["email"], seed_insurance_agent["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****8888",
        policy_type="Platinum",
        start_date=date.today() - timedelta(days=30),
        status="ACTIVE",
    )
    claim = InsuranceClaim(
        patient_id=pat_profile.id,
        policy=policy,
        claim_reference="MNX-ADJUDICATE",
        claim_type="CASHLESS",
        service_date=date.today() - timedelta(days=5),
        amount=1200.00,
        status="SUBMITTED",
    )
    db_session.add_all([policy, claim])
    await db_session.commit()

    # SUBMITTED -> UNDER_REVIEW
    res_review = await client.patch(
        f"/api/v1/insurance/claims/{claim.id}/status",
        json={"status": "UNDER_REVIEW", "message": "Claim under senior adjudicator review"},
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert res_review.status_code == 200
    assert res_review.json()["status"] == "UNDER_REVIEW"

    # UNDER_REVIEW -> APPROVED
    res_approve = await client.patch(
        f"/api/v1/insurance/claims/{claim.id}/status",
        json={"status": "APPROVED", "message": "Approved for full settlement amount"},
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert res_approve.status_code == 200
    assert res_approve.json()["status"] == "APPROVED"

    # APPROVED -> SETTLED
    res_settle = await client.patch(
        f"/api/v1/insurance/claims/{claim.id}/status",
        json={"status": "SETTLED", "message": "Funds disbursed to provider account"},
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert res_settle.status_code == 200
    assert res_settle.json()["status"] == "SETTLED"


@pytest.mark.asyncio
async def test_22_claim_invalid_status_transition_conflict(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_insurance_agent: dict
):
    """Attempting an invalid state transition (e.g. SETTLED to UNDER_REVIEW) returns HTTP 409 Conflict."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session, owner_user_id=seed_insurance_agent["id"], status="VERIFIED")
    agent_token = await _get_token(client, seed_insurance_agent["email"], seed_insurance_agent["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****8888",
        policy_type="Platinum",
        start_date=date.today() - timedelta(days=30),
        status="ACTIVE",
    )
    claim = InsuranceClaim(
        patient_id=pat_profile.id,
        policy=policy,
        claim_reference="MNX-CONFLICT01",
        claim_type="CASHLESS",
        service_date=date.today() - timedelta(days=5),
        amount=500.00,
        status="SETTLED",
    )
    db_session.add_all([policy, claim])
    await db_session.commit()

    res = await client.patch(
        f"/api/v1/insurance/claims/{claim.id}/status",
        json={"status": "UNDER_REVIEW"},
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert res.status_code == 409


@pytest.mark.asyncio
async def test_23_patient_cannot_update_claim_adjudication_status(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Patients cannot adjust adjudication status (returns HTTP 403 Forbidden)."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****8888",
        policy_type="Platinum",
        start_date=date.today() - timedelta(days=30),
        status="ACTIVE",
    )
    claim = InsuranceClaim(
        patient_id=pat_profile.id,
        policy=policy,
        claim_reference="MNX-FORBID01",
        claim_type="CASHLESS",
        service_date=date.today() - timedelta(days=5),
        amount=500.00,
        status="SUBMITTED",
    )
    db_session.add_all([policy, claim])
    await db_session.commit()

    res = await client.patch(
        f"/api/v1/insurance/claims/{claim.id}/status",
        json={"status": "APPROVED"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_24_claim_timeline_lifecycle_tracking(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_insurance_agent: dict
):
    """Claim timeline records lifecycle transitions chronologically."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session, owner_user_id=seed_insurance_agent["id"], status="VERIFIED")
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    agent_token = await _get_token(client, seed_insurance_agent["email"], seed_insurance_agent["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****8888",
        policy_type="Platinum",
        start_date=date.today() - timedelta(days=30),
        status="ACTIVE",
    )
    claim = InsuranceClaim(
        patient_id=pat_profile.id,
        policy=policy,
        claim_reference="MNX-TIMELINE01",
        claim_type="CASHLESS",
        service_date=date.today() - timedelta(days=5),
        amount=600.00,
        status="DRAFT",
    )
    db_session.add_all([policy, claim])
    await db_session.commit()

    # Patient submits
    await client.post(
        f"/api/v1/insurance/claims/{claim.id}/submit",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    # Agent reviews
    await client.patch(
        f"/api/v1/insurance/claims/{claim.id}/status",
        json={"status": "UNDER_REVIEW", "message": "Medical records inspection"},
        headers={"Authorization": f"Bearer {agent_token}"},
    )

    # Fetch timeline
    res_timeline = await client.get(
        f"/api/v1/insurance/claims/{claim.id}/timeline",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert res_timeline.status_code == 200
    events = res_timeline.json()
    assert len(events) >= 2
    types = [e["event_type"] for e in events]
    assert "CLAIM_SUBMITTED" in types
    assert "CLAIM_STATUS_CHANGED" in types


# ===========================================================================
# 6. Prior Authorizations
# ===========================================================================


@pytest.mark.asyncio
async def test_25_preauthorization_draft_and_submit(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Patient can create a prior authorization request for a future date and submit it."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    hospital = await _seed_hospital(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****7777",
        policy_type="Comprehensive",
        start_date=date.today() - timedelta(days=60),
        status="ACTIVE",
    )
    db_session.add(policy)
    await db_session.commit()

    future_date = date.today() + timedelta(days=14)
    payload = {
        "policy_id": str(policy.id),
        "hospital_id": str(hospital.id),
        "service_date": str(future_date),
        "amount": "4500.00",
        "description": "Elective knee arthroscopy and physical therapy admission",
    }
    res_draft = await client.post(
        "/api/v1/insurance/preauthorizations",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_draft.status_code == 201
    draft_data = res_draft.json()
    assert draft_data["request_reference"].startswith("PA-")
    assert draft_data["status"] == "DRAFT"

    # Submit
    res_submit = await client.post(
        f"/api/v1/insurance/preauthorizations/{draft_data['id']}/submit",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_submit.status_code == 200
    assert res_submit.json()["status"] == "SUBMITTED"


@pytest.mark.asyncio
async def test_26_preauthorization_past_date_rejected(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Prior authorization cannot be drafted for past service dates (HTTP 422)."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    hospital = await _seed_hospital(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****7777",
        policy_type="Comprehensive",
        start_date=date.today() - timedelta(days=60),
        status="ACTIVE",
    )
    db_session.add(policy)
    await db_session.commit()

    payload = {
        "policy_id": str(policy.id),
        "hospital_id": str(hospital.id),
        "service_date": str(date.today() - timedelta(days=5)),
        "amount": "1000.00",
    }
    res = await client.post(
        "/api/v1/insurance/preauthorizations",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_27_preauthorization_agent_review_and_approval(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict, seed_insurance_agent: dict
):
    """Insurance agent can review and approve a submitted prior authorization."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session, owner_user_id=seed_insurance_agent["id"], status="VERIFIED")
    hospital = await _seed_hospital(db_session)
    agent_token = await _get_token(client, seed_insurance_agent["email"], seed_insurance_agent["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****7777",
        policy_type="Comprehensive",
        start_date=date.today() - timedelta(days=60),
        status="ACTIVE",
    )
    preauth = InsurancePreAuthorization(
        patient_id=pat_profile.id,
        policy=policy,
        hospital=hospital,
        request_reference="PA-REVIEW01",
        service_date=date.today() + timedelta(days=10),
        amount=3000.00,
        status="SUBMITTED",
    )
    db_session.add_all([policy, preauth])
    await db_session.commit()

    res = await client.patch(
        f"/api/v1/insurance/preauthorizations/{preauth.id}/status",
        json={"status": "APPROVED", "message": "Inpatient procedure authorized up to policy limits"},
        headers={"Authorization": f"Bearer {agent_token}"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "APPROVED"


# ===========================================================================
# 7. Multi-Tenant IDOR Protection & Role Boundaries
# ===========================================================================


@pytest.mark.asyncio
async def test_28_agent_scoped_to_assigned_provider_idor(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_insurance_agent: dict,
    seed_insurance_agent_two: dict,
):
    """Insurance Agent 2 cannot access or update claims belonging to Insurance Provider 1."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider1 = await _seed_provider(db_session, owner_user_id=seed_insurance_agent["id"], name="Provider 1")
    provider2 = await _seed_provider(db_session, owner_user_id=seed_insurance_agent_two["id"], name="Provider 2")

    policy1 = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider1.id,
        policy_number_reference="****1001",
        policy_type="Gold",
        start_date=date.today() - timedelta(days=30),
        status="ACTIVE",
    )
    claim1 = InsuranceClaim(
        patient_id=pat_profile.id,
        policy=policy1,
        claim_reference="MNX-P1CLAIM",
        claim_type="CASHLESS",
        service_date=date.today() - timedelta(days=3),
        status="SUBMITTED",
    )
    db_session.add_all([policy1, claim1])
    await db_session.commit()

    agent2_token = await _get_token(client, seed_insurance_agent_two["email"], seed_insurance_agent_two["password"])

    # Agent 2 attempts to view Claim 1
    res_get = await client.get(
        f"/api/v1/insurance/claims/{claim1.id}",
        headers={"Authorization": f"Bearer {agent2_token}"},
    )
    assert res_get.status_code == 404

    # Agent 2 attempts to update Claim 1 status
    res_patch = await client.patch(
        f"/api/v1/insurance/claims/{claim1.id}/status",
        json={"status": "UNDER_REVIEW"},
        headers={"Authorization": f"Bearer {agent2_token}"},
    )
    assert res_patch.status_code == 404


@pytest.mark.asyncio
async def test_29_hospital_admin_scoping_and_review(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_hospital_admin: dict,
):
    """Hospital admin can set status to UNDER_REVIEW but cannot unilaterally APPROVE claims."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    hospital = await _seed_hospital(db_session, admin_user_id=seed_hospital_admin["id"])
    provider = await _seed_provider(db_session)
    hosp_token = await _get_token(client, seed_hospital_admin["email"], seed_hospital_admin["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****5001",
        policy_type="HMO",
        start_date=date.today() - timedelta(days=30),
        status="ACTIVE",
    )
    claim = InsuranceClaim(
        patient_id=pat_profile.id,
        policy=policy,
        hospital=hospital,
        claim_reference="MNX-HOSP01",
        claim_type="CASHLESS",
        service_date=date.today() - timedelta(days=1),
        status="SUBMITTED",
    )
    db_session.add_all([policy, claim])
    await db_session.commit()

    # Hospital admin reviews claim -> 200
    res_review = await client.patch(
        f"/api/v1/insurance/claims/{claim.id}/status",
        json={"status": "UNDER_REVIEW", "message": "Hospital billing department verified itemized invoice"},
        headers={"Authorization": f"Bearer {hosp_token}"},
    )
    assert res_review.status_code == 200

    # Hospital admin attempts approval -> 403 Forbidden
    res_approve = await client.patch(
        f"/api/v1/insurance/claims/{claim.id}/status",
        json={"status": "APPROVED"},
        headers={"Authorization": f"Bearer {hosp_token}"},
    )
    assert res_approve.status_code == 403


# ===========================================================================
# 8. Mass-Assignment & Integrity Protection
# ===========================================================================


@pytest.mark.asyncio
async def test_30_mass_assignment_protection(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Payloads containing extraneous, unauthorized attributes are rejected with HTTP 422."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****9999",
        policy_type="Standard",
        start_date=date.today() - timedelta(days=30),
        status="ACTIVE",
    )
    db_session.add(policy)
    await db_session.commit()

    payload = {
        "policy_id": str(policy.id),
        "claim_type": "CASHLESS",
        "service_date": str(date.today() - timedelta(days=2)),
        "status": "APPROVED",  # Mass-assignment attempt to self-approve
        "injected_field": "hacked_value",
    }
    res = await client.post(
        "/api/v1/insurance/claims",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422


# ===========================================================================
# 9. Operational Summary & Audit Verification
# ===========================================================================


@pytest.mark.asyncio
async def test_31_insurance_summary_metrics(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Summary endpoint aggregates caller active policies, claims, and preauthorizations accurately."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****1122",
        policy_type="Standard",
        start_date=date.today() - timedelta(days=30),
        end_date=date.today() + timedelta(days=15),  # Expiring soon
        status="ACTIVE",
    )
    claim = InsuranceClaim(
        patient_id=pat_profile.id,
        policy=policy,
        claim_reference="MNX-SUMM01",
        claim_type="CASHLESS",
        service_date=date.today() - timedelta(days=2),
        status="SUBMITTED",
    )
    db_session.add_all([policy, claim])
    await db_session.commit()

    res = await client.get(
        "/api/v1/insurance/summary",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["active_policies"] >= 1
    assert data["total_claims"] >= 1
    assert data["pending_claims"] >= 1
    assert data["expiring_policies"] >= 1


@pytest.mark.asyncio
async def test_32_audit_logging_verified(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    """Verifies that insurance domain operations append HIPAA compliance records to the audit_logs table."""
    pat_profile = await _seed_patient_profile(db_session, seed_patient["id"])
    provider = await _seed_provider(db_session)
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    policy = InsurancePolicy(
        patient_id=pat_profile.id,
        provider_id=provider.id,
        policy_number_reference="****7777",
        policy_type="Standard",
        start_date=date.today() - timedelta(days=30),
        status="ACTIVE",
    )
    db_session.add(policy)
    await db_session.commit()

    # Trigger eligibility check which generates an audit log
    await client.post(
        "/api/v1/insurance/eligibility-check",
        json={"patient_id": str(pat_profile.id), "service_type": "hospitalization"},
        headers={"Authorization": f"Bearer {token}"},
    )

    q = select(AuditLog).where(AuditLog.user_id == seed_patient["id"])
    logs = (await db_session.execute(q)).scalars().all()
    assert len(logs) > 0
    actions = [log.action for log in logs]
    assert "ELIGIBILITY_CHECKED" in actions
