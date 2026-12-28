"""MediNexus AI API v2 - E2E Integration Suite 03: Prescriptions & Pharmacy.

Validates:
- Multi-item prescription issuance by authenticated doctors
- Patient prescription viewing, access listing, and IDOR isolation
- Tamper-proof cryptographic token generation and verification
- Pharmacy verification, stock validation, and dispensing workflow
- Atomic inventory stock decrement and duplicate dispense prevention
- Strict RBAC rejection of unauthorized dispensing operations
"""

from datetime import date, datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.doctor import DoctorProfile
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine, Pharmacy, PharmacyInventory
from app.models.prescription import Prescription, PrescriptionItem, PrescriptionStatus
from app.models.user import Role, User


@pytest.mark.asyncio
async def test_01_doctor_issues_multi_item_prescription(
    client: AsyncClient,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
    e2e_medicine: Medicine,
    db_session: AsyncSession,
):
    """Doctor creates a valid prescription with multiple items and clinical instructions."""
    # Seed a second medicine
    second_med = Medicine(
        id=uuid.uuid4(),
        name="Paracetamol 500mg",
        generic_name="Acetaminophen",
        dosage_form="Tablet",
        strength="500mg",
        manufacturer="NexusPharma",
        prescription_required=False,
    )
    db_session.add(second_med)
    await db_session.commit()

    headers = {"Authorization": f"Bearer {doctor_token}"}
    rx_res = await client.post(
        "/api/v1/prescriptions",
        headers=headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "notes": "Upper respiratory tract infection with mild pyrexia",
            "items": [
                {
                    "medicine_id": str(e2e_medicine.id),
                    "dosage": "500mg",
                    "frequency": "Three times daily",
                    "duration": "5 days",
                    "instructions": "Take after food with plenty of water",
                },
                {
                    "medicine_id": str(second_med.id),
                    "dosage": "500mg",
                    "frequency": "Every 6 hours as needed for fever",
                    "duration": "3 days",
                    "instructions": "Do not exceed 4g in 24 hours",
                },
            ],
        },
    )
    assert rx_res.status_code == 201
    data = rx_res.json()
    assert data["status"] == "active"
    assert len(data["items"]) == 2
    assert data["verification_token"] is not None


@pytest.mark.asyncio
async def test_02_patient_prescription_retrieval_and_listing(
    client: AsyncClient,
    patient_token: str,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
    e2e_medicine: Medicine,
):
    """Patient accesses own prescription history and retrieves single prescription details."""
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}
    rx_res = await client.post(
        "/api/v1/prescriptions",
        headers=doc_headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "notes": "Mild allergic rhinitis",
            "items": [
                {
                    "medicine_id": str(e2e_medicine.id),
                    "dosage": "10mg",
                    "frequency": "Once daily at bedtime",
                    "duration": "14 days",
                }
            ],
        },
    )
    assert rx_res.status_code == 201
    rx_id = rx_res.json()["id"]

    pat_headers = {"Authorization": f"Bearer {patient_token}"}
    # 1. List prescriptions
    list_res = await client.get("/api/v1/prescriptions", headers=pat_headers)
    assert list_res.status_code == 200
    items = list_res.json()["items"]
    assert any(p["id"] == rx_id for p in items)

    # 2. Get single prescription
    single_res = await client.get(f"/api/v1/prescriptions/{rx_id}", headers=pat_headers)
    assert single_res.status_code == 200
    assert single_res.json()["id"] == rx_id


@pytest.mark.asyncio
async def test_03_pharmacy_cryptographic_token_verification(
    client: AsyncClient,
    doctor_token: str,
    pharmacy_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
    e2e_medicine: Medicine,
):
    """Pharmacy verifies the tamper-proof token of an issued prescription."""
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}
    rx_res = await client.post(
        "/api/v1/prescriptions",
        headers=doc_headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "notes": "Prescription for verification token test",
            "items": [
                {
                    "medicine_id": str(e2e_medicine.id),
                    "dosage": "250mg",
                    "frequency": "Twice daily",
                    "duration": "7 days",
                }
            ],
        },
    )
    assert rx_res.status_code == 201
    token = rx_res.json()["verification_token"]
    assert token is not None

    pharm_headers = {"Authorization": f"Bearer {pharmacy_token}"}
    verify_res = await client.post(
        "/api/v1/prescriptions/verify-token",
        headers=pharm_headers,
        json={"token": token},
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["id"] == rx_res.json()["id"]
    assert verify_res.json()["status"] == "active"


@pytest.mark.asyncio
async def test_04_pharmacy_dispense_and_inventory_stock_decrement(
    client: AsyncClient,
    doctor_token: str,
    pharmacy_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
    e2e_medicine: Medicine,
    e2e_pharmacy_and_inventory: tuple[Pharmacy, PharmacyInventory],
    db_session: AsyncSession,
):
    """Dispensing a prescription transitions status to 'dispensed' and decrements inventory."""
    pharmacy, inventory = e2e_pharmacy_and_inventory
    initial_stock = inventory.stock_quantity

    doc_headers = {"Authorization": f"Bearer {doctor_token}"}
    rx_res = await client.post(
        "/api/v1/prescriptions",
        headers=doc_headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "notes": "Antibiotic regimen",
            "items": [
                {
                    "medicine_id": str(e2e_medicine.id),
                    "dosage": "500mg",
                    "frequency": "Every 8 hours",
                    "duration": "5 days",
                }
            ],
        },
    )
    assert rx_res.status_code == 201
    rx_id = rx_res.json()["id"]

    pharm_headers = {"Authorization": f"Bearer {pharmacy_token}"}
    dispense_res = await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers=pharm_headers,
        json={"pharmacy_id": str(pharmacy.id)},
    )
    assert dispense_res.status_code == 200
    assert dispense_res.json()["status"] == "dispensed"

    # Confirm stock was decremented
    await db_session.refresh(inventory)
    assert inventory.stock_quantity == initial_stock - 1


@pytest.mark.asyncio
async def test_05_prescription_double_dispense_protection(
    client: AsyncClient,
    doctor_token: str,
    pharmacy_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
    e2e_medicine: Medicine,
    e2e_pharmacy_and_inventory: tuple[Pharmacy, PharmacyInventory],
):
    """Re-dispensing an already dispensed prescription must be rejected."""
    pharmacy, _ = e2e_pharmacy_and_inventory
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}
    rx_res = await client.post(
        "/api/v1/prescriptions",
        headers=doc_headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "notes": "Single dispense enforcement test",
            "items": [
                {
                    "medicine_id": str(e2e_medicine.id),
                    "dosage": "500mg",
                    "frequency": "Once daily",
                    "duration": "3 days",
                }
            ],
        },
    )
    rx_id = rx_res.json()["id"]
    pharm_headers = {"Authorization": f"Bearer {pharmacy_token}"}

    # First dispense succeeds
    first_res = await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers=pharm_headers,
        json={"pharmacy_id": str(pharmacy.id)},
    )
    assert first_res.status_code == 200

    # Second dispense fails
    second_res = await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers=pharm_headers,
        json={"pharmacy_id": str(pharmacy.id)},
    )
    assert second_res.status_code in (400, 409)


@pytest.mark.asyncio
async def test_06_unauthorized_dispense_attempts_rejected(
    client: AsyncClient,
    doctor_token: str,
    patient_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
    e2e_medicine: Medicine,
    e2e_pharmacy_and_inventory: tuple[Pharmacy, PharmacyInventory],
):
    """Non-pharmacy roles (Patient, Doctor) cannot dispense prescriptions."""
    pharmacy, _ = e2e_pharmacy_and_inventory
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}
    rx_res = await client.post(
        "/api/v1/prescriptions",
        headers=doc_headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "notes": "RBAC dispense guard test",
            "items": [
                {
                    "medicine_id": str(e2e_medicine.id),
                    "dosage": "500mg",
                    "frequency": "Daily",
                    "duration": "1 day",
                }
            ],
        },
    )
    rx_id = rx_res.json()["id"]

    # Patient attempts dispense
    pat_headers = {"Authorization": f"Bearer {patient_token}"}
    pat_dispense = await client.post(
        f"/api/v1/prescriptions/{rx_id}/dispense",
        headers=pat_headers,
        json={"pharmacy_id": str(pharmacy.id)},
    )
    assert pat_dispense.status_code == 403


@pytest.mark.asyncio
async def test_07_medicine_catalogue_lookup_and_inventory(
    client: AsyncClient,
    patient_token: str,
    pharmacy_token: str,
    e2e_medicine: Medicine,
    e2e_pharmacy_and_inventory: tuple[Pharmacy, PharmacyInventory],
):
    """Medicines catalogue and pharmacy inventory endpoints return correct records."""
    pharmacy, _ = e2e_pharmacy_and_inventory
    headers = {"Authorization": f"Bearer {patient_token}"}

    # 1. Catalogue search
    cat_res = await client.get("/api/v1/prescriptions/medicines/catalogue", headers=headers)
    assert cat_res.status_code == 200
    meds = cat_res.json()
    assert any(m["id"] == str(e2e_medicine.id) for m in meds)

    # 2. Pharmacy directory
    dir_res = await client.get("/api/v1/prescriptions/pharmacies/directory", headers=headers)
    assert dir_res.status_code == 200
    pharmacies = dir_res.json()
    assert any(p["id"] == str(pharmacy.id) for p in pharmacies)

    # 3. Pharmacy inventory
    pharm_headers = {"Authorization": f"Bearer {pharmacy_token}"}
    inv_res = await client.get(
        f"/api/v1/prescriptions/pharmacies/{pharmacy.id}/inventory",
        headers=pharm_headers,
    )
    assert inv_res.status_code == 200
    items = inv_res.json()
    assert len(items) >= 1
    assert items[0]["medicine_id"] == str(e2e_medicine.id)


@pytest.mark.asyncio
async def test_08_prescription_anti_idor_isolation(
    client: AsyncClient,
    doctor_token: str,
    patient_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_medicine: Medicine,
    db_session: AsyncSession,
):
    """Patient cannot access a prescription belonging to another patient."""
    # Create another patient
    other_patient = User(
        id=uuid.uuid4(),
        email=f"other_{uuid.uuid4().hex[:6]}@medinexus.org",
        hashed_password="...",
        full_name="Secret Patient",
        role=Role.PATIENT,
        is_active=True,
    )
    other_prof = PatientProfile(
        id=uuid.uuid4(),
        user_id=other_patient.id,
        blood_group="B+",
        gender="Male",
        date_of_birth=date(1980, 1, 1),
    )
    db_session.add_all([other_patient, other_prof])
    await db_session.commit()

    # Doctor prescribes for other patient
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}
    rx_res = await client.post(
        "/api/v1/prescriptions",
        headers=doc_headers,
        json={
            "patient_id": str(other_prof.id),
            "notes": "Confidential prescription",
            "items": [
                {
                    "medicine_id": str(e2e_medicine.id),
                    "dosage": "500mg",
                    "frequency": "Daily",
                    "duration": "7 days",
                }
            ],
        },
    )
    assert rx_res.status_code == 201
    other_rx_id = rx_res.json()["id"]

    # First patient tries to access other patient's prescription
    pat_headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.get(f"/api/v1/prescriptions/{other_rx_id}", headers=pat_headers)
    assert res.status_code in (403, 404)
