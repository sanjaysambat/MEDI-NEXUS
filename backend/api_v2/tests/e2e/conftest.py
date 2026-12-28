"""MediNexus AI API v2 - End-to-End Test Infrastructure & Reusable Fixtures.

Provides cross-domain fixtures, tokens, clinical profiles, and entity seeders
for comprehensive end-to-end integration and release candidate verification.
Strictly isolated from external networks and production databases.
"""

from datetime import date, datetime, timedelta, timezone
from typing import Any
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.consent import Consent
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.insurance import InsurancePolicy, InsuranceProvider
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine, Pharmacy, PharmacyInventory
from app.models.prescription import Prescription, PrescriptionItem, PrescriptionStatus
from app.models.user import Role, User


async def authenticate_user(client: AsyncClient, email: str, password: str) -> str:
    """Helper to authenticate and retrieve an access token via /api/v1/auth/login."""
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, f"Authentication failed for {email}: {response.text}"
    return response.json()["access_token"]


@pytest.fixture
async def patient_token(client: AsyncClient, seed_patient: dict) -> str:
    """Authenticate seed_patient and return access token."""
    return await authenticate_user(client, seed_patient["email"], seed_patient["password"])


@pytest.fixture
async def doctor_token(client: AsyncClient, seed_doctor: dict) -> str:
    """Authenticate seed_doctor and return access token."""
    return await authenticate_user(client, seed_doctor["email"], seed_doctor["password"])


@pytest.fixture
async def admin_token(client: AsyncClient, seed_admin: dict) -> str:
    """Authenticate seed_admin and return access token."""
    return await authenticate_user(client, seed_admin["email"], seed_admin["password"])


@pytest.fixture
async def pharmacy_token(client: AsyncClient, seed_pharmacy_admin: dict) -> str:
    """Authenticate seed_pharmacy_admin and return access token."""
    return await authenticate_user(client, seed_pharmacy_admin["email"], seed_pharmacy_admin["password"])


@pytest.fixture
async def lab_token(client: AsyncClient, seed_lab_admin: dict) -> str:
    """Authenticate seed_lab_admin and return access token."""
    return await authenticate_user(client, seed_lab_admin["email"], seed_lab_admin["password"])


@pytest.fixture
async def insurance_token(client: AsyncClient, seed_insurance_agent: dict) -> str:
    """Authenticate seed_insurance_agent and return access token."""
    return await authenticate_user(client, seed_insurance_agent["email"], seed_insurance_agent["password"])


@pytest.fixture
async def e2e_patient_profile(db_session: AsyncSession, seed_patient: dict) -> PatientProfile:
    """Seed patient profile in test database."""
    profile = PatientProfile(
        id=uuid.uuid4(),
        user_id=seed_patient["id"],
        blood_group="A+",
        date_of_birth=date(1988, 5, 12),
        city="San Francisco",
        state="CA",
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


@pytest.fixture
async def e2e_hospital(db_session: AsyncSession, seed_hospital_admin: dict) -> Hospital:
    """Seed accredited hospital."""
    hosp = Hospital(
        id=uuid.uuid4(),
        name="MediNexus Memorial Central Hospital",
        type=HospitalType.PRIVATE,
        address="100 Innovation Way",
        city="San Francisco",
        state="CA",
        phone="+15554449999",
        emergency=True,
        admin_user_id=seed_hospital_admin["id"],
    )
    db_session.add(hosp)
    await db_session.commit()
    await db_session.refresh(hosp)
    return hosp


@pytest.fixture
async def e2e_doctor_profile(
    db_session: AsyncSession,
    seed_doctor: dict,
    e2e_hospital: Hospital,
) -> DoctorProfile:
    """Seed verified doctor profile affiliated with hospital."""
    profile = DoctorProfile(
        id=uuid.uuid4(),
        user_id=seed_doctor["id"],
        specialty="Cardiology",
        registration_number="DOC-MED-889900",
        verification=VerificationStatus.VERIFIED,
        hospital_id=e2e_hospital.id,
        work_start_hour=8,
        work_end_hour=18,
        slot_minutes=30,
        consultation_fee=200.0,
        consultation_modes="Video, In-person",
        experience_years=14,
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


@pytest.fixture
async def e2e_medicine(db_session: AsyncSession) -> Medicine:
    """Seed standard formulary medicine."""
    med = Medicine(
        id=uuid.uuid4(),
        name="Amoxicillin Clavulanate 625mg",
        generic_name="Amoxicillin / Clavulanic Acid",
        brand_name="Augmentin",
        strength="625mg",
        dosage_form="Tablet",
        prescription_required=True,
    )
    db_session.add(med)
    await db_session.commit()
    await db_session.refresh(med)
    return med


@pytest.fixture
async def e2e_pharmacy_and_inventory(
    db_session: AsyncSession,
    e2e_medicine: Medicine,
    seed_pharmacy_admin: dict,
) -> tuple[Pharmacy, PharmacyInventory]:
    """Seed registered pharmacy and in-stock inventory."""
    pharmacy = Pharmacy(
        id=uuid.uuid4(),
        name="MediNexus Apex Care Pharmacy",
        registration_number="PHARM-SF-7788",
        city="San Francisco",
        state="CA",
        phone="+15552223333",
        email=seed_pharmacy_admin["email"],
        verification_status="VERIFIED",
    )
    db_session.add(pharmacy)
    await db_session.commit()

    inv = PharmacyInventory(
        id=uuid.uuid4(),
        pharmacy_id=pharmacy.id,
        medicine_id=e2e_medicine.id,
        stock_quantity=50,
        price=18.50,
        batch_number="BATCH-AUG-2026",
    )
    db_session.add(inv)
    await db_session.commit()
    await db_session.refresh(pharmacy)
    await db_session.refresh(inv)
    return pharmacy, inv


@pytest.fixture
async def e2e_laboratory_and_test(
    db_session: AsyncSession,
    seed_lab_admin: dict,
) -> tuple[Laboratory, LabTest]:
    """Seed verified laboratory and diagnostic test."""
    lab = Laboratory(
        id=uuid.uuid4(),
        name="MediNexus BioAnalytics Diagnostic Center",
        registration_number="LAB-SF-9911",
        address="500 Bio Research Drive",
        city="San Francisco",
        state="CA",
        phone="+15558883344",
        email=seed_lab_admin["email"],
        verification_status="VERIFIED",
    )
    db_session.add(lab)
    await db_session.commit()

    test = LabTest(
        id=uuid.uuid4(),
        laboratory_id=lab.id,
        name="Lipid Profile Comprehensive",
        code="LIPID-COMP-01",
        description="Cholesterol, HDL, LDL, Triglycerides panel",
        price=75.0,
    )
    db_session.add(test)
    await db_session.commit()
    await db_session.refresh(lab)
    await db_session.refresh(test)
    return lab, test


@pytest.fixture
async def e2e_insurance(
    db_session: AsyncSession,
    e2e_patient_profile: PatientProfile,
) -> tuple[InsuranceProvider, InsurancePolicy]:
    """Seed verified insurance provider and active policy for patient."""
    provider = InsuranceProvider(
        id=uuid.uuid4(),
        name="BlueShield Health Assurance",
        code=f"BSHA-{uuid.uuid4().hex[:6].upper()}",
        email="claims@blueshield-medinexus.org",
        phone="+15559990001",
        verification_status="VERIFIED",
    )
    db_session.add(provider)
    await db_session.commit()

    policy = InsurancePolicy(
        id=uuid.uuid4(),
        provider_id=provider.id,
        patient_id=e2e_patient_profile.id,
        policy_number_reference=f"BSHA-POL-{uuid.uuid4().hex[:6].upper()}",
        policy_type="COMPREHENSIVE",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
        status="ACTIVE",
    )
    db_session.add(policy)
    await db_session.commit()
    await db_session.refresh(provider)
    await db_session.refresh(policy)
    return provider, policy
