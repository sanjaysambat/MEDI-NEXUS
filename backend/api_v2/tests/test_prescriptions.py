"""MediNexus AI API v2 - Prescriptions & Pharmacy Integration Test Suite.

Validates:
- Doctor prescription issuance (verified practitioner, valid patient, formulary medicines)
- Dual ownership and IDOR isolation (Patient access, Doctor access, Cross-patient blocking)
- Tamper-proof cryptographic prescription verification tokens
- Pharmacy stock fulfillment, atomic decrement, and insufficient stock prevention
- State lifecycle transitions (active -> dispensed, cancellation, terminal dispensed protection)
- Expired/cancelled prescription dispensing prevention
- Strict RBAC across PATIENT, DOCTOR, PHARMACY_ADMIN, and SYSTEM_ADMIN
- Mass-assignment and client-injected status prevention
- Absence of sensitive security credentials and zero PHI in JWTs
- Regression safety across all API v2 domains
"""

from datetime import date, datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine, Pharmacy, PharmacyInventory
from app.models.prescription import Prescription, PrescriptionStatus
from app.models.user import Role, User


async def _get_token(client: AsyncClient, email: str, password: str) -> str:
    """Helper to authenticate and return access token."""
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, f"Login failed for {email}: {res.text}"
    return res.json()["access_token"]


async def _seed_patient_profile(db_session: AsyncSession, user_id: uuid.UUID) -> PatientProfile:
    """Helper to ensure a patient profile exists in test database."""
    profile = PatientProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        blood_group="O+",
        city="Los Angeles",
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


async def _seed_doctor_profile(
    db_session: AsyncSession,
    user_id: uuid.UUID,
    verified: bool = True,
    specialty: str = "Cardiology",
) -> DoctorProfile:
    """Helper to ensure a doctor profile exists in test database."""
    profile = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        specialty=specialty,
        verification=VerificationStatus.VERIFIED if verified else VerificationStatus.PENDING,
        work_start_hour=9,
        work_end_hour=17,
        slot_minutes=30,
        consultation_fee=150.0,
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    return profile


async def _seed_medicine(
    db_session: AsyncSession,
    name: str = "Metformin Hydrochloride 500mg",
    generic_name: str = "Metformin",
    strength: str = "500mg",
) -> Medicine:
    """Helper to seed formulary medicine."""
    med = Medicine(
        id=uuid.uuid4(),
        name=name,
        generic_name=generic_name,
        brand_name="Glycomet",
        strength=strength,
        dosage_form="Tablet",
        prescription_required=True,
    )
    db_session.add(med)
    await db_session.commit()
    await db_session.refresh(med)
    return med


async def _seed_pharmacy_with_inventory(
    db_session: AsyncSession,
    medicine_id: uuid.UUID,
    stock: int = 5,
    owner_email: str = "pharmacist@medinexus.org",
) -> tuple[Pharmacy, PharmacyInventory]:
    """Helper to seed pharmacy and stock level."""
    pharmacy = Pharmacy(
        id=uuid.uuid4(),
        name="MedPlus Central Pharmacy",
        registration_number=f"PHARM-REG-{uuid.uuid4().hex[:6]}",
        city="Seattle",
        state="WA",
        phone="+15551112222",
        email=owner_email,
        verification_status="VERIFIED",
    )
    db_session.add(pharmacy)
    await db_session.commit()

    inv = PharmacyInventory(
        id=uuid.uuid4(),
        pharmacy_id=pharmacy.id,
        medicine_id=medicine_id,
        stock_quantity=stock,
        price=12.50,
        batch_number="BATCH-2026-01",
    )
    db_session.add(inv)
    await db_session.commit()
    await db_session.refresh(pharmacy)
    await db_session.refresh(inv)
    return pharmacy, inv


# ============================================================================
# 1. PRESCRIPTION CREATION TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_01_doctor_can_create_prescription(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """1. Authorized verified doctor can issue a digital prescription for a patient."""
    doc_prof = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    med1 = await _seed_medicine(db_session, "Amoxicillin 250mg", "Amoxicillin", "250mg")
    med2 = await _seed_medicine(db_session, "Paracetamol 500mg", "Acetaminophen", "500mg")

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    payload = {
        "patient_id": str(pat_prof.id),
        "notes": "Take after food with water. Monitor temperature.",
        "items": [
            {
                "medicine_id": str(med1.id),
                "dosage": "250mg",
                "frequency": "Thrice daily",
                "duration": "7 days",
                "route": "Oral",
                "instructions": "Complete entire course",
            },
            {
                "medicine_id": str(med2.id),
                "dosage": "500mg",
                "frequency": "As needed",
                "duration": "3 days",
                "route": "Oral",
                "instructions": "Take for fever > 100F",
            },
        ],
    }
    response = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json=payload,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["patient_id"] == str(pat_prof.id)
    assert data["doctor_id"] == str(doc_prof.id)
    assert data["doctor_name"] == "Dr. Gregory House"
    assert data["status"] == "active"
    assert len(data["items"]) == 2
    assert "verification_token" in data
    assert len(data["verification_token"]) > 20
    assert data["items"][0]["medicine_name"] == "Amoxicillin 250mg"
    assert data["items"][1]["medicine_name"] == "Paracetamol 500mg"


@pytest.mark.asyncio
async def test_02_unauthenticated_doctor_request_rejected(client: AsyncClient):
    """2. Unauthenticated request to issue prescription is rejected with 401."""
    response = await client.post(
        "/api/v1/prescriptions",
        json={"patient_id": str(uuid.uuid4()), "items": [{"medicine_id": str(uuid.uuid4())}]},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_03_patient_cannot_create_prescription(
    client: AsyncClient,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """3. Patient role is denied prescription creation (403 Forbidden)."""
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    response = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat_prof.id), "items": [{"medicine_id": str(uuid.uuid4())}]},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_04_pharmacy_admin_cannot_create_prescription(
    client: AsyncClient,
    seed_pharmacy_admin: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """4. Pharmacy staff is denied prescription issuance (403 Forbidden)."""
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_pharmacy_admin["email"], seed_pharmacy_admin["password"])

    response = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat_prof.id), "items": [{"medicine_id": str(uuid.uuid4())}]},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_05_invalid_patient_rejected(
    client: AsyncClient,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """5. Referencing a non-existent patient UUID returns 404 Not Found."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    response = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(uuid.uuid4()), "items": [{"medicine_id": str(uuid.uuid4())}]},
    )
    assert response.status_code == 404
    assert "patient" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_06_unverified_doctor_cannot_create_prescription(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """6. Doctor with PENDING verification status cannot issue prescriptions (403 Forbidden)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"], verified=False)
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    response = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat_prof.id), "items": [{"medicine_id": str(med.id)}]},
    )
    assert response.status_code == 403
    assert "verified" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_07_invalid_appointment_rejected(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """7. Supplying a non-existent appointment UUID returns 404 Not Found."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    response = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "patient_id": str(pat_prof.id),
            "appointment_id": str(uuid.uuid4()),
            "items": [{"medicine_id": str(med.id)}],
        },
    )
    assert response.status_code == 404
    assert "appointment" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_08_appointment_belonging_to_another_doctor_rejected(
    client: AsyncClient,
    seed_doctor: dict,
    seed_doctor_two: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """8. Doctor A cannot attach their prescription to Doctor B's appointment (403 Forbidden)."""
    doc1 = await _seed_doctor_profile(db_session, seed_doctor["id"])
    doc2 = await _seed_doctor_profile(db_session, seed_doctor_two["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)

    # Appointment belongs to Doctor 2
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        patient_user_id=seed_patient["id"],
        doctor_id=doc2.id,
        start_time=now + timedelta(days=1),
        end_time=now + timedelta(days=1, minutes=30),
        status=AppointmentStatus.CONFIRMED,
    )
    db_session.add(appt)
    await db_session.commit()

    # Doctor 1 attempts to use Doctor 2's appointment
    doc1_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    response = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc1_token}"},
        json={
            "patient_id": str(pat_prof.id),
            "appointment_id": str(appt.id),
            "items": [{"medicine_id": str(med.id)}],
        },
    )
    assert response.status_code == 403
    assert "does not belong to this doctor" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_09_appointment_belonging_to_another_patient_rejected(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """9. Attaching an appointment that belongs to a different patient is rejected (403 Forbidden)."""
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat1 = await _seed_patient_profile(db_session, seed_patient["id"])
    pat2 = await _seed_patient_profile(db_session, seed_patient_two["id"])
    med = await _seed_medicine(db_session)

    # Appointment belongs to Patient 2
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        patient_user_id=seed_patient_two["id"],
        doctor_id=doc.id,
        start_time=now + timedelta(days=1),
        end_time=now + timedelta(days=1, minutes=30),
        status=AppointmentStatus.CONFIRMED,
    )
    db_session.add(appt)
    await db_session.commit()

    # Doctor attempts to prescribe for Patient 1 using Patient 2's appointment
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    response = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "patient_id": str(pat1.id),
            "appointment_id": str(appt.id),
            "items": [{"medicine_id": str(med.id)}],
        },
    )
    assert response.status_code == 403
    assert "does not belong to this patient" in response.json()["detail"].lower()


# ============================================================================
# 2. PATIENT RETRIEVAL & IDOR TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_10_patient_can_retrieve_own_prescription(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """10. Patient can retrieve details of their own issued digital prescription."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat_prof = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat_prof.id), "items": [{"medicine_id": str(med.id)}]},
    )
    rx_id = create_res.json()["id"]

    # Patient retrieves prescription
    get_res = await client.get(
        f"/api/v1/prescriptions/{rx_id}",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert get_res.status_code == 200
    data = get_res.json()
    assert data["id"] == rx_id
    assert data["doctor_name"] == "Dr. Gregory House"
    assert len(data["items"]) == 1


@pytest.mark.asyncio
async def test_11_patient_cannot_retrieve_another_patient_prescription(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """11. Patient B attempting to access Patient A's prescription receives 404 (IDOR protection)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat1 = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    med = await _seed_medicine(db_session)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pat2_token = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat1.id), "items": [{"medicine_id": str(med.id)}]},
    )
    rx_id = create_res.json()["id"]

    # Patient 2 attempts access
    res = await client.get(
        f"/api/v1/prescriptions/{rx_id}",
        headers={"Authorization": f"Bearer {pat2_token}"},
    )
    assert res.status_code == 404
    assert "not found" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_12_patient_can_list_own_prescriptions(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """12. Patient listing returns only their own prescriptions."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id)}]},
    )

    list_res = await client.get(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1
    assert list_res.json()["items"][0]["patient_id"] == str(pat.id)


@pytest.mark.asyncio
async def test_13_patient_cannot_query_another_patient_prescriptions_via_filter(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """13. Patient querying with another patient's ID filter receives 403 Forbidden."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    pat2 = await _seed_patient_profile(db_session, seed_patient_two["id"])

    pat1_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    res = await client.get(
        f"/api/v1/prescriptions?patient_id={pat2.id}",
        headers={"Authorization": f"Bearer {pat1_token}"},
    )
    assert res.status_code == 403


# ============================================================================
# 3. DOCTOR ACCESS & IDOR TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_14_doctor_can_retrieve_own_issued_prescription(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """14. Doctor can retrieve details of prescriptions they issued."""
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id)}]},
    )
    rx_id = create_res.json()["id"]

    get_res = await client.get(
        f"/api/v1/prescriptions/{rx_id}",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert get_res.status_code == 200
    assert get_res.json()["doctor_id"] == str(doc.id)


@pytest.mark.asyncio
async def test_15_doctor_cannot_access_unrelated_doctor_prescription(
    client: AsyncClient,
    seed_doctor: dict,
    seed_doctor_two: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """15. Doctor B cannot access Doctor A's prescription without a clinical relationship (404 Not Found)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_doctor_profile(db_session, seed_doctor_two["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)

    doc1_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    doc2_token = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc1_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id)}]},
    )
    rx_id = create_res.json()["id"]

    # Doctor 2 attempts access
    res = await client.get(
        f"/api/v1/prescriptions/{rx_id}",
        headers={"Authorization": f"Bearer {doc2_token}"},
    )
    assert res.status_code == 404


# ============================================================================
# 4. PHARMACY VERIFICATION & DISPENSING TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_16_authorized_pharmacy_can_verify_prescription_token(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_pharmacy_admin: dict,
    db_session: AsyncSession,
):
    """16. Pharmacy staff can cryptographically verify signed prescription tokens."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pharm_token = await _get_token(client, seed_pharmacy_admin["email"], seed_pharmacy_admin["password"])

    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id)}]},
    )
    token = create_res.json()["verification_token"]
    rx_id = create_res.json()["id"]

    verify_res = await client.post(
        "/api/v1/prescriptions/verify-token",
        headers={"Authorization": f"Bearer {pharm_token}"},
        json={"token": token},
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["id"] == rx_id
    assert verify_res.json()["status"] == "active"


@pytest.mark.asyncio
async def test_17_unauthorized_user_cannot_verify_token(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """17. Patient and unauthenticated visitors cannot verify prescription tokens (403 / 401)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id)}]},
    )
    token = create_res.json()["verification_token"]

    # Patient attempt
    p_res = await client.post(
        "/api/v1/prescriptions/verify-token",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"token": token},
    )
    assert p_res.status_code == 403

    # Unauthenticated attempt
    anon_res = await client.post(
        "/api/v1/prescriptions/verify-token",
        json={"token": token},
    )
    assert anon_res.status_code == 401


@pytest.mark.asyncio
async def test_18_invalid_token_rejected(
    client: AsyncClient,
    seed_pharmacy_admin: dict,
):
    """18. Malformed or invalid token strings return 400 Bad Request."""
    pharm_token = await _get_token(client, seed_pharmacy_admin["email"], seed_pharmacy_admin["password"])
    res = await client.post(
        "/api/v1/prescriptions/verify-token",
        headers={"Authorization": f"Bearer {pharm_token}"},
        json={"token": "completely.invalid.token.signature"},
    )
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_19_pharmacy_can_dispense_prescription_with_sufficient_stock(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_pharmacy_admin: dict,
    db_session: AsyncSession,
):
    """19. Pharmacy staff successfully dispenses prescription and stock is decremented atomically."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)
    pharmacy, inv = await _seed_pharmacy_with_inventory(db_session, med.id, stock=5)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pharm_token = await _get_token(client, seed_pharmacy_admin["email"], seed_pharmacy_admin["password"])

    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id)}]},
    )
    rx_id = create_res.json()["id"]

    # Dispense prescription specifying fulfilling pharmacy
    disp_res = await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers={"Authorization": f"Bearer {pharm_token}"},
        json={"pharmacy_id": str(pharmacy.id)},
    )
    assert disp_res.status_code == 200
    assert disp_res.json()["status"] == "dispensed"

    # Verify inventory stock was decremented from 5 to 4
    await db_session.refresh(inv)
    assert inv.stock_quantity == 4


@pytest.mark.asyncio
async def test_20_repeated_dispense_attempt_rejected(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_pharmacy_admin: dict,
    db_session: AsyncSession,
):
    """20. Dispensing an already dispensed prescription returns 400 and prevents duplicate deduction."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)
    pharmacy, inv = await _seed_pharmacy_with_inventory(db_session, med.id, stock=5)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pharm_token = await _get_token(client, seed_pharmacy_admin["email"], seed_pharmacy_admin["password"])

    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id)}]},
    )
    rx_id = create_res.json()["id"]

    # First dispense
    d1 = await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers={"Authorization": f"Bearer {pharm_token}"},
        json={"pharmacy_id": str(pharmacy.id)},
    )
    assert d1.status_code == 200

    # Second dispense attempt
    d2 = await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers={"Authorization": f"Bearer {pharm_token}"},
        json={"pharmacy_id": str(pharmacy.id)},
    )
    assert d2.status_code == 400
    assert "already been dispensed" in d2.json()["detail"].lower()

    # Stock quantity remains 4 (not double-decremented)
    await db_session.refresh(inv)
    assert inv.stock_quantity == 4


@pytest.mark.asyncio
async def test_21_insufficient_stock_prevents_dispensing(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_pharmacy_admin: dict,
    db_session: AsyncSession,
):
    """21. When stock is 0, dispensing fails with 400 INSUFFICIENT_STOCK."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)
    pharmacy, inv = await _seed_pharmacy_with_inventory(db_session, med.id, stock=0)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pharm_token = await _get_token(client, seed_pharmacy_admin["email"], seed_pharmacy_admin["password"])

    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id)}]},
    )
    rx_id = create_res.json()["id"]

    disp_res = await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers={"Authorization": f"Bearer {pharm_token}"},
        json={"pharmacy_id": str(pharmacy.id)},
    )
    assert disp_res.status_code == 400
    assert "insufficient stock" in disp_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_22_cancelled_prescription_cannot_be_dispensed(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_pharmacy_admin: dict,
    db_session: AsyncSession,
):
    """22. Cancelled prescription cannot be dispensed (400 Bad Request)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)
    pharmacy, _ = await _seed_pharmacy_with_inventory(db_session, med.id, stock=10)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pharm_token = await _get_token(client, seed_pharmacy_admin["email"], seed_pharmacy_admin["password"])

    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id)}]},
    )
    rx_id = create_res.json()["id"]

    # Pharmacy updates status to cancelled
    await client.patch(
        f"/api/v1/prescriptions/{rx_id}/status",
        headers={"Authorization": f"Bearer {pharm_token}"},
        json={"status": "cancelled"},
    )

    # Attempt to dispense
    disp_res = await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers={"Authorization": f"Bearer {pharm_token}"},
        json={"pharmacy_id": str(pharmacy.id)},
    )
    assert disp_res.status_code == 400
    assert "cancelled" in disp_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_23_expired_prescription_cannot_be_dispensed(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_pharmacy_admin: dict,
    db_session: AsyncSession,
):
    """23. Expired prescription cannot be dispensed (400 Bad Request)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)
    pharmacy, _ = await _seed_pharmacy_with_inventory(db_session, med.id, stock=10)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pharm_token = await _get_token(client, seed_pharmacy_admin["email"], seed_pharmacy_admin["password"])

    past_date = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "expires_at": past_date, "items": [{"medicine_id": str(med.id)}]},
    )
    rx_id = create_res.json()["id"]

    # Attempt to dispense
    disp_res = await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers={"Authorization": f"Bearer {pharm_token}"},
        json={"pharmacy_id": str(pharmacy.id)},
    )
    assert disp_res.status_code == 400
    assert "expired" in disp_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_24_pharmacy_can_update_prescription_status(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_pharmacy_admin: dict,
    db_session: AsyncSession,
):
    """24. Pharmacy staff can update prescription status (e.g. to cancelled)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pharm_token = await _get_token(client, seed_pharmacy_admin["email"], seed_pharmacy_admin["password"])

    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id)}]},
    )
    rx_id = create_res.json()["id"]

    res = await client.patch(
        f"/api/v1/prescriptions/{rx_id}/status",
        headers={"Authorization": f"Bearer {pharm_token}"},
        json={"status": "cancelled"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "cancelled"


@pytest.mark.asyncio
async def test_25_dispensed_prescription_status_cannot_be_modified(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    seed_pharmacy_admin: dict,
    db_session: AsyncSession,
):
    """25. Terminal state protection: Dispensed prescription status cannot be changed (400 Bad Request)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)
    pharmacy, _ = await _seed_pharmacy_with_inventory(db_session, med.id, stock=5)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pharm_token = await _get_token(client, seed_pharmacy_admin["email"], seed_pharmacy_admin["password"])

    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id)}]},
    )
    rx_id = create_res.json()["id"]

    # Dispense
    await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers={"Authorization": f"Bearer {pharm_token}"},
        json={"pharmacy_id": str(pharmacy.id)},
    )

    # Attempt status modification
    mod_res = await client.patch(
        f"/api/v1/prescriptions/{rx_id}/status",
        headers={"Authorization": f"Bearer {pharm_token}"},
        json={"status": "cancelled"},
    )
    assert mod_res.status_code == 400
    assert "dispensed" in mod_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_26_patient_cannot_dispense_or_update_status(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """26. Patient role is denied dispensing and status update actions (403 Forbidden)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    create_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id)}]},
    )
    rx_id = create_res.json()["id"]

    # Patient tries to dispense
    d_res = await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert d_res.status_code == 403

    # Patient tries to update status
    s_res = await client.patch(
        f"/api/v1/prescriptions/{rx_id}/status",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"status": "cancelled"},
    )
    assert s_res.status_code == 403


# ============================================================================
# 5. VALIDATION & SECURITY AUDIT TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_27_empty_items_list_rejected(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """27. Prescriptions must contain at least 1 item (rejected with 422)."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": []},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_28_invalid_medicine_id_rejected(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """28. Supplying non-existent medicine UUID returns 404 Not Found."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(uuid.uuid4())}]},
    )
    assert res.status_code == 404
    assert "medicine" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_29_extra_fields_rejected_mass_assignment_block(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """29. Injected fields (e.g. status, doctor_id) are rejected with 422 Unprocessable Entity."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "patient_id": str(pat.id),
            "doctor_id": str(uuid.uuid4()),  # Injected
            "status": "dispensed",            # Injected
            "items": [{"medicine_id": str(med.id)}],
        },
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_30_security_responses_do_not_expose_secrets(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """30. Prescription responses never contain password hashes or security credentials."""
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    med = await _seed_medicine(db_session)
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "items": [{"medicine_id": str(med.id)}]},
    )
    assert res.status_code == 201
    text = res.text.lower()
    assert "password" not in text
    assert "argon2" not in text
    assert "hashed_password" not in text


@pytest.mark.asyncio
async def test_31_jwt_remains_free_of_phi(
    client: AsyncClient,
    seed_doctor: dict,
):
    """31. Authentication JWT tokens contain zero clinical or prescription data."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    payload = decode_token(token)

    allowed_keys = {"sub", "type", "jti", "iat", "exp"}
    assert set(payload.keys()) == allowed_keys
    for forbidden in ["prescription", "medicine", "dosage", "drug", "rx", "phi"]:
        assert forbidden not in payload


# ============================================================================
# 6. PHARMACY CATALOGUE & INVENTORY TESTS
# ============================================================================


@pytest.mark.asyncio
async def test_32_pharmacy_and_medicine_catalogue_endpoints(
    client: AsyncClient,
    seed_admin: dict,
    db_session: AsyncSession,
):
    """32. Admin can register pharmacy, add medicines, and query directory & inventory."""
    admin_token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    # Register pharmacy
    p_res = await client.post(
        "/api/v1/pharmacy",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"name": "Apollo Care Pharmacy", "city": "Bangalore", "phone": "+918888888888"},
    )
    assert p_res.status_code == 201
    pharm_id = p_res.json()["id"]

    # Add medicine
    m_res = await client.post(
        "/api/v1/pharmacy/medicines",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"name": "Ibuprofen 400mg", "generic_name": "Ibuprofen", "strength": "400mg"},
    )
    assert m_res.status_code == 201
    med_id = m_res.json()["id"]

    # Public list pharmacies
    list_p = await client.get("/api/v1/pharmacy?city=Bangalore")
    assert list_p.status_code == 200
    assert any(p["id"] == pharm_id for p in list_p.json())

    # Public search medicines
    list_m = await client.get("/api/v1/pharmacy/medicines?search=ibuprofen")
    assert list_m.status_code == 200
    assert any(m["id"] == med_id for m in list_m.json())
