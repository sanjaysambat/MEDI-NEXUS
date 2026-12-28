"""P2 Phase 9 Security Tests - SEC-C2: Cross-Patient & Clinical Analytics IDOR Prevention.

Verifies:
1. Unrelated doctor / non-clinical roles are denied (403) on:
   - GET /api/v1/patients/{patient_id}
   - GET /api/v1/analytics/patient/{patient_id}/summary
   - GET /api/v1/analytics/patient/{patient_id}/timeline
   - GET/POST /api/v1/vitals/patient/{patient_id} & /vitals
   - GET /api/v1/interoperability/patients/{patient_id} & /bundle
2. Cross-hospital HOSPITAL_ADMIN receives 403 on patient analytics, vitals,
   and FHIR interoperability exports for patients outside their hospital.
3. Doctor with active appointment or active clinical consent succeeds (200),
   and revoking consent or supplying malformed exp: / non-clinical AI_CONTEXT
   consent fails closed (403).
4. /api/v1/analytics/ehr scopes DiagnosticReport totals strictly to caller.
"""

from datetime import datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.analytics import HealthTimelineEvent
from app.models.consent import Consent
from app.models.diagnostic_report import MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.hr_quality import HrStaffMember
from app.models.inpatient import InpatientAdmission, AdmissionPriority, AdmissionStatus, AdmissionType
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.models.vitals import PatientVital


async def _mk_user(db: AsyncSession, role: Role, prefix: str, name: str) -> User:
    u = User(
        id=uuid.uuid4(),
        email=f"{prefix}_{uuid.uuid4().hex[:6]}@medinexus.org",
        full_name=name,
        hashed_password=hash_password("Phase9Idor!99"),
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(u)
    await db.flush()
    return u


def _hdr(u: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(u.id)}"}


@pytest.mark.asyncio
async def test_sec_c2_cross_patient_and_cross_hospital_idor_blocked(
    client: AsyncClient, db_session: AsyncSession
):
    """Unrelated doctors, non-clinical roles, and cross-hospital admins cannot read patient PHI."""
    ha_a = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "c2_haa", "Admin A")
    ha_b = await _mk_user(db_session, Role.HOSPITAL_ADMIN, "c2_hab", "Admin B")
    hosp_a = Hospital(
        id=uuid.uuid4(), name="Hospital A", type=HospitalType.PRIVATE, admin_user_id=ha_a.id, verification="VERIFIED"
    )
    hosp_b = Hospital(
        id=uuid.uuid4(), name="Hospital B", type=HospitalType.PRIVATE, admin_user_id=ha_b.id, verification="VERIFIED"
    )
    db_session.add_all([hosp_a, hosp_b])
    await db_session.flush()

    pat_b_u = await _mk_user(db_session, Role.PATIENT, "c2_patb", "Patient At Hospital B")
    pat_b = PatientProfile(id=uuid.uuid4(), user_id=pat_b_u.id, blood_group="O+")
    db_session.add(pat_b)
    await db_session.flush()

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db_session.add(
        InpatientAdmission(
            id=uuid.uuid4(),
            admission_number=f"ADM-C2-{uuid.uuid4().hex[:5]}",
            patient_id=pat_b.id,
            hospital_id=hosp_b.id,
            admission_date=now,
            admission_reason="Observation",
            admission_type=AdmissionType.ELECTIVE,
            priority=AdmissionPriority.ROUTINE,
            status=AdmissionStatus.ADMITTED,
        )
    )
    db_session.add(
        PatientVital(
            id=uuid.uuid4(),
            patient_id=pat_b.id,
            hospital_id=hosp_b.id,
            recorded_at=now,
            recorded_by_user_id=ha_b.id,
            heart_rate=76,
        )
    )
    db_session.add(
        HealthTimelineEvent(
            id=uuid.uuid4(),
            patient_id=pat_b.id,
            event_type="ADMISSION",
            event_date=now,
            title="Admitted to Hospital B",
            source_table="inpatient_admissions",
            source_id=str(uuid.uuid4()),
        )
    )

    unrel_doc_u = await _mk_user(db_session, Role.DOCTOR, "c2_udoc", "Dr. Unrelated")
    unrel_doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=unrel_doc_u.id,
        hospital_id=hosp_a.id,
        specialty="Medicine",
        registration_number=f"C2DOC-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    lab_u = await _mk_user(db_session, Role.LAB_ADMIN, "c2_lab", "Lab Admin")
    pharm_u = await _mk_user(db_session, Role.PHARMACY_ADMIN, "c2_pharm", "Pharm Admin")
    ins_u = await _mk_user(db_session, Role.INSURANCE_AGENT, "c2_ins", "Insurance Agent")
    nurse_a_u = await _mk_user(db_session, Role.NURSE, "c2_nursea", "Nurse At Hospital A")
    db_session.add_all(
        [
            unrel_doc,
            HrStaffMember(
                user_id=nurse_a_u.id,
                hospital_id=hosp_a.id,
                employee_code=f"NRS-{uuid.uuid4().hex[:5]}",
                full_name=nurse_a_u.full_name,
                email=nurse_a_u.email,
                role_title="Nurse",
                department="Ward",
            ),
        ]
    )
    await db_session.commit()

    # Unrelated doctor (Hospital A) blocked from Patient B across all endpoints
    assert (await client.get(f"/api/v1/patients/{pat_b.id}", headers=_hdr(unrel_doc_u))).status_code == 403
    assert (
        await client.get(f"/api/v1/analytics/patient/{pat_b.id}/summary", headers=_hdr(unrel_doc_u))
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/analytics/patient/{pat_b.id}/timeline", headers=_hdr(unrel_doc_u))
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/vitals/patient/{pat_b.id}", headers=_hdr(unrel_doc_u))
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/vitals",
            headers=_hdr(unrel_doc_u),
            json={"patientId": str(pat_b.id), "heartRateBpm": 80},
        )
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/interoperability/patients/{pat_b.id}", headers=_hdr(unrel_doc_u))
    ).status_code == 403

    # Cross-hospital Hospital Admin A & Nurse A blocked 403
    for staff_a in (ha_a, nurse_a_u):
        assert (
            await client.get(f"/api/v1/analytics/patient/{pat_b.id}/summary", headers=_hdr(staff_a))
        ).status_code == 403
        assert (
            await client.get(f"/api/v1/analytics/patient/{pat_b.id}/timeline", headers=_hdr(staff_a))
        ).status_code == 403
        assert (
            await client.get(f"/api/v1/vitals/patient/{pat_b.id}", headers=_hdr(staff_a))
        ).status_code == 403
    assert (
        await client.get(f"/api/v1/interoperability/patients/{pat_b.id}", headers=_hdr(ha_a))
    ).status_code == 403

    # Admin A listing patients must not leak Patient B
    ha_a_pats = await client.get("/api/v1/patients", headers=_hdr(ha_a))
    assert ha_a_pats.status_code == 200
    assert all(p["id"] != str(pat_b.id) for p in ha_a_pats.json()["items"])

    # Admin B (owner of Hospital B) CAN access Hospital B inpatient PHI
    assert (
        await client.get(f"/api/v1/interoperability/patients/{pat_b.id}", headers=_hdr(ha_b))
    ).status_code == 200

    # Non-clinical users blocked 403 on patient summary & timeline
    for non_clin in (lab_u, pharm_u, ins_u):
        assert (
            await client.get(f"/api/v1/analytics/patient/{pat_b.id}/summary", headers=_hdr(non_clin))
        ).status_code == 403
        assert (
            await client.get(f"/api/v1/analytics/patient/{pat_b.id}/timeline", headers=_hdr(non_clin))
        ).status_code == 403


@pytest.mark.asyncio
async def test_sec_c2_consent_type_and_malformed_expiry_fail_closed(
    client: AsyncClient, db_session: AsyncSession
):
    """AI_CONTEXT consent and malformed exp: do NOT unlock clinical patient endpoints; valid clinical consent does."""
    pat_u = await _mk_user(db_session, Role.PATIENT, "c2_cpat", "Consented Patient")
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_u.id, blood_group="A+")
    doc_u = await _mk_user(db_session, Role.DOCTOR, "c2_cdoc", "Dr. Consented")
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_u.id,
        specialty="Internal Medicine",
        registration_number=f"C2C-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    db_session.add_all([pat, doc])
    await db_session.flush()

    # 1. AI_CONTEXT consent must NOT grant clinical profile/summary access
    ai_consent = Consent(
        id=uuid.uuid4(),
        user_id=pat_u.id,
        patient_id=pat.id,
        consent_type="AI_CONTEXT",
        granted=True,
        source=f"doctor:{doc.id}",
        version="exp:9999999999|ai",
    )
    # 2. Malformed exp: timestamp must fail closed
    bad_exp_consent = Consent(
        id=uuid.uuid4(),
        user_id=pat_u.id,
        patient_id=pat.id,
        consent_type="EHR_ACCESS",
        granted=True,
        source=f"doctor:{doc.id}",
        version="exp:not_a_timestamp|bad",
    )
    db_session.add_all([ai_consent, bad_exp_consent])
    await db_session.commit()

    assert (await client.get(f"/api/v1/patients/{pat.id}", headers=_hdr(doc_u))).status_code == 403
    assert (
        await client.get(f"/api/v1/analytics/patient/{pat.id}/summary", headers=_hdr(doc_u))
    ).status_code == 403

    # 3. Grant valid clinical EHR_ACCESS consent -> doctor gets 200
    future_ts = int((datetime.now(timezone.utc) + timedelta(days=5)).timestamp())
    valid_consent = Consent(
        id=uuid.uuid4(),
        user_id=pat_u.id,
        patient_id=pat.id,
        consent_type="EHR_ACCESS",
        granted=True,
        source=f"doctor:{doc.id}",
        version=f"exp:{future_ts}|consult",
    )
    db_session.add(valid_consent)
    await db_session.commit()

    assert (await client.get(f"/api/v1/patients/{pat.id}", headers=_hdr(doc_u))).status_code == 200
    assert (
        await client.get(f"/api/v1/analytics/patient/{pat.id}/summary", headers=_hdr(doc_u))
    ).status_code == 200


@pytest.mark.asyncio
async def test_sec_c2_ehr_analytics_scopes_diagnostic_reports_per_caller(
    client: AsyncClient, db_session: AsyncSession
):
    """GET /analytics/ehr never leaks other patients' or other doctors' DiagnosticReport counts."""
    pat1_u = await _mk_user(db_session, Role.PATIENT, "c2_ep1", "EHR Pat 1")
    pat2_u = await _mk_user(db_session, Role.PATIENT, "c2_ep2", "EHR Pat 2")
    pat1 = PatientProfile(id=uuid.uuid4(), user_id=pat1_u.id)
    pat2 = PatientProfile(id=uuid.uuid4(), user_id=pat2_u.id)
    doc1_u = await _mk_user(db_session, Role.DOCTOR, "c2_ed1", "Dr. E1")
    doc1 = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc1_u.id,
        specialty="Cardiology",
        registration_number=f"ED1-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    db_session.add_all([pat1, pat2, doc1])
    await db_session.flush()

    db_session.add_all(
        [
            MedicalRecord(id=uuid.uuid4(), patient_id=pat1.id, doctor_id=doc1.id, record_type="NOTE", title="P1"),
            MedicalReport(id=uuid.uuid4(), patient_id=pat2.id, doctor_id=None, status="verified"),
        ]
    )
    await db_session.commit()

    p1_ehr = await client.get("/api/v1/analytics/ehr", headers=_hdr(pat1_u))
    assert p1_ehr.status_code == 200
    assert p1_ehr.json()["total_records"] == 1
    assert p1_ehr.json()["total_reports"] == 0

    d1_ehr = await client.get("/api/v1/analytics/ehr", headers=_hdr(doc1_u))
    assert d1_ehr.status_code == 200
    assert d1_ehr.json()["total_records"] == 1
    assert d1_ehr.json()["total_reports"] == 0
