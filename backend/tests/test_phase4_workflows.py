import uuid
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.clinical import (
    LaboratoryRecord,
    LabOrder,
    LabResult,
    LabTest,
    Medicine,
    Pharmacy,
    PharmacyInventory,
    Prescription,
    PrescriptionItem,
)
from app.models.profiles import DoctorProfile, PatientProfile, Verification
from app.models.user import Role, User
from tests.conftest import auth, signup


@pytest.fixture
async def workflow_setup(client):
    """Sets up an admin, a lab admin, a pharmacy admin, a doctor, and patients in test DB."""
    # 1. System Admin
    admin_tok = await signup(client, "sysadmin@medinexus.health", "PATIENT", "Sys Admin")
    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(User.email == "sysadmin@medinexus.health"))).scalar_one()
        u.role = Role.SYSTEM_ADMIN
        await s.commit()

    # 2. Lab Admin
    lab_admin_tok = await signup(client, "labadmin@medinexus.health", "PATIENT", "Lab Manager")
    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(User.email == "labadmin@medinexus.health"))).scalar_one()
        u.role = Role.LAB_ADMIN
        await s.commit()

    # 3. Pharmacy Admin
    pharm_admin_tok = await signup(client, "pharmadmin@medinexus.health", "PATIENT", "Chief Pharmacist")
    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(User.email == "pharmadmin@medinexus.health"))).scalar_one()
        u.role = Role.PHARMACY_ADMIN
        await s.commit()

    # 4. Verified Doctor
    doctor_tok = await signup(client, "dr.workflow@medinexus.health", "DOCTOR", "Dr. Workflow")
    async with SessionLocal() as s:
        doc_prof = (await s.execute(select(DoctorProfile).join(User).where(User.email == "dr.workflow@medinexus.health"))).scalar_one()
        doc_prof.verification = Verification.VERIFIED
        doctor_id = str(doc_prof.id)
        await s.commit()

    # 5. Patient
    patient_tok = await signup(client, "patient.workflow@medinexus.health", "PATIENT", "Alice Workflow")
    async with SessionLocal() as s:
        p = (await s.execute(select(PatientProfile).join(User).where(User.email == "patient.workflow@medinexus.health"))).scalar_one()
        patient_id = str(p.id)

    return {
        "admin_tok": admin_tok,
        "lab_admin_tok": lab_admin_tok,
        "pharm_admin_tok": pharm_admin_tok,
        "doctor_tok": doctor_tok,
        "doctor_id": doctor_id,
        "patient_tok": patient_tok,
        "patient_id": patient_id,
    }


# ============================================================================
# Step 2: Laboratory Staff Portal & Workflows
# ============================================================================

async def test_laboratory_order_workflow_transitions(client, workflow_setup):
    admin_tok = workflow_setup["admin_tok"]
    lab_admin_tok = workflow_setup["lab_admin_tok"]
    patient_tok = workflow_setup["patient_tok"]
    patient_id = workflow_setup["patient_id"]

    # 1. Setup Lab & Test
    lab_res = await client.post(
        "/api/v1/laboratory",
        json={"name": "Apex Pathology Labs", "city": "Mumbai"},
        headers=auth(admin_tok),
    )
    assert lab_res.status_code == 201
    lab_id = lab_res.json()["data"]["id"]

    test_res = await client.post(
        f"/api/v1/laboratory/{lab_id}/tests",
        json={"name": "Lipid Profile Panel", "price": 450.0},
        headers=auth(admin_tok),
    )
    assert test_res.status_code == 201
    test_id = test_res.json()["data"]["id"]

    # 2. Patient creates Lab Order -> status 'ordered'
    order_res = await client.post(
        "/api/v1/laboratory/orders",
        json={"laboratoryId": lab_id, "testIds": [test_id], "orderNotes": "Fasting sample"},
        headers=auth(patient_tok),
    )
    assert order_res.status_code == 201
    order = order_res.json()["data"]
    order_id = order["id"]
    assert order["status"] == "ordered"
    result_id = order["results"][0]["id"]

    # 3. Lab Admin lists orders with status filter
    filter_res = await client.get("/api/v1/laboratory/orders?status=ordered", headers=auth(lab_admin_tok))
    assert filter_res.status_code == 200
    matched_ids = [o["id"] for o in filter_res.json()["data"]]
    assert order_id in matched_ids

    # 4. Lab Admin advances status: 'ordered' -> 'in_progress'
    trans_res = await client.patch(
        f"/api/v1/laboratory/orders/{order_id}/status",
        json={"status": "in_progress"},
        headers=auth(lab_admin_tok),
    )
    assert trans_res.status_code == 200
    assert trans_res.json()["data"]["status"] == "in_progress"

    # 5. Lab Admin enters results
    results_payload = {
        "results": [
            {
                "resultId": result_id,
                "resultValue": "185",
                "unit": "mg/dL",
                "referenceRange": "< 200 mg/dL",
                "status": "completed",
            }
        ]
    }
    enter_res = await client.put(
        f"/api/v1/laboratory/orders/{order_id}/results",
        json=results_payload,
        headers=auth(lab_admin_tok),
    )
    assert enter_res.status_code == 200
    updated_results = enter_res.json()["data"]["results"]
    assert updated_results[0]["resultValue"] == "185"
    assert updated_results[0]["unit"] == "mg/dL"
    assert updated_results[0]["referenceRange"] == "< 200 mg/dL"

    # 6. Lab Admin completes order: 'in_progress' -> 'completed'
    complete_res = await client.patch(
        f"/api/v1/laboratory/orders/{order_id}/status",
        json={"status": "completed"},
        headers=auth(lab_admin_tok),
    )
    assert complete_res.status_code == 200
    assert complete_res.json()["data"]["status"] == "completed"

    # 7. Terminal status check: cannot transition completed order
    fail_res = await client.patch(
        f"/api/v1/laboratory/orders/{order_id}/status",
        json={"status": "in_progress"},
        headers=auth(lab_admin_tok),
    )
    assert fail_res.status_code == 400


# ============================================================================
# Step 3: Pharmacy Staff Portal & Dispensing Workflows
# ============================================================================

async def test_pharmacy_prescription_dispensing_workflow(client, workflow_setup):
    admin_tok = workflow_setup["admin_tok"]
    pharm_admin_tok = workflow_setup["pharm_admin_tok"]
    doctor_tok = workflow_setup["doctor_tok"]
    patient_id = workflow_setup["patient_id"]

    # 1. Setup Pharmacy & Medicine Formulary
    pharm_res = await client.post(
        "/api/v1/pharmacy",
        json={"name": "Apollo Care Pharmacy", "city": "Bengaluru"},
        headers=auth(admin_tok),
    )
    assert pharm_res.status_code == 201
    pharmacy_id = pharm_res.json()["data"]["id"]

    med_res = await client.post(
        "/api/v1/pharmacy/medicines",
        json={"name": "Metformin HCl", "strength": "500mg", "dosageForm": "Tablet"},
        headers=auth(admin_tok),
    )
    assert med_res.status_code == 201
    medicine_id = med_res.json()["data"]["id"]

    # Seed Inventory in DB: stock = 10
    async with SessionLocal() as s:
        inv = PharmacyInventory(
            pharmacy_id=uuid.UUID(pharmacy_id),
            medicine_id=uuid.UUID(medicine_id),
            stock_quantity=10,
            price=25.0,
        )
        s.add(inv)
        await s.commit()

    # 2. Doctor issues prescription
    rx_res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": patient_id,
            "notes": "Take with meals",
            "items": [{"medicineId": medicine_id, "dosage": "500mg", "frequency": "BID", "duration": "30 days"}],
        },
        headers=auth(doctor_tok),
    )
    assert rx_res.status_code == 201
    rx_id = rx_res.json()["data"]["id"]
    assert rx_res.json()["data"]["status"] == "active"

    # 3. Pharmacy staff lists queue with status=active
    queue_res = await client.get("/api/v1/pharmacy/prescriptions?status=active", headers=auth(pharm_admin_tok))
    assert queue_res.status_code == 200
    assert any(p["id"] == rx_id for p in queue_res.json()["data"])

    # 4. Pharmacy staff dispenses prescription with inventory deduction
    dispense_res = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/dispense",
        json={"pharmacyId": pharmacy_id},
        headers=auth(pharm_admin_tok),
    )
    assert dispense_res.status_code == 200
    assert dispense_res.json()["data"]["status"] == "dispensed"

    # 5. Check inventory decremented to 9
    async with SessionLocal() as s:
        inv_check = (
            await s.execute(
                select(PharmacyInventory).where(
                    PharmacyInventory.pharmacy_id == uuid.UUID(pharmacy_id),
                    PharmacyInventory.medicine_id == uuid.UUID(medicine_id),
                )
            )
        ).scalar_one()
        assert inv_check.stock_quantity == 9

    # 6. Safe duplicate-processing prevention: Attempting to dispense again fails with 400 ALREADY_DISPENSED
    dup_res = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/dispense",
        json={"pharmacyId": pharmacy_id},
        headers=auth(pharm_admin_tok),
    )
    assert dup_res.status_code == 400
    assert dup_res.json()["error"]["code"] == "ALREADY_DISPENSED"



async def test_pharmacy_cancellation_and_rbac_protection(client, workflow_setup):
    doctor_tok = workflow_setup["doctor_tok"]
    patient_tok = workflow_setup["patient_tok"]
    pharm_admin_tok = workflow_setup["pharm_admin_tok"]
    patient_id = workflow_setup["patient_id"]
    admin_tok = workflow_setup["admin_tok"]

    # 1. Setup medicine & prescription
    med_res = await client.post(
        "/api/v1/pharmacy/medicines",
        json={"name": "Amoxicillin", "strength": "250mg"},
        headers=auth(admin_tok),
    )
    med_id = med_res.json()["data"]["id"]

    rx_res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={"patientId": patient_id, "items": [{"medicineId": med_id, "dosage": "250mg"}]},
        headers=auth(doctor_tok),
    )
    rx_id = rx_res.json()["data"]["id"]

    # 2. RBAC: Patient attempts to dispense -> 403 Forbidden
    patient_dispense = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/dispense",
        json={},
        headers=auth(patient_tok),
    )
    assert patient_dispense.status_code == 403

    # 3. RBAC: Doctor attempts to dispense -> 403 Forbidden
    doc_dispense = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/dispense",
        json={},
        headers=auth(doctor_tok),
    )
    assert doc_dispense.status_code == 403

    # 4. Pharmacy Admin cancels prescription
    cancel_res = await client.patch(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/status",
        json={"status": "cancelled"},
        headers=auth(pharm_admin_tok),
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["data"]["status"] == "cancelled"

    # 5. Cannot dispense cancelled prescription
    dispense_cancelled = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/dispense",
        json={},
        headers=auth(pharm_admin_tok),
    )
    assert dispense_cancelled.status_code == 400
    assert dispense_cancelled.json()["error"]["code"] == "PRESCRIPTION_CANCELLED"

