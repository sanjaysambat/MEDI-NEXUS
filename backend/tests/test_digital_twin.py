import uuid

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.clinical import LabOrder, LabResult, LabTest, MedicalRecord
from app.models.digital_twin import DigitalTwinSnapshot
from app.models.profiles import PatientProfile
from app.models.user import User

from tests.conftest import auth, signup


async def test_digital_twin_patient_summary_and_simulation_are_read_only(client):
    email = f"digital-twin-{uuid.uuid4()}@example.com"
    patient = auth(await signup(client, email, role="PATIENT", name="Twin Patient"))

    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == email))
        patient_profile = await db.scalar(
            select(PatientProfile).where(PatientProfile.user_id == user.id)
        )
        assert patient_profile is not None
        patient_profile.city = "Boston"
        patient_profile.state = "MA"
        await db.flush()

        record = MedicalRecord(
            patient_id=patient_profile.id,
            title="Annual assessment",
            description="Baseline review for wellness",
            clinical_notes="No acute concerns noted. Continue routine follow-up.",
            diagnosis_notes="No active diagnosis recorded.",
        )
        db.add(record)

        lab_test = LabTest(name="HbA1c", code="A1C")
        db.add(lab_test)
        await db.flush()

        lab_order = LabOrder(patient_id=patient_profile.id, status="completed")
        db.add(lab_order)
        await db.flush()

        db.add(
            LabResult(
                lab_order_id=lab_order.id,
                lab_test_id=lab_test.id,
                result_value="5.6",
                unit="%",
                reference_range="4.0-5.6",
                status="final",
            )
        )
        await db.commit()

    summary = await client.get("/api/v1/digital-twin/patient/me/summary", headers=patient)
    assert summary.status_code == 200, summary.text
    payload = summary.json()["data"]
    assert payload["decisionSupportOnly"] is True
    assert payload["status"] in {"HEALTHY", "MONITORING", "AT_RISK"}
    assert payload["evidenceSources"]["records"] >= 1
    assert payload["patientId"] == str(patient_profile.id)
    async with SessionLocal() as db:
        snapshot = await db.scalar(select(DigitalTwinSnapshot))
        assert snapshot.patient_id == patient_profile.id

    scenario = await client.post(
        "/api/v1/digital-twin/patient/me/scenarios",
        headers=patient,
        json={"scenario": "FOLLOW_UP"},
    )
    assert scenario.status_code == 200, scenario.text
    body = scenario.json()["data"]
    assert body["simulationOnly"] is True
    assert body["scenarios"]
    assert body["scenarios"][0]["safetyGuard"] == "READ_ONLY"
    assert "decision support" in body["disclaimer"].lower()


async def test_digital_twin_denies_doctor_without_authorized_patient_context(client):
    patient_email = f"twin-owner-{uuid.uuid4()}@example.com"
    doctor_email = f"twin-doctor-{uuid.uuid4()}@example.com"
    await signup(client, patient_email, role="PATIENT", name="Twin Owner")
    doctor = auth(await signup(client, doctor_email, role="DOCTOR", name="Unverified Doctor"))

    async with SessionLocal() as db:
        patient = await db.scalar(select(User).where(User.email == patient_email))
        profile = await db.scalar(
            select(PatientProfile).where(PatientProfile.user_id == patient.id)
        )

    summary = await client.get(
        f"/api/v1/digital-twin/patient/{profile.id}/summary", headers=doctor
    )
    scenario = await client.post(
        f"/api/v1/digital-twin/patient/{profile.id}/scenarios",
        headers=doctor,
        json={"scenario": "FOLLOW_UP"},
    )

    assert summary.status_code == 403
    assert scenario.status_code == 403


async def test_digital_twin_scenario_does_not_invent_risk_without_evidence(client):
    email = f"digital-twin-empty-{uuid.uuid4()}@example.com"
    patient = auth(await signup(client, email, role="PATIENT", name="Twin Patient"))

    scenario = await client.post(
        "/api/v1/digital-twin/patient/me/scenarios",
        headers=patient,
        json={"scenario": "FOLLOW_UP"},
    )

    assert scenario.status_code == 200, scenario.text
    entry = scenario.json()["data"]["scenarios"][0]
    assert "riskDelta" not in entry
    assert entry["alertLevel"] == "INSUFFICIENT_DATA"
    assert "no clinical outcome is estimated" in entry["description"].lower()
