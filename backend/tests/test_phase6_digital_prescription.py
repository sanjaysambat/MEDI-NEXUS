import uuid
from datetime import datetime, timezone, timedelta
import pytest
import jwt
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.analytics import HealthTimelineEvent, TimelineEventType
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.clinical import (
    MedicalRecord,
    Medicine,
    Pharmacy,
    PharmacyInventory,
    Prescription,
    PrescriptionItem,
)
from app.models.notification import Notification
from app.models.profiles import DoctorProfile, PatientProfile, Verification
from app.models.user import Role, User
from tests.conftest import auth, signup


@pytest.fixture
async def prescription_setup(client):
    """Sets up admin, pharmacy staff, authorized doctor, unauthorized doctor, and two patients."""
    # 1. System Admin
    admin_tok = await signup(client, "admin.rx@medinexus.health", "PATIENT", "Sys Admin")
    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(User.email == "admin.rx@medinexus.health"))).scalar_one()
        u.role = Role.SYSTEM_ADMIN
        await s.commit()

    # 2. Pharmacy Admin
    pharmacy_admin_tok = await signup(client, "pharmacist@medinexus.health", "PATIENT", "Chief Pharmacist")
    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(User.email == "pharmacist@medinexus.health"))).scalar_one()
        u.role = Role.PHARMACY_ADMIN
        await s.commit()

    # 3. Authorized Doctor (Dr. Carol) - has appointment with Alice
    doc_a_tok = await signup(client, "dr.carol.rx@medinexus.health", "DOCTOR", "Dr. Carol")
    async with SessionLocal() as s:
        doc_prof = (await s.execute(select(DoctorProfile).join(User).where(User.email == "dr.carol.rx@medinexus.health"))).scalar_one()
        doc_prof.verification = Verification.VERIFIED
        doc_a_id = str(doc_prof.id)
        await s.commit()

    # 4. Unauthorized Doctor (Dr. Dave) - no appointment with Alice
    doc_b_tok = await signup(client, "dr.dave.rx@medinexus.health", "DOCTOR", "Dr. Dave")
    async with SessionLocal() as s:
        doc_prof = (await s.execute(select(DoctorProfile).join(User).where(User.email == "dr.dave.rx@medinexus.health"))).scalar_one()
        doc_prof.verification = Verification.VERIFIED
        doc_b_id = str(doc_prof.id)
        await s.commit()

    # 5. Patient A (Alice)
    patient_a_tok = await signup(client, "alice.rx@medinexus.health", "PATIENT", "Alice Patient")
    async with SessionLocal() as s:
        p_a = (await s.execute(select(PatientProfile).join(User).where(User.email == "alice.rx@medinexus.health"))).scalar_one()
        patient_a_id = str(p_a.id)
        patient_a_user_id = str(p_a.user_id)

        # Establish clinical relationship via confirmed consultation appointment
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        appt = Appointment(
            patient_user_id=p_a.user_id,
            doctor_id=uuid.UUID(doc_a_id),
            start_time=now - timedelta(hours=2),
            end_time=now - timedelta(hours=1),
            status="CONFIRMED",
            appointment_type="CONSULTATION",
        )
        s.add(appt)
        await s.commit()
        appt_id = str(appt.id)

    # 6. Patient B (Bob) - Unrelated patient for IDOR tests
    patient_b_tok = await signup(client, "bob.rx@medinexus.health", "PATIENT", "Bob Patient")
    async with SessionLocal() as s:
        p_b = (await s.execute(select(PatientProfile).join(User).where(User.email == "bob.rx@medinexus.health"))).scalar_one()
        patient_b_id = str(p_b.id)

    # 7. Seed Registered Pharmacy
    pharm_res = await client.post(
        "/api/v1/pharmacy",
        json={
            "name": "MedPlus Health Pharmacy",
            "registrationNumber": "MEDPLUS-RX-001",
            "city": "Chennai",
            "state": "Tamil Nadu",
            "phone": "+919876543210",
        },
        headers=auth(admin_tok),
    )
    assert pharm_res.status_code == 201
    pharmacy_id = pharm_res.json()["data"]["id"]

    # 8. Seed Medicines into Catalogue
    med1_res = await client.post(
        "/api/v1/pharmacy/medicines",
        json={
            "name": "Metformin Hydrochloride 500mg",
            "genericName": "Metformin",
            "brandName": "Glycomet",
            "strength": "500mg",
            "dosageForm": "Tablet",
            "prescriptionRequired": True,
        },
        headers=auth(admin_tok),
    )
    assert med1_res.status_code == 201
    med1_id = med1_res.json()["data"]["id"]

    med2_res = await client.post(
        "/api/v1/pharmacy/medicines",
        json={
            "name": "Amoxicillin Trihydrate 250mg",
            "genericName": "Amoxicillin",
            "brandName": "Mox",
            "strength": "250mg",
            "dosageForm": "Capsule",
            "prescriptionRequired": True,
        },
        headers=auth(admin_tok),
    )
    assert med2_res.status_code == 201
    med2_id = med2_res.json()["data"]["id"]

    # 9. Seed Pharmacy Inventory (Stock: med1 = 5, med2 = 10)
    async with SessionLocal() as s:
        inv1 = PharmacyInventory(
            pharmacy_id=uuid.UUID(pharmacy_id),
            medicine_id=uuid.UUID(med1_id),
            stock_quantity=5,
            price=15.50,
            batch_number="BATCH-M1-2026",
        )
        inv2 = PharmacyInventory(
            pharmacy_id=uuid.UUID(pharmacy_id),
            medicine_id=uuid.UUID(med2_id),
            stock_quantity=10,
            price=25.00,
            batch_number="BATCH-M2-2026",
        )
        s.add_all([inv1, inv2])
        await s.commit()

    return {
        "admin_tok": admin_tok,
        "pharmacy_admin_tok": pharmacy_admin_tok,
        "doc_a_tok": doc_a_tok,
        "doc_a_id": doc_a_id,
        "doc_b_tok": doc_b_tok,
        "doc_b_id": doc_b_id,
        "patient_a_tok": patient_a_tok,
        "patient_a_id": patient_a_id,
        "patient_a_user_id": patient_a_user_id,
        "patient_b_tok": patient_b_tok,
        "patient_b_id": patient_b_id,
        "appt_id": appt_id,
        "pharmacy_id": pharmacy_id,
        "med1_id": med1_id,
        "med2_id": med2_id,
    }


@pytest.mark.asyncio
async def test_01_authorized_doctor_issues_prescription(client, prescription_setup):
    """Test 1: Authorized doctor issues digital prescription within consultation context."""
    s = prescription_setup
    payload = {
        "patientId": s["patient_a_id"],
        "appointmentId": s["appt_id"],
        "notes": "Take after food with water. Monitor blood sugar weekly.",
        "items": [
            {
                "medicineId": s["med1_id"],
                "dosage": "500mg",
                "frequency": "Twice daily",
                "duration": "30 days",
                "route": "Oral",
                "instructions": "Take after meals",
            },
            {
                "medicineId": s["med2_id"],
                "dosage": "250mg",
                "frequency": "Thrice daily",
                "duration": "7 days",
                "route": "Oral",
                "instructions": "Complete entire course",
            },
        ],
    }
    res = await client.post("/api/v1/pharmacy/prescriptions", json=payload, headers=auth(s["doc_a_tok"]))
    assert res.status_code == 201, res.text
    body = res.json()["data"]

    assert body["status"] == "active"
    assert body["patientId"] == s["patient_a_id"]
    assert body["doctorId"] == s["doc_a_id"]
    assert body["doctorName"] == "Dr. Carol"
    assert len(body["items"]) == 2
    assert "verificationToken" in body
    assert len(body["verificationToken"]) > 20

    rx_id = body["id"]

    # Verify MedicalRecord was automatically created
    async with SessionLocal() as db:
        mr = (
            await db.execute(
                select(MedicalRecord).where(
                    MedicalRecord.patient_id == uuid.UUID(s["patient_a_id"]),
                    MedicalRecord.record_type == "prescription",
                )
            )
        ).scalar_one_or_none()
        assert mr is not None
        assert f"[PRESCRIPTION_ID:{rx_id}]" in mr.description
        assert "Metformin" in mr.clinical_notes

        # Verify TimelineEvent was automatically created
        tle = (
            await db.execute(
                select(HealthTimelineEvent).where(
                    HealthTimelineEvent.patient_id == uuid.UUID(s["patient_a_id"]),
                    HealthTimelineEvent.source_table == "prescriptions",
                    HealthTimelineEvent.source_id == rx_id,
                )
            )
        ).scalar_one_or_none()
        assert tle is not None
        assert tle.event_type == TimelineEventType.PRESCRIPTION.value

        # Verify Patient Notification was issued
        notif = (
            await db.execute(
                select(Notification).where(
                    Notification.user_id == uuid.UUID(s["patient_a_user_id"]),
                    Notification.type == "PRESCRIPTION_ISSUED",
                )
            )
        ).scalar_one_or_none()
        assert notif is not None
        assert f"[PRESCRIPTION_ID:{rx_id}]" in notif.message


@pytest.mark.asyncio
async def test_02_unrelated_doctor_cannot_issue_prescription(client, prescription_setup):
    """Test 2: Unrelated doctor without patient relationship cannot issue prescription (HTTP 403)."""
    s = prescription_setup
    payload = {
        "patientId": s["patient_a_id"],
        "notes": "Unauthorized attempt",
        "items": [
            {
                "medicineId": s["med1_id"],
                "dosage": "500mg",
                "frequency": "Once daily",
            }
        ],
    }
    res = await client.post("/api/v1/pharmacy/prescriptions", json=payload, headers=auth(s["doc_b_tok"]))
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_03_patient_views_own_issued_prescription(client, prescription_setup):
    """Test 3: Patient views their own issued digital prescription and items."""
    s = prescription_setup
    # Doctor issues prescription
    res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": s["patient_a_id"],
            "appointmentId": s["appt_id"],
            "notes": "Follow regimen strictly",
            "items": [{"medicineId": s["med1_id"], "dosage": "500mg", "frequency": "Once daily"}],
        },
        headers=auth(s["doc_a_tok"]),
    )
    assert res.status_code == 201
    rx_id = res.json()["data"]["id"]

    # Patient views list
    list_res = await client.get("/api/v1/pharmacy/prescriptions", headers=auth(s["patient_a_tok"]))
    assert list_res.status_code == 200
    rxs = list_res.json()["data"]
    assert any(r["id"] == rx_id for r in rxs)

    # Patient views single prescription details
    detail_res = await client.get(f"/api/v1/pharmacy/prescriptions/{rx_id}", headers=auth(s["patient_a_tok"]))
    assert detail_res.status_code == 200
    detail = detail_res.json()["data"]
    assert detail["id"] == rx_id
    assert detail["doctorName"] == "Dr. Carol"
    assert len(detail["items"]) == 1
    assert detail["verificationToken"] is not None


@pytest.mark.asyncio
async def test_04_patient_cannot_view_another_patient_prescription(client, prescription_setup):
    """Test 4: Patient cannot view another patient's prescription (HTTP 403 IDOR prevention)."""
    s = prescription_setup
    # Doctor issues prescription for Patient A
    res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": s["patient_a_id"],
            "appointmentId": s["appt_id"],
            "items": [{"medicineId": s["med1_id"], "dosage": "500mg"}],
        },
        headers=auth(s["doc_a_tok"]),
    )
    rx_id = res.json()["data"]["id"]

    # Patient B attempts to retrieve Patient A's prescription
    res_idor = await client.get(f"/api/v1/pharmacy/prescriptions/{rx_id}", headers=auth(s["patient_b_tok"]))
    assert res_idor.status_code == 403

    # Patient B attempts list with patient_id filter for Patient A
    res_list_idor = await client.get(
        f"/api/v1/pharmacy/prescriptions?patient_id={s['patient_a_id']}",
        headers=auth(s["patient_b_tok"]),
    )
    assert res_list_idor.status_code == 403


@pytest.mark.asyncio
async def test_05_authorized_pharmacy_can_verify_prescription_via_token(client, prescription_setup):
    """Test 5: Authorized pharmacy verifies digital prescription via token."""
    s = prescription_setup
    # Doctor issues prescription
    res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": s["patient_a_id"],
            "appointmentId": s["appt_id"],
            "notes": "Verify via token test",
            "items": [{"medicineId": s["med1_id"], "dosage": "500mg"}],
        },
        headers=auth(s["doc_a_tok"]),
    )
    token = res.json()["data"]["verificationToken"]
    rx_id = res.json()["data"]["id"]

    # Pharmacy staff verifies token
    verify_res = await client.post(
        "/api/v1/pharmacy/prescriptions/verify-token",
        json={"token": token},
        headers=auth(s["pharmacy_admin_tok"]),
    )
    assert verify_res.status_code == 200
    v_data = verify_res.json()["data"]
    assert v_data["id"] == rx_id
    assert v_data["status"] == "active"
    assert len(v_data["items"]) == 1


@pytest.mark.asyncio
async def test_06_unauthorized_user_cannot_verify_token_or_access_prescription(client, prescription_setup):
    """Test 6: Unauthorized user (patient/unauthenticated) cannot verify token (HTTP 403 / 401)."""
    s = prescription_setup
    res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": s["patient_a_id"],
            "appointmentId": s["appt_id"],
            "items": [{"medicineId": s["med1_id"], "dosage": "500mg"}],
        },
        headers=auth(s["doc_a_tok"]),
    )
    token = res.json()["data"]["verificationToken"]

    # Patient tries to call verify-token endpoint
    patient_res = await client.post(
        "/api/v1/pharmacy/prescriptions/verify-token",
        json={"token": token},
        headers=auth(s["patient_a_tok"]),
    )
    assert patient_res.status_code == 403

    # Unauthenticated user tries to call verify-token endpoint
    anon_res = await client.post(
        "/api/v1/pharmacy/prescriptions/verify-token",
        json={"token": token},
    )
    assert anon_res.status_code == 401

    # Invalid token string by pharmacy staff
    invalid_res = await client.post(
        "/api/v1/pharmacy/prescriptions/verify-token",
        json={"token": "invalid.jwt.token.string"},
        headers=auth(s["pharmacy_admin_tok"]),
    )
    assert invalid_res.status_code == 400


@pytest.mark.asyncio
async def test_07_expired_or_cancelled_prescription_cannot_be_dispensed(client, prescription_setup):
    """Test 7: Expired or cancelled prescription cannot be dispensed (HTTP 400)."""
    s = prescription_setup

    # Case A: Cancelled prescription
    res1 = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": s["patient_a_id"],
            "appointmentId": s["appt_id"],
            "items": [{"medicineId": s["med1_id"], "dosage": "500mg"}],
        },
        headers=auth(s["doc_a_tok"]),
    )
    rx1_id = res1.json()["data"]["id"]

    # Pharmacy updates status to cancelled
    cancel_res = await client.patch(
        f"/api/v1/pharmacy/prescriptions/{rx1_id}/status",
        json={"status": "cancelled"},
        headers=auth(s["pharmacy_admin_tok"]),
    )
    assert cancel_res.status_code == 200

    # Dispense attempt on cancelled
    disp_res1 = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx1_id}/dispense",
        json={"pharmacyId": s["pharmacy_id"]},
        headers=auth(s["pharmacy_admin_tok"]),
    )
    assert disp_res1.status_code == 400
    assert "PRESCRIPTION_CANCELLED" in disp_res1.text

    # Case B: Expired prescription
    past_date = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    res2 = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": s["patient_a_id"],
            "appointmentId": s["appt_id"],
            "expiresAt": past_date,
            "items": [{"medicineId": s["med1_id"], "dosage": "500mg"}],
        },
        headers=auth(s["doc_a_tok"]),
    )
    rx2_id = res2.json()["data"]["id"]

    # Dispense attempt on expired
    disp_res2 = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx2_id}/dispense",
        json={"pharmacyId": s["pharmacy_id"]},
        headers=auth(s["pharmacy_admin_tok"]),
    )
    assert disp_res2.status_code == 400
    assert "PRESCRIPTION_EXPIRED" in disp_res2.text


@pytest.mark.asyncio
async def test_08_insufficient_stock_prevents_dispensing(client, prescription_setup):
    """Test 8: Insufficient pharmacy stock prevents dispensing (HTTP 400)."""
    s = prescription_setup
    # Zero out stock for medicine 1
    async with SessionLocal() as db:
        inv = (
            await db.execute(
                select(PharmacyInventory).where(
                    PharmacyInventory.pharmacy_id == uuid.UUID(s["pharmacy_id"]),
                    PharmacyInventory.medicine_id == uuid.UUID(s["med1_id"]),
                )
            )
        ).scalar_one()
        inv.stock_quantity = 0
        await db.commit()

    # Issue prescription
    res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": s["patient_a_id"],
            "appointmentId": s["appt_id"],
            "items": [{"medicineId": s["med1_id"], "dosage": "500mg"}],
        },
        headers=auth(s["doc_a_tok"]),
    )
    rx_id = res.json()["data"]["id"]

    # Dispense attempt fails due to 0 stock
    disp_res = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/dispense",
        json={"pharmacyId": s["pharmacy_id"]},
        headers=auth(s["pharmacy_admin_tok"]),
    )
    assert disp_res.status_code == 400
    assert "INSUFFICIENT_STOCK" in disp_res.text


@pytest.mark.asyncio
async def test_09_successful_dispensing_decrements_stock_and_updates_status(client, prescription_setup):
    """Test 9: Successful dispensing decrements pharmacy stock and transitions status to 'dispensed'."""
    s = prescription_setup
    # Verify starting stock for med1 is 5
    inv_res_pre = await client.get(f"/api/v1/pharmacy/{s['pharmacy_id']}/inventory", headers=auth(s["admin_tok"]))
    stock_pre = next(i["stockQuantity"] for i in inv_res_pre.json()["data"] if i["medicineId"] == s["med1_id"])
    assert stock_pre == 5

    # Issue prescription
    res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": s["patient_a_id"],
            "appointmentId": s["appt_id"],
            "items": [{"medicineId": s["med1_id"], "dosage": "500mg"}],
        },
        headers=auth(s["doc_a_tok"]),
    )
    rx_id = res.json()["data"]["id"]

    # Dispense prescription
    disp_res = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/dispense",
        json={"pharmacyId": s["pharmacy_id"]},
        headers=auth(s["pharmacy_admin_tok"]),
    )
    assert disp_res.status_code == 200
    assert disp_res.json()["data"]["status"] == "dispensed"

    # Verify inventory stock was decremented to 4
    inv_res_post = await client.get(f"/api/v1/pharmacy/{s['pharmacy_id']}/inventory", headers=auth(s["admin_tok"]))
    stock_post = next(i["stockQuantity"] for i in inv_res_post.json()["data"] if i["medicineId"] == s["med1_id"])
    assert stock_post == 4

    # Verify patient received dispense notification
    async with SessionLocal() as db:
        notif = (
            await db.execute(
                select(Notification).where(
                    Notification.user_id == uuid.UUID(s["patient_a_user_id"]),
                    Notification.type == "PRESCRIPTION_DISPENSED",
                )
            )
        ).scalar_one_or_none()
        assert notif is not None
        assert f"[PRESCRIPTION_ID:{rx_id}]" in notif.message


@pytest.mark.asyncio
async def test_10_repeated_dispensing_attempt_fails_already_dispensed(client, prescription_setup):
    """Test 10: Repeated dispensing attempt fails with ALREADY_DISPENSED and does not double-decrement stock."""
    s = prescription_setup
    res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": s["patient_a_id"],
            "appointmentId": s["appt_id"],
            "items": [{"medicineId": s["med1_id"], "dosage": "500mg"}],
        },
        headers=auth(s["doc_a_tok"]),
    )
    rx_id = res.json()["data"]["id"]

    # First dispense
    disp1 = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/dispense",
        json={"pharmacyId": s["pharmacy_id"]},
        headers=auth(s["pharmacy_admin_tok"]),
    )
    assert disp1.status_code == 200

    # Second dispense attempt
    disp2 = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/dispense",
        json={"pharmacyId": s["pharmacy_id"]},
        headers=auth(s["pharmacy_admin_tok"]),
    )
    assert disp2.status_code == 400
    assert "ALREADY_DISPENSED" in disp2.text

    # Verify stock was only decremented once (from 5 to 4)
    inv_res = await client.get(f"/api/v1/pharmacy/{s['pharmacy_id']}/inventory", headers=auth(s["admin_tok"]))
    stock = next(i["stockQuantity"] for i in inv_res.json()["data"] if i["medicineId"] == s["med1_id"])
    assert stock == 4


@pytest.mark.asyncio
async def test_11_idempotency_does_not_duplicate_medical_record_or_timeline(client, prescription_setup):
    """Test 11: Idempotent handlers prevent duplicating MedicalRecord and TimelineEvent for the same prescription."""
    s = prescription_setup
    res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": s["patient_a_id"],
            "appointmentId": s["appt_id"],
            "notes": "Idempotency test prescription",
            "items": [{"medicineId": s["med1_id"], "dosage": "500mg"}],
        },
        headers=auth(s["doc_a_tok"]),
    )
    rx_id = res.json()["data"]["id"]
    rx_tag = f"[PRESCRIPTION_ID:{rx_id}]"

    async with SessionLocal() as db:
        # Verify exactly 1 MedicalRecord
        records = (
            await db.execute(
                select(MedicalRecord).where(
                    MedicalRecord.patient_id == uuid.UUID(s["patient_a_id"]),
                    MedicalRecord.record_type == "prescription",
                    MedicalRecord.description.like(f"%{rx_tag}%"),
                )
            )
        ).scalars().all()
        assert len(records) == 1

        # Verify exactly 1 HealthTimelineEvent
        events = (
            await db.execute(
                select(HealthTimelineEvent).where(
                    HealthTimelineEvent.patient_id == uuid.UUID(s["patient_a_id"]),
                    HealthTimelineEvent.source_table == "prescriptions",
                    HealthTimelineEvent.source_id == rx_id,
                )
            )
        ).scalars().all()
        assert len(events) == 1

        # Verify exactly 1 Notification
        notifs = (
            await db.execute(
                select(Notification).where(
                    Notification.user_id == uuid.UUID(s["patient_a_user_id"]),
                    Notification.type == "PRESCRIPTION_ISSUED",
                    Notification.message.like(f"%{rx_tag}%"),
                )
            )
        ).scalars().all()
        assert len(notifs) == 1


@pytest.mark.asyncio
async def test_12_audit_entries_verified_for_issue_and_dispense(client, prescription_setup):
    """Test 12: Audit entries verified for ISSUE_PRESCRIPTION and DISPENSE_PRESCRIPTION."""
    s = prescription_setup
    # Issue prescription
    res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": s["patient_a_id"],
            "appointmentId": s["appt_id"],
            "items": [{"medicineId": s["med1_id"], "dosage": "500mg"}],
        },
        headers=auth(s["doc_a_tok"]),
    )
    rx_id = res.json()["data"]["id"]

    # Dispense prescription
    await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx_id}/dispense",
        json={"pharmacyId": s["pharmacy_id"]},
        headers=auth(s["pharmacy_admin_tok"]),
    )

    # Verify AuditLog entries
    async with SessionLocal() as db:
        logs = (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.entity_type == "prescription",
                    AuditLog.entity_id == rx_id,
                )
            )
        ).scalars().all()

        actions = [log.action for log in logs]
        assert "ISSUE_PRESCRIPTION" in actions
        assert "DISPENSE_PRESCRIPTION" in actions


@pytest.mark.asyncio
async def test_13_verification_token_contains_only_signed_metadata(client, prescription_setup):
    """Test 13: Verification token contains only signed metadata without exposing sensitive clinical data."""
    s = prescription_setup
    sensitive_notes = "Patient has severe acute chronic respiratory infection and penicillin hypersensitivity."
    res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": s["patient_a_id"],
            "appointmentId": s["appt_id"],
            "notes": sensitive_notes,
            "items": [{"medicineId": s["med1_id"], "dosage": "500mg", "instructions": "Take with antacid"}],
        },
        headers=auth(s["doc_a_tok"]),
    )
    token = res.json()["data"]["verificationToken"]
    rx_id = res.json()["data"]["id"]

    # Decode without verifying signature to inspect payload contents
    payload = jwt.decode(token, options={"verify_signature": False})

    # Assert standard signed metadata claims
    assert payload["sub"] == rx_id
    assert payload["type"] == "prescription_verify"
    assert "iat" in payload
    assert "exp" in payload

    # Assert strict zero clinical information leakage
    token_str = token.lower()
    raw_payload_str = str(payload).lower()

    assert "penicillin" not in raw_payload_str
    assert "respiratory" not in raw_payload_str
    assert "infection" not in raw_payload_str
    assert "metformin" not in raw_payload_str
    assert "alice" not in raw_payload_str
    assert "carol" not in raw_payload_str
