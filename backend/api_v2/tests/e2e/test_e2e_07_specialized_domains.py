"""MediNexus AI API v2 - E2E Integration Suite 07: Specialized Domains.

Validates:
- Notifications: Multi-channel delivery, unread count tracking, mark-read, read-all, preferences
- Insurance & Claims: Provider discovery, policy listing, claim creation, submission lifecycle, terminal state protection
- Emergency & Critical Care: Break-glass emergency access request, audited patient profile access, grant revocation
- Telemedicine: Provider status check, appointment-linked session lifecycle, waiting room/join, clinical consultation notes
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.doctor import DoctorProfile
from app.models.insurance import InsurancePolicy, InsuranceProvider
from app.models.notification import Notification
from app.models.patient import PatientProfile


@pytest.mark.asyncio
async def test_01_notification_delivery_and_unread_count(
    client: AsyncClient,
    patient_token: str,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """Notification delivery updates patient unread count badge."""
    # Seed notification
    notif = Notification(
        id=uuid.uuid4(),
        user_id=seed_patient["id"],
        type="APPOINTMENT_CONFIRMED",
        title="Consultation Confirmed",
        message="Your consultation with Dr. Williams has been scheduled.",
        channel="IN_APP",
        is_read=False,
    )
    db_session.add(notif)
    await db_session.commit()

    headers = {"Authorization": f"Bearer {patient_token}"}
    count_res = await client.get("/api/v1/notifications/unread-count", headers=headers)
    assert count_res.status_code == 200
    assert count_res.json()["unread_count"] >= 1

    list_res = await client.get("/api/v1/notifications", headers=headers)
    assert list_res.status_code == 200
    assert any(n["id"] == str(notif.id) for n in list_res.json()["items"])


@pytest.mark.asyncio
async def test_02_notification_mark_read_and_read_all(
    client: AsyncClient,
    patient_token: str,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """Patient marks individual notification as read and performs bulk read-all."""
    notif = Notification(
        id=uuid.uuid4(),
        user_id=seed_patient["id"],
        type="INFO",
        title="Test Notification",
        message="System update available.",
        channel="IN_APP",
        is_read=False,
    )
    db_session.add(notif)
    await db_session.commit()

    headers = {"Authorization": f"Bearer {patient_token}"}

    # 1. Mark single notification as read
    read_res = await client.post(f"/api/v1/notifications/{notif.id}/read", headers=headers)
    assert read_res.status_code == 200
    assert read_res.json()["is_read"] is True

    # 2. Mark all as read
    bulk_res = await client.post("/api/v1/notifications/read-all", headers=headers)
    assert bulk_res.status_code == 200
    assert bulk_res.json()["success"] is True


@pytest.mark.asyncio
async def test_03_notification_preferences_management(
    client: AsyncClient,
    patient_token: str,
):
    """Patient retrieves and updates communication delivery preferences."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    pref_res = await client.get("/api/v1/notifications/preferences", headers=headers)
    assert pref_res.status_code == 200
    prefs = pref_res.json()
    assert "in_app_enabled" in prefs
    assert "email_enabled" in prefs

    # Update preferences
    patch_res = await client.patch(
        "/api/v1/notifications/preferences",
        headers=headers,
        json={"email_enabled": False, "sms_enabled": False},
    )
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated["email_enabled"] is False
    assert updated["sms_enabled"] is False


@pytest.mark.asyncio
async def test_04_insurance_provider_and_policy_discovery(
    client: AsyncClient,
    patient_token: str,
    e2e_insurance: tuple[InsuranceProvider, InsurancePolicy],
):
    """Patient browses verified insurance providers and discovers enrolled policies."""
    provider, policy = e2e_insurance
    headers = {"Authorization": f"Bearer {patient_token}"}

    # Providers list
    prov_res = await client.get("/api/v1/insurance/providers", headers=headers)
    assert prov_res.status_code == 200
    providers = prov_res.json()
    assert any(p["id"] == str(provider.id) for p in providers)

    # Policies list
    pol_res = await client.get("/api/v1/insurance/policies", headers=headers)
    assert pol_res.status_code == 200
    assert len(pol_res.json()["items"]) >= 1


@pytest.mark.asyncio
async def test_05_insurance_claim_draft_and_submit_workflow(
    client: AsyncClient,
    patient_token: str,
    e2e_insurance: tuple[InsuranceProvider, InsurancePolicy],
):
    """Patient drafts an insurance reimbursement claim and submits it for adjudication."""
    _, policy = e2e_insurance
    headers = {"Authorization": f"Bearer {patient_token}"}

    # 1. Draft claim
    claim_res = await client.post(
        "/api/v1/insurance/claims",
        headers=headers,
        json={
            "policy_id": str(policy.id),
            "claim_type": "REIMBURSEMENT",
            "service_date": "2026-11-01",
            "amount": "350.00",
            "description": "Outpatient specialist consultation and diagnostic tests",
        },
    )
    assert claim_res.status_code == 201
    claim = claim_res.json()
    assert claim["status"] == "DRAFT"
    claim_id = claim["id"]

    # 2. Submit claim
    submit_res = await client.post(
        f"/api/v1/insurance/claims/{claim_id}/submit",
        headers=headers,
    )
    assert submit_res.status_code == 200
    assert submit_res.json()["status"] in ("SUBMITTED", "PENDING_REVIEW")


@pytest.mark.asyncio
async def test_06_insurance_claim_terminal_protection(
    client: AsyncClient,
    patient_token: str,
    e2e_insurance: tuple[InsuranceProvider, InsurancePolicy],
):
    """Modifying a claim once submitted or in terminal status is rejected."""
    _, policy = e2e_insurance
    headers = {"Authorization": f"Bearer {patient_token}"}

    claim_res = await client.post(
        "/api/v1/insurance/claims",
        headers=headers,
        json={
            "policy_id": str(policy.id),
            "claim_type": "CASHLESS",
            "service_date": "2026-11-02",
            "amount": "500.00",
            "description": "Pre-authorization check",
        },
    )
    claim_id = claim_res.json()["id"]

    # Submit claim
    await client.post(f"/api/v1/insurance/claims/{claim_id}/submit", headers=headers)

    # Attempt mutation of submitted claim
    patch_res = await client.patch(
        f"/api/v1/insurance/claims/{claim_id}",
        headers=headers,
        json={"amount": "999.00"},
    )
    assert patch_res.status_code in (400, 403, 409)


@pytest.mark.asyncio
async def test_07_emergency_break_glass_access_lifecycle(
    client: AsyncClient,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
):
    """Treating clinician requests break-glass emergency access to patient critical profile."""
    headers = {"Authorization": f"Bearer {doctor_token}"}
    access_res = await client.post(
        "/api/v1/emergency/access",
        headers=headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "reason": "Patient presented unresponsive in emergency room; immediate profile access required.",
        },
    )
    assert access_res.status_code == 201
    grant = access_res.json()
    assert grant["patient_id"] == str(e2e_patient_profile.id)
    assert "expires_at" in grant
    grant_id = grant["id"]

    # Retrieve patient emergency profile using active grant
    prof_res = await client.get(
        f"/api/v1/emergency/access/{grant_id}/profile",
        headers=headers,
    )
    assert prof_res.status_code == 200
    data = prof_res.json()
    assert "profile" in data
    assert data["profile"]["blood_group"] == e2e_patient_profile.blood_group


@pytest.mark.asyncio
async def test_08_emergency_break_glass_revocation(
    client: AsyncClient,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    e2e_patient_profile: PatientProfile,
):
    """Emergency break-glass grant can be revoked once the critical encounter concludes."""
    headers = {"Authorization": f"Bearer {doctor_token}"}
    access_res = await client.post(
        "/api/v1/emergency/access",
        headers=headers,
        json={
            "patient_id": str(e2e_patient_profile.id),
            "reason": "Acute anaphylactic episode requiring urgent resuscitation notes access.",
        },
    )
    grant_id = access_res.json()["id"]

    # Revoke grant
    revoke_res = await client.post(
        f"/api/v1/emergency/access/{grant_id}/revoke",
        headers=headers,
    )
    assert revoke_res.status_code == 200


@pytest.mark.asyncio
async def test_09_telemedicine_provider_status_and_session_creation(
    client: AsyncClient,
    doctor_token: str,
    e2e_doctor_profile: DoctorProfile,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """Verify WebRTC media provider configuration and create consultation session for appointment."""
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}

    # 1. Provider status
    status_res = await client.get("/api/v1/telemedicine/provider-status", headers=doc_headers)
    assert status_res.status_code == 200
    p_status = status_res.json()
    assert p_status["provider"] == "WEBRTC"
    assert "ice_servers" in p_status

    # 2. Seed confirmed appointment
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=e2e_doctor_profile.id,
        patient_user_id=seed_patient["id"],
        start_time=now_utc + timedelta(hours=1),
        end_time=now_utc + timedelta(hours=1, minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.TELEMEDICINE.value,
        reason="Virtual follow-up consultation",
    )
    db_session.add(appt)
    await db_session.commit()

    # 3. Create telemedicine session
    session_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers=doc_headers,
        json={"appointment_id": str(appt.id)},
    )
    assert session_res.status_code == 201
    s_data = session_res.json()
    assert s_data["appointment_id"] == str(appt.id)
    assert s_data["status"] in ("CREATED", "SCHEDULED", "WAITING")


@pytest.mark.asyncio
async def test_10_telemedicine_join_and_consultation_notes(
    client: AsyncClient,
    doctor_token: str,
    patient_token: str,
    e2e_doctor_profile: DoctorProfile,
    seed_patient: dict,
    db_session: AsyncSession,
):
    """Patient and Doctor join session, and clinician authors clinical consultation notes."""
    doc_headers = {"Authorization": f"Bearer {doctor_token}"}
    pat_headers = {"Authorization": f"Bearer {patient_token}"}

    # 1. Seed appointment and session
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=e2e_doctor_profile.id,
        patient_user_id=seed_patient["id"],
        start_time=now_utc + timedelta(minutes=5),
        end_time=now_utc + timedelta(minutes=35),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.TELEMEDICINE.value,
        reason="Remote cardiology assessment",
    )
    db_session.add(appt)
    await db_session.commit()

    session_res = await client.post(
        "/api/v1/telemedicine/sessions",
        headers=doc_headers,
        json={"appointment_id": str(appt.id)},
    )
    session_id = session_res.json()["id"]

    # 2. Doctor joins session
    doc_join = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/join",
        headers=doc_headers,
    )
    assert doc_join.status_code == 200
    assert doc_join.json()["authorized"] is True

    # 3. Patient joins session
    pat_join = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/join",
        headers=pat_headers,
    )
    assert pat_join.status_code == 200
    assert pat_join.json()["authorized"] is True

    # 4. Clinician authors clinical note
    note_res = await client.post(
        f"/api/v1/telemedicine/sessions/{session_id}/clinical-note",
        headers=doc_headers,
        json={
            "chief_complaint": "Palpitations during light aerobic exercise",
            "assessment": "Sinus tachycardia, no acute arrhythmia identified.",
            "plan": "Holter monitor study recommended for 48 hours.",
        },
    )
    assert note_res.status_code in (200, 201)
    note_data = note_res.json()
    assert "Palpitations" in note_data.get("chief_complaint", "")
