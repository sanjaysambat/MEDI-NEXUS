import uuid
from datetime import datetime, timezone, timedelta
import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.analytics import HealthTimelineEvent, TimelineEventType
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.clinical import (
    LaboratoryRecord,
    LabOrder,
    LabResult,
    LabTest,
    MedicalRecord,
)
from app.models.notification import Notification
from app.models.profiles import DoctorProfile, PatientProfile, Verification
from app.models.user import Role, User
from tests.conftest import auth, signup


@pytest.fixture
async def phase6_setup(client):
    """Sets up an admin, a lab admin, an authorized doctor, an unauthorized doctor, and two patients."""
    # 1. System Admin
    admin_tok = await signup(client, "admin.p6@medinexus.health", "PATIENT", "Sys Admin")
    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(User.email == "admin.p6@medinexus.health"))).scalar_one()
        u.role = Role.SYSTEM_ADMIN
        await s.commit()

    # 2. Lab Admin
    lab_admin_tok = await signup(client, "labadmin.p6@medinexus.health", "PATIENT", "Lab Director")
    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(User.email == "labadmin.p6@medinexus.health"))).scalar_one()
        u.role = Role.LAB_ADMIN
        await s.commit()

    # 3. Authorized Doctor (has verified relationship with Patient A)
    doc_a_tok = await signup(client, "dr.carol.p6@medinexus.health", "DOCTOR", "Dr. Carol")
    async with SessionLocal() as s:
        doc_prof = (await s.execute(select(DoctorProfile).join(User).where(User.email == "dr.carol.p6@medinexus.health"))).scalar_one()
        doc_prof.verification = Verification.VERIFIED
        doc_a_id = str(doc_prof.id)
        await s.commit()

    # 4. Unauthorized Doctor (has NO appointment or relationship with Patient A)
    doc_b_tok = await signup(client, "dr.dave.p6@medinexus.health", "DOCTOR", "Dr. Dave")
    async with SessionLocal() as s:
        doc_prof = (await s.execute(select(DoctorProfile).join(User).where(User.email == "dr.dave.p6@medinexus.health"))).scalar_one()
        doc_prof.verification = Verification.VERIFIED
        doc_b_id = str(doc_prof.id)
        await s.commit()

    # 5. Patient A
    patient_a_tok = await signup(client, "alice.p6@medinexus.health", "PATIENT", "Alice Patient")
    async with SessionLocal() as s:
        p_a = (await s.execute(select(PatientProfile).join(User).where(User.email == "alice.p6@medinexus.health"))).scalar_one()
        patient_a_id = str(p_a.id)
        patient_a_user_id = str(p_a.user_id)

        # Create active appointment establishing clinical relationship between Dr. Carol and Patient A
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        appt = Appointment(
            patient_user_id=p_a.user_id,
            doctor_id=uuid.UUID(doc_a_id),
            start_time=now - timedelta(days=1),
            end_time=now - timedelta(days=1, hours=-1),
            status="CONFIRMED",
            appointment_type="IN_PERSON",
        )
        s.add(appt)
        await s.commit()

    # 6. Patient B (unrelated patient for cross-patient IDOR tests)
    patient_b_tok = await signup(client, "bob.p6@medinexus.health", "PATIENT", "Bob Patient")
    async with SessionLocal() as s:
        p_b = (await s.execute(select(PatientProfile).join(User).where(User.email == "bob.p6@medinexus.health"))).scalar_one()
        patient_b_id = str(p_b.id)

    # 7. Seed Laboratory and 2 Diagnostic Tests
    lab_res = await client.post(
        "/api/v1/laboratory",
        json={
            "name": "Apollo Diagnostics Central",
            "registrationNumber": "APOLLO-LAB-P6",
            "city": "Chennai",
            "state": "Tamil Nadu",
        },
        headers=auth(admin_tok),
    )
    assert lab_res.status_code == 201
    lab_id = lab_res.json()["data"]["id"]

    test_hba1c_res = await client.post(
        f"/api/v1/laboratory/{lab_id}/tests",
        json={"name": "HbA1c Glycated Hemoglobin", "code": "HBA1C", "price": 450.0},
        headers=auth(admin_tok),
    )
    assert test_hba1c_res.status_code == 201
    test_hba1c_id = test_hba1c_res.json()["data"]["id"]

    test_lipid_res = await client.post(
        f"/api/v1/laboratory/{lab_id}/tests",
        json={"name": "Lipid Profile (Total Cholesterol)", "code": "CHOL", "price": 600.0},
        headers=auth(admin_tok),
    )
    assert test_lipid_res.status_code == 201
    test_lipid_id = test_lipid_res.json()["data"]["id"]

    return {
        "admin_tok": admin_tok,
        "lab_admin_tok": lab_admin_tok,
        "doc_a_tok": doc_a_tok,
        "doc_a_id": doc_a_id,
        "doc_b_tok": doc_b_tok,
        "doc_b_id": doc_b_id,
        "patient_a_tok": patient_a_tok,
        "patient_a_id": patient_a_id,
        "patient_a_user_id": patient_a_user_id,
        "patient_b_tok": patient_b_tok,
        "patient_b_id": patient_b_id,
        "lab_id": lab_id,
        "test_hba1c_id": test_hba1c_id,
        "test_lipid_id": test_lipid_id,
    }


@pytest.mark.asyncio
async def test_phase6_paperless_digital_health_record_workflow(client, phase6_setup):
    """
    End-to-end test suite for Phase 6 Paperless Digital Health Record workflow:
    LAB -> VERIFIED/COMPLETED REPORT -> PATIENT MEDICAL RECORD -> TIMELINE -> NOTIFICATION.
    Satisfies TEST 1 through TEST 7.
    """
    s = phase6_setup
    admin_tok = s["admin_tok"]
    lab_admin_tok = s["lab_admin_tok"]
    doc_a_tok = s["doc_a_tok"]
    doc_a_id = s["doc_a_id"]
    doc_b_tok = s["doc_b_tok"]
    patient_a_tok = s["patient_a_tok"]
    patient_a_id = s["patient_a_id"]
    patient_b_tok = s["patient_b_tok"]
    lab_id = s["lab_id"]
    test_hba1c_id = s["test_hba1c_id"]
    test_lipid_id = s["test_lipid_id"]

    # 1. Place Lab Order for Patient A associated with Dr. Carol
    order_payload = {
        "laboratoryId": lab_id,
        "patientId": patient_a_id,
        "testIds": [test_hba1c_id, test_lipid_id],
        "orderNotes": "Fasting sample required. Monitor glycemic control.",
    }
    order_res = await client.post(
        "/api/v1/laboratory/orders",
        json=order_payload,
        headers=auth(doc_a_tok),
    )
    assert order_res.status_code == 201
    order = order_res.json()["data"]
    order_id = order["id"]
    assert order["status"] == "ordered"
    assert len(order["results"]) == 2

    result_hba1c_id = next(r["id"] for r in order["results"] if r["labTestId"] == test_hba1c_id)
    result_lipid_id = next(r["id"] for r in order["results"] if r["labTestId"] == test_lipid_id)

    # 2. Advance status to 'in_progress'
    trans_res = await client.patch(
        f"/api/v1/laboratory/orders/{order_id}/status",
        json={"status": "in_progress"},
        headers=auth(lab_admin_tok),
    )
    assert trans_res.status_code == 200
    assert trans_res.json()["data"]["status"] == "in_progress"

    # =========================================================================
    # TEST 7: Incomplete/non-verified laboratory results do NOT get published
    # =========================================================================
    premature_complete_res = await client.patch(
        f"/api/v1/laboratory/orders/{order_id}/status",
        json={"status": "completed"},
        headers=auth(lab_admin_tok),
    )
    assert premature_complete_res.status_code == 400
    assert premature_complete_res.json()["error"]["code"] == "INCOMPLETE_RESULTS"

    # Verify no MedicalRecord or Timeline event was created prematurely
    async with SessionLocal() as session:
        records_count = (await session.execute(
            select(MedicalRecord).where(
                MedicalRecord.patient_id == uuid.UUID(patient_a_id),
                MedicalRecord.record_type == "lab_report",
            )
        )).scalars().all()
        assert len(records_count) == 0

        timeline_count = (await session.execute(
            select(HealthTimelineEvent).where(
                HealthTimelineEvent.patient_id == uuid.UUID(patient_a_id),
                HealthTimelineEvent.source_table == "lab_orders",
            )
        )).scalars().all()
        assert len(timeline_count) == 0

    # 3. Enter verified lab results for both tests
    results_payload = {
        "results": [
            {
                "resultId": result_hba1c_id,
                "resultValue": "6.8 (High)",
                "unit": "%",
                "referenceRange": "4.0 - 5.6 %",
                "status": "completed",
            },
            {
                "resultId": result_lipid_id,
                "resultValue": "180",
                "unit": "mg/dL",
                "referenceRange": "< 200 mg/dL",
                "status": "completed",
            },
        ]
    }
    enter_res = await client.put(
        f"/api/v1/laboratory/orders/{order_id}/results",
        json=results_payload,
        headers=auth(lab_admin_tok),
    )
    assert enter_res.status_code == 200
    assert enter_res.json()["data"]["results"][0]["resultValue"] == "6.8 (High)"

    # =========================================================================
    # TEST 1: Completed lab report creates one MedicalRecord
    # =========================================================================
    complete_res = await client.patch(
        f"/api/v1/laboratory/orders/{order_id}/status",
        json={"status": "completed"},
        headers=auth(lab_admin_tok),
    )
    assert complete_res.status_code == 200
    assert complete_res.json()["data"]["status"] == "completed"

    # Patient A queries their medical records endpoint
    patient_records_res = await client.get(
        "/api/v1/medical-records",
        headers=auth(patient_a_tok),
    )
    assert patient_records_res.status_code == 200
    records = patient_records_res.json()["data"]
    lab_records = [r for r in records if r["recordType"] == "lab_report"]
    assert len(lab_records) == 1

    published_record = lab_records[0]
    assert "Apollo Diagnostics Central" in published_record["title"]
    assert f"[LAB_ORDER_ID:{order_id}]" in published_record["description"]
    assert "HbA1c Glycated Hemoglobin: 6.8 (High) % (Ref: 4.0 - 5.6 %) [VERIFIED]" in published_record["clinicalNotes"]
    assert "Lipid Profile (Total Cholesterol): 180 mg/dL" in published_record["clinicalNotes"]
    assert "Abnormal" in published_record["diagnosisNotes"]
    assert published_record["authoredByClinician"] is True

    # =========================================================================
    # TEST 2: Completed lab report creates one LAB_RESULT timeline event
    # =========================================================================
    async with SessionLocal() as session:
        events = (await session.execute(
            select(HealthTimelineEvent).where(
                HealthTimelineEvent.patient_id == uuid.UUID(patient_a_id),
                HealthTimelineEvent.source_table == "lab_orders",
                HealthTimelineEvent.source_id == str(order_id),
            )
        )).scalars().all()
        assert len(events) == 1
        ev = events[0]
        assert ev.event_type == TimelineEventType.LAB_RESULT.value
        assert "Apollo Diagnostics Central" in ev.title
        assert ev.extra_json["medical_record_id"] == published_record["id"]

    # =========================================================================
    # TEST 3: Patient & Ordering Doctor receive expected in-app notifications
    # =========================================================================
    patient_notifs_res = await client.get(
        "/api/v1/notifications",
        headers=auth(patient_a_tok),
    )
    assert patient_notifs_res.status_code == 200
    patient_notifs = patient_notifs_res.json()["data"]
    lab_notifs = [n for n in patient_notifs if n["type"] == "LAB_REPORT_READY"]
    assert len(lab_notifs) == 1
    assert "Apollo Diagnostics Central" in lab_notifs[0]["message"]
    assert "available in your MediNexus medical records" in lab_notifs[0]["message"]

    doctor_notifs_res = await client.get(
        "/api/v1/notifications",
        headers=auth(doc_a_tok),
    )
    assert doctor_notifs_res.status_code == 200
    doc_notifs = doctor_notifs_res.json()["data"]
    doc_lab_notifs = [n for n in doc_notifs if n["type"] == "LAB_REPORT_AVAILABLE"]
    assert len(doc_lab_notifs) == 1
    assert "Apollo Diagnostics Central" in doc_lab_notifs[0]["message"]

    # =========================================================================
    # TEST 4: Repeating completion/publication does NOT create duplicate MedicalRecords
    # =========================================================================
    # Explicitly call completion / publication again
    repeat_complete_res = await client.patch(
        f"/api/v1/laboratory/orders/{order_id}/status",
        json={"status": "completed"},
        headers=auth(lab_admin_tok),
    )
    assert repeat_complete_res.status_code == 200

    repeat_publish_res = await client.post(
        f"/api/v1/laboratory/orders/{order_id}/publish",
        headers=auth(lab_admin_tok),
    )
    assert repeat_publish_res.status_code == 200
    assert repeat_publish_res.json()["data"]["recordCreated"] is False

    # Check patient record count remains exactly 1
    records_res_after = await client.get(
        "/api/v1/medical-records",
        headers=auth(patient_a_tok),
    )
    lab_records_after = [r for r in records_res_after.json()["data"] if r["recordType"] == "lab_report"]
    assert len(lab_records_after) == 1

    # =========================================================================
    # TEST 5: Repeating operation does NOT create duplicate timeline events
    # =========================================================================
    async with SessionLocal() as session:
        events_after = (await session.execute(
            select(HealthTimelineEvent).where(
                HealthTimelineEvent.patient_id == uuid.UUID(patient_a_id),
                HealthTimelineEvent.source_table == "lab_orders",
                HealthTimelineEvent.source_id == str(order_id),
            )
        )).scalars().all()
        assert len(events_after) == 1

    # Check notification count also remains exactly 1 (no duplicate notifications)
    patient_notifs_after = (await client.get("/api/v1/notifications", headers=auth(patient_a_tok))).json()["data"]
    assert len([n for n in patient_notifs_after if n["type"] == "LAB_REPORT_READY"]) == 1

    # =========================================================================
    # TEST 6: Unauthorized users cannot access patient's report (RBAC/IDOR)
    # =========================================================================
    record_id = published_record["id"]

    # 1. Unrelated Patient B cannot get Patient A's specific record
    patient_b_get_res = await client.get(
        f"/api/v1/medical-records/{record_id}",
        headers=auth(patient_b_tok),
    )
    assert patient_b_get_res.status_code == 403

    # 2. Unrelated Patient B cannot list Patient A's records
    patient_b_list_res = await client.get(
        f"/api/v1/medical-records?patient_id={patient_a_id}",
        headers=auth(patient_b_tok),
    )
    assert patient_b_list_res.status_code == 403

    # 3. Unauthorized Doctor B (no appointment relationship) cannot list Patient A's records
    doc_b_access_res = await client.get(
        f"/api/v1/medical-records?patient_id={patient_a_id}",
        headers=auth(doc_b_tok),
    )
    assert doc_b_access_res.status_code == 403

    # 4. Authorized Doctor Carol (has active clinical relationship) CAN access Patient A's records
    doc_a_access_res = await client.get(
        f"/api/v1/medical-records?patient_id={patient_a_id}",
        headers=auth(doc_a_tok),
    )
    assert doc_a_access_res.status_code == 200
    doc_view_records = [r for r in doc_a_access_res.json()["data"] if r["recordType"] == "lab_report"]
    assert len(doc_view_records) >= 1
    assert doc_view_records[0]["id"] == record_id

    # 5. Audit Trail Verification
    async with SessionLocal() as session:
        audits = (await session.execute(
            select(AuditLog).where(
                AuditLog.action == "LAB_REPORT_PUBLISHED_TO_EHR",
                AuditLog.entity_id == str(order_id),
            )
        )).scalars().all()
        assert len(audits) >= 1
        audit_entry = audits[0]
        assert audit_entry.log_metadata["patient_id"] == patient_a_id
        assert audit_entry.log_metadata["medical_record_id"] == record_id
