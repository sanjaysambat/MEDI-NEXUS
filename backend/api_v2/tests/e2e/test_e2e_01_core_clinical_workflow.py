"""MediNexus AI API v2 - End-to-End Core Clinical Workflow Tests.

Verifies the complete canonical multi-domain patient journey:
Registration -> Profile -> Doctor Directory -> Appointment Booking ->
Consultation -> Prescription -> Pharmacy Verification & Dispense ->
Diagnostic Lab Order -> Specimen & Result -> EHR Clinical Timeline ->
Clinical AI Decision Support -> Consent Governance -> FHIR Bundle Export ->
Audit Trail & Analytics Verification.
"""

from datetime import date, datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.doctor import DoctorProfile
from app.models.hospital import Hospital
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine, Pharmacy, PharmacyInventory
from app.models.prescription import Prescription, PrescriptionItem, PrescriptionStatus
from app.models.user import Role, User


@pytest.mark.asyncio
async def test_01_patient_registration_and_profile_setup(client: AsyncClient):
    """E2E Step 1: Patient registers new account, logs in, and creates patient profile."""
    # 1. Register new patient
    patient_email = f"e2e_patient_{uuid.uuid4().hex[:8]}@medinexus.org"
    password = "PatientSecurePass123!"
    reg_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": patient_email,
            "password": password,
            "full_name": "Eleanor Vance",
            "phone": "+15551112233",
            "role": "PATIENT",
        },
    )
    assert reg_res.status_code == 201
    user_id = reg_res.json()["id"]

    # 2. Login to obtain access token
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": patient_email, "password": password},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    auth_headers = {"Authorization": f"Bearer {token}"}

    # 3. Create profile
    profile_res = await client.post(
        "/api/v1/patients/profile",
        headers=auth_headers,
        json={
            "blood_group": "B+",
            "date_of_birth": "1992-04-15",
            "emergency_notes": "Emergency contact: Thomas Vance +15559990011",
            "city": "Boston",
            "state": "MA",
        },
    )
    assert profile_res.status_code == 201
    profile_data = profile_res.json()
    assert profile_data["blood_group"] == "B+"
    assert profile_data["city"] == "Boston"

    # 4. Fetch self profile
    get_profile = await client.get("/api/v1/patients/profile", headers=auth_headers)
    assert get_profile.status_code == 200
    assert get_profile.json()["id"] == profile_data["id"]


@pytest.mark.asyncio
async def test_02_doctor_discovery_and_appointment_booking(
    client: AsyncClient,
    seed_patient: dict,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
    e2e_doctor_profile: DoctorProfile,
):
    """E2E Step 2: Patient discovers doctor in directory and books consultation."""
    auth_headers = {"Authorization": f"Bearer {patient_token}"}

    # 1. Search doctor directory
    directory_res = await client.get("/api/v1/doctors", headers=auth_headers)
    assert directory_res.status_code == 200
    doctors = directory_res.json()["items"]
    assert len(doctors) > 0
    matched_doctor = next((d for d in doctors if d["id"] == str(e2e_doctor_profile.id)), None)
    assert matched_doctor is not None
    assert matched_doctor["specialty"] == "Cardiology"

    # 2. Book appointment
    tomorrow = datetime.now(timezone.utc) + timedelta(days=1)
    # Align to 10:00 UTC
    appt_start = tomorrow.replace(hour=10, minute=0, second=0, microsecond=0)
    appt_end = appt_start + timedelta(minutes=30)

    book_res = await client.post(
        "/api/v1/appointments",
        headers=auth_headers,
        json={
            "doctor_id": str(e2e_doctor_profile.id),
            "start_time": appt_start.isoformat(),
            "reason": "Annual cardiovascular assessment",
            "appointment_type": "CONSULTATION",
        },
    )
    assert book_res.status_code == 201
    appt_data = book_res.json()
    assert appt_data["doctor_id"] == str(e2e_doctor_profile.id)
    assert appt_data["status"] in ("PENDING", "CONFIRMED")


@pytest.mark.asyncio
async def test_03_doctor_reviews_consultation_context(
    client: AsyncClient,
    seed_doctor: dict,
    doctor_token: str,
    seed_patient: dict,
    e2e_doctor_profile: DoctorProfile,
    db_session: AsyncSession,
):
    """E2E Step 3: Doctor reviews scheduled appointments and opens patient consultation."""
    # Seed an appointment
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=e2e_doctor_profile.id,
        patient_user_id=seed_patient["id"],
        start_time=now_utc + timedelta(hours=2),
        end_time=now_utc + timedelta(hours=2, minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
        reason="Follow-up consultation",
    )
    db_session.add(appt)
    await db_session.commit()

    doc_headers = {"Authorization": f"Bearer {doctor_token}"}
    list_res = await client.get("/api/v1/appointments/doctor", headers=doc_headers)
    assert list_res.status_code == 200
    appts = list_res.json()["items"]
    assert any(a["id"] == str(appt.id) for a in appts)

    # Doctor views appointment details
    detail_res = await client.get(f"/api/v1/appointments/{appt.id}", headers=doc_headers)
    assert detail_res.status_code == 200
    assert detail_res.json()["reason"] == "Follow-up consultation"


@pytest.mark.asyncio
async def test_04_doctor_issues_prescription(
    client: AsyncClient,
    seed_doctor: dict,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    seed_patient: dict,
    e2e_patient_profile: PatientProfile,
    e2e_medicine: Medicine,
    patient_token: str,
):
    """E2E Step 4: Doctor issues prescription and patient retrieves prescription record."""
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}

    # Doctor creates prescription
    rx_res = await client.post(
        "/api/v1/prescriptions",
        headers=doc_headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "notes": "Bacterial respiratory tract infection",
            "items": [
                {
                    "medicine_id": str(e2e_medicine.id),
                    "dosage": "1 tablet",
                    "frequency": "Twice daily after meals",
                    "duration": "7 days",
                    "instructions": "Complete entire course",
                }
            ],
        },
    )
    assert rx_res.status_code == 201
    rx_data = rx_res.json()
    assert rx_data["notes"] == "Bacterial respiratory tract infection"
    assert rx_data["status"] == "active"
    assert len(rx_data["items"]) == 1
    rx_id = rx_data["id"]

    # Patient retrieves their prescriptions
    pat_headers = {"Authorization": f"Bearer {patient_token}"}
    pat_rx_res = await client.get(f"/api/v1/prescriptions/{rx_id}", headers=pat_headers)
    assert pat_rx_res.status_code == 200
    assert pat_rx_res.json()["id"] == rx_id


@pytest.mark.asyncio
async def test_05_pharmacy_verification_and_dispense(
    client: AsyncClient,
    seed_doctor: dict,
    seed_patient: dict,
    e2e_patient_profile: PatientProfile,
    e2e_doctor_profile: DoctorProfile,
    e2e_medicine: Medicine,
    e2e_pharmacy_and_inventory: tuple[Pharmacy, PharmacyInventory],
    pharmacy_token: str,
    db_session: AsyncSession,
):
    """E2E Step 5: Pharmacy verifies prescription and dispenses medicine, decrementing inventory."""
    pharmacy, inventory = e2e_pharmacy_and_inventory
    initial_stock = inventory.stock_quantity

    # Create active prescription
    rx = Prescription(
        id=uuid.uuid4(),
        doctor_id=e2e_doctor_profile.id,
        patient_id=e2e_patient_profile.id,
        status="active",
        notes="Acute Bronchitis",
    )
    db_session.add(rx)
    await db_session.commit()

    item = PrescriptionItem(
        id=uuid.uuid4(),
        prescription_id=rx.id,
        medicine_id=e2e_medicine.id,
        dosage="625mg",
        frequency="BID",
        duration="7 days",
        instructions="Take with food",
    )
    db_session.add(item)
    await db_session.commit()

    pharm_headers = {"Authorization": f"Bearer {pharmacy_token}"}

    # 1. Pharmacy verifies prescription
    verify_res = await client.get(f"/api/v1/prescriptions/{rx.id}", headers=pharm_headers)
    assert verify_res.status_code == 200
    assert verify_res.json()["status"] == "active"

    # 2. Pharmacy dispenses prescription
    dispense_res = await client.post(
        f"/api/v1/prescriptions/{rx.id}/dispense",
        headers=pharm_headers,
        json={
            "pharmacy_id": str(pharmacy.id),
        },
    )
    assert dispense_res.status_code == 200
    assert dispense_res.json()["status"] == "dispensed"

    # 3. Verify stock quantity decremented
    await db_session.refresh(inventory)
    assert inventory.stock_quantity == initial_stock - 1

    # 4. Attempting duplicate dispense on terminal status is blocked
    dup_res = await client.post(
        f"/api/v1/prescriptions/{rx.id}/dispense",
        headers=pharm_headers,
        json={"pharmacy_id": str(pharmacy.id)},
    )
    assert dup_res.status_code in (400, 409)


@pytest.mark.asyncio
async def test_06_diagnostics_order_and_specimen_intake(
    client: AsyncClient,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    lab_token: str,
    e2e_patient_profile: PatientProfile,
    e2e_laboratory_and_test: tuple[Laboratory, LabTest],
):
    """E2E Step 6: Clinician orders lab test and laboratory collects specimen."""
    lab, test = e2e_laboratory_and_test
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}

    # Clinician creates diagnostic order
    order_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers=doc_headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "laboratory_id": str(lab.id),
            "test_ids": [str(test.id)],
            "order_notes": "Evaluate lipid levels for cardiovascular risk",
        },
    )
    assert order_res.status_code == 201
    order_id = order_res.json()["id"]

    # Laboratory records specimen collection
    lab_headers = {"Authorization": f"Bearer {lab_token}"}
    specimen_res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/specimen",
        headers=lab_headers,
        json={
            "specimen_type": "Blood",
            "collection_notes": "Venipuncture clean draw",
        },
    )
    assert specimen_res.status_code == 200


@pytest.mark.asyncio
async def test_07_laboratory_results_submission(
    client: AsyncClient,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    lab_token: str,
    e2e_patient_profile: PatientProfile,
    e2e_laboratory_and_test: tuple[Laboratory, LabTest],
):
    """E2E Step 7: Laboratory completes test analysis and updates order status to completed."""
    lab, test = e2e_laboratory_and_test
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}
    lab_headers = {"Authorization": f"Bearer {lab_token}"}

    # 1. Place order
    order_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers=doc_headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "laboratory_id": str(lab.id),
            "test_ids": [str(test.id)],
            "order_notes": "Lipid panel",
        },
    )
    assert order_res.status_code == 201
    order_id = order_res.json()["id"]

    # 2. Specimen intake
    await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/specimen",
        headers=lab_headers,
        json={"specimen_type": "Serum"},
    )

    # 3. Enter lab results
    result_id = order_res.json()["results"][0]["id"]
    res_input = await client.put(
        f"/api/v1/diagnostics/orders/{order_id}/results",
        headers=lab_headers,
        json={
            "results": [
                {
                    "result_id": result_id,
                    "result_value": "180 mg/dL",
                    "unit": "mg/dL",
                    "reference_range": "< 200 mg/dL",
                }
            ]
        },
    )
    assert res_input.status_code == 200

    # 4. Lab updates order status to completed
    update_res = await client.patch(
        f"/api/v1/diagnostics/orders/{order_id}/status",
        headers=lab_headers,
        json={"status": "completed"},
    )
    assert update_res.status_code == 200
    assert update_res.json()["status"] == "completed"


@pytest.mark.asyncio
async def test_08_ehr_timeline_and_clinical_overview(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
):
    """E2E Step 8: Patient retrieves EHR overview and unified chronological clinical timeline."""
    headers = {"Authorization": f"Bearer {patient_token}"}

    overview_res = await client.get("/api/v1/ehr/overview", headers=headers)
    assert overview_res.status_code == 200
    overview = overview_res.json()
    assert "patient" in overview

    timeline_res = await client.get("/api/v1/ehr/timeline", headers=headers)
    assert timeline_res.status_code == 200
    timeline = timeline_res.json()
    assert "items" in timeline


@pytest.mark.asyncio
async def test_09_clinical_ai_decision_support_and_safety(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
):
    """E2E Step 9: Clinical AI checks drug-drug interactions and provides structured decision support."""
    headers = {"Authorization": f"Bearer {patient_token}"}

    # Drug interaction screening between prescribed medications
    ai_res = await client.post(
        "/api/v1/clinical-ai/interaction-check",
        headers=headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "medications": ["Amoxicillin", "Methotrexate"],
        },
    )
    assert ai_res.status_code == 200
    ai_data = ai_res.json()
    assert "interactions_found" in ai_data
    assert "disclaimer" in ai_data


@pytest.mark.asyncio
async def test_10_consent_governance_and_fhir_bundle_export(
    client: AsyncClient,
    patient_token: str,
    seed_doctor: dict,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
):
    """E2E Step 10: Patient creates consent grant and exports consent-governed FHIR Bundle."""
    headers = {"Authorization": f"Bearer {patient_token}"}

    # 1. Patient creates consent for doctor
    consent_res = await client.post(
        "/api/v1/consents",
        headers=headers,
        json={
            "recipient_doctor_id": str(e2e_doctor_profile.id),
            "consent_type": "ALL",
            "purpose": "Comprehensive outpatient cardiovascular care",
            "validity_days": 90,
        },
    )
    assert consent_res.status_code == 201
    assert consent_res.json()["is_active"] is True

    # 2. Export deterministic FHIR Bundle
    bundle_res = await client.get(
        f"/api/v1/interoperability/patients/{e2e_patient_profile.id}/bundle",
        headers=headers,
    )
    assert bundle_res.status_code == 200
    bundle = bundle_res.json()
    assert bundle["resourceType"] == "Bundle"
    assert bundle["type"] == "collection"
    assert len(bundle["entry"]) >= 1
    assert bundle["entry"][0]["resource"]["resourceType"] == "Patient"


@pytest.mark.asyncio
async def test_11_audit_trail_and_analytics_integrity(
    client: AsyncClient,
    admin_token: str,
):
    """E2E Step 11: System Administrator verifies audit events and system operational analytics."""
    headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Audit logs inspection
    audit_res = await client.get("/api/v1/analytics/audit", headers=headers)
    assert audit_res.status_code == 200
    audit_data = audit_res.json()
    assert "items" in audit_data

    # Verify no cleartext secrets or passwords leaked in audit metadata
    raw_text = audit_res.text.lower()
    assert "supersecretpassword" not in raw_text
    assert "patientsecurepass" not in raw_text

    # 2. System analytics overview
    analytics_res = await client.get("/api/v1/analytics/summary", headers=headers)
    assert analytics_res.status_code == 200
    summary = analytics_res.json()
    assert "total_patients" in summary or "activity_summary" in summary
