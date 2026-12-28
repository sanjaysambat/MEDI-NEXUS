"""Step 27 - X-Ray / Medical Image Analysis & Document AI Test Suite.

Comprehensive automated verification covering:
1. Authenticated upload of valid image formats (PNG, JPEG, TIFF, DICOM)
2. Unauthenticated upload rejection (401 Unauthorized)
3. Invalid / forbidden file format rejection (415 Unsupported Media Type)
4. Oversized file rejection exceeding 10MB limit (413 Payload Too Large)
5. Empty / zero-byte file rejection (422 Unprocessable Entity)
6. Patient ownership verification: patient retrieves own study
7. Authorized doctor / supervising physician can access study
8. Unauthorized doctor / other patient IDOR attempt is rejected (403 Forbidden)
9. Study detail retrieval returns expected metadata (modality, body site, etc.)
10. Image analysis request transitions status safely to ANALYSIS_UNAVAILABLE without fabricated findings
11. Privacy & Audit: Zero raw image bytes or PHI leaked in audit logs
12. Clinician review recording: Doctor submits review (ACCEPTED, REJECTED, MODIFIED) -> CLINICIAN_REVIEWED
13. Diagnostic report generation: returns structured imaging report with clinical disclaimer
14. Medical AI status reporting: encrypted_storage_ready=True, imaging_model_configured=False
15. Authenticated document binary download: retrieves decrypted original bytes
16. Frontend compatibility: envelope structures for medical-ai and imaging services
17. Doctor pending reviews queue: lists unreviewed items
18. Idempotency key handling: duplicate analysis requests return existing job
19. Non-image file rejected from image analysis (422 Unprocessable Entity)
20. Medical record linkage: optional medical_record_id links properly
"""

from datetime import datetime, timedelta, timezone
import io
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.appointment import Appointment, AppointmentStatus
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.imaging import (
    MedicalAIJob,
    MedicalAIResult,
    MedicalAIReview,
    MedicalDocument,
    MedicalImageStudy,
)
from app.models.patient import PatientProfile
from app.models.user import Role, User


# ---------------------------------------------------------------------------
# Test Helpers & Sample Payloads
# ---------------------------------------------------------------------------


async def _create_test_user(
    db: AsyncSession,
    role: Role,
    email_prefix: str,
    full_name: str,
) -> tuple[User, str]:
    """Create test user with role and return (user, access_token)."""
    user = User(
        id=uuid.uuid4(),
        email=f"{email_prefix}_{uuid.uuid4().hex[:6]}@example.com",
        hashed_password=hash_password("SecurePassword123!"),
        full_name=full_name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    if role == Role.PATIENT:
        patient = PatientProfile(
            id=uuid.uuid4(),
            user_id=user.id,
            date_of_birth=datetime(1990, 1, 1).date(),
            gender="MALE",
        )
        db.add(patient)
        await db.commit()
    elif role == Role.DOCTOR:
        doctor = DoctorProfile(
            id=uuid.uuid4(),
            user_id=user.id,
            specialty="Radiology",
            registration_number=f"DOC-{uuid.uuid4().hex[:6]}",
            experience_years=5,
            verification=VerificationStatus.VERIFIED,
        )
        db.add(doctor)
        await db.commit()

    token = create_access_token(user.id)
    return user, token


async def _link_care_relationship(
    db: AsyncSession, doctor_user_id: uuid.UUID, patient_user_id: uuid.UUID
) -> None:
    """Establish an explicit clinical appointment relationship between a doctor and patient."""
    doc_prof = await db.scalar(select(DoctorProfile).where(DoctorProfile.user_id == doctor_user_id))
    assert doc_prof is not None
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(
        Appointment(
            patient_user_id=patient_user_id,
            doctor_id=doc_prof.id,
            start_time=now,
            end_time=now + timedelta(minutes=30),
            status=AppointmentStatus.CONFIRMED,
            reason="Diagnostic radiology review",
        )
    )
    await db.commit()


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# Sample binary files with valid magic bytes
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 200
TIFF_BYTES = b"II*\x00" + b"\x00" * 200
DICOM_BYTES = b"\x00" * 128 + b"DICM" + b"\x00" * 200
PDF_BYTES = b"%PDF-1.4" + b"\x00" * 200


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_01_authenticated_upload_valid_formats(client: AsyncClient, db_session: AsyncSession):
    """Authenticated upload of valid image formats (PNG, JPEG, TIFF, DICOM) succeeds with status NOT_ANALYZED."""
    patient, token = await _create_test_user(db_session, Role.PATIENT, "img_pat1", "Alice Imaging")

    formats = [
        ("chest_xray.png", PNG_BYTES, "image/png", "X_RAY", "CHEST"),
        ("knee_scan.jpg", JPEG_BYTES, "image/jpeg", "X_RAY", "KNEE"),
        ("spine_scan.tiff", TIFF_BYTES, "image/tiff", "CT", "SPINE"),
        ("brain_scan.dcm", DICOM_BYTES, "application/dicom", "MRI", "BRAIN"),
    ]

    for fname, data, mime, modality, site in formats:
        response = await client.post(
            "/api/v1/imaging/studies",
            headers=_auth_header(token),
            files={"file": (fname, data, mime)},
            data={"modality": modality, "body_site": site},
        )
        assert response.status_code == 201, f"Failed for {fname}: {response.text}"
        body = response.json()
        assert body["modality"] == modality
        assert body["bodySite"] == site
        assert body["status"] == "NOT_ANALYZED"
        assert body["fileName"] == fname
        assert "id" in body
        assert "documentId" in body


@pytest.mark.asyncio
async def test_02_unauthenticated_upload_rejection(client: AsyncClient):
    """Unauthenticated upload attempt is rejected with 401 Unauthorized."""
    response = await client.post(
        "/api/v1/imaging/studies",
        files={"file": ("scan.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_03_invalid_file_type_rejection(client: AsyncClient, db_session: AsyncSession):
    """Forbidden extensions and spoofed magic bytes are rejected with 415 Unsupported Media Type."""
    _, token = await _create_test_user(db_session, Role.PATIENT, "img_pat2", "Bob Malformed")

    # Disallowed extension
    res1 = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(token),
        files={"file": ("malware.exe", b"MZ\x90\x00" + b"\x00" * 100, "application/octet-stream")},
        data={"modality": "X_RAY"},
    )
    assert res1.status_code == 415

    # Spoofed extension with corrupted/invalid magic bytes
    res2 = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(token),
        files={"file": ("fake.png", b"NOT_A_REAL_PNG_HEADER", "image/png")},
        data={"modality": "X_RAY"},
    )
    assert res2.status_code == 415


@pytest.mark.asyncio
async def test_04_oversized_file_rejection(client: AsyncClient, db_session: AsyncSession):
    """Files exceeding 10MB limit are rejected with 413 Payload Too Large."""
    _, token = await _create_test_user(db_session, Role.PATIENT, "img_pat3", "Charlie Oversized")

    # 10MB + 1 byte
    oversized_data = b"\x89PNG\r\n\x1a\n" + b"\x00" * (10 * 1024 * 1024 + 10)
    response = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(token),
        files={"file": ("huge.png", oversized_data, "image/png")},
        data={"modality": "X_RAY"},
    )
    assert response.status_code == 413


@pytest.mark.asyncio
async def test_05_empty_file_rejection(client: AsyncClient, db_session: AsyncSession):
    """Empty (zero-byte) file is rejected with 422 Unprocessable Entity."""
    _, token = await _create_test_user(db_session, Role.PATIENT, "img_pat4", "David Empty")

    response = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(token),
        files={"file": ("empty.png", b"", "image/png")},
        data={"modality": "X_RAY"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_06_patient_ownership_verification(client: AsyncClient, db_session: AsyncSession):
    """Patient can list and retrieve their own uploaded imaging studies."""
    patient, token = await _create_test_user(db_session, Role.PATIENT, "img_pat5", "Eve Owner")

    # Upload study
    res_up = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(token),
        files={"file": ("eve_xray.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY", "body_site": "PELVIS"},
    )
    assert res_up.status_code == 201
    study_id = res_up.json()["id"]

    # List studies
    res_list = await client.get("/api/v1/imaging/studies", headers=_auth_header(token))
    assert res_list.status_code == 200
    list_body = res_list.json()
    assert list_body["success"] is True
    assert any(s["id"] == study_id for s in list_body["data"])

    # Get single study
    res_get = await client.get(f"/api/v1/imaging/studies/{study_id}", headers=_auth_header(token))
    assert res_get.status_code == 200
    assert res_get.json()["id"] == study_id


@pytest.mark.asyncio
async def test_07_authorized_doctor_access(client: AsyncClient, db_session: AsyncSession):
    """Verified doctor can access and inspect patient's imaging study."""
    patient, pat_token = await _create_test_user(db_session, Role.PATIENT, "img_pat6", "Frank Patient")
    doctor, doc_token = await _create_test_user(db_session, Role.DOCTOR, "img_doc1", "Dr. Gregory House")
    await _link_care_relationship(db_session, doctor.id, patient.id)

    # Patient uploads study
    res_up = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(pat_token),
        files={"file": ("frank_chest.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY", "body_site": "CHEST"},
    )
    assert res_up.status_code == 201
    study_id = res_up.json()["id"]

    # Doctor retrieves study
    res_doc = await client.get(f"/api/v1/imaging/studies/{study_id}", headers=_auth_header(doc_token))
    assert res_doc.status_code == 200
    assert res_doc.json()["id"] == study_id


@pytest.mark.asyncio
async def test_08_unauthorized_idor_rejection(client: AsyncClient, db_session: AsyncSession):
    """Another unrelated patient cannot access the study (IDOR protection -> 403 Forbidden)."""
    pat_a, token_a = await _create_test_user(db_session, Role.PATIENT, "img_pat7a", "Grace Patient A")
    pat_b, token_b = await _create_test_user(db_session, Role.PATIENT, "img_pat7b", "Heidi Patient B")

    # Patient A uploads study
    res_up = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(token_a),
        files={"file": ("grace_scan.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY"},
    )
    study_id = res_up.json()["id"]

    # Patient B attempts to retrieve Patient A's study
    res_idor = await client.get(f"/api/v1/imaging/studies/{study_id}", headers=_auth_header(token_b))
    assert res_idor.status_code == 403


@pytest.mark.asyncio
async def test_09_study_detail_retrieval(client: AsyncClient, db_session: AsyncSession):
    """Study retrieval returns full metadata including modality, body_site, and file info."""
    _, token = await _create_test_user(db_session, Role.PATIENT, "img_pat8", "Ivan Detail")

    res_up = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(token),
        files={"file": ("detailed_xray.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY", "body_site": "LUMBAR_SPINE"},
    )
    study_id = res_up.json()["id"]

    res_get = await client.get(f"/api/v1/imaging/studies/{study_id}", headers=_auth_header(token))
    assert res_get.status_code == 200
    study = res_get.json()
    assert study["modality"] == "X_RAY"
    assert study["bodySite"] == "LUMBAR_SPINE"
    assert study["status"] == "NOT_ANALYZED"
    assert study["fileName"] == "detailed_xray.png"
    assert study["fileSize"] == len(PNG_BYTES)


@pytest.mark.asyncio
async def test_10_analysis_safely_marks_unavailable(client: AsyncClient, db_session: AsyncSession):
    """Image analysis request marks study ANALYSIS_UNAVAILABLE without fabricating findings or fake disease percentages."""
    _, token = await _create_test_user(db_session, Role.PATIENT, "img_pat9", "Judy NonFabricate")

    res_up = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(token),
        files={"file": ("safe_xray.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY", "body_site": "CHEST"},
    )
    study_id = res_up.json()["id"]

    # Request analysis
    res_an = await client.post(
        f"/api/v1/imaging/studies/{study_id}/analyze",
        headers=_auth_header(token),
    )
    assert res_an.status_code == 200
    job = res_an.json()
    assert job["status"] == "FAILED"
    assert job["stage"] == "ANALYSIS_UNAVAILABLE"
    assert job["errorCode"] == "IMAGING_MODEL_UNAVAILABLE"

    # Check study result endpoint
    res_result = await client.get(
        f"/api/v1/imaging/studies/{study_id}/result",
        headers=_auth_header(token),
    )
    assert res_result.status_code == 200
    result_data = res_result.json()
    assert result_data["status"] == "ANALYSIS_UNAVAILABLE"
    assert result_data["modelStatus"] == "DISABLED"
    assert "clinicalDisclaimer" in result_data
    assert "assistive decision-support tool" in result_data["clinicalDisclaimer"]


@pytest.mark.asyncio
async def test_11_zero_phi_or_raw_bytes_in_audit_logs(client: AsyncClient, db_session: AsyncSession):
    """Verify that audit logs never store raw image bytes or plaintext PHI."""
    patient, token = await _create_test_user(db_session, Role.PATIENT, "img_pat10", "Ken Audit")

    res_up = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(token),
        files={"file": ("audit_check.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY"},
    )
    study_id = res_up.json()["id"]

    # Check audit log in DB
    logs = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.user_id == patient.id,
                AuditLog.action == "MEDICAL_DOCUMENT_UPLOADED",
            )
        )
    ).scalars().all()

    assert len(logs) >= 1
    log = logs[0]
    log_meta = log.log_metadata or {}
    assert "raw_bytes" not in log_meta
    assert "data" not in log_meta
    assert "content" not in log_meta
    # Metadata should only contain safe identifiers
    assert "modality" in log_meta
    assert "file_size" in log_meta


@pytest.mark.asyncio
async def test_12_clinician_review_workflow(client: AsyncClient, db_session: AsyncSession):
    """Doctor can submit clinical review (ACCEPTED/REJECTED/MODIFIED) transitioning study to CLINICIAN_REVIEWED."""
    patient, pat_token = await _create_test_user(db_session, Role.PATIENT, "img_pat11", "Laura Patient")
    doctor, doc_token = await _create_test_user(db_session, Role.DOCTOR, "img_doc2", "Dr. John Watson")
    await _link_care_relationship(db_session, doctor.id, patient.id)

    # Patient uploads study
    res_up = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(pat_token),
        files={"file": ("laura_scan.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY", "body_site": "WRIST"},
    )
    study_id = res_up.json()["id"]

    # Non-doctor attempt to review is rejected (403)
    res_fail = await client.post(
        f"/api/v1/imaging/studies/{study_id}/review",
        headers=_auth_header(pat_token),
        json={"decision": "ACCEPTED", "notes": "Looks normal"},
    )
    assert res_fail.status_code == 403

    # Doctor submits review
    res_rev = await client.post(
        f"/api/v1/imaging/studies/{study_id}/review",
        headers=_auth_header(doc_token),
        json={
            "decision": "ACCEPTED",
            "notes": "No acute fracture or dislocation identified. Soft tissues intact.",
        },
    )
    assert res_rev.status_code == 200
    rev_body = res_rev.json()
    assert rev_body["status"] == "CLINICIAN_REVIEWED"


@pytest.mark.asyncio
async def test_13_report_generation_with_disclaimer(client: AsyncClient, db_session: AsyncSession):
    """Diagnostic report endpoint returns structured report with explicit clinical disclaimer."""
    patient, pat_token = await _create_test_user(db_session, Role.PATIENT, "img_pat12", "Mike Report")
    doctor, doc_token = await _create_test_user(db_session, Role.DOCTOR, "img_doc3", "Dr. Beverly Crusher")
    await _link_care_relationship(db_session, doctor.id, patient.id)

    res_up = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(pat_token),
        files={"file": ("mike_chest.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY", "body_site": "CHEST"},
    )
    study_id = res_up.json()["id"]

    # Prior to review: report is UNVERIFIED
    res_rep1 = await client.get(
        f"/api/v1/imaging/studies/{study_id}/report",
        headers=_auth_header(pat_token),
    )
    assert res_rep1.status_code == 200
    rep1 = res_rep1.json()
    assert rep1["verificationStatus"] == "UNVERIFIED"
    assert "disclaimer" in rep1
    assert "NOT an autonomous diagnostic device" in rep1["disclaimer"]

    # Doctor reviews
    await client.post(
        f"/api/v1/imaging/studies/{study_id}/review",
        headers=_auth_header(doc_token),
        json={"decision": "ACCEPTED", "notes": "Clear lung fields, normal cardiothoracic ratio."},
    )

    # After review: report is VERIFIED
    res_rep2 = await client.get(
        f"/api/v1/imaging/studies/{study_id}/report",
        headers=_auth_header(pat_token),
    )
    assert res_rep2.status_code == 200
    rep2 = res_rep2.json()
    assert rep2["verificationStatus"] == "VERIFIED"
    assert rep2["status"] == "CLINICIAN_REVIEWED"
    assert "Clear lung fields" in rep2["findings"][0]


@pytest.mark.asyncio
async def test_14_medical_ai_status_reporting(client: AsyncClient, db_session: AsyncSession):
    """Medical AI status reports encryption vault ready, imaging model disabled, with limitations."""
    _, token = await _create_test_user(db_session, Role.PATIENT, "img_pat13", "Nina Status")

    response = await client.get("/api/v1/medical-ai/status", headers=_auth_header(token))
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["encryptedStorageReady"] is True
    assert data["imagingModelConfigured"] is False
    assert len(data["limitations"]) > 0


@pytest.mark.asyncio
async def test_15_authenticated_binary_download(client: AsyncClient, db_session: AsyncSession):
    """Authenticated user downloads original decrypted binary matching initial payload."""
    patient, pat_token = await _create_test_user(db_session, Role.PATIENT, "img_pat14", "Oscar Download")
    _, other_pat_token = await _create_test_user(db_session, Role.PATIENT, "img_pat14b", "Paul Stranger")

    # Upload via medical-ai endpoint
    res_up = await client.post(
        "/api/v1/medical-ai/documents",
        headers=_auth_header(pat_token),
        files={"document": ("original_scan.png", PNG_BYTES, "image/png")},
    )
    assert res_up.status_code == 201
    doc_id = res_up.json()["data"]["id"]

    # Owner downloads
    res_dl = await client.get(
        f"/api/v1/medical-ai/documents/{doc_id}/download",
        headers=_auth_header(pat_token),
    )
    assert res_dl.status_code == 200
    assert res_dl.content == PNG_BYTES
    assert "original_scan.png" in res_dl.headers.get("content-disposition", "")

    # Unauthorized patient cannot download
    res_dl_idor = await client.get(
        f"/api/v1/medical-ai/documents/{doc_id}/download",
        headers=_auth_header(other_pat_token),
    )
    assert res_dl_idor.status_code == 403


@pytest.mark.asyncio
async def test_16_frontend_envelope_compatibility(client: AsyncClient, db_session: AsyncSession):
    """Verify medical-ai endpoints adhere to frontend ApiResult<T> envelope (success, data, message)."""
    _, token = await _create_test_user(db_session, Role.PATIENT, "img_pat15", "Quinn Envelope")

    # Documents listing
    res_docs = await client.get("/api/v1/medical-ai/documents", headers=_auth_header(token))
    assert res_docs.status_code == 200
    body = res_docs.json()
    assert "success" in body
    assert "data" in body
    assert "message" in body
    assert isinstance(body["data"], list)


@pytest.mark.asyncio
async def test_17_doctor_pending_reviews_queue(client: AsyncClient, db_session: AsyncSession):
    """Doctor pending reviews queue lists studies awaiting clinician sign-off."""
    patient, pat_token = await _create_test_user(db_session, Role.PATIENT, "img_pat16", "Rita Patient")
    doctor, doc_token = await _create_test_user(db_session, Role.DOCTOR, "img_doc4", "Dr. Leonard McCoy")
    await _link_care_relationship(db_session, doctor.id, patient.id)

    # Upload and request analysis
    res_up = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(pat_token),
        files={"file": ("rita_xray.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY"},
    )
    study_id = res_up.json()["id"]

    await client.post(
        f"/api/v1/imaging/studies/{study_id}/analyze",
        headers=_auth_header(pat_token),
    )

    # Doctor checks pending reviews
    res_pending = await client.get("/api/v1/medical-ai/reviews/pending", headers=_auth_header(doc_token))
    assert res_pending.status_code == 200
    pending_items = res_pending.json()["data"]
    assert any(item["fileName"] == "rita_xray.png" for item in pending_items)


@pytest.mark.asyncio
async def test_18_idempotency_key_handling(client: AsyncClient, db_session: AsyncSession):
    """Duplicate requests with the same Idempotency-Key return the existing job."""
    _, token = await _create_test_user(db_session, Role.PATIENT, "img_pat17", "Sam Idempotent")

    res_up = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(token),
        files={"file": ("sam_xray.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY"},
    )
    study_id = res_up.json()["id"]

    key = f"idem-key-{uuid.uuid4().hex}"
    res1 = await client.post(
        f"/api/v1/imaging/studies/{study_id}/analyze",
        headers={**_auth_header(token), "Idempotency-Key": key},
    )
    assert res1.status_code == 200
    job1_id = res1.json()["id"]

    res2 = await client.post(
        f"/api/v1/imaging/studies/{study_id}/analyze",
        headers={**_auth_header(token), "Idempotency-Key": key},
    )
    assert res2.status_code == 200
    job2_id = res2.json()["id"]
    assert job1_id == job2_id


@pytest.mark.asyncio
async def test_19_non_image_document_rejected_from_image_analysis(
    client: AsyncClient, db_session: AsyncSession
):
    """Non-image document (PDF report) is rejected from image analysis with 422 Unprocessable Entity."""
    _, token = await _create_test_user(db_session, Role.PATIENT, "img_pat18", "Tina PDF")

    res_up = await client.post(
        "/api/v1/medical-ai/documents",
        headers=_auth_header(token),
        files={"document": ("lab_report.pdf", PDF_BYTES, "application/pdf")},
    )
    assert res_up.status_code == 201
    doc_id = res_up.json()["data"]["id"]

    res_analyze = await client.post(
        f"/api/v1/medical-ai/images/{doc_id}/analyze",
        headers=_auth_header(token),
    )
    assert res_analyze.status_code == 422


@pytest.mark.asyncio
async def test_20_medical_record_linkage(client: AsyncClient, db_session: AsyncSession):
    """Imaging study with medical_record_id links correctly and returns in study details."""
    _, token = await _create_test_user(db_session, Role.PATIENT, "img_pat19", "Uma RecordLink")
    record_id = uuid.uuid4()

    res_up = await client.post(
        "/api/v1/imaging/studies",
        headers=_auth_header(token),
        files={"file": ("linked_xray.png", PNG_BYTES, "image/png")},
        data={"modality": "X_RAY", "body_site": "FOOT", "medical_record_id": str(record_id)},
    )
    assert res_up.status_code == 201
    study = res_up.json()
    assert study["medicalRecordId"] == str(record_id)
