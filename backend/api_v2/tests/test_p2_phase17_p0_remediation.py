"""P2 Phase 17 - Critical Bug & P0 Security Remediation Regression Suite.

Verifies:
1. AI Assistant blood pressure red-flag boundary, malformed, missing, and crisis evaluation.
2. Imaging summary_encrypted at-rest AES-256-GCM encryption & decrypted API retrieval + fail-closed corruption.
3. Clinical AI malformed consent expiry fail-closed rejection.
4. Analytics effective_role enforcement & emergency PHI scoping per patient.
5. Government scheme partial updates preserving rules/documents & version conflict 409 rejection.
6. Insurance claim DRAFT submit, cancel, and duplicate submit 409 rejection.
7. Medical vault signing key fail-closed behavior in production when encryption key is unset.
"""

from datetime import date, datetime, timedelta, timezone
import uuid

from fastapi import HTTPException
from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.models.consent import Consent
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.emergency import EmergencyAccessGrant, EmergencyPatientInfo
from app.models.government import GovernmentScheme
from app.models.imaging import MedicalAIResult, MedicalDocument, MedicalImageStudy
from app.models.insurance import InsuranceClaim, InsurancePolicy, InsuranceProvider
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.services.ai_assistant import _evaluate_bp_red_flag
from app.services.analytics import AnalyticsService
from app.services.clinical_ai import ClinicalAIService
from app.services.medical_vault import derive_vault_hmac_signing_key


# ---------------------------------------------------------------------------
# 1. AI Assistant BP Red-Flag Evaluation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "should_trigger"),
    [
        ("My blood pressure is 120/80 mmHg", False),
        ("BP reading 135/85 today", False),
        ("Recorded BP 160/100 at home", False),
        ("BP 179/119 right now", False),
        ("BP 180/119 severe headache", True),
        ("BP 179/120 dizzy", True),
        ("BP 180/120 emergency", True),
        ("BP 210/130 chest tightness", True),
        ("I have a mild headache with no vitals", False),
        ("BP 80/120 inverted reading", False),
        ("BP 999/999 implausible numbers", False),
        ("BP 10/5 typo", False),
    ],
)
def test_ai_bp_red_flag_boundaries(text: str, should_trigger: bool):
    result = _evaluate_bp_red_flag(text)
    if should_trigger:
        assert result is not None, f"Expected hypertensive red flag for: {text}"
        assert isinstance(result.get("rules_triggered"), list)
        assert len(result["rules_triggered"]) >= 1
    else:
        assert result is None, f"Did not expect red flag for: {text}"


# ---------------------------------------------------------------------------
# 2. Imaging Summary Encryption at Rest & Decryption on Read
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_imaging_summary_encrypted_at_rest_and_decrypted_on_read(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    patient_user = await db_session.get(User, seed_patient["id"])
    assert patient_user is not None

    profile = PatientProfile(
        id=uuid.uuid4(),
        user_id=patient_user.id,
        date_of_birth=date(1992, 3, 14),
        gender="FEMALE",
    )
    db_session.add(profile)
    await db_session.flush()

    doc = MedicalDocument(
        id=uuid.uuid4(),
        patient_id=profile.id,
        owner_user_id=patient_user.id,
        uploaded_by=patient_user.id,
        document_type="medical_image",
        file_name="chest_xray.png",
        file_url="vault://imaging/test.mnx",
        mime_type="image/png",
        file_size=1024,
        checksum="abc123",
        status="ACTIVE",
    )
    db_session.add(doc)
    await db_session.flush()

    study = MedicalImageStudy(
        id=uuid.uuid4(),
        document_id=doc.id,
        modality="X_RAY",
        body_site="Chest",
        status="NOT_ANALYZED",
    )
    db_session.add(study)
    await db_session.commit()

    token = create_access_token(patient_user.id)
    headers = {"Authorization": f"Bearer {token}"}

    req_res = await client.post(
        f"/api/v1/imaging/studies/{study.id}/analyze",
        headers=headers,
    )
    assert req_res.status_code == 200, req_res.text

    stored = await db_session.scalar(
        select(MedicalAIResult).where(MedicalAIResult.document_id == doc.id)
    )
    assert stored is not None
    assert stored.summary_encrypted.startswith("mnx1:"), "summary_encrypted must store encrypted envelope, not plaintext"

    read_res = await client.get(
        f"/api/v1/medical-ai/documents/{doc.id}/result",
        headers=headers,
    )
    assert read_res.status_code == 200, read_res.text
    result_data = read_res.json().get("data") or read_res.json()
    assert "Automated screening unavailable" in result_data["summary"]

    # Corrupt ciphertext -> fail closed (HTTP 503)
    stored.summary_encrypted = "mnx1:corrupted_invalid_ciphertext"
    await db_session.commit()

    corrupt_res = await client.get(
        f"/api/v1/medical-ai/documents/{doc.id}/result",
        headers=headers,
    )
    assert corrupt_res.status_code == 503


# ---------------------------------------------------------------------------
# 3. Clinical AI Malformed Consent Expiry Fail-Closed
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_clinical_ai_malformed_consent_expiry_fails_closed(
    db_session: AsyncSession, seed_patient: dict, seed_doctor: dict
):
    p_prof = PatientProfile(
        id=uuid.uuid4(),
        user_id=seed_patient["id"],
        date_of_birth=date(1988, 1, 10),
        gender="MALE",
    )
    d_prof = DoctorProfile(
        id=uuid.uuid4(),
        user_id=seed_doctor["id"],
        specialty="Cardiology",
        registration_number=f"REG-{uuid.uuid4().hex[:6]}",
        experience_years=8,
        verification=VerificationStatus.VERIFIED,
    )
    db_session.add_all([p_prof, d_prof])
    await db_session.flush()

    malformed_consent = Consent(
        id=uuid.uuid4(),
        user_id=seed_patient["id"],
        patient_id=p_prof.id,
        consent_type="medical_data_use",
        granted=True,
        version="exp:not-a-valid-timestamp|scope:read",
        granted_at=datetime.now(timezone.utc),
        source=f"doctor:{d_prof.id}",
    )
    db_session.add(malformed_consent)
    await db_session.commit()

    svc = ClinicalAIService(db_session)
    allowed, reason = await svc.check_doctor_patient_access(d_prof.id, p_prof.id)
    assert allowed is False
    assert reason == "NO_RELATIONSHIP_OR_CONSENT"


# ---------------------------------------------------------------------------
# 4. Analytics Effective Role & Emergency Scoping
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_analytics_emergency_scoped_per_patient_and_effective_role(
    db_session: AsyncSession, seed_patient: dict
):
    other_user = User(
        id=uuid.uuid4(),
        email=f"other_{uuid.uuid4().hex[:6]}@example.com",
        hashed_password=hash_password("SecurePass123!"),
        full_name="Other Patient",
        role=Role.PATIENT,
        is_active=True,
        email_verified=True,
    )
    db_session.add(other_user)
    await db_session.flush()

    p1 = PatientProfile(id=uuid.uuid4(), user_id=seed_patient["id"], gender="FEMALE")
    p2 = PatientProfile(id=uuid.uuid4(), user_id=other_user.id, gender="MALE")
    db_session.add_all([p1, p2])
    await db_session.flush()

    e1 = EmergencyPatientInfo(id=uuid.uuid4(), patient_id=p1.id, allergies="Peanuts")
    e2 = EmergencyPatientInfo(id=uuid.uuid4(), patient_id=p2.id, allergies="Latex")
    db_session.add_all([e1, e2])
    await db_session.commit()

    patient_user = await db_session.get(User, seed_patient["id"])
    assert patient_user is not None

    svc = AnalyticsService(db_session)
    out = await svc.get_emergency_analytics(patient_user, None, None)
    assert out.emergency_info_records == 1, "Patient must only count own emergency info record, not global count"

    # Enterprise NURSE user must not receive PATIENT data even if base role was NURSE
    nurse_user = User(
        id=uuid.uuid4(),
        email=f"nurse_{uuid.uuid4().hex[:6]}@example.com",
        hashed_password=hash_password("SecurePass123!"),
        full_name="Nurse Analytics",
        role=Role.NURSE,
        is_active=True,
        email_verified=True,
    )
    db_session.add(nurse_user)
    await db_session.commit()
    nurse_out = await svc.get_emergency_analytics(nurse_user, None, None)
    assert nurse_out.emergency_info_records == 0


# ---------------------------------------------------------------------------
# 5. Government Scheme Partial Update Preservation & Version Conflict (409)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_government_scheme_partial_update_preserves_rules_and_rejects_stale_version(
    client: AsyncClient, db_session: AsyncSession, seed_admin: dict
):
    scheme = GovernmentScheme(
        id=uuid.uuid4(),
        name="State Health Coverage",
        description="Initial description",
        eligibility_rules={"age": {"label": "Age", "inputType": "number", "minimum": 18}},
        required_documents=[{"name": "Identity Card", "officiallyRequired": False}],
        verification_status="UNVERIFIED",
        scheme_status="ACTIVE",
        active_status=True,
        version=1,
    )
    db_session.add(scheme)
    await db_session.commit()

    token = create_access_token(seed_admin["id"])
    headers = {"Authorization": f"Bearer {token}"}

    # Update omitting eligibilityRules and requiredDocuments must preserve existing data
    res = await client.put(
        f"/api/v1/government/admin/schemes/{scheme.id}",
        headers=headers,
        json={
            "name": "State Health Coverage Updated",
            "verificationStatus": "UNVERIFIED",
            "schemeStatus": "ACTIVE",
            "expectedVersion": 1,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()["data"]
    assert body["version"] == 2
    assert "age" in (body["eligibilityRules"] or {})
    assert len(body["requiredDocuments"]) == 1

    # Stale expectedVersion=1 now conflicts (409)
    conflict_res = await client.put(
        f"/api/v1/government/admin/schemes/{scheme.id}",
        headers=headers,
        json={
            "name": "Stale Overwrite Attempt",
            "verificationStatus": "UNVERIFIED",
            "schemeStatus": "ACTIVE",
            "expectedVersion": 1,
        },
    )
    assert conflict_res.status_code == 409


# ---------------------------------------------------------------------------
# 6. Insurance Claim DRAFT Submit / Cancel / Duplicate Submit Conflict
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_insurance_claim_draft_submit_cancel_and_duplicate_conflict(
    client: AsyncClient, db_session: AsyncSession, seed_patient: dict
):
    p_prof = PatientProfile(id=uuid.uuid4(), user_id=seed_patient["id"], gender="FEMALE")
    prov = InsuranceProvider(id=uuid.uuid4(), name="Mutual Health", verification_status="VERIFIED")
    db_session.add_all([p_prof, prov])
    await db_session.flush()

    policy = InsurancePolicy(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        provider_id=prov.id,
        policy_number_reference="POL-1234",
        policy_type="INDIVIDUAL",
        start_date=date(2025, 1, 1),
        end_date=date(2027, 1, 1),
        status="ACTIVE",
    )
    db_session.add(policy)
    await db_session.flush()

    c_submit = InsuranceClaim(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        policy_id=policy.id,
        claim_reference="CLM-DRAFT-01",
        claim_type="REIMBURSEMENT",
        service_date=date(2026, 6, 1),
        amount=2500.0,
        status="DRAFT",
    )
    c_cancel = InsuranceClaim(
        id=uuid.uuid4(),
        patient_id=p_prof.id,
        policy_id=policy.id,
        claim_reference="CLM-DRAFT-02",
        claim_type="REIMBURSEMENT",
        service_date=date(2026, 6, 2),
        amount=1200.0,
        status="DRAFT",
    )
    db_session.add_all([c_submit, c_cancel])
    await db_session.commit()

    token = create_access_token(seed_patient["id"])
    headers = {"Authorization": f"Bearer {token}"}

    # Cancel draft succeeds
    cancel_res = await client.post(f"/api/v1/insurance/claims/{c_cancel.id}/cancel", headers=headers)
    assert cancel_res.status_code == 200, cancel_res.text
    cancel_body = cancel_res.json().get("data") or cancel_res.json()
    assert cancel_body["status"] == "CANCELLED"

    # Submit draft succeeds once, second submit returns 409 Conflict
    sub_res = await client.post(f"/api/v1/insurance/claims/{c_submit.id}/submit", headers=headers)
    assert sub_res.status_code == 200, sub_res.text
    sub_body = sub_res.json().get("data") or sub_res.json()
    assert sub_body["status"] == "SUBMITTED"

    dup_res = await client.post(f"/api/v1/insurance/claims/{c_submit.id}/submit", headers=headers)
    assert dup_res.status_code == 409

    cancel_submitted_res = await client.post(f"/api/v1/insurance/claims/{c_submit.id}/cancel", headers=headers)
    assert cancel_submitted_res.status_code == 409


# ---------------------------------------------------------------------------
# 7. Medical Vault Signing Key Production Fail-Closed
# ---------------------------------------------------------------------------


def test_medical_vault_signing_key_fails_closed_in_production(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_ENCRYPTION_KEY", "")
    with pytest.raises(HTTPException) as exc_info:
        derive_vault_hmac_signing_key()
    assert exc_info.value.status_code == 503
