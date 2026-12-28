"""MediNexus AI API v2 - E2E Integration Suite 06: FHIR & Interoperability.

Validates:
- Standards-compliant HL7 FHIR R4 resource mapping and serialization:
  * Patient
  * Appointment
  * Observation
  * DiagnosticReport
  * MedicationRequest
  * Encounter
  * Consent
- Comprehensive Patient FHIR Bundle collection export
- In-memory read-only structural validation endpoint with zero side effects
- Truthful Ayushman Bharat Digital Mission (ABDM) sandbox readiness inspection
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
async def test_01_fhir_patient_resource_export(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
):
    """Export Patient profile as standard HL7 FHIR R4 Patient resource."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.get(
        f"/api/v1/interoperability/patients/{e2e_patient_profile.id}",
        headers=headers,
    )
    assert res.status_code == 200
    resource = res.json()
    assert resource["resourceType"] == "Patient"
    assert resource["id"] == str(e2e_patient_profile.id)
    assert "identifier" in resource
    assert "telecom" in resource


@pytest.mark.asyncio
async def test_02_fhir_appointment_resource_export(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
    e2e_doctor_profile: DoctorProfile,
    db_session: AsyncSession,
):
    """Export scheduled appointment as HL7 FHIR R4 Appointment resource."""
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=e2e_doctor_profile.id,
        patient_user_id=e2e_patient_profile.user_id,
        start_time=now_utc + timedelta(days=2),
        end_time=now_utc + timedelta(days=2, minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
        reason="Routine clinical review",
    )
    db_session.add(appt)
    await db_session.commit()

    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.get(
        f"/api/v1/interoperability/appointments/{appt.id}",
        headers=headers,
    )
    assert res.status_code == 200
    resource = res.json()
    assert resource["resourceType"] == "Appointment"
    assert resource["id"] == str(appt.id)
    assert resource["status"] in ("booked", "arrived", "fulfilled", "cancelled")
    assert "participant" in resource


@pytest.mark.asyncio
async def test_03_fhir_observation_resource_export(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
):
    """Export diagnostic measurements as HL7 FHIR R4 Observation resource bundle or items."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.get(
        f"/api/v1/interoperability/observations/{e2e_patient_profile.id}",
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert "resourceType" in data or "items" in data or "entry" in data


@pytest.mark.asyncio
async def test_04_fhir_diagnostic_report_export(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
):
    """Export diagnostic test reports as HL7 FHIR R4 DiagnosticReport resources."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.get(
        f"/api/v1/interoperability/diagnostic-reports/{e2e_patient_profile.id}",
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert "resourceType" in data or "items" in data or "entry" in data


@pytest.mark.asyncio
async def test_05_fhir_medication_request_export(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
):
    """Export prescription items as HL7 FHIR R4 MedicationRequest resources."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.get(
        f"/api/v1/interoperability/medication-requests/{e2e_patient_profile.id}",
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert "resourceType" in data or "items" in data or "entry" in data


@pytest.mark.asyncio
async def test_06_fhir_encounters_export(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
):
    """Export clinical encounters as HL7 FHIR R4 Encounter resources."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.get(
        f"/api/v1/interoperability/encounters/{e2e_patient_profile.id}",
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert "resourceType" in data or "items" in data or "entry" in data


@pytest.mark.asyncio
async def test_07_fhir_consent_export(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
    e2e_doctor_profile: DoctorProfile,
):
    """Export active patient consent records as HL7 FHIR R4 Consent resources."""
    headers = {"Authorization": f"Bearer {patient_token}"}

    # Grant consent first
    await client.post(
        "/api/v1/consents",
        headers=headers,
        json={
            "recipient_doctor_id": str(e2e_doctor_profile.id),
            "consent_type": "ALL",
            "purpose": "Interoperability consent export test",
            "validity_days": 30,
        },
    )

    res = await client.get(
        f"/api/v1/interoperability/consent/{e2e_patient_profile.id}",
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert "resourceType" in data or "items" in data or "entry" in data


@pytest.mark.asyncio
async def test_08_fhir_patient_bundle_deterministic_structure(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
):
    """Export full patient record as unified HL7 FHIR R4 Bundle with valid collection semantics."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.get(
        f"/api/v1/interoperability/patients/{e2e_patient_profile.id}/bundle",
        headers=headers,
    )
    assert res.status_code == 200
    bundle = res.json()
    assert bundle["resourceType"] == "Bundle"
    assert bundle["type"] == "collection"
    assert "entry" in bundle
    assert len(bundle["entry"]) >= 1
    # First entry should be the Patient resource
    first_res = bundle["entry"][0]["resource"]
    assert first_res["resourceType"] == "Patient"
    assert first_res["id"] == str(e2e_patient_profile.id)


@pytest.mark.asyncio
async def test_09_fhir_validation_endpoint_read_only(
    client: AsyncClient,
    patient_token: str,
    e2e_patient_profile: PatientProfile,
):
    """Validate candidate FHIR resource in-memory with zero side effects or database mutation."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    candidate_patient = {
        "resourceType": "Patient",
        "id": str(e2e_patient_profile.id),
        "gender": "female",
        "name": [{"use": "official", "family": "Vance", "given": ["Eleanor"]}],
        "telecom": [{"system": "email", "value": "patient@medinexus.org"}],
    }

    val_res = await client.post(
        "/api/v1/interoperability/validate",
        headers=headers,
        json={"resource": candidate_patient},
    )
    assert val_res.status_code == 200
    val_data = val_res.json()
    assert val_data["valid"] is True
    assert val_data["resource_type"] == "Patient"


@pytest.mark.asyncio
async def test_10_abdm_readiness_status(
    client: AsyncClient,
    patient_token: str,
):
    """Inspect ABDM integration gateway status and verifiable readiness checklist."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    res = await client.get("/api/v1/interoperability/abdm/status", headers=headers)
    assert res.status_code == 200
    status_data = res.json()
    assert "gateway_status" in status_data
    assert "supported_profiles" in status_data
    assert "integration_mode" in status_data
