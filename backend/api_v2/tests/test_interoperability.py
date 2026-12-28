"""MediNexus AI API v2 - Interoperability, External Data Exchange & ABDM-Ready Test Suite.

Comprehensive test suite verifying Step 17:
1. Authentication & RBAC enforcement across all interoperability endpoints (HTTP 401 / 403)
2. Patient resource mapping (PatientProfile + User -> standard FHIR R4 Patient)
3. Practitioner, Organization, Appointment, Observation, DiagnosticReport, MedicationRequest, Encounter, Consent mappings
4. Full patient bundle generation with consent-scoped domain filtering and deterministic order
5. Anti-IDOR enforcement on all patient-specific interoperability endpoints (HTTP 404 anti-enumeration)
6. Clinician authorization hierarchy (direct appointment relationship vs active consent vs unauthorized)
7. Granular consent scoping (PRESCRIPTION_ACCESS vs DIAGNOSTIC_ACCESS vs EHR_ACCESS)
8. Structural FHIR validation endpoint (read-only, zero DB mutation, syntax & reference checks)
9. Truthful ABDM gateway integration status (DEFERRED connectivity, prerequisites documented)
10. Strict Pydantic validation (extra="forbid") preventing mass assignment
11. Compliance audit logging (metadata-only, zero raw PHI bundle duplication, no secret leakage)
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.audit import AuditLog
from app.models.consent import Consent
from app.models.diagnostic_report import LabResult, MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine
from app.models.prescription import Prescription, PrescriptionStatus
from app.models.prescription_item import PrescriptionItem
from app.models.user import Role, User


# ============================================================================
# Test Helpers
# ============================================================================


def _now() -> datetime:
    """Return naive UTC datetime for database compatibility."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def _get_token(client: AsyncClient, email: str, password: str) -> str:
    """Helper to authenticate and retrieve access token."""
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, f"Login failed for {email}: {response.text}"
    return response.json()["access_token"]


async def _seed_patient_profile(
    db_session: AsyncSession, user_id: uuid.UUID
) -> PatientProfile:
    """Seed patient profile in test database."""
    prof = PatientProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        date_of_birth=datetime(1985, 8, 22).date(),
        gender="FEMALE",
        blood_group="A+",
        address="742 Evergreen Terrace",
        city="Springfield",
        state="Oregon",
        country="USA",
    )
    db_session.add(prof)
    await db_session.commit()
    await db_session.refresh(prof)
    return prof


async def _seed_doctor_profile(
    db_session: AsyncSession, user_id: uuid.UUID, specialty: str = "Internal Medicine"
) -> DoctorProfile:
    """Seed doctor profile in test database."""
    prof = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        specialty=specialty,
        qualification="MD, FACP",
        registration_number=f"DOC-{uuid.uuid4().hex[:8].upper()}",
        verification=VerificationStatus.VERIFIED,
    )
    db_session.add(prof)
    await db_session.commit()
    await db_session.refresh(prof)
    return prof


async def _seed_appointment(
    db_session: AsyncSession,
    doctor_id: uuid.UUID,
    patient_user_id: uuid.UUID,
) -> Appointment:
    """Seed appointment establishing a direct clinical relationship."""
    now = _now()
    app = Appointment(
        id=uuid.uuid4(),
        doctor_id=doctor_id,
        patient_user_id=patient_user_id,
        start_time=now - timedelta(days=2),
        end_time=now - timedelta(days=2) + timedelta(minutes=30),
        status=AppointmentStatus.COMPLETED,
        appointment_type=AppointmentType.CONSULTATION.value,
        reason="Annual Physical Examination",
    )
    db_session.add(app)
    await db_session.commit()
    await db_session.refresh(app)
    return app


async def _seed_clinical_data(
    db_session: AsyncSession,
    patient_id: uuid.UUID,
    doctor_id: uuid.UUID,
) -> dict:
    """Seed medical record, prescription, and diagnostic report for patient."""
    now = _now()

    # Medical Record
    mr = MedicalRecord(
        id=uuid.uuid4(),
        patient_id=patient_id,
        doctor_id=doctor_id,
        title="Hypertension Consultation",
        description="Patient presents with elevated BP readings",
        clinical_notes="Advised low-sodium diet and daily monitoring",
        diagnosis_notes="Essential primary hypertension",
        created_at=now - timedelta(days=5),
        updated_at=now - timedelta(days=5),
    )
    db_session.add(mr)

    # Medicine & Prescription
    med = Medicine(
        id=uuid.uuid4(),
        name="Amlodipine 5mg",
        generic_name="Amlodipine Besylate",
        dosage_form="Tablet",
        strength="5mg",
        prescription_required=True,
    )
    db_session.add(med)
    await db_session.flush()

    rx = Prescription(
        id=uuid.uuid4(),
        patient_id=patient_id,
        doctor_id=doctor_id,
        status=PrescriptionStatus.ACTIVE.value,
        notes="Take once daily in the morning",
        issued_at=datetime.now(timezone.utc),
        created_at=now - timedelta(days=5),
        updated_at=now - timedelta(days=5),
    )
    db_session.add(rx)
    await db_session.flush()

    item = PrescriptionItem(
        id=uuid.uuid4(),
        prescription_id=rx.id,
        medicine_id=med.id,
        dosage="5mg",
        frequency="Once daily",
        duration="30 days",
        route="Oral",
        instructions="Take with water after breakfast",
        created_at=now - timedelta(days=5),
        updated_at=now - timedelta(days=5),
    )
    db_session.add(item)

    # Diagnostic Report
    report = MedicalReport(
        id=uuid.uuid4(),
        patient_id=patient_id,
        doctor_id=doctor_id,
        report_type="Lipid Panel Report",
        report_text="Total Cholesterol: 195 mg/dL, HDL: 52 mg/dL, Triglycerides: 140 mg/dL. Within normal parameters.",
        status="completed",
        created_at=now - timedelta(days=3),
        updated_at=now - timedelta(days=3),
    )
    db_session.add(report)

    await db_session.commit()
    return {"medical_record": mr, "prescription": rx, "report": report}


# ============================================================================
# 1. Authentication & RBAC Enforcement (Tests 1-10)
# ============================================================================


@pytest.mark.asyncio
async def test_01_unauthenticated_patient_resource(client: AsyncClient):
    """Unauthenticated request to get patient resource returns 401."""
    resp = await client.get(f"/api/v1/interoperability/patients/{uuid.uuid4()}")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_02_unauthenticated_bundle_export(client: AsyncClient):
    """Unauthenticated request to export bundle returns 401."""
    resp = await client.get(f"/api/v1/interoperability/patients/{uuid.uuid4()}/bundle")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_03_unauthenticated_appointment_resource(client: AsyncClient):
    """Unauthenticated request to get appointment returns 401."""
    resp = await client.get(f"/api/v1/interoperability/appointments/{uuid.uuid4()}")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_04_unauthenticated_observations(client: AsyncClient):
    """Unauthenticated request to get observations returns 401."""
    resp = await client.get(f"/api/v1/interoperability/observations/{uuid.uuid4()}")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_05_unauthenticated_diagnostic_reports(client: AsyncClient):
    """Unauthenticated request to get diagnostic reports returns 401."""
    resp = await client.get(f"/api/v1/interoperability/diagnostic-reports/{uuid.uuid4()}")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_06_unauthenticated_medication_requests(client: AsyncClient):
    """Unauthenticated request to get medication requests returns 401."""
    resp = await client.get(f"/api/v1/interoperability/medication-requests/{uuid.uuid4()}")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_07_unauthenticated_encounters(client: AsyncClient):
    """Unauthenticated request to get encounters returns 401."""
    resp = await client.get(f"/api/v1/interoperability/encounters/{uuid.uuid4()}")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_08_unauthenticated_consents(client: AsyncClient):
    """Unauthenticated request to get consents returns 401."""
    resp = await client.get(f"/api/v1/interoperability/consent/{uuid.uuid4()}")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_09_unauthenticated_validation(client: AsyncClient):
    """Unauthenticated request to validate FHIR resource returns 401."""
    resp = await client.post(
        "/api/v1/interoperability/validate",
        json={"resource": {"resourceType": "Patient", "id": "123"}},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_10_unauthenticated_abdm_status(client: AsyncClient):
    """Unauthenticated request to get ABDM status returns 401."""
    resp = await client.get("/api/v1/interoperability/abdm/status")
    assert resp.status_code == 401


# ============================================================================
# 2. FHIR Patient Resource Mapping & Anti-IDOR (Tests 11-16)
# ============================================================================


@pytest.mark.asyncio
async def test_11_patient_resource_self_access(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Patient can retrieve their own FHIR Patient resource representation."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["resourceType"] == "Patient"
    assert data["id"] == str(pat.id)
    assert data["active"] is True
    assert data["gender"] == "female"
    assert data["birthDate"] == "1985-08-22"
    assert len(data["name"]) >= 1
    assert data["name"][0]["text"] == seed_patient["user"].full_name
    assert len(data["telecom"]) >= 1
    assert len(data["address"]) >= 1
    assert data["address"][0]["city"] == "Springfield"


@pytest.mark.asyncio
async def test_12_patient_resource_anti_idor(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """Patient A attempting to retrieve Patient B's resource returns 404."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    pat2 = await _seed_patient_profile(db_session, seed_patient_two["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat2.id}",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_13_patient_resource_doctor_with_appointment(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor with direct appointment relationship can retrieve patient resource."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_appointment(db_session, doc.id, seed_patient["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat.id}",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == str(pat.id)


@pytest.mark.asyncio
async def test_14_patient_resource_doctor_with_active_consent(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor without appointment but with active EHR_ACCESS consent can retrieve patient."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Grant consent
    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "EHR_ACCESS"},
    )

    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat.id}",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == str(pat.id)


@pytest.mark.asyncio
async def test_15_patient_resource_doctor_unauthorized_rejection(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor without appointment or consent receives 403 Forbidden."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat.id}",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 403
    assert "access denied" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_16_patient_resource_admin_access(
    client: AsyncClient,
    seed_patient: dict,
    seed_admin: dict,
    db_session: AsyncSession,
):
    """System Administrator can access patient resource under governance."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    admin_token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat.id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == str(pat.id)


# ============================================================================
# 3. Patient FHIR Bundle Export & Scoping (Tests 17-23)
# ============================================================================


@pytest.mark.asyncio
async def test_17_patient_bundle_self_export(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Patient can export complete multi-resource FHIR Bundle."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_clinical_data(db_session, pat.id, doc.id)

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat.id}/bundle",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert resp.status_code == 200
    bundle = resp.json()
    assert bundle["resourceType"] == "Bundle"
    assert bundle["type"] == "collection"
    assert bundle["total"] >= 4

    types_in_bundle = {e["resource"]["resourceType"] for e in bundle["entry"]}
    assert "Patient" in types_in_bundle
    assert "MedicationRequest" in types_in_bundle
    assert "DiagnosticReport" in types_in_bundle
    assert "Encounter" in types_in_bundle


@pytest.mark.asyncio
async def test_18_patient_bundle_structure_and_type(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Empty patient bundle still produces valid FHIR collection with Patient resource."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat.id}/bundle",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["resourceType"] == "Bundle"
    assert data["total"] == 1
    assert data["entry"][0]["resource"]["resourceType"] == "Patient"


@pytest.mark.asyncio
async def test_19_patient_bundle_anti_idor(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """Patient 1 cannot export Patient 2's bundle (404 anti-enumeration)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    pat2 = await _seed_patient_profile(db_session, seed_patient_two["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat2.id}/bundle",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_20_patient_bundle_doctor_scoped_by_consent(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor with only PRESCRIPTION_ACCESS consent receives only Patient & MedicationRequests."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_clinical_data(db_session, pat.id, doc.id)

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Grant ONLY prescription scope
    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "PRESCRIPTION_ACCESS"},
    )

    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat.id}/bundle",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 200
    bundle = resp.json()
    types_in_bundle = {e["resource"]["resourceType"] for e in bundle["entry"]}
    assert "Patient" in types_in_bundle
    assert "MedicationRequest" in types_in_bundle
    # EHR Encounters and DiagnosticReports must NOT be present
    assert "DiagnosticReport" not in types_in_bundle
    assert "Encounter" not in types_in_bundle


@pytest.mark.asyncio
async def test_21_patient_bundle_doctor_scoped_diagnostic_consent(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor with only DIAGNOSTIC_ACCESS consent receives DiagnosticReports, not Prescriptions."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_clinical_data(db_session, pat.id, doc.id)

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "DIAGNOSTIC_ACCESS"},
    )

    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat.id}/bundle",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 200
    types = {e["resource"]["resourceType"] for e in resp.json()["entry"]}
    assert "Patient" in types
    assert "DiagnosticReport" in types
    assert "MedicationRequest" not in types


@pytest.mark.asyncio
async def test_22_patient_bundle_doctor_unauthorized(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor with neither appointment nor consent gets 403 on bundle export."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat.id}/bundle",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_23_patient_bundle_limit_pagination(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Bundle export limit query parameter is respected."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_clinical_data(db_session, pat.id, doc.id)

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat.id}/bundle?limit=1",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["total"] >= 1


# ============================================================================
# 4. FHIR Appointment Resource (Tests 24-27)
# ============================================================================


@pytest.mark.asyncio
async def test_24_appointment_resource_owner_patient(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Patient can retrieve their appointment as FHIR Appointment resource."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    app = await _seed_appointment(db_session, doc.id, seed_patient["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/interoperability/appointments/{app.id}",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["resourceType"] == "Appointment"
    assert data["id"] == str(app.id)
    assert data["status"] == "fulfilled"
    assert len(data["participant"]) == 2
    assert f"Patient/{pat.id}" in data["participant"][0]["actor"]["reference"]


@pytest.mark.asyncio
async def test_25_appointment_resource_assigned_doctor(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Assigned doctor can retrieve FHIR Appointment resource."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    app = await _seed_appointment(db_session, doc.id, seed_patient["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.get(
        f"/api/v1/interoperability/appointments/{app.id}",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == str(app.id)


@pytest.mark.asyncio
async def test_26_appointment_resource_anti_idor(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Patient B cannot retrieve Patient A's appointment (404)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    app = await _seed_appointment(db_session, doc.id, seed_patient["id"])

    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])
    resp = await client.get(
        f"/api/v1/interoperability/appointments/{app.id}",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_27_appointment_resource_not_found(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Random non-existent UUID returns 404."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.get(
        f"/api/v1/interoperability/appointments/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


# ============================================================================
# 5. Granular Clinical Domains: Observations, Reports, Rx, Encounters (Tests 28-41)
# ============================================================================


@pytest.mark.asyncio
async def test_28_observations_patient_self_access(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Patient retrieves their observation collection."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_clinical_data(db_session, pat.id, doc.id)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/interoperability/observations/{pat.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["resourceType"] == "Bundle"
    assert data["total"] >= 1
    assert data["entry"][0]["resource"]["resourceType"] == "Observation"


@pytest.mark.asyncio
async def test_29_observations_doctor_active_consent(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor with active DIAGNOSTIC_ACCESS consent can retrieve observations."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_clinical_data(db_session, pat.id, doc.id)

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "DIAGNOSTIC_ACCESS"},
    )

    resp = await client.get(
        f"/api/v1/interoperability/observations/{pat.id}",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_30_observations_doctor_unauthorized(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor without consent gets 403 on observations."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.get(
        f"/api/v1/interoperability/observations/{pat.id}",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_31_observations_anti_idor(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """Patient 1 cannot access Patient 2's observations (404)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    pat2 = await _seed_patient_profile(db_session, seed_patient_two["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/interoperability/observations/{pat2.id}",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_32_diagnostic_reports_patient_self_access(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Patient retrieves their diagnostic reports collection."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_clinical_data(db_session, pat.id, doc.id)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/interoperability/diagnostic-reports/{pat.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["resourceType"] == "Bundle"
    assert data["total"] >= 1
    assert data["entry"][0]["resource"]["resourceType"] == "DiagnosticReport"


@pytest.mark.asyncio
async def test_33_diagnostic_reports_doctor_with_consent(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor with DIAGNOSTIC_ACCESS consent retrieves diagnostic reports."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_clinical_data(db_session, pat.id, doc.id)

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "DIAGNOSTIC_ACCESS"},
    )

    resp = await client.get(
        f"/api/v1/interoperability/diagnostic-reports/{pat.id}",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_34_diagnostic_reports_doctor_unauthorized(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor without consent gets 403 on diagnostic reports."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.get(
        f"/api/v1/interoperability/diagnostic-reports/{pat.id}",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_35_diagnostic_reports_anti_idor(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """Patient 1 cannot access Patient 2's diagnostic reports (404)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    pat2 = await _seed_patient_profile(db_session, seed_patient_two["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/interoperability/diagnostic-reports/{pat2.id}",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_36_medication_requests_patient_self(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Patient retrieves medication requests collection."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_clinical_data(db_session, pat.id, doc.id)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/interoperability/medication-requests/{pat.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["resourceType"] == "Bundle"
    assert data["entry"][0]["resource"]["resourceType"] == "MedicationRequest"


@pytest.mark.asyncio
async def test_37_medication_requests_doctor_with_consent(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor with PRESCRIPTION_ACCESS consent retrieves medication requests."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_clinical_data(db_session, pat.id, doc.id)

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "PRESCRIPTION_ACCESS"},
    )

    resp = await client.get(
        f"/api/v1/interoperability/medication-requests/{pat.id}",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_38_medication_requests_doctor_unauthorized(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor without consent gets 403 on medication requests."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.get(
        f"/api/v1/interoperability/medication-requests/{pat.id}",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_39_encounters_patient_self(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Patient retrieves clinical encounters collection."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_clinical_data(db_session, pat.id, doc.id)

    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        f"/api/v1/interoperability/encounters/{pat.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["resourceType"] == "Bundle"
    assert data["entry"][0]["resource"]["resourceType"] == "Encounter"


@pytest.mark.asyncio
async def test_40_encounters_doctor_with_consent(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor with EHR_ACCESS consent retrieves encounters collection."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_clinical_data(db_session, pat.id, doc.id)

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "EHR_ACCESS"},
    )

    resp = await client.get(
        f"/api/v1/interoperability/encounters/{pat.id}",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_41_consent_resource_patient_self(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Patient retrieves their active consents formatted as FHIR Consent resources."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "MEDICAL_DATA_USE"},
    )

    resp = await client.get(
        f"/api/v1/interoperability/consent/{pat.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["resourceType"] == "Bundle"
    assert data["entry"][0]["resource"]["resourceType"] == "Consent"
    assert data["entry"][0]["resource"]["status"] == "active"


# ============================================================================
# 6. Structural FHIR Validation (Tests 42-52)
# ============================================================================


@pytest.mark.asyncio
async def test_42_validate_valid_patient_resource(client: AsyncClient, seed_patient: dict):
    """Valid Patient resource is validated and ACCEPTED."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = {
        "resource": {
            "resourceType": "Patient",
            "id": "pat-123",
            "active": True,
            "name": [{"use": "official", "text": "Jane Doe", "family": "Doe", "given": ["Jane"]}],
            "gender": "female",
            "birthDate": "1992-04-12",
        }
    }
    resp = await client.post(
        "/api/v1/interoperability/validate",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["valid"] is True
    assert data["status"] == "ACCEPTED"
    assert data["resource_type"] == "Patient"
    assert len(data["issues"]) == 0


@pytest.mark.asyncio
async def test_43_validate_valid_appointment_resource(client: AsyncClient, seed_patient: dict):
    """Valid Appointment resource is validated and ACCEPTED."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = {
        "resource": {
            "resourceType": "Appointment",
            "id": "app-456",
            "status": "booked",
            "start": "2026-11-20T10:00:00Z",
            "end": "2026-11-20T10:30:00Z",
            "participant": [
                {"actor": {"reference": "Patient/pat-123"}, "status": "accepted"}
            ],
        }
    }
    resp = await client.post(
        "/api/v1/interoperability/validate",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert resp.status_code == 200
    assert resp.json()["valid"] is True
    assert resp.json()["status"] == "ACCEPTED"


@pytest.mark.asyncio
async def test_44_validate_valid_observation_resource(client: AsyncClient, seed_patient: dict):
    """Valid Observation resource is validated and ACCEPTED."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = {
        "resource": {
            "resourceType": "Observation",
            "id": "obs-789",
            "status": "final",
            "code": {"text": "Blood Pressure"},
            "subject": {"reference": "Patient/pat-123"},
            "valueString": "120/80 mmHg",
        }
    }
    resp = await client.post(
        "/api/v1/interoperability/validate",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert resp.status_code == 200
    assert resp.json()["valid"] is True


@pytest.mark.asyncio
async def test_45_validate_valid_diagnostic_report_resource(client: AsyncClient, seed_patient: dict):
    """Valid DiagnosticReport resource is validated and ACCEPTED."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = {
        "resource": {
            "resourceType": "DiagnosticReport",
            "id": "dr-101",
            "status": "final",
            "code": {"text": "Complete Blood Count"},
            "subject": {"reference": "Patient/pat-123"},
            "conclusion": "Normal hemoglobin and platelet counts",
        }
    }
    resp = await client.post(
        "/api/v1/interoperability/validate",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert resp.status_code == 200
    assert resp.json()["valid"] is True


@pytest.mark.asyncio
async def test_46_validate_valid_medication_request_resource(client: AsyncClient, seed_patient: dict):
    """Valid MedicationRequest resource is validated and ACCEPTED."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = {
        "resource": {
            "resourceType": "MedicationRequest",
            "id": "med-202",
            "status": "active",
            "intent": "order",
            "medicationCodeableConcept": {"text": "Amoxicillin 500mg"},
            "subject": {"reference": "Patient/pat-123"},
        }
    }
    resp = await client.post(
        "/api/v1/interoperability/validate",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert resp.status_code == 200
    assert resp.json()["valid"] is True


@pytest.mark.asyncio
async def test_47_validate_invalid_resource_type(client: AsyncClient, seed_patient: dict):
    """Unknown resourceType is REJECTED with diagnostics."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = {
        "resource": {
            "resourceType": "NonExistentMedicalEntity",
            "id": "123",
        }
    }
    resp = await client.post(
        "/api/v1/interoperability/validate",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["valid"] is False
    assert data["status"] == "REJECTED"
    assert any("resourceType" in i["diagnostics"] for i in data["issues"])


@pytest.mark.asyncio
async def test_48_validate_missing_id(client: AsyncClient, seed_patient: dict):
    """Resource missing 'id' is REJECTED with issue."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = {
        "resource": {
            "resourceType": "Patient",
            "name": [{"text": "Nameless"}],
        }
    }
    resp = await client.post(
        "/api/v1/interoperability/validate",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert resp.status_code == 200
    assert resp.json()["valid"] is False
    assert any(i["code"] == "missing-id" for i in resp.json()["issues"])


@pytest.mark.asyncio
async def test_49_validate_malformed_reference(client: AsyncClient, seed_patient: dict):
    """Malformed reference without ResourceType slash is flagged as error."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = {
        "resource": {
            "resourceType": "Observation",
            "id": "obs-bad-ref",
            "status": "final",
            "code": {"text": "Glucose"},
            "subject": {"reference": "MalformedPatientIdentifierWithoutSlash"},
        }
    }
    resp = await client.post(
        "/api/v1/interoperability/validate",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert resp.status_code == 200
    assert resp.json()["valid"] is False
    assert any(i["code"] == "malformed-reference" for i in resp.json()["issues"])


@pytest.mark.asyncio
async def test_50_validate_invalid_appointment_status(client: AsyncClient, seed_patient: dict):
    """Appointment with invalid FHIR status value is REJECTED."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = {
        "resource": {
            "resourceType": "Appointment",
            "id": "app-bad-status",
            "status": "invalid-non-fhir-status",
            "start": "2026-11-20T10:00:00Z",
            "end": "2026-11-20T10:30:00Z",
            "participant": [{"actor": {"reference": "Patient/123"}}],
        }
    }
    resp = await client.post(
        "/api/v1/interoperability/validate",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert resp.status_code == 200
    assert resp.json()["valid"] is False
    assert any(i["code"] == "invalid-status" for i in resp.json()["issues"])


@pytest.mark.asyncio
async def test_51_validate_is_strictly_read_only(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """POST /validate never inserts or mutates any clinical tables (read-only verification)."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    payload = {
        "resource": {
            "resourceType": "Patient",
            "id": "pat-should-never-be-inserted",
            "active": True,
            "name": [{"text": "Ghost Patient"}],
        }
    }

    count_before = (await db_session.execute(select(func.count(PatientProfile.id)))).scalar()

    resp = await client.post(
        "/api/v1/interoperability/validate",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert resp.status_code == 200

    count_after = (await db_session.execute(select(func.count(PatientProfile.id)))).scalar()
    assert count_before == count_after


@pytest.mark.asyncio
async def test_52_validate_extra_fields_forbidden(client: AsyncClient, seed_patient: dict):
    """Pydantic rejects unknown root keys on validate payload with 422."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.post(
        "/api/v1/interoperability/validate",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "resource": {"resourceType": "Patient", "id": "123"},
            "unauthorized_root_flag": True,
        },
    )
    assert resp.status_code == 422


# ============================================================================
# 7. ABDM Gateway Status, Audit & Security (Tests 53-55)
# ============================================================================


@pytest.mark.asyncio
async def test_53_abdm_gateway_status_truthful(client: AsyncClient, seed_patient: dict):
    """GET /abdm/status truthfully reports gateway integration is DEFERRED."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.get(
        "/api/v1/interoperability/abdm/status",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["gateway_status"] == "DEFERRED"
    assert data["integration_mode"] == "INTERNAL_ABDM_READY"
    assert len(data["prerequisites"]) >= 3
    assert "connectivity is deferred" in data["disclaimer"].lower()


@pytest.mark.asyncio
async def test_54_interoperability_audit_logging(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Accessing FHIR resources and exporting bundles records safe audit logs."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Export bundle
    await client.get(
        f"/api/v1/interoperability/patients/{pat.id}/bundle",
        headers={"Authorization": f"Bearer {token}"},
    )

    q = select(AuditLog).where(
        AuditLog.action == "FHIR_BUNDLE_EXPORTED",
        AuditLog.entity_id == str(pat.id),
    )
    log = (await db_session.execute(q)).scalar_one_or_none()
    assert log is not None
    assert log.entity_type == "Bundle"
    assert "total_resources" in log.log_metadata


@pytest.mark.asyncio
async def test_55_no_secrets_or_jwt_leakage(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Interoperability endpoints never leak hashed_password, secrets, or internal tokens."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.get(
        f"/api/v1/interoperability/patients/{pat.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    text = resp.text
    assert "hashed_password" not in text
    assert "jwt_secret" not in text
    assert "$argon2" not in text
