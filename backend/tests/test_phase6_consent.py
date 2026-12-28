import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.analytics import HealthTimelineEvent, TimelineEventType
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.clinical import (
    Consent,
    LaboratoryRecord,
    LabOrder,
    LabResult,
    LabTest,
    MedicalRecord,
    Medicine,
    Prescription,
)
from app.models.notification import Notification
from app.models.profiles import DoctorProfile, PatientProfile, Verification
from app.models.user import Role, User
from tests.conftest import auth, signup


@pytest.fixture
async def consent_setup(client):
    """
    Sets up:
    - System Admin & Lab Admin
    - Dr. Primary (has appointment with Alice -> direct clinical relationship)
    - Dr. External (verified doctor, NO appointment with Alice -> requires consent)
    - Dr. Third (verified doctor, NO appointment & NO consent -> always unauthorized)
    - Alice (Patient A) with a completed/published lab order, an issued prescription, and a clinical record
    - Bob (Patient B) unrelated patient for IDOR checks
    """
    admin_tok = await signup(client, "admin.c@medinexus.health", "PATIENT", "Sys Admin")
    lab_admin_tok = await signup(client, "labadmin.c@medinexus.health", "PATIENT", "Lab Admin")
    doc_primary_tok = await signup(client, "dr.primary.c@medinexus.health", "DOCTOR", "Dr. Primary")
    doc_ext_tok = await signup(client, "dr.external.c@medinexus.health", "DOCTOR", "Dr. External")
    doc_third_tok = await signup(client, "dr.third.c@medinexus.health", "DOCTOR", "Dr. Third")
    patient_a_tok = await signup(client, "alice.c@medinexus.health", "PATIENT", "Alice Consent")
    patient_b_tok = await signup(client, "bob.c@medinexus.health", "PATIENT", "Bob Unrelated")

    async with SessionLocal() as s:
        u_admin = (await s.execute(select(User).where(User.email == "admin.c@medinexus.health"))).scalar_one()
        u_admin.role = Role.SYSTEM_ADMIN

        u_lab = (await s.execute(select(User).where(User.email == "labadmin.c@medinexus.health"))).scalar_one()
        u_lab.role = Role.LAB_ADMIN

        d_pri = (await s.execute(select(DoctorProfile).join(User).where(User.email == "dr.primary.c@medinexus.health"))).scalar_one()
        d_pri.verification = Verification.VERIFIED
        d_pri.specialty = "Internal Medicine"

        d_ext = (await s.execute(select(DoctorProfile).join(User).where(User.email == "dr.external.c@medinexus.health"))).scalar_one()
        d_ext.verification = Verification.VERIFIED
        d_ext.specialty = "Cardiology"

        d_third = (await s.execute(select(DoctorProfile).join(User).where(User.email == "dr.third.c@medinexus.health"))).scalar_one()
        d_third.verification = Verification.VERIFIED
        d_third.specialty = "Dermatology"

        p_a = (await s.execute(select(PatientProfile).join(User).where(User.email == "alice.c@medinexus.health"))).scalar_one()
        p_b = (await s.execute(select(PatientProfile).join(User).where(User.email == "bob.c@medinexus.health"))).scalar_one()

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        appt = Appointment(
            patient_user_id=p_a.user_id,
            doctor_id=d_pri.id,
            start_time=now - timedelta(days=1),
            end_time=now - timedelta(days=1, hours=-1),
            status="CONFIRMED",
            appointment_type="CONSULTATION",
        )
        s.add(appt)
        await s.commit()

        doc_primary_id = str(d_pri.id)
        doc_ext_id = str(d_ext.id)
        doc_third_id = str(d_third.id)
        patient_a_id = str(p_a.id)
        patient_b_id = str(p_b.id)
        appt_id = str(appt.id)

    # Seed Lab + Lab Test -> Order -> Completed & Published to EHR
    lab_res = await client.post(
        "/api/v1/laboratory",
        json={"name": "Interoperability Lab", "registrationNumber": "LAB-INT-01", "city": "Chennai", "state": "TN"},
        headers=auth(admin_tok),
    )
    assert lab_res.status_code == 201, lab_res.text
    lab_id = lab_res.json()["data"]["id"]

    test_res = await client.post(
        f"/api/v1/laboratory/{lab_id}/tests",
        json={"name": "Lipid Profile", "code": "LIP-01", "price": 500.0},
        headers=auth(admin_tok),
    )
    assert test_res.status_code == 201, test_res.text
    test_id = test_res.json()["data"]["id"]

    order_res = await client.post(
        "/api/v1/laboratory/orders",
        json={
            "patientId": patient_a_id,
            "laboratoryId": lab_id,
            "testIds": [test_id],
            "orderNotes": "Fasting lipid panel",
        },
        headers=auth(doc_primary_tok),
    )
    assert order_res.status_code == 201, order_res.text
    lab_order_id = order_res.json()["data"]["id"]
    lab_result_id = order_res.json()["data"]["results"][0]["id"]

    upd_lab = await client.put(
        f"/api/v1/laboratory/orders/{lab_order_id}/results",
        json={"results": [{"resultId": lab_result_id, "resultValue": "185", "unit": "mg/dL", "referenceRange": "<200", "status": "completed"}]},
        headers=auth(lab_admin_tok),
    )
    assert upd_lab.status_code == 200, upd_lab.text

    st_prog = await client.patch(
        f"/api/v1/laboratory/orders/{lab_order_id}/status",
        json={"status": "in_progress"},
        headers=auth(lab_admin_tok),
    )
    assert st_prog.status_code == 200, st_prog.text

    st_done = await client.patch(
        f"/api/v1/laboratory/orders/{lab_order_id}/status",
        json={"status": "completed"},
        headers=auth(lab_admin_tok),
    )
    assert st_done.status_code == 200, st_done.text

    # Seed Medicine -> Issued Prescription for Alice
    med_res = await client.post(
        "/api/v1/pharmacy/medicines",
        json={"name": "Atorvastatin 10mg", "genericName": "Atorvastatin", "strength": "10mg", "dosageForm": "Tablet"},
        headers=auth(admin_tok),
    )
    assert med_res.status_code == 201, med_res.text
    med_id = med_res.json()["data"]["id"]

    rx_res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": patient_a_id,
            "appointmentId": appt_id,
            "notes": "Take once daily at bedtime",
            "items": [{"medicineId": med_id, "dosage": "10mg", "frequency": "OD", "duration": "30 days", "route": "Oral"}],
        },
        headers=auth(doc_primary_tok),
    )
    assert rx_res.status_code == 201, rx_res.text
    rx_id = rx_res.json()["data"]["id"]

    # Seed Clinical MedicalRecord for Alice
    rec_res = await client.post(
        "/api/v1/medical-records",
        json={
            "patientId": patient_a_id,
            "appointmentId": appt_id,
            "recordType": "clinical",
            "title": "Cardiovascular Risk Assessment",
            "diagnosisNotes": "Borderline hyperlipidemia",
            "clinicalNotes": "Advised dietary modification and statin therapy",
        },
        headers=auth(doc_primary_tok),
    )
    assert rec_res.status_code == 201, rec_res.text
    clinical_rec_id = rec_res.json()["data"]["id"]

    # Locate the lab_report and prescription MedicalRecords
    async with SessionLocal() as s:
        lab_mr = (
            await s.execute(
                select(MedicalRecord).where(
                    MedicalRecord.patient_id == uuid.UUID(patient_a_id),
                    MedicalRecord.record_type == "lab_report",
                )
            )
        ).scalar_one()
        rx_mr = (
            await s.execute(
                select(MedicalRecord).where(
                    MedicalRecord.patient_id == uuid.UUID(patient_a_id),
                    MedicalRecord.record_type == "prescription",
                )
            )
        ).scalar_one()
        lab_mr_id = str(lab_mr.id)
        rx_mr_id = str(rx_mr.id)

    return {
        "admin_tok": admin_tok,
        "doc_primary_tok": doc_primary_tok,
        "doc_primary_id": doc_primary_id,
        "doc_ext_tok": doc_ext_tok,
        "doc_ext_id": doc_ext_id,
        "doc_third_tok": doc_third_tok,
        "doc_third_id": doc_third_id,
        "patient_a_tok": patient_a_tok,
        "patient_a_id": patient_a_id,
        "patient_b_tok": patient_b_tok,
        "patient_b_id": patient_b_id,
        "lab_order_id": lab_order_id,
        "rx_id": rx_id,
        "clinical_rec_id": clinical_rec_id,
        "lab_mr_id": lab_mr_id,
        "rx_mr_id": rx_mr_id,
    }


# ============================================================================
# TEST 1 & 2: Patient Consent Creation & Cross-Patient/Role IDOR Guards
# ============================================================================

async def test_1_patient_can_create_consent_for_authorized_recipient(client, consent_setup):
    res = await client.post(
        "/api/v1/consent",
        json={
            "recipientDoctorId": consent_setup["doc_ext_id"],
            "consentType": "LAB_REPORT",
            "purpose": "Cardiology second opinion",
            "durationDays": 14,
        },
        headers=auth(consent_setup["patient_a_tok"]),
    )
    assert res.status_code == 201, res.text
    data = res.json()["data"]
    assert data["patientId"] == consent_setup["patient_a_id"]
    assert data["recipientId"] == consent_setup["doc_ext_id"]
    assert data["consentType"] == "LAB_REPORT"
    assert data["granted"] is True
    assert data["isActive"] is True
    assert data["revokedAt"] is None
    assert data["verificationToken"]


async def test_2_patient_cannot_create_consent_for_another_patient(client, consent_setup):
    # Bob tries to grant consent specifying Alice's patientId -> 403
    res_bob = await client.post(
        "/api/v1/consent",
        json={
            "recipientDoctorId": consent_setup["doc_ext_id"],
            "patientId": consent_setup["patient_a_id"],
            "consentType": "ALL",
        },
        headers=auth(consent_setup["patient_b_tok"]),
    )
    assert res_bob.status_code == 403

    # Doctor tries to forge consent on patient's behalf -> 403
    res_doc = await client.post(
        "/api/v1/consent",
        json={
            "recipientDoctorId": consent_setup["doc_ext_id"],
            "patientId": consent_setup["patient_a_id"],
            "consentType": "ALL",
        },
        headers=auth(consent_setup["doc_ext_tok"]),
    )
    assert res_doc.status_code == 403


# ============================================================================
# TEST 3 & 4: External Recipient Without vs With Valid LAB_REPORT Consent
# ============================================================================

async def test_3_recipient_without_consent_cannot_access_lab_report(client, consent_setup):
    ext_headers = auth(consent_setup["doc_ext_tok"])
    pid = consent_setup["patient_a_id"]

    r_list = await client.get(f"/api/v1/laboratory/orders?patient_id={pid}", headers=ext_headers)
    assert r_list.status_code == 403

    r_detail = await client.get(f"/api/v1/laboratory/orders/{consent_setup['lab_order_id']}", headers=ext_headers)
    assert r_detail.status_code == 403

    r_mr = await client.get(f"/api/v1/medical-records?patient_id={pid}&record_type=lab_report", headers=ext_headers)
    assert r_mr.status_code == 403

    r_tl = await client.get(f"/api/v1/analytics/patient/{pid}/timeline", headers=ext_headers)
    assert r_tl.status_code == 403


async def test_4_recipient_with_valid_lab_consent_can_access_lab_report(client, consent_setup):
    c_res = await client.post(
        "/api/v1/consent",
        json={"recipientDoctorId": consent_setup["doc_ext_id"], "consentType": "LAB_REPORT", "durationDays": 7},
        headers=auth(consent_setup["patient_a_tok"]),
    )
    assert c_res.status_code == 201

    ext_headers = auth(consent_setup["doc_ext_tok"])
    pid = consent_setup["patient_a_id"]

    r_list = await client.get(f"/api/v1/laboratory/orders?patient_id={pid}", headers=ext_headers)
    assert r_list.status_code == 200
    assert any(o["id"] == consent_setup["lab_order_id"] for o in r_list.json()["data"])

    r_detail = await client.get(f"/api/v1/laboratory/orders/{consent_setup['lab_order_id']}", headers=ext_headers)
    assert r_detail.status_code == 200
    assert r_detail.json()["data"]["results"][0]["resultValue"] == "185"

    r_mr = await client.get(f"/api/v1/medical-records?patient_id={pid}&record_type=lab_report", headers=ext_headers)
    assert r_mr.status_code == 200
    assert any(m["id"] == consent_setup["lab_mr_id"] for m in r_mr.json()["data"])


# ============================================================================
# TEST 5 & 6: Granular Scope Enforcement (LAB_REPORT vs PRESCRIPTION)
# ============================================================================

async def test_5_lab_report_only_consent_denies_prescription_records(client, consent_setup):
    await client.post(
        "/api/v1/consent",
        json={"recipientDoctorId": consent_setup["doc_ext_id"], "consentType": "LAB_REPORT", "durationDays": 7},
        headers=auth(consent_setup["patient_a_tok"]),
    )
    ext_headers = auth(consent_setup["doc_ext_tok"])
    pid = consent_setup["patient_a_id"]

    assert (await client.get(f"/api/v1/pharmacy/prescriptions?patient_id={pid}", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/pharmacy/prescriptions/{consent_setup['rx_id']}", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/medical-records?patient_id={pid}&record_type=prescription", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/medical-records/{consent_setup['rx_mr_id']}", headers=ext_headers)).status_code == 403

    # Unfiltered medical-records list must ONLY include lab_report records, never prescriptions or clinical notes
    r_all_mr = await client.get(f"/api/v1/medical-records?patient_id={pid}", headers=ext_headers)
    assert r_all_mr.status_code == 200
    record_types = {r["recordType"] for r in r_all_mr.json()["data"]}
    assert "prescription" not in record_types
    assert "clinical" not in record_types
    assert "lab_report" in record_types


async def test_6_prescription_only_consent_denies_lab_reports(client, consent_setup):
    await client.post(
        "/api/v1/consent",
        json={"recipientDoctorId": consent_setup["doc_ext_id"], "consentType": "PRESCRIPTION", "durationDays": 7},
        headers=auth(consent_setup["patient_a_tok"]),
    )
    ext_headers = auth(consent_setup["doc_ext_tok"])
    pid = consent_setup["patient_a_id"]

    # Permitted: prescriptions
    rx_list = await client.get(f"/api/v1/pharmacy/prescriptions?patient_id={pid}", headers=ext_headers)
    assert rx_list.status_code == 200
    assert any(rx["id"] == consent_setup["rx_id"] for rx in rx_list.json()["data"])

    # Denied: lab reports
    assert (await client.get(f"/api/v1/laboratory/orders?patient_id={pid}", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/laboratory/orders/{consent_setup['lab_order_id']}", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/medical-records?patient_id={pid}&record_type=lab_report", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/medical-records/{consent_setup['lab_mr_id']}", headers=ext_headers)).status_code == 403


# ============================================================================
# TEST 7, 8, 9: Expiry, Immediate Revocation, and Patient Ownership Preservation
# ============================================================================

async def test_7_expired_consent_denies_access(client, consent_setup):
    c_res = await client.post(
        "/api/v1/consent",
        json={"recipientDoctorId": consent_setup["doc_ext_id"], "consentType": "ALL", "durationDays": 1},
        headers=auth(consent_setup["patient_a_tok"]),
    )
    assert c_res.status_code == 201
    cid = uuid.UUID(c_res.json()["data"]["id"])
    tok = c_res.json()["data"]["verificationToken"]

    # Backdate expiry in DB to 1 hour ago
    past_ts = int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp())
    async with SessionLocal() as s:
        c = await s.get(Consent, cid)
        c.version = f"exp:{past_ts}|Expired test"
        await s.commit()

    ext_headers = auth(consent_setup["doc_ext_tok"])
    pid = consent_setup["patient_a_id"]
    assert (await client.get(f"/api/v1/laboratory/orders?patient_id={pid}", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/pharmacy/prescriptions?patient_id={pid}", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/medical-records?patient_id={pid}", headers=ext_headers)).status_code == 403
    assert (await client.post("/api/v1/consent/verify-token", json={"token": tok}, headers=ext_headers)).status_code == 403


async def test_8_revoked_consent_denies_access_immediately(client, consent_setup):
    c_res = await client.post(
        "/api/v1/consent",
        json={"recipientDoctorId": consent_setup["doc_ext_id"], "consentType": "ALL", "durationDays": 30},
        headers=auth(consent_setup["patient_a_tok"]),
    )
    cid = c_res.json()["data"]["id"]
    tok = c_res.json()["data"]["verificationToken"]
    ext_headers = auth(consent_setup["doc_ext_tok"])
    pid = consent_setup["patient_a_id"]

    # Access works before revocation
    assert (await client.get(f"/api/v1/medical-records?patient_id={pid}", headers=ext_headers)).status_code == 200

    # Patient revokes consent
    rev_res = await client.post(f"/api/v1/consent/{cid}/revoke", headers=auth(consent_setup["patient_a_tok"]))
    assert rev_res.status_code == 200
    assert rev_res.json()["data"]["isActive"] is False
    assert rev_res.json()["data"]["granted"] is False
    assert rev_res.json()["data"]["revokedAt"] is not None

    # Immediate denial everywhere
    assert (await client.get(f"/api/v1/laboratory/orders?patient_id={pid}", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/pharmacy/prescriptions?patient_id={pid}", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/medical-records?patient_id={pid}", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/analytics/patient/{pid}/timeline", headers=ext_headers)).status_code == 403
    assert (await client.post("/api/v1/consent/verify-token", json={"token": tok}, headers=ext_headers)).status_code == 403


async def test_9_patient_retains_own_records_after_revoking_consent(client, consent_setup):
    c_res = await client.post(
        "/api/v1/consent",
        json={"recipientDoctorId": consent_setup["doc_ext_id"], "consentType": "ALL", "durationDays": 30},
        headers=auth(consent_setup["patient_a_tok"]),
    )
    cid = c_res.json()["data"]["id"]
    await client.post(f"/api/v1/consent/{cid}/revoke", headers=auth(consent_setup["patient_a_tok"]))

    pat_headers = auth(consent_setup["patient_a_tok"])
    assert (await client.get("/api/v1/medical-records", headers=pat_headers)).status_code == 200
    assert len((await client.get("/api/v1/medical-records", headers=pat_headers)).json()["data"]) >= 3
    assert (await client.get("/api/v1/laboratory/orders", headers=pat_headers)).status_code == 200
    assert (await client.get("/api/v1/pharmacy/prescriptions", headers=pat_headers)).status_code == 200


# ============================================================================
# TEST 10 & 11: Unrelated Recipient Isolation & Zero-PHI Token
# ============================================================================

async def test_10_unrelated_recipient_cannot_access_even_with_patient_id_and_other_consent(client, consent_setup):
    # Alice grants consent ONLY to Dr. External
    await client.post(
        "/api/v1/consent",
        json={"recipientDoctorId": consent_setup["doc_ext_id"], "consentType": "ALL", "durationDays": 30},
        headers=auth(consent_setup["patient_a_tok"]),
    )
    pid = consent_setup["patient_a_id"]

    # Dr. Third (unrelated doctor) attempts access with Alice's patientId -> 403
    third_headers = auth(consent_setup["doc_third_tok"])
    assert (await client.get(f"/api/v1/laboratory/orders?patient_id={pid}", headers=third_headers)).status_code == 403
    assert (await client.get(f"/api/v1/pharmacy/prescriptions?patient_id={pid}", headers=third_headers)).status_code == 403
    assert (await client.get(f"/api/v1/medical-records?patient_id={pid}", headers=third_headers)).status_code == 403

    # Bob (unrelated patient) attempts access with Alice's patientId -> 403
    bob_headers = auth(consent_setup["patient_b_tok"])
    assert (await client.get(f"/api/v1/laboratory/orders?patient_id={pid}", headers=bob_headers)).status_code == 403
    assert (await client.get(f"/api/v1/pharmacy/prescriptions?patient_id={pid}", headers=bob_headers)).status_code == 403
    assert (await client.get(f"/api/v1/medical-records?patient_id={pid}", headers=bob_headers)).status_code == 403


async def test_11_consent_token_contains_zero_phi_and_is_recipient_bound(client, consent_setup):
    c_res = await client.post(
        "/api/v1/consent",
        json={"recipientDoctorId": consent_setup["doc_ext_id"], "consentType": "LAB_REPORT", "durationDays": 10},
        headers=auth(consent_setup["patient_a_tok"]),
    )
    token = c_res.json()["data"]["verificationToken"]
    settings = get_settings()
    decoded = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])

    assert decoded["type"] == "consent_access"
    assert set(decoded.keys()) == {"sub", "patient_id", "recipient_id", "scope", "type", "iat", "exp"}
    serialized = str(decoded)
    for sensitive_term in ("Alice", "hyperlipidemia", "Atorvastatin", "185", "Lipid"):
        assert sensitive_term not in serialized

    # Dr. Third cannot verify a token issued to Dr. External -> 403
    wrong_doc_res = await client.post(
        "/api/v1/consent/verify-token",
        json={"token": token},
        headers=auth(consent_setup["doc_third_tok"]),
    )
    assert wrong_doc_res.status_code == 403

    # Dr. External CAN verify the token -> 200
    right_doc_res = await client.post(
        "/api/v1/consent/verify-token",
        json={"token": token},
        headers=auth(consent_setup["doc_ext_tok"]),
    )
    assert right_doc_res.status_code == 200


# ============================================================================
# TEST 12, 13, 14: Consent Audit Trail
# ============================================================================

async def test_12_consent_creation_generates_audit_record(client, consent_setup):
    c_res = await client.post(
        "/api/v1/consent",
        json={"recipientDoctorId": consent_setup["doc_ext_id"], "consentType": "LAB_REPORT", "durationDays": 15},
        headers=auth(consent_setup["patient_a_tok"]),
    )
    assert c_res.status_code == 201
    cid = c_res.json()["data"]["id"]

    async with SessionLocal() as s:
        logs = (
            await s.execute(select(AuditLog).where(AuditLog.entity_id == cid))
        ).scalars().all()
        actions = {l.action for l in logs}
        assert "CONSENT_CREATED" in actions
        assert "CONSENT_GRANTED" in actions
        for l in logs:
            meta_str = str(l.log_metadata or {})
            assert "hyperlipidemia" not in meta_str
            assert "185" not in meta_str


async def test_13_consent_revocation_generates_audit_record(client, consent_setup):
    c_res = await client.post(
        "/api/v1/consent",
        json={"recipientDoctorId": consent_setup["doc_ext_id"], "consentType": "LAB_REPORT", "durationDays": 15},
        headers=auth(consent_setup["patient_a_tok"]),
    )
    cid = c_res.json()["data"]["id"]
    rev_res = await client.post(f"/api/v1/consent/{cid}/revoke", headers=auth(consent_setup["patient_a_tok"]))
    assert rev_res.status_code == 200

    async with SessionLocal() as s:
        rev_logs = (
            await s.execute(
                select(AuditLog).where(
                    AuditLog.entity_id == cid,
                    AuditLog.action == "CONSENT_REVOKED",
                )
            )
        ).scalars().all()
        assert len(rev_logs) == 1
        # Clinical record and audit trail preserved
        assert await s.get(MedicalRecord, uuid.UUID(consent_setup["lab_mr_id"])) is not None


async def test_14_authorized_access_generates_audit_record(client, consent_setup):
    c_res = await client.post(
        "/api/v1/consent",
        json={"recipientDoctorId": consent_setup["doc_ext_id"], "consentType": "LAB_REPORT", "durationDays": 15},
        headers=auth(consent_setup["patient_a_tok"]),
    )
    assert c_res.status_code == 201

    ext_headers = auth(consent_setup["doc_ext_tok"])
    r_order = await client.get(f"/api/v1/laboratory/orders/{consent_setup['lab_order_id']}", headers=ext_headers)
    assert r_order.status_code == 200

    async with SessionLocal() as s:
        acc_logs = (
            await s.execute(select(AuditLog).where(AuditLog.action == "CONSENT_ACCESSED"))
        ).scalars().all()
        assert len(acc_logs) >= 1
        for l in acc_logs:
            meta_str = str(l.log_metadata or {})
            assert "hyperlipidemia" not in meta_str
            assert "185" not in meta_str


# ============================================================================
# TEST 15 & 16: Idempotency & Direct Doctor-Patient Relationship Regression
# ============================================================================

async def test_15_repeated_grant_and_revoke_are_idempotent(client, consent_setup):
    payload = {"recipientDoctorId": consent_setup["doc_ext_id"], "consentType": "PRESCRIPTION", "durationDays": 30}
    r1 = await client.post("/api/v1/consent", json=payload, headers=auth(consent_setup["patient_a_tok"]))
    r2 = await client.post("/api/v1/consent", json=payload, headers=auth(consent_setup["patient_a_tok"]))
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["data"]["id"] == r2.json()["data"]["id"]

    cid = r1.json()["data"]["id"]
    async with SessionLocal() as s:
        c_rows = (
            await s.execute(
                select(Consent).where(
                    Consent.patient_id == uuid.UUID(consent_setup["patient_a_id"]),
                    Consent.consent_type == "PRESCRIPTION",
                )
            )
        ).scalars().all()
        assert len(c_rows) == 1

        notifs = (await s.execute(select(Notification).where(Notification.title == "Medical Access Consent Granted"))).scalars().all()
        assert len(notifs) == 1

    # Repeated revocation does not fail or double-log
    rev1 = await client.post(f"/api/v1/consent/{cid}/revoke", headers=auth(consent_setup["patient_a_tok"]))
    rev2 = await client.post(f"/api/v1/consent/{cid}/revoke", headers=auth(consent_setup["patient_a_tok"]))
    assert rev1.status_code == 200
    assert rev2.status_code == 200
    assert rev1.json()["data"]["revokedAt"] == rev2.json()["data"]["revokedAt"]

    async with SessionLocal() as s:
        rev_logs = (await s.execute(select(AuditLog).where(AuditLog.action == "CONSENT_REVOKED"))).scalars().all()
        assert len(rev_logs) == 1


async def test_16_direct_doctor_relationship_works_without_consent(client, consent_setup):
    pri_headers = auth(consent_setup["doc_primary_tok"])
    pid = consent_setup["patient_a_id"]

    # Dr. Primary has an appointment with Alice and needs zero consent records
    assert (await client.get(f"/api/v1/laboratory/orders?patient_id={pid}", headers=pri_headers)).status_code == 200
    assert (await client.get(f"/api/v1/pharmacy/prescriptions?patient_id={pid}", headers=pri_headers)).status_code == 200
    assert (await client.get(f"/api/v1/medical-records?patient_id={pid}", headers=pri_headers)).status_code == 200
    assert (await client.get(f"/api/v1/analytics/patient/{pid}/timeline", headers=pri_headers)).status_code == 200
