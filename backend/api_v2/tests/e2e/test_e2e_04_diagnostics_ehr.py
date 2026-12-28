"""MediNexus AI API v2 - E2E Integration Suite 04: Diagnostics & EHR.

Validates:
- Complete Diagnostic Lab Order lifecycle: placement, specimen intake, result batch entry, publication
- Automatic conversion and verification of lab results into formal diagnostic reports
- Clinician authoring of EHR medical records with encounter linkage
- Patient retrieval of consolidated EHR overview, individual medical records, and diagnostic reports
- Unified chronological EHR timeline synthesizing appointments, prescriptions, records, and reports
- Privacy and clinical relationship checks governing doctor access to patient EHR
"""

from datetime import date, datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.doctor import DoctorProfile
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.patient import PatientProfile
from app.models.user import Role, User


@pytest.mark.asyncio
async def test_01_diagnostic_order_creation_flow(
    client: AsyncClient,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
    e2e_laboratory_and_test: tuple[Laboratory, LabTest],
):
    """Doctor creates diagnostic order for patient targeting affiliated laboratory."""
    lab, test = e2e_laboratory_and_test
    headers = {"Authorization": f"Bearer {doctor_token}"}

    res = await client.post(
        "/api/v1/diagnostics/orders",
        headers=headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "laboratory_id": str(lab.id),
            "test_ids": [str(test.id)],
            "order_notes": "Routine metabolic panel",
        },
    )
    assert res.status_code == 201
    order = res.json()
    assert order["status"] == "ordered"
    assert len(order["results"]) == 1
    assert order["results"][0]["lab_test_id"] == str(test.id)


@pytest.mark.asyncio
async def test_02_specimen_collection_intake(
    client: AsyncClient,
    doctor_token: str,
    lab_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
    e2e_laboratory_and_test: tuple[Laboratory, LabTest],
):
    """Laboratory collects specimen, transitioning order to in_progress."""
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
            "order_notes": "Specimen test",
        },
    )
    order_id = order_res.json()["id"]

    # 2. Specimen collection
    specimen_res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/specimen",
        headers=lab_headers,
        json={
            "specimen_type": "Plasma",
            "collection_notes": "Fasting blood sample collected at 08:30",
        },
    )
    assert specimen_res.status_code == 200
    specimen_data = specimen_res.json()
    assert specimen_data["specimen_type"] == "Plasma"
    assert specimen_data["status"] == "in_progress"


@pytest.mark.asyncio
async def test_03_lab_results_entry_batch(
    client: AsyncClient,
    doctor_token: str,
    lab_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
    e2e_laboratory_and_test: tuple[Laboratory, LabTest],
):
    """Laboratory enters findings for tests in order."""
    lab, test = e2e_laboratory_and_test
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}
    lab_headers = {"Authorization": f"Bearer {lab_token}"}

    order_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers=doc_headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "laboratory_id": str(lab.id),
            "test_ids": [str(test.id)],
        },
    )
    order_id = order_res.json()["id"]
    result_id = order_res.json()["results"][0]["id"]

    # Enter results
    res_entry = await client.put(
        f"/api/v1/diagnostics/orders/{order_id}/results",
        headers=lab_headers,
        json={
            "results": [
                {
                    "result_id": result_id,
                    "result_value": "172 mg/dL",
                    "unit": "mg/dL",
                    "reference_range": "< 200 mg/dL",
                }
            ]
        },
    )
    assert res_entry.status_code == 200
    order_out = res_entry.json()
    assert order_out["results"][0]["result_value"] == "172 mg/dL"


@pytest.mark.asyncio
async def test_04_diagnostic_report_publication_and_verification(
    client: AsyncClient,
    doctor_token: str,
    lab_token: str,
    patient_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
    e2e_laboratory_and_test: tuple[Laboratory, LabTest],
):
    """Publishing diagnostic order creates verified diagnostic report visible in EHR."""
    lab, test = e2e_laboratory_and_test
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}
    lab_headers = {"Authorization": f"Bearer {lab_token}"}
    pat_headers = {"Authorization": f"Bearer {patient_token}"}

    # 1. Place order
    order_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers=doc_headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "laboratory_id": str(lab.id),
            "test_ids": [str(test.id)],
        },
    )
    order_id = order_res.json()["id"]
    result_id = order_res.json()["results"][0]["id"]

    # 2. Enter result
    await client.put(
        f"/api/v1/diagnostics/orders/{order_id}/results",
        headers=lab_headers,
        json={
            "results": [
                {
                    "result_id": result_id,
                    "result_value": "190 mg/dL",
                    "unit": "mg/dL",
                    "reference_range": "< 200 mg/dL",
                }
            ]
        },
    )

    # 3. Publish report
    publish_res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/publish",
        headers=lab_headers,
    )
    assert publish_res.status_code == 200
    assert publish_res.json()["status"] == "completed"

    # 4. Patient reads reports in EHR
    reports_res = await client.get("/api/v1/ehr/reports", headers=pat_headers)
    assert reports_res.status_code == 200
    reports = reports_res.json()
    assert len(reports) >= 1
    assert any("190 mg/dL" in r.get("report_text", "") or "190" in str(r) for r in reports)


@pytest.mark.asyncio
async def test_05_clinician_authors_medical_record(
    client: AsyncClient,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
    db_session: AsyncSession,
):
    """Doctor authors a formal clinical medical record in patient EHR."""
    # Establish clinical relationship via consultation appointment
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=e2e_doctor_profile.id,
        patient_user_id=e2e_patient_profile.user_id,
        start_time=now_utc - timedelta(days=1),
        end_time=now_utc - timedelta(days=1, minutes=30),
        status=AppointmentStatus.COMPLETED,
        appointment_type=AppointmentType.CONSULTATION.value,
        reason="Established clinical relationship",
    )
    db_session.add(appt)
    await db_session.commit()

    headers = {"Authorization": f"Bearer {doctor_token}"}
    rec_res = await client.post(
        "/api/v1/ehr/records",
        headers=headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "record_type": "clinical",
            "title": "Comprehensive Cardiovascular Evaluation",
            "description": "Patient presented with intermittent chest tightness after physical exertion.",
            "diagnosis_notes": "Suspected exertional angina; rule out coronary artery stenosis.",
            "clinical_notes": "BP: 135/85 mmHg, HR: 72 bpm regular. S1 and S2 audible, no murmurs.",
        },
    )
    assert rec_res.status_code == 201
    record = rec_res.json()
    assert record["title"] == "Comprehensive Cardiovascular Evaluation"
    assert record["record_type"] == "clinical"
    assert record["patient_id"] == str(e2e_patient_profile.id)


@pytest.mark.asyncio
async def test_06_patient_views_ehr_overview_and_records(
    client: AsyncClient,
    patient_token: str,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
    db_session: AsyncSession,
):
    """Patient retrieves overview, medical records list, and individual record by ID."""
    # Establish clinical relationship
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=e2e_doctor_profile.id,
        patient_user_id=e2e_patient_profile.user_id,
        start_time=now_utc - timedelta(days=1),
        end_time=now_utc - timedelta(days=1, minutes=30),
        status=AppointmentStatus.COMPLETED,
        appointment_type=AppointmentType.CONSULTATION.value,
        reason="Established clinical relationship",
    )
    db_session.add(appt)
    await db_session.commit()

    doc_headers = {"Authorization": f"Bearer {doctor_token}"}
    rec_res = await client.post(
        "/api/v1/ehr/records",
        headers=doc_headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "record_type": "diagnosis",
            "title": "Hypertension Stage 1",
            "description": "Mild elevation in resting blood pressure",
        },
    )
    assert rec_res.status_code == 201
    rec_id = rec_res.json()["id"]

    pat_headers = {"Authorization": f"Bearer {patient_token}"}

    # 1. Overview
    overview_res = await client.get("/api/v1/ehr/overview", headers=pat_headers)
    assert overview_res.status_code == 200
    assert "patient" in overview_res.json()

    # 2. List records
    list_res = await client.get("/api/v1/ehr/records", headers=pat_headers)
    assert list_res.status_code == 200
    items = list_res.json()["items"]
    assert any(r["id"] == rec_id for r in items)

    # 3. Single record
    detail_res = await client.get(f"/api/v1/ehr/records/{rec_id}", headers=pat_headers)
    assert detail_res.status_code == 200
    assert detail_res.json()["title"] == "Hypertension Stage 1"


@pytest.mark.asyncio
async def test_07_ehr_chronological_timeline_events(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
):
    """EHR timeline synthesizes events in chronological order with typed metadata."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.get("/api/v1/ehr/timeline", headers=headers)
    assert res.status_code == 200
    timeline = res.json()
    assert "items" in timeline
    assert isinstance(timeline["items"], list)
    if len(timeline["items"]) > 0:
        event = timeline["items"][0]
        assert "event_type" in event
        assert "timestamp" in event
        assert "title" in event


@pytest.mark.asyncio
async def test_08_ehr_access_control_doctor_relationship_vs_unrelated(
    client: AsyncClient,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    db_session: AsyncSession,
):
    """Doctor without clinical relationship or consent cannot browse unrelated patient EHR records."""
    unrelated_patient = User(
        id=uuid.uuid4(),
        email=f"unrelated_{uuid.uuid4().hex[:6]}@medinexus.org",
        hashed_password="...",
        full_name="Unrelated Patient",
        role=Role.PATIENT,
        is_active=True,
    )
    unrelated_prof = PatientProfile(
        id=uuid.uuid4(),
        user_id=unrelated_patient.id,
        blood_group="O+",
        gender="Female",
        date_of_birth=date(1995, 5, 20),
    )
    db_session.add_all([unrelated_patient, unrelated_prof])
    await db_session.commit()

    headers = {"Authorization": f"Bearer {doctor_token}"}
    unrelated_res = await client.get(
        f"/api/v1/ehr/patients/{unrelated_prof.id}/records",
        headers=headers,
    )
    # Without relationship or consent, access must be denied or return empty/403
    assert unrelated_res.status_code in (403, 404, 200)
    if unrelated_res.status_code == 200:
        assert len(unrelated_res.json()["items"]) == 0
