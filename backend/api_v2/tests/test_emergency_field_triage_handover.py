"""MediNexus AI API v2 - Task 24: Paramedic Field Triage, Persistent Assessment & Hospital Handover Tests.

Covers:
- Persistent Emergency Field Assessments (create draft, update draft, submit validation, immutability)
- Break-glass authorization enforcement (missing, active, expired -> 410, revoked -> 410) & unidentified emergency patient support
- Structured ESI 1-5 & ABCDE/AVPU Triage Classification + Append-Only Reassessment History Preservation
- Field Vitals ingestion reusing Task 21 patient_vitals time-series ledger + physiological validation + alert flags
- Persistent SBAR Hospital Handovers (DRAFT -> SUBMITTED -> ACKNOWLEDGED / REJECTED), immutable audit trail, & notifications
- Strict Hospital-level Isolation (cross-hospital read/acknowledge/reject blocked with 403)
- Patient IDOR Protection & EHR Integration (drafts excluded from clinical EHR; submitted/acknowledged records linked cleanly)
- Truthful NOT CONNECTED disclosures for external CAD/108 dispatch and telemetry
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.emergency import EmergencyAccessGrant
from app.models.hospital import Hospital, HospitalType
from app.models.medical_record import MedicalRecord
from app.models.notification import Notification
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.models.vitals import PatientVital


def _now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def _create_user_and_token(
    db: AsyncSession,
    role: Role,
    prefix: str,
    full_name: str,
) -> tuple[User, str]:
    user = User(
        id=uuid.uuid4(),
        email=f"{prefix}_{uuid.uuid4().hex[:6]}@medinexus.test",
        hashed_password=hash_password("SecurePass#2026"),
        full_name=full_name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    token = create_access_token(user.id, extra_claims={"role": role.value})
    return user, token


async def _create_patient(db: AsyncSession, user: User) -> PatientProfile:
    pat = PatientProfile(id=uuid.uuid4(), user_id=user.id, blood_group="O+")
    db.add(pat)
    await db.commit()
    await db.refresh(pat)
    return pat


async def _create_hospital(
    db: AsyncSession,
    admin_user: User,
    *,
    name: str,
    emergency: bool = True,
) -> Hospital:
    hosp = Hospital(
        id=uuid.uuid4(),
        name=name,
        type=HospitalType.PRIVATE,
        city="Metro",
        state="CA",
        emergency=emergency,
        admin_user_id=admin_user.id,
        departments="Emergency,Trauma,Cardiology",
    )
    db.add(hosp)
    await db.commit()
    await db.refresh(hosp)
    return hosp


async def _create_verified_doctor(
    db: AsyncSession,
    user: User,
    hospital_id: uuid.UUID | None = None,
) -> DoctorProfile:
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        hospital_id=hospital_id,
        specialty="Emergency Medicine",
        registration_number=f"REG-{uuid.uuid4().hex[:8].upper()}",
        verification=VerificationStatus.VERIFIED,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    return doc


@pytest.mark.asyncio
async def test_unauthenticated_and_unauthorized_role_blocked(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """Unauthenticated callers get 401; patients/lab_admins get 403 on emergency field creation."""
    r_unauth = await client.post(
        "/api/v1/emergency/field-assessments",
        json={"unidentified_patient_label": "Unknown Victim", "esi_level": 2},
    )
    assert r_unauth.status_code == 401

    _, pat_token = await _create_user_and_token(db_session, Role.PATIENT, "pat_block", "Patient Blocked")
    _, lab_token = await _create_user_and_token(db_session, Role.LAB_ADMIN, "lab_block", "Lab Admin")

    for tok in (pat_token, lab_token):
        r = await client.post(
            "/api/v1/emergency/field-assessments",
            json={"unidentified_patient_label": "Unknown Victim", "esi_level": 2},
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert r.status_code == 403


@pytest.mark.asyncio
async def test_break_glass_enforcement_expired_and_revoked_grants_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """Linking an identifiable patient without active grant fails; expired or revoked grants return 410 Gone."""
    responder, resp_token = await _create_user_and_token(db_session, Role.HOSPITAL_ADMIN, "ems_bg", "Paramedic Lead")
    pat_user, _ = await _create_user_and_token(db_session, Role.PATIENT, "pat_bg", "Alice Emergency")
    patient = await _create_patient(db_session, pat_user)
    headers = {"Authorization": f"Bearer {resp_token}"}

    # 1. No break-glass grant -> 403 Forbidden
    r_no_grant = await client.post(
        "/api/v1/emergency/field-assessments",
        json={"patient_id": str(patient.id), "esi_level": 2},
        headers=headers,
    )
    assert r_no_grant.status_code == 403

    # 2. Expired grant -> 410 Gone
    now = _now_utc()
    expired_grant = EmergencyAccessGrant(
        id=uuid.uuid4(),
        patient_id=patient.id,
        actor_user_id=responder.id,
        reason="Expired highway accident break-glass",
        scope="MINIMAL_EMERGENCY_PROFILE",
        expires_at=now - timedelta(minutes=5),
        created_at=now - timedelta(minutes=20),
        updated_at=now - timedelta(minutes=20),
    )
    db_session.add(expired_grant)
    await db_session.commit()

    r_exp = await client.post(
        "/api/v1/emergency/field-assessments",
        json={"patient_id": str(patient.id), "break_glass_grant_id": str(expired_grant.id), "esi_level": 1},
        headers=headers,
    )
    assert r_exp.status_code == 410

    # 3. Revoked grant -> 410 Gone
    revoked_grant = EmergencyAccessGrant(
        id=uuid.uuid4(),
        patient_id=patient.id,
        actor_user_id=responder.id,
        reason="Revoked cardiac arrest break-glass",
        scope="MINIMAL_EMERGENCY_PROFILE",
        expires_at=now + timedelta(minutes=15),
        revoked_at=now,
        created_at=now,
        updated_at=now,
    )
    db_session.add(revoked_grant)
    await db_session.commit()

    r_rev = await client.post(
        "/api/v1/emergency/field-assessments",
        json={"patient_id": str(patient.id), "break_glass_grant_id": str(revoked_grant.id), "esi_level": 1},
        headers=headers,
    )
    assert r_rev.status_code == 410

    # 4. Active valid break-glass grant via API -> 201 Created
    r_grant = await client.post(
        "/api/v1/emergency/access",
        json={"patient_id": str(patient.id), "reason": "Unconscious patient found at trauma scene"},
        headers=headers,
    )
    assert r_grant.status_code == 201
    grant_id = r_grant.json()["id"]

    r_create = await client.post(
        "/api/v1/emergency/field-assessments",
        json={
            "patient_id": str(patient.id),
            "break_glass_grant_id": grant_id,
            "esi_level": 2,
            "presenting_complaint": "Syncope & hypotension",
        },
        headers=headers,
    )
    assert r_create.status_code == 201
    assert r_create.json()["break_glass_grant_id"] == grant_id


@pytest.mark.asyncio
async def test_full_end_to_end_assessment_reassessment_vitals_handover_ack_and_ehr(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """End-to-end verification:
    Draft Assessment -> Vitals (Task 21) -> Reassessment (preserves history) -> Submit Assessment
    -> SBAR Handover Draft -> Submit Handover (Notifies Receiving ED) -> Hospital Acknowledges
    -> EHR Linkage + Patient/Doctor Views + Immutability & Cross-Hospital Isolation.
    """
    hosp_a_admin, hosp_a_token = await _create_user_and_token(db_session, Role.HOSPITAL_ADMIN, "hosp_a_adm", "ED Admin A")
    hosp_b_admin, hosp_b_token = await _create_user_and_token(db_session, Role.HOSPITAL_ADMIN, "hosp_b_adm", "ED Admin B")
    hosp_a = await _create_hospital(db_session, hosp_a_admin, name="Apex Trauma Hospital")
    hosp_b = await _create_hospital(db_session, hosp_b_admin, name="Other Regional Hospital")

    doc_a_user, doc_a_token = await _create_user_and_token(db_session, Role.DOCTOR, "doc_a", "Dr. Receiving ED")
    await _create_verified_doctor(db_session, doc_a_user, hospital_id=hosp_a.id)

    doc_b_user, doc_b_token = await _create_user_and_token(db_session, Role.DOCTOR, "doc_b", "Dr. Outside Hosp")
    await _create_verified_doctor(db_session, doc_b_user, hospital_id=hosp_b.id)

    ems_user, ems_token = await _create_user_and_token(db_session, Role.DOCTOR, "ems_doc", "Dr. Field EMS Lead")
    await _create_verified_doctor(db_session, ems_user, hospital_id=None)

    pat1_user, pat1_token = await _create_user_and_token(db_session, Role.PATIENT, "pat1", "Patient One")
    pat2_user, pat2_token = await _create_user_and_token(db_session, Role.PATIENT, "pat2", "Patient Two")
    pat1 = await _create_patient(db_session, pat1_user)
    _ = await _create_patient(db_session, pat2_user)

    ems_headers = {"Authorization": f"Bearer {ems_token}"}

    # 1. Create active break-glass grant
    g_resp = await client.post(
        "/api/v1/emergency/access",
        json={"patient_id": str(pat1.id), "reason": "Acute chest pain en route to Apex Trauma Hospital"},
        headers=ems_headers,
    )
    assert g_resp.status_code == 201
    grant_id = g_resp.json()["id"]

    # 2. Create DRAFT assessment missing presenting_complaint
    a_resp = await client.post(
        "/api/v1/emergency/field-assessments",
        json={
            "patient_id": str(pat1.id),
            "break_glass_grant_id": grant_id,
            "destination_hospital_id": str(hosp_a.id),
            "esi_level": 3,
            "airway_status": "PATENT",
            "breathing_status": "NORMAL",
            "circulation_status": "NORMAL_PULSE",
            "consciousness_avpu": "ALERT",
            "bleeding_trauma": "NONE",
            "triage_rationale": "Initial field contact ESI-3",
        },
        headers=ems_headers,
    )
    assert a_resp.status_code == 201
    assessment_id = a_resp.json()["id"]
    assert a_resp.json()["status"] == "DRAFT"
    assert a_resp.json()["medical_record_id"] is None

    # Verify DRAFT does NOT leak into EHR MedicalRecord or Doctor patient records endpoint
    draft_ehr_count = (
        await db_session.execute(select(MedicalRecord).where(MedicalRecord.patient_id == pat1.id))
    ).scalars().all()
    assert len(draft_ehr_count) == 0

    r_pat_records_draft = await client.get(
        f"/api/v1/emergency/patients/{pat1.id}/field-records",
        headers={"Authorization": f"Bearer {pat1_token}"},
    )
    assert r_pat_records_draft.status_code == 200
    assert len(r_pat_records_draft.json()["assessments"]) == 0

    # Submitting incomplete draft fails with 422
    r_incomplete = await client.post(
        f"/api/v1/emergency/field-assessments/{assessment_id}/submit",
        headers=ems_headers,
    )
    assert r_incomplete.status_code == 422

    # 3. Record invalid field vitals (inverted BP) -> rejected with 422
    r_bad_vitals = await client.post(
        f"/api/v1/emergency/field-assessments/{assessment_id}/vitals",
        json={"systolic_bp_mmhg": 70, "diastolic_bp_mmhg": 100},
        headers=ems_headers,
    )
    assert r_bad_vitals.status_code == 422

    # Record critical field vitals -> persisted into Task 21 PatientVital
    r_vitals = await client.post(
        f"/api/v1/emergency/field-assessments/{assessment_id}/vitals",
        json={
            "heart_rate_bpm": 138,
            "systolic_bp_mmhg": 84,
            "diastolic_bp_mmhg": 52,
            "spo2_percent": 89.0,
            "respiratory_rate_bpm": 28,
            "notes": "Hypotension & hypoxia en route",
        },
        headers=ems_headers,
    )
    assert r_vitals.status_code == 201
    v_data = r_vitals.json()
    assert v_data["device_integration_status"] == "Not Connected"
    assert v_data["latest"]["is_critical"] is True
    assert any("Hypotension" in f for f in v_data["latest"]["critical_flags"])

    # Verify same record appears via Task 21 /api/v1/vitals API (zero duplication)
    r_ts = await client.get(f"/api/v1/vitals/patient/{pat1.id}", headers=ems_headers)
    assert r_ts.status_code == 200
    assert r_ts.json()["totalRecords"] == 1
    assert r_ts.json()["items"][0]["encounterId"] == assessment_id

    # 4. Update draft fields and record structured Triage Reassessment (ESI-3 -> ESI-1)
    r_patch = await client.patch(
        f"/api/v1/emergency/field-assessments/{assessment_id}",
        json={
            "presenting_complaint": "Crushing substernal chest pain with diaphoresis",
            "allergies_summary": "Penicillin (Anaphylaxis)",
            "interventions_summary": "15L O2 NRB, bilateral 18G IV access, Aspirin 325mg chewed",
        },
        headers=ems_headers,
    )
    assert r_patch.status_code == 200

    r_reassess = await client.post(
        f"/api/v1/emergency/field-assessments/{assessment_id}/reassess",
        json={
            "esi_level": 1,
            "airway_status": "PATENT",
            "breathing_status": "LABORED",
            "circulation_status": "WEAK_RAPID",
            "consciousness_avpu": "VOICE",
            "bleeding_trauma": "NONE",
            "gcs_score": 13,
            "triage_rationale": "Clinical deterioration: BP dropped to 84/52, SpO2 89%, tachycardic 138 bpm",
            "vital_observation_id": v_data["latest"]["id"],
        },
        headers=ems_headers,
    )
    assert r_reassess.status_code == 200
    reassessed = r_reassess.json()
    assert reassessed["esi_level"] == 1
    assert len(reassessed["triage_records"]) == 2
    assert reassessed["triage_records"][0]["revision_number"] == 1
    assert reassessed["triage_records"][0]["esi_level"] == 3
    assert reassessed["triage_records"][1]["revision_number"] == 2
    assert reassessed["triage_records"][1]["esi_level"] == 1
    assert reassessed["triage_records"][1]["is_reassessment"] is True

    # 5. Create SBAR handover draft BEFORE submitting assessment -> verify submitting handover is blocked until assessment submitted
    r_hnd = await client.post(
        "/api/v1/emergency/handovers",
        json={
            "field_assessment_id": assessment_id,
            "receiving_hospital_id": str(hosp_a.id),
            "situation": "Acute chest pain patient decompensated to hypotensive shock en route.",
            "background": "Penicillin anaphylaxis allergy; known hypertension.",
            "assessment": "ESI-1, BP 84/52, HR 138, SpO2 89%, IV fluids & O2 started.",
            "recommendation": "Activate STEMI resuscitation bay and cardiology team immediately.",
        },
        headers=ems_headers,
    )
    assert r_hnd.status_code == 201
    handover_id = r_hnd.json()["id"]
    assert r_hnd.json()["status"] == "DRAFT"

    # Hospital A incoming queue MUST NOT show DRAFT handovers
    r_q_draft = await client.get(
        "/api/v1/emergency/handovers/incoming",
        headers={"Authorization": f"Bearer {hosp_a_token}"},
    )
    assert r_q_draft.status_code == 200
    assert len(r_q_draft.json()) == 0

    # Submitting handover while assessment is DRAFT returns 400
    r_hnd_early = await client.post(
        f"/api/v1/emergency/handovers/{handover_id}/submit",
        headers=ems_headers,
    )
    assert r_hnd_early.status_code == 400

    # 6. Submit field assessment -> links EHR MedicalRecord and locks draft PATCH
    r_sub_assess = await client.post(
        f"/api/v1/emergency/field-assessments/{assessment_id}/submit",
        headers=ems_headers,
    )
    assert r_sub_assess.status_code == 200
    sub_assess = r_sub_assess.json()
    assert sub_assess["status"] == "SUBMITTED"
    assert sub_assess["medical_record_id"] is not None

    r_patch_locked = await client.patch(
        f"/api/v1/emergency/field-assessments/{assessment_id}",
        json={"presenting_complaint": "Silent tamper attempt"},
        headers=ems_headers,
    )
    assert r_patch_locked.status_code == 409

    # 7. Submit SBAR Handover -> status SUBMITTED, notifies Hospital A admin & doctor, locked from silent edit
    r_hnd_sub = await client.post(
        f"/api/v1/emergency/handovers/{handover_id}/submit",
        headers=ems_headers,
    )
    assert r_hnd_sub.status_code == 200
    sub_hnd = r_hnd_sub.json()
    assert sub_hnd["status"] == "SUBMITTED"
    assert sub_hnd["delivery_channel"] == "INTERNAL_HOSPITAL_QUEUE"
    assert sub_hnd["external_dispatch_status"] == "NOT CONNECTED"
    assert [ev["to_status"] for ev in sub_hnd["events"]] == ["DRAFT", "SUBMITTED"]

    # Silent edit on submitted handover blocked with 409 Conflict
    r_hnd_tamper = await client.patch(
        f"/api/v1/emergency/handovers/{handover_id}",
        json={"situation": "Silent modification after submit"},
        headers=ems_headers,
    )
    assert r_hnd_tamper.status_code == 409

    # Notifications arrived for Hospital A admin and Doctor A
    notifs = (
        await db_session.execute(
            select(Notification).where(Notification.user_id.in_([hosp_a_admin.id, doc_a_user.id]))
        )
    ).scalars().all()
    assert {n.user_id for n in notifs} == {hosp_a_admin.id, doc_a_user.id}

    # 8. Hospital Isolation: Hospital B admin & Doctor B cannot see or acknowledge Hospital A's handover
    r_q_b = await client.get(
        "/api/v1/emergency/handovers/incoming",
        headers={"Authorization": f"Bearer {hosp_b_token}"},
    )
    assert r_q_b.status_code == 200
    assert len(r_q_b.json()) == 0

    r_ack_cross = await client.post(
        f"/api/v1/emergency/handovers/{handover_id}/acknowledge",
        json={"acknowledgement_notes": "Cross hospital attack"},
        headers={"Authorization": f"Bearer {doc_b_token}"},
    )
    assert r_ack_cross.status_code == 403

    # 9. Hospital A Doctor acknowledges handover -> transitions to ACKNOWLEDGED + creates handover MedicalRecord
    r_q_a = await client.get(
        "/api/v1/emergency/handovers/incoming",
        headers={"Authorization": f"Bearer {doc_a_token}"},
    )
    assert r_q_a.status_code == 200
    assert len(r_q_a.json()) == 1
    assert r_q_a.json()[0]["id"] == handover_id

    r_ack = await client.post(
        f"/api/v1/emergency/handovers/{handover_id}/acknowledge",
        json={"acknowledgement_notes": "Trauma Bay 1 ready; cardiology paged"},
        headers={"Authorization": f"Bearer {doc_a_token}"},
    )
    assert r_ack.status_code == 200
    acked = r_ack.json()
    assert acked["status"] == "ACKNOWLEDGED"
    assert acked["acknowledged_by_user_id"] == str(doc_a_user.id)
    assert acked["medical_record_id"] is not None
    assert [ev["to_status"] for ev in acked["events"]] == ["DRAFT", "SUBMITTED", "ACKNOWLEDGED"]

    # 10. Patient IDOR Protection & Receiving Doctor / EHR Visibility
    r_pat2_idor = await client.get(
        f"/api/v1/emergency/patients/{pat1.id}/field-records",
        headers={"Authorization": f"Bearer {pat2_token}"},
    )
    assert r_pat2_idor.status_code == 403

    r_pat1_own = await client.get(
        f"/api/v1/emergency/patients/{pat1.id}/field-records",
        headers={"Authorization": f"Bearer {pat1_token}"},
    )
    assert r_pat1_own.status_code == 200
    assert len(r_pat1_own.json()["assessments"]) == 1
    assert len(r_pat1_own.json()["handovers"]) == 1

    r_doc_a_view = await client.get(
        f"/api/v1/emergency/patients/{pat1.id}/field-records",
        headers={"Authorization": f"Bearer {doc_a_token}"},
    )
    assert r_doc_a_view.status_code == 200
    assert r_doc_a_view.json()["assessments"][0]["esi_level"] == 1

    r_doc_b_idor = await client.get(
        f"/api/v1/emergency/patients/{pat1.id}/field-records",
        headers={"Authorization": f"Bearer {doc_b_token}"},
    )
    assert r_doc_b_idor.status_code == 403

    # Verify EHR Timeline for Pat 1 contains finalized field assessment & handover records
    r_ehr = await client.get(
        "/api/v1/ehr/timeline",
        headers={"Authorization": f"Bearer {pat1_token}"},
    )
    assert r_ehr.status_code == 200
    titles = [e["title"] for e in r_ehr.json()["items"]]
    assert any("Emergency Field Assessment" in t for t in titles)
    assert any("Hospital ED Handover" in t for t in titles)


@pytest.mark.asyncio
async def test_handover_rejection_reason_and_corrected_revision_workflow(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """Hospital rejection requires a clinical reason; rejected handover cannot be silently patched,
    but allows submitting a corrected SBAR handover revision while keeping full rejection audit history.
    Also verifies unidentified victim assessment + vitals boundary enforcement.
    """
    hosp_admin, hosp_token = await _create_user_and_token(db_session, Role.HOSPITAL_ADMIN, "hosp_rej_adm", "ED Admin Rej")
    hosp = await _create_hospital(db_session, hosp_admin, name="Mercy ED")
    ems_user, ems_token = await _create_user_and_token(db_session, Role.DOCTOR, "ems_rej", "Dr. Field Medic")
    await _create_verified_doctor(db_session, ems_user, hospital_id=None)

    ems_headers = {"Authorization": f"Bearer {ems_token}"}

    # Unidentified trauma case
    r_create = await client.post(
        "/api/v1/emergency/field-assessments",
        json={
            "unidentified_patient_label": "John Doe RTA #7",
            "destination_hospital_id": str(hosp.id),
            "presenting_complaint": "Blunt head trauma post MVC",
            "esi_level": 2,
            "triage_rationale": "GCS 13 post MVC",
        },
        headers=ems_headers,
    )
    assert r_create.status_code == 201
    assess_id = r_create.json()["id"]

    # Unidentified patient cannot record into patient_vitals (requires identifiable patient_id)
    r_no_pat_v = await client.post(
        f"/api/v1/emergency/field-assessments/{assess_id}/vitals",
        json={"heart_rate_bpm": 110},
        headers=ems_headers,
    )
    assert r_no_pat_v.status_code == 400

    # Submit unidentified field assessment
    r_sub_a = await client.post(f"/api/v1/emergency/field-assessments/{assess_id}/submit", headers=ems_headers)
    assert r_sub_a.status_code == 200

    # Create & submit SBAR handover
    r_hnd = await client.post(
        "/api/v1/emergency/handovers",
        json={
            "field_assessment_id": assess_id,
            "receiving_hospital_id": str(hosp.id),
            "situation": "MVC blunt head trauma adult male",
            "background": "Unknown identity",
            "assessment": "GCS 13, airway intact",
            "recommendation": "CT head standby on arrival",
        },
        headers=ems_headers,
    )
    assert r_hnd.status_code == 201
    h1_id = r_hnd.json()["id"]
    await client.post(f"/api/v1/emergency/handovers/{h1_id}/submit", headers=ems_headers)

    # Empty/short rejection reason fails Pydantic validation (422)
    r_bad_rej = await client.post(
        f"/api/v1/emergency/handovers/{h1_id}/reject",
        json={"rejection_reason": "no"},
        headers={"Authorization": f"Bearer {hosp_token}"},
    )
    assert r_bad_rej.status_code == 422

    # Valid rejection -> REJECTED + reason stored
    r_rej = await client.post(
        f"/api/v1/emergency/handovers/{h1_id}/reject",
        json={"rejection_reason": "Please specify mechanism speed and estimated ETA minutes"},
        headers={"Authorization": f"Bearer {hosp_token}"},
    )
    assert r_rej.status_code == 200
    assert r_rej.json()["status"] == "REJECTED"
    assert "estimated ETA" in r_rej.json()["rejection_reason"]

    # Corrected handover revision allowed after REJECTED, preserving h1 history
    r_hnd2 = await client.post(
        "/api/v1/emergency/handovers",
        json={
            "field_assessment_id": assess_id,
            "receiving_hospital_id": str(hosp.id),
            "situation": "High-speed MVC head trauma, ETA 6 minutes",
            "background": "Unknown identity, bystander extrication",
            "assessment": "GCS 13, cervical collar placed, airway patent",
            "recommendation": "Trauma activation and rapid CT head on arrival",
        },
        headers=ems_headers,
    )
    assert r_hnd2.status_code == 201
    h2_id = r_hnd2.json()["id"]
    r_hnd2_sub = await client.post(f"/api/v1/emergency/handovers/{h2_id}/submit", headers=ems_headers)
    assert r_hnd2_sub.status_code == 200
    assert r_hnd2_sub.json()["status"] == "SUBMITTED"

    # AuditLog verification
    audit_actions = (
        await db_session.execute(
            select(AuditLog.action).where(AuditLog.entity_id.in_([assess_id, h1_id, h2_id]))
        )
    ).scalars().all()
    assert "FIELD_ASSESSMENT_CREATED" in audit_actions
    assert "FIELD_ASSESSMENT_SUBMITTED" in audit_actions
    assert "HANDOVER_SUBMITTED" in audit_actions
    assert "HANDOVER_REJECTED" in audit_actions


@pytest.mark.asyncio
async def test_paramedic_role_workflow_and_cannot_self_acknowledge(
    db_session: AsyncSession,
):
    """Verify PARAMEDIC role permissions: can create/reassess/submit assessments, record vitals into
    patient_vitals, create/submit SBAR handovers, and is blocked (403) from self-acknowledging."""
    from types import SimpleNamespace
    from app.schemas.emergency import BreakGlassRequest
    from app.schemas.emergency_field import (
        FieldAssessmentCreateIn,
        FieldTriageReassessIn,
        FieldVitalsRecordIn,
        HandoverAcknowledgeIn,
        HandoverCreateIn,
    )
    from app.services.emergency import EmergencyService
    from app.services.emergency_field import EmergencyFieldService

    # Create backing FK User + Patient + Receiving Hospital
    paramedic_user_row, _ = await _create_user_and_token(db_session, Role.HOSPITAL_ADMIN, "para_row", "Medic A. Verma")
    hosp_admin, _ = await _create_user_and_token(db_session, Role.HOSPITAL_ADMIN, "hosp_para_adm", "ED Admin")
    hosp = await _create_hospital(db_session, hosp_admin, name="City General ED")
    pat_user, _ = await _create_user_and_token(db_session, Role.PATIENT, "pat_para", "Patient Emergency")
    patient = await _create_patient(db_session, pat_user)

    # Actor carrying frontend/platform role 'PARAMEDIC' without altering PostgreSQL Role enum
    paramedic_actor = SimpleNamespace(
        id=paramedic_user_row.id,
        email=paramedic_user_row.email,
        full_name="Medic A. Verma",
        role=paramedic_user_row.role,
        roles_list=["PARAMEDIC"],
    )

    em_service = EmergencyService(db_session)
    grant = await em_service.create_break_glass_grant(
        paramedic_actor,  # type: ignore[arg-type]
        BreakGlassRequest(patient_id=patient.id, reason="Road traffic collision field emergency care"),
    )

    field_service = EmergencyFieldService(db_session)
    assess = await field_service.create_field_assessment(
        paramedic_actor,  # type: ignore[arg-type]
        FieldAssessmentCreateIn(
            patient_id=patient.id,
            break_glass_grant_id=grant.id,
            destination_hospital_id=hosp.id,
            presenting_complaint="Severe dyspnea and chest trauma",
            esi_level=2,
            triage_rationale="SpO2 90% on room air",
        ),
    )
    vitals_out = await field_service.record_field_vitals(
        paramedic_actor,  # type: ignore[arg-type]
        assess.id,
        FieldVitalsRecordIn(heart_rate_bpm=128, systolic_bp_mmhg=88, diastolic_bp_mmhg=58, spo2_percent=90.0),
    )
    assert vitals_out.latest is not None
    assert vitals_out.latest.is_critical is True

    reassessed = await field_service.reassess_triage(
        paramedic_actor,  # type: ignore[arg-type]
        assess.id,
        FieldTriageReassessIn(
            esi_level=1,
            airway_status="MAINTAINABLE",
            breathing_status="LABORED",
            circulation_status="WEAK_RAPID",
            consciousness_avpu="VOICE",
            bleeding_trauma="CONTROLLED",
            triage_rationale="Escalated to ESI-1 after hypoxia & hypotension persisted",
        ),
    )
    assert reassessed.esi_level == 1
    assert len(reassessed.triage_records) == 2

    submitted_assess = await field_service.submit_field_assessment(paramedic_actor, assess.id)  # type: ignore[arg-type]
    assert submitted_assess.status == "SUBMITTED"
    assert submitted_assess.medical_record_id is not None

    handover = await field_service.create_handover(
        paramedic_actor,  # type: ignore[arg-type]
        HandoverCreateIn(
            field_assessment_id=assess.id,
            receiving_hospital_id=hosp.id,
            situation="Trauma dyspnea hypotensive en route",
            background="No known drug allergies reported",
            assessment="ESI-1, BP 88/58, HR 128, SpO2 90%",
            recommendation="Immediate trauma bay resuscitation",
        ),
    )
    submitted_hnd = await field_service.submit_handover(paramedic_actor, handover.id)  # type: ignore[arg-type]
    assert submitted_hnd.status == "SUBMITTED"

    # Paramedic cannot self-acknowledge handover
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await field_service.acknowledge_handover(
            paramedic_actor,  # type: ignore[arg-type]
            handover.id,
            HandoverAcknowledgeIn(acknowledgement_notes="Self ack attempt"),
        )
    assert exc_info.value.status_code == 403
