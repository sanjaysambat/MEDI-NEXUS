"""MediNexus AI API v2 - Patient Consent, Governance & Regulatory Compliance Test Suite.

Comprehensive test suite verifying Step 16:
1. Authentication & RBAC enforcement across all consent endpoints (HTTP 401 / 403)
2. Patient-controlled consent granting with doctor scoping, default & custom validity
3. Anti-IDOR enforcement on retrieval, revocation, and listing (HTTP 404 anti-enumeration)
4. Consent revocation via PATCH and POST with idempotent repeat revocation
5. Consent listing, active-only filtering, scope filtering, and pagination
6. Complete lifecycle history tracking (granted, expired, revoked)
7. Read-only authorization check (`POST /api/v1/consents/check`) hierarchy:
   - Patient Self -> basis: PATIENT_SELF
   - Cross-patient rejection -> basis: FORBIDDEN_CROSS_PATIENT
   - Administrator governance -> basis: ADMIN_GOVERNANCE
   - Clinician direct relationship -> basis: DIRECT_RELATIONSHIP
   - Clinician active consent -> basis: CONSENT_GRANTED
   - No relationship or consent -> basis: NO_RELATIONSHIP_OR_CONSENT
   - Expired or revoked consent rejection
   - Scope mismatch vs wildcard "ALL" evaluation
8. Signed tamper-proof cryptographic consent token creation and verification
9. Regulatory compliance attestation logging (HIPAA, GDPR, ABDM, DISHA)
10. Strict Pydantic schema validation (`extra="forbid"`) preventing mass assignment
11. Immutable audit trail verification across all lifecycle and verification actions
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_consent_token
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.audit import AuditLog
from app.models.consent import Consent
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.schemas.consent import ConsentScope, STANDARD_CONSENT_DISCLAIMER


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


async def _seed_patient_profile(db_session: AsyncSession, user_id: uuid.UUID) -> PatientProfile:
    """Seed patient profile in test database."""
    prof = PatientProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        date_of_birth=datetime(1990, 5, 15).date(),
        gender="FEMALE",
        blood_group="O+",
    )
    db_session.add(prof)
    await db_session.commit()
    await db_session.refresh(prof)
    return prof


async def _seed_doctor_profile(
    db_session: AsyncSession, user_id: uuid.UUID, specialty: str = "Cardiology"
) -> DoctorProfile:
    """Seed doctor profile in test database."""
    prof = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        specialty=specialty,
        qualification="MD, MBBS",
        registration_number=f"DOC-{uuid.uuid4().hex[:8].upper()}",
        verification=VerificationStatus.VERIFIED,
    )
    db_session.add(prof)
    await db_session.commit()
    await db_session.refresh(prof)
    return prof


async def _seed_appointment(
    db_session: AsyncSession,
    patient_id: uuid.UUID,
    doctor_id: uuid.UUID,
    patient_user_id: uuid.UUID,
) -> Appointment:
    """Seed appointment establishing a direct clinical relationship."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    app = Appointment(
        id=uuid.uuid4(),
        doctor_id=doctor_id,
        patient_user_id=patient_user_id,
        start_time=now - timedelta(days=1),
        end_time=now - timedelta(days=1) + timedelta(minutes=30),
        status=AppointmentStatus.COMPLETED,
        appointment_type=AppointmentType.CONSULTATION.value,
    )
    db_session.add(app)
    await db_session.commit()
    await db_session.refresh(app)
    return app


# ============================================================================
# 1. Authentication & RBAC Enforcement (Tests 1-4)
# ============================================================================


@pytest.mark.asyncio
async def test_01_grant_consent_unauthenticated(client: AsyncClient):
    """Unauthenticated request to grant consent returns 401."""
    resp = await client.post("/api/v1/consents", json={"consent_type": "MEDICAL_DATA_USE"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_02_grant_consent_as_doctor_forbidden(
    client: AsyncClient, seed_doctor: dict, db_session: AsyncSession
):
    """Doctor role cannot grant consent (only patients can grant)."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "MEDICAL_DATA_USE"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_03_grant_consent_as_admin_forbidden(
    client: AsyncClient, seed_admin: dict, db_session: AsyncSession
):
    """System admin cannot grant consent via patient grant endpoint."""
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])
    resp = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "MEDICAL_DATA_USE"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_04_grant_consent_without_patient_profile(
    client: AsyncClient, seed_patient: dict
):
    """Patient without profile registration returns 404."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "MEDICAL_DATA_USE"},
    )
    assert resp.status_code == 404
    assert "profile not found" in resp.json()["detail"].lower()


# ============================================================================
# 2. Consent Granting Lifecycle (Tests 5-9)
# ============================================================================


@pytest.mark.asyncio
async def test_05_grant_consent_success_default_validity(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Patient grants general medical consent with default validity."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": ConsentScope.MEDICAL_DATA_USE.value},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["consent_type"] == "MEDICAL_DATA_USE"
    assert data["granted"] is True
    assert data["is_active"] is True
    assert data["expires_at"] is not None
    assert data["recipient_doctor_id"] is None


@pytest.mark.asyncio
async def test_06_grant_consent_with_target_doctor(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Patient grants granular EHR consent to a specific clinician."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"], specialty="Neurology")
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "recipient_doctor_id": str(doc.id),
            "consent_type": ConsentScope.EHR_ACCESS.value,
            "purpose": "Neurological workup consultation",
            "validity_days": 60,
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["recipient_doctor_id"] == str(doc.id)
    assert data["recipient_specialty"] == "Neurology"
    assert data["is_active"] is True
    assert data["verification_token"] is not None


@pytest.mark.asyncio
async def test_07_grant_consent_invalid_doctor_id(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Granting consent to non-existent doctor ID returns 404."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    fake_id = str(uuid.uuid4())
    resp = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"recipient_doctor_id": fake_id, "consent_type": "PRESCRIPTION_ACCESS"},
    )
    assert resp.status_code == 404
    assert "doctor profile not found" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_08_grant_consent_idempotent_duplicate(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Submitting duplicate active consent grant updates and re-activates existing record."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    payload = {
        "recipient_doctor_id": str(doc.id),
        "consent_type": ConsentScope.DIAGNOSTIC_ACCESS.value,
        "validity_days": 30,
    }
    resp1 = await client.post(
        "/api/v1/consents", headers={"Authorization": f"Bearer {token}"}, json=payload
    )
    assert resp1.status_code == 201
    id1 = resp1.json()["id"]

    # Re-grant with longer validity
    payload["validity_days"] = 90
    resp2 = await client.post(
        "/api/v1/consents", headers={"Authorization": f"Bearer {token}"}, json=payload
    )
    assert resp2.status_code == 201
    id2 = resp2.json()["id"]
    assert id1 == id2  # Idempotently updated


@pytest.mark.asyncio
async def test_09_grant_consent_extra_fields_forbidden(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Pydantic rejects unknown/extra fields with 422."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "MEDICAL_DATA_USE", "malicious_override": True},
    )
    assert resp.status_code == 422


# ============================================================================
# 3. Consent Listing & Filtering (Tests 10-17)
# ============================================================================


@pytest.mark.asyncio
async def test_10_list_consents_unauthenticated(client: AsyncClient):
    """Listing consents without token returns 401."""
    resp = await client.get("/api/v1/consents")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_11_list_consents_patient_scoped(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Patient only sees their own consent records."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Grant 2 consents
    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": ConsentScope.MEDICAL_DATA_USE.value},
    )
    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": ConsentScope.TELEMEDICINE_ACCESS.value},
    )

    resp = await client.get("/api/v1/consents", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    assert len(data["items"]) == 2


@pytest.mark.asyncio
async def test_12_list_consents_patient_anti_idor(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """Patient 1 cannot see Patient 2's consents in list."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    # Patient 1 creates consent
    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token1}"},
        json={"consent_type": ConsentScope.EHR_ACCESS.value},
    )

    # Patient 2 lists consents -> empty
    resp = await client.get("/api/v1/consents", headers={"Authorization": f"Bearer {token2}"})
    assert resp.status_code == 200
    assert resp.json()["total"] == 0


@pytest.mark.asyncio
async def test_13_list_consents_filter_active_only(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Filter active_only returns only active unrevoked records."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Create 1 consent and revoke it
    res1 = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": ConsentScope.CLINICAL_AI_ACCESS.value},
    )
    cid = res1.json()["id"]
    await client.patch(
        f"/api/v1/consents/{cid}/revoke", headers={"Authorization": f"Bearer {token}"}
    )

    # Create 2nd active consent
    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": ConsentScope.PRESCRIPTION_ACCESS.value},
    )

    # List all
    resp_all = await client.get("/api/v1/consents", headers={"Authorization": f"Bearer {token}"})
    assert resp_all.json()["total"] == 2

    # List active only
    resp_act = await client.get(
        "/api/v1/consents?active_only=true", headers={"Authorization": f"Bearer {token}"}
    )
    assert resp_act.json()["total"] == 1
    assert resp_act.json()["items"][0]["consent_type"] == "PRESCRIPTION_ACCESS"


@pytest.mark.asyncio
async def test_14_list_consents_filter_scope(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Filtering by consent_type scope returns matching records."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "EHR_ACCESS"},
    )
    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "PRESCRIPTION_ACCESS"},
    )

    resp = await client.get(
        "/api/v1/consents?consent_type=EHR_ACCESS",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["total"] == 1
    assert resp.json()["items"][0]["consent_type"] == "EHR_ACCESS"


@pytest.mark.asyncio
async def test_15_list_consents_doctor_scoped(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    seed_doctor_two: dict,
    db_session: AsyncSession,
):
    """Doctor only lists consents granted to them or facility-wide."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc1 = await _seed_doctor_profile(db_session, seed_doctor["id"])
    doc2 = await _seed_doctor_profile(db_session, seed_doctor_two["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc1_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    doc2_token = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    # Grant to Doctor 1
    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc1.id), "consent_type": "EHR_ACCESS"},
    )

    # Doctor 1 lists -> 1 item
    r1 = await client.get("/api/v1/consents", headers={"Authorization": f"Bearer {doc1_token}"})
    assert r1.status_code == 200
    assert r1.json()["total"] == 1

    # Doctor 2 lists -> 0 items
    r2 = await client.get("/api/v1/consents", headers={"Authorization": f"Bearer {doc2_token}"})
    assert r2.status_code == 200
    assert r2.json()["total"] == 0


@pytest.mark.asyncio
async def test_16_list_consents_admin_can_view_all(
    client: AsyncClient,
    seed_patient: dict,
    seed_admin: dict,
    db_session: AsyncSession,
):
    """System Administrator can view all consent records."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    adm_token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"consent_type": "ALL"},
    )

    resp = await client.get("/api/v1/consents", headers={"Authorization": f"Bearer {adm_token}"})
    assert resp.status_code == 200
    assert resp.json()["total"] >= 1


@pytest.mark.asyncio
async def test_17_list_consents_pagination(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Pagination parameters page & limit are respected."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    for scope in ["MEDICAL_DATA_USE", "EHR_ACCESS", "PRESCRIPTION_ACCESS"]:
        await client.post(
            "/api/v1/consents",
            headers={"Authorization": f"Bearer {token}"},
            json={"consent_type": scope},
        )

    resp = await client.get(
        "/api/v1/consents?page=1&limit=2", headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 3
    assert len(data["items"]) == 2
    assert data["page"] == 1
    assert data["limit"] == 2


# ============================================================================
# 4. Single Consent Retrieval & Anti-IDOR (Tests 18-23)
# ============================================================================


@pytest.mark.asyncio
async def test_18_get_consent_unauthenticated(client: AsyncClient):
    """Retrieving consent without token returns 401."""
    resp = await client.get(f"/api/v1/consents/{uuid.uuid4()}")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_19_get_consent_by_id_patient_owner(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Owner patient can retrieve own consent record by ID."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "TELEMEDICINE_ACCESS"},
    )
    cid = res.json()["id"]

    resp = await client.get(
        f"/api/v1/consents/{cid}", headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == cid
    assert resp.json()["consent_type"] == "TELEMEDICINE_ACCESS"


@pytest.mark.asyncio
async def test_20_get_consent_by_id_patient_idor_rejection(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """Patient 2 accessing Patient 1's consent gets 404 anti-enumeration."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token1}"},
        json={"consent_type": "EHR_ACCESS"},
    )
    cid = res.json()["id"]

    resp = await client.get(
        f"/api/v1/consents/{cid}", headers={"Authorization": f"Bearer {token2}"}
    )
    assert resp.status_code == 404  # Anti-IDOR protected


@pytest.mark.asyncio
async def test_21_get_consent_by_id_doctor_recipient(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Recipient doctor can retrieve consent granted specifically to them."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "PRESCRIPTION_ACCESS"},
    )
    cid = res.json()["id"]

    resp = await client.get(
        f"/api/v1/consents/{cid}", headers={"Authorization": f"Bearer {doc_token}"}
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == cid


@pytest.mark.asyncio
async def test_22_get_consent_by_id_unauthorized_doctor_idor(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    seed_doctor_two: dict,
    db_session: AsyncSession,
):
    """Doctor 2 gets 404 attempting to view consent granted to Doctor 1."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc1 = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_doctor_profile(db_session, seed_doctor_two["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc2_token = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc1.id), "consent_type": "EHR_ACCESS"},
    )
    cid = res.json()["id"]

    resp = await client.get(
        f"/api/v1/consents/{cid}", headers={"Authorization": f"Bearer {doc2_token}"}
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_23_get_consent_by_id_not_found(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Random non-existent consent UUID returns 404."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.get(
        f"/api/v1/consents/{uuid.uuid4()}", headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 404


# ============================================================================
# 5. Consent Revocation (Tests 24-30)
# ============================================================================


@pytest.mark.asyncio
async def test_24_revoke_consent_unauthenticated(client: AsyncClient):
    """Revoking consent without token returns 401."""
    resp = await client.patch(f"/api/v1/consents/{uuid.uuid4()}/revoke")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_25_revoke_consent_by_owner_patient(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Patient revoking active consent transitions status to inactive."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "INSURANCE_CLAIMS_ACCESS"},
    )
    cid = res.json()["id"]

    resp = await client.patch(
        f"/api/v1/consents/{cid}/revoke",
        headers={"Authorization": f"Bearer {token}"},
        json={"reason": "Treatment ended"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["granted"] is False
    assert data["is_active"] is False
    assert data["revoked_at"] is not None


@pytest.mark.asyncio
async def test_26_revoke_consent_post_alternative(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """POST /revoke alternative route functions identically."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "EMERGENCY_OVERRIDE_NOTIFICATION"},
    )
    cid = res.json()["id"]

    resp = await client.post(
        f"/api/v1/consents/{cid}/revoke",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["granted"] is False


@pytest.mark.asyncio
async def test_27_revoke_consent_idor_rejection(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """Patient 2 cannot revoke Patient 1's consent (404 anti-enumeration)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_patient_profile(db_session, seed_patient_two["id"])

    token1 = await _get_token(client, seed_patient["email"], seed_patient["password"])
    token2 = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])

    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token1}"},
        json={"consent_type": "EHR_ACCESS"},
    )
    cid = res.json()["id"]

    resp = await client.patch(
        f"/api/v1/consents/{cid}/revoke",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_28_revoke_consent_by_doctor_forbidden(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor cannot revoke patient's consent (403 forbidden)."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "EHR_ACCESS"},
    )
    cid = res.json()["id"]

    resp = await client.patch(
        f"/api/v1/consents/{cid}/revoke",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_29_revoke_consent_idempotency(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Calling revoke on already revoked consent succeeds idempotently."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "CLINICAL_AI_ACCESS"},
    )
    cid = res.json()["id"]

    # First revocation
    r1 = await client.patch(
        f"/api/v1/consents/{cid}/revoke", headers={"Authorization": f"Bearer {token}"}
    )
    assert r1.status_code == 200

    # Second revocation
    r2 = await client.patch(
        f"/api/v1/consents/{cid}/revoke", headers={"Authorization": f"Bearer {token}"}
    )
    assert r2.status_code == 200
    assert r2.json()["is_active"] is False


@pytest.mark.asyncio
async def test_30_revoke_consent_audit_logged(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Consent revocation generates immutable audit log."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "EHR_ACCESS"},
    )
    cid = res.json()["id"]

    await client.patch(
        f"/api/v1/consents/{cid}/revoke",
        headers={"Authorization": f"Bearer {token}"},
        json={"reason": "Auditing test"},
    )

    q = select(AuditLog).where(
        AuditLog.action == "CONSENT_REVOKED",
        AuditLog.entity_id == cid,
    )
    log = (await db_session.execute(q)).scalar_one_or_none()
    assert log is not None
    assert log.entity_type == "CONSENT"


# ============================================================================
# 6. Consent History & Verification Check (Tests 31-43)
# ============================================================================


@pytest.mark.asyncio
async def test_31_consent_history_patient_scoped(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Consent history returns all lifecycle entries for the patient."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Create & revoke one, create another active
    r1 = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "DIAGNOSTIC_ACCESS"},
    )
    await client.patch(
        f"/api/v1/consents/{r1.json()['id']}/revoke",
        headers={"Authorization": f"Bearer {token}"},
    )
    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "PRESCRIPTION_ACCESS"},
    )

    resp = await client.get("/api/v1/consents/history", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["total"] == 2


@pytest.mark.asyncio
async def test_32_consent_check_unauthenticated(client: AsyncClient):
    """POST /check without authentication returns 401."""
    resp = await client.post(
        "/api/v1/consents/check",
        json={"patient_id": str(uuid.uuid4()), "scope": "EHR_ACCESS"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_33_consent_check_patient_self_authorized(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Patient checking own patient profile is authorized via PATIENT_SELF basis."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.post(
        "/api/v1/consents/check",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat.id), "scope": "EHR_ACCESS"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["authorized"] is True
    assert data["basis"] == "PATIENT_SELF"
    assert data["scope"] == "EHR_ACCESS"


@pytest.mark.asyncio
async def test_34_consent_check_patient_cross_patient_rejected(
    client: AsyncClient,
    seed_patient: dict,
    seed_patient_two: dict,
    db_session: AsyncSession,
):
    """Patient checking another patient's profile is denied."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    pat2 = await _seed_patient_profile(db_session, seed_patient_two["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    resp = await client.post(
        "/api/v1/consents/check",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat2.id), "scope": "EHR_ACCESS"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["authorized"] is False
    assert data["basis"] == "FORBIDDEN_CROSS_PATIENT"


@pytest.mark.asyncio
async def test_35_consent_check_admin_authorized(
    client: AsyncClient,
    seed_patient: dict,
    seed_admin: dict,
    db_session: AsyncSession,
):
    """Administrator checking consent returns authorized via ADMIN_GOVERNANCE."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_admin["email"], seed_admin["password"])

    resp = await client.post(
        "/api/v1/consents/check",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat.id), "scope": "EHR_ACCESS"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["authorized"] is True
    assert data["basis"] == "ADMIN_GOVERNANCE"


@pytest.mark.asyncio
async def test_36_consent_check_doctor_direct_relationship(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor with direct appointment relationship is authorized via DIRECT_RELATIONSHIP."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_appointment(db_session, pat.id, doc.id, seed_patient["id"])

    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/consents/check",
        headers={"Authorization": f"Bearer {token}"},
        json={"patient_id": str(pat.id), "scope": "EHR_ACCESS"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["authorized"] is True
    assert data["basis"] == "DIRECT_RELATIONSHIP"


@pytest.mark.asyncio
async def test_37_consent_check_doctor_active_consent_granted(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor without direct relationship but with active consent is authorized via CONSENT_GRANTED."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Patient grants EHR_ACCESS to Doctor
    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "EHR_ACCESS"},
    )

    resp = await client.post(
        "/api/v1/consents/check",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "scope": "EHR_ACCESS"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["authorized"] is True
    assert data["basis"] == "CONSENT_GRANTED"


@pytest.mark.asyncio
async def test_38_consent_check_doctor_no_relationship_or_consent(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Doctor with neither relationship nor consent returns unauthorized."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    resp = await client.post(
        "/api/v1/consents/check",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "scope": "EHR_ACCESS"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["authorized"] is False
    assert data["basis"] == "NO_RELATIONSHIP_OR_CONSENT"


@pytest.mark.asyncio
async def test_39_consent_check_doctor_expired_consent(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Expired consent fails verification check."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Directly seed an expired consent
    past_exp = int((datetime.now(timezone.utc) - timedelta(days=2)).timestamp())
    expired_consent = Consent(
        id=uuid.uuid4(),
        user_id=seed_patient["id"],
        patient_id=pat.id,
        consent_type="EHR_ACCESS",
        granted=True,
        version=f"exp:{past_exp}|expired",
        granted_at=datetime.now(timezone.utc) - timedelta(days=35),
        source=f"doctor:{doc.id}",
        created_at=_now(),
        updated_at=_now(),
    )
    db_session.add(expired_consent)
    await db_session.commit()

    resp = await client.post(
        "/api/v1/consents/check",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "scope": "EHR_ACCESS"},
    )
    assert resp.status_code == 200
    assert resp.json()["authorized"] is False
    assert resp.json()["basis"] == "NO_RELATIONSHIP_OR_CONSENT"


@pytest.mark.asyncio
async def test_40_consent_check_doctor_revoked_consent(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Revoked consent immediately revokes access authorization."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    # Grant consent
    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "EHR_ACCESS"},
    )
    cid = res.json()["id"]

    # Verify authorized
    r1 = await client.post(
        "/api/v1/consents/check",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "scope": "EHR_ACCESS"},
    )
    assert r1.json()["authorized"] is True

    # Revoke consent
    await client.patch(
        f"/api/v1/consents/{cid}/revoke", headers={"Authorization": f"Bearer {pat_token}"}
    )

    # Re-verify -> now unauthorized
    r2 = await client.post(
        "/api/v1/consents/check",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "scope": "EHR_ACCESS"},
    )
    assert r2.json()["authorized"] is False
    assert r2.json()["basis"] == "NO_RELATIONSHIP_OR_CONSENT"


@pytest.mark.asyncio
async def test_41_consent_check_doctor_scope_mismatch(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Consent for PRESCRIPTION_ACCESS does not authorize EHR_ACCESS."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "PRESCRIPTION_ACCESS"},
    )

    # Check EHR_ACCESS
    resp = await client.post(
        "/api/v1/consents/check",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "scope": "EHR_ACCESS"},
    )
    assert resp.json()["authorized"] is False


@pytest.mark.asyncio
async def test_42_consent_check_doctor_wildcard_all_scope(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Wildcard scope 'ALL' authorizes any requested domain scope."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "ALL"},
    )

    for scope in ["EHR_ACCESS", "PRESCRIPTION_ACCESS", "DIAGNOSTIC_ACCESS", "CLINICAL_AI_ACCESS"]:
        resp = await client.post(
            "/api/v1/consents/check",
            headers={"Authorization": f"Bearer {doc_token}"},
            json={"patient_id": str(pat.id), "scope": scope},
        )
        assert resp.json()["authorized"] is True


@pytest.mark.asyncio
async def test_43_consent_check_is_read_only(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Calling POST /consents/check is strictly read-only and does not mutate consents table."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    await _seed_doctor_profile(db_session, seed_doctor["id"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    count_before = (await db_session.execute(select(Consent))).scalars().all()

    await client.post(
        "/api/v1/consents/check",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"patient_id": str(pat.id), "scope": "EHR_ACCESS"},
    )

    count_after = (await db_session.execute(select(Consent))).scalars().all()
    assert len(count_before) == len(count_after)


# ============================================================================
# 7. Cryptographic Tokens & Attestation (Tests 44-50)
# ============================================================================


@pytest.mark.asyncio
async def test_44_verify_consent_token_success(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    db_session: AsyncSession,
):
    """Valid cryptographic consent verification token can be verified."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc = await _seed_doctor_profile(db_session, seed_doctor["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])

    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc.id), "consent_type": "EHR_ACCESS"},
    )
    v_token = res.json()["verification_token"]
    assert v_token is not None

    resp = await client.post(
        "/api/v1/consents/verify-token",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"token": v_token},
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == res.json()["id"]
    assert resp.json()["is_active"] is True


@pytest.mark.asyncio
async def test_45_verify_consent_token_tampered_or_invalid(
    client: AsyncClient, seed_doctor: dict
):
    """Tampered or invalid token returns 400 Bad Request."""
    token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    resp = await client.post(
        "/api/v1/consents/verify-token",
        headers={"Authorization": f"Bearer {token}"},
        json={"token": "invalid.tampered.token.here"},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_46_verify_consent_token_wrong_doctor(
    client: AsyncClient,
    seed_patient: dict,
    seed_doctor: dict,
    seed_doctor_two: dict,
    db_session: AsyncSession,
):
    """Doctor 2 verifying token issued for Doctor 1 returns 403 Forbidden."""
    pat = await _seed_patient_profile(db_session, seed_patient["id"])
    doc1 = await _seed_doctor_profile(db_session, seed_doctor["id"])
    await _seed_doctor_profile(db_session, seed_doctor_two["id"])

    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    doc2_token = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])

    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {pat_token}"},
        json={"recipient_doctor_id": str(doc1.id), "consent_type": "EHR_ACCESS"},
    )
    v_token = res.json()["verification_token"]

    resp = await client.post(
        "/api/v1/consents/verify-token",
        headers={"Authorization": f"Bearer {doc2_token}"},
        json={"token": v_token},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_47_record_attestation_success(
    client: AsyncClient, seed_patient: dict
):
    """Regulatory compliance attestation is recorded with audit confirmation."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.post(
        "/api/v1/consents/attestation",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "framework": "HIPAA",
            "attestation_statement": "Patient acknowledged Notice of Privacy Practices v2.1",
            "version": "2.1",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["framework"] == "HIPAA"
    assert data["version"] == "2.1"
    assert data["attestation_id"] is not None
    assert "statutory compliance certification" in data["disclaimer"]


@pytest.mark.asyncio
async def test_48_record_attestation_extra_fields_forbidden(
    client: AsyncClient, seed_patient: dict
):
    """Extra fields on attestation are forbidden (422)."""
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    resp = await client.post(
        "/api/v1/consents/attestation",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "framework": "GDPR",
            "attestation_statement": "Valid statement",
            "extra_field": "disallowed",
        },
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_49_granular_domain_scopes_enum_validation(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """All 9 granular consent scopes are supported by the domain."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    scopes = [
        ConsentScope.ALL.value,
        ConsentScope.MEDICAL_DATA_USE.value,
        ConsentScope.EHR_ACCESS.value,
        ConsentScope.PRESCRIPTION_ACCESS.value,
        ConsentScope.DIAGNOSTIC_ACCESS.value,
        ConsentScope.CLINICAL_AI_ACCESS.value,
        ConsentScope.INSURANCE_CLAIMS_ACCESS.value,
        ConsentScope.TELEMEDICINE_ACCESS.value,
        ConsentScope.EMERGENCY_OVERRIDE_NOTIFICATION.value,
    ]

    for sc in scopes:
        resp = await client.post(
            "/api/v1/consents",
            headers={"Authorization": f"Bearer {token}"},
            json={"consent_type": sc},
        )
        assert resp.status_code == 201
        assert resp.json()["consent_type"] == sc


@pytest.mark.asyncio
async def test_50_audit_logging_compliance(
    client: AsyncClient, seed_patient: dict, db_session: AsyncSession
):
    """Consent operations generate compliant AuditLog records."""
    await _seed_patient_profile(db_session, seed_patient["id"])
    token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Grant consent
    res = await client.post(
        "/api/v1/consents",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent_type": "EHR_ACCESS"},
    )
    cid = res.json()["id"]

    # Verify audit log for grant exists
    q_grant = select(AuditLog).where(
        AuditLog.action == "CONSENT_GRANTED",
        AuditLog.entity_id == cid,
    )
    log_grant = (await db_session.execute(q_grant)).scalar_one_or_none()
    assert log_grant is not None
    assert log_grant.entity_type == "CONSENT"

    # View consent
    await client.get(f"/api/v1/consents/{cid}", headers={"Authorization": f"Bearer {token}"})
    q_view = select(AuditLog).where(
        AuditLog.action == "CONSENT_VIEWED",
        AuditLog.entity_id == cid,
    )
    log_view = (await db_session.execute(q_view)).scalar_one_or_none()
    assert log_view is not None
