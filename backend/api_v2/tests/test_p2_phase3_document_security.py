"""MediNexus AI API v2 - P2 Phase 3 Document & File Security Validation Suite.

Verifies:
1. AES-256-GCM authenticated encryption, HKDF-SHA256 derivation, MNX1 framing,
   unique nonces, tamper/wrong-key rejection, legacy Fernet compatibility,
   missing-key fail-closed behavior, missing-file / OSError handling, and
   interrupted upload rollback cleanup.
2. Upload security: bounded streaming reads (HTTP 413), magic-byte & extension
   validation, path-traversal filename sanitization, CRLF header hardening,
   and corrupted PDF verification handling.
3. Authorization & IDOR isolation: patient cross-patient denial, hospital-bound
   HOSPITAL_ADMIN (own vs cross-hospital vs unbound) in DocumentVault and
   ImagingService, facility-bound DOCTOR/RADIOLOGIST cross-hospital isolation,
   pending-review scoping, deleted/revoked document 404 blocking, and
   unauthorized Lab/Rx PDF access denial.
4. Download security headers (Content-Disposition, X-Content-Type-Options,
   Content-Security-Policy, Cache-Control) and zero secret/PHI leak in audits.
"""

from datetime import datetime, timezone
import hashlib
import uuid

from cryptography.fernet import Fernet
from fastapi import HTTPException
from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.audit import AuditLog
from app.models.diagnostic_order import LabOrder, LabOrderStatus
from app.models.diagnostic_report import LabResult, LabResultStatus
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.hr_quality import HrStaffMember
from app.models.imaging import MedicalDocument
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine
from app.models.prescription import Prescription
from app.models.prescription_item import PrescriptionItem
from app.models.user import Role, User
from app.services.imaging import ImagingService
from app.services.medical_vault import (
    EncryptedMedicalVault,
    safe_download_filename,
)


PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
    b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)
PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\n%%EOF"


@pytest.fixture(autouse=True)
def isolated_vault_storage(tmp_path, monkeypatch):
    """Keep all test encrypted documents strictly in pytest tmp_path."""
    vault_dir = tmp_path / "p2_phase3_vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    settings = get_settings()
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_STORAGE_PATH", str(vault_dir))
    return vault_dir


async def _seed_user(
    db: AsyncSession,
    role: Role,
    prefix: str,
    full_name: str,
) -> tuple[User, str]:
    pw = f"SynthP3!{uuid.uuid4().hex[:8]}"
    user = User(
        id=uuid.uuid4(),
        email=f"{prefix}_{uuid.uuid4().hex[:8]}@medinexus.org",
        full_name=full_name,
        hashed_password=hash_password(pw),
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user, pw


async def _login(client: AsyncClient, email: str, password: str) -> str:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


async def _seed_hospital(db: AsyncSession, admin_user_id: uuid.UUID, name: str) -> Hospital:
    hosp = Hospital(
        id=uuid.uuid4(),
        name=name,
        type=HospitalType.PRIVATE,
        city="Boston",
        state="MA",
        admin_user_id=admin_user_id,
        emergency=True,
    )
    db.add(hosp)
    await db.commit()
    await db.refresh(hosp)
    return hosp


# ---------------------------------------------------------------------------
# 1. Encryption, Framing, Legacy Compatibility & Recovery
# ---------------------------------------------------------------------------


def test_01_vault_aes256gcm_framing_unique_nonces_and_tamper_detection(isolated_vault_storage):
    vault = EncryptedMedicalVault()
    sample = b"Synthetic clinical PDF content - patient test"

    key_a, sum_a = vault.store(sample)
    key_b, sum_b = vault.store(sample)

    assert key_a != key_b
    assert sum_a == sum_b == hashlib.sha256(sample).hexdigest()

    raw_a = vault.resolve_path(key_a).read_bytes()
    raw_b = vault.resolve_path(key_b).read_bytes()
    assert raw_a.startswith(b"MNX1")
    assert raw_b.startswith(b"MNX1")
    # Distinct 12-byte GCM nonces ensure identical plaintext yields distinct ciphertexts
    assert raw_a[4:16] != raw_b[4:16]
    assert raw_a != raw_b

    assert vault.retrieve(key_a, expected_checksum=sum_a) == sample

    # Tamper ciphertext / GCM auth tag -> fail closed 503 with safe message
    tampered = bytearray(raw_a)
    tampered[-1] ^= 0xFF
    vault.resolve_path(key_a).write_bytes(bytes(tampered))
    with pytest.raises(HTTPException) as exc_tamper:
        vault.retrieve(key_a, expected_checksum=sum_a)
    assert exc_tamper.value.status_code == 503
    assert "could not be retrieved securely" in str(exc_tamper.value.detail).lower()

    # Wrong checksum detection -> HTTP 422
    with pytest.raises(HTTPException) as exc_sum:
        vault.retrieve(key_b, expected_checksum="0" * 64)
    assert exc_sum.value.status_code == 422


def test_02_vault_wrong_key_legacy_fernet_and_missing_key_fail_closed(
    isolated_vault_storage, monkeypatch
):
    settings = get_settings()
    legacy_key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_ENCRYPTION_KEY", legacy_key)

    # New AES-256-GCM vault with legacy Fernet key configured
    vault = EncryptedMedicalVault()
    sample = b"%PDF-1.4\n%Synthetic Legacy Compatibility Test\n%%EOF"
    gcm_key, gcm_sum = vault.store(sample)

    # Write a legacy Fernet-encrypted blob into the same isolated vault
    legacy_blob = Fernet(legacy_key.encode("ascii")).encrypt(sample)
    legacy_storage_key = f"{uuid.uuid4().hex}.enc"
    vault.resolve_path(legacy_storage_key).write_bytes(legacy_blob)
    assert vault.retrieve(legacy_storage_key, expected_checksum=gcm_sum) == sample

    # Wrong key rejects both MNX1 and legacy Fernet payloads safely
    other_key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_ENCRYPTION_KEY", other_key)
    wrong_vault = EncryptedMedicalVault()
    for skey in (gcm_key, legacy_storage_key):
        with pytest.raises(HTTPException) as exc_wrong:
            wrong_vault.retrieve(skey)
        assert exc_wrong.value.status_code == 503

    # Missing file -> HTTP 404
    with pytest.raises(HTTPException) as exc_missing:
        wrong_vault.retrieve(f"{uuid.uuid4().hex}.enc")
    assert exc_missing.value.status_code == 404

    # Simulated filesystem permission / IO error -> HTTP 503 without exposing OS path
    monkeypatch.setattr(
        vault.resolve_path(gcm_key).__class__,
        "read_bytes",
        lambda _self: (_ for _ in ()).throw(PermissionError("denied internal path")),
    )
    with pytest.raises(HTTPException) as exc_io:
        vault.retrieve(gcm_key)
    assert exc_io.value.status_code == 503
    assert "internal path" not in str(exc_io.value.detail)

    # Missing key in non-test environment must fail closed
    monkeypatch.setattr(settings, "ENVIRONMENT", "staging")
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_ENCRYPTION_KEY", "")
    with pytest.raises(HTTPException) as exc_nokey:
        EncryptedMedicalVault()
    assert exc_nokey.value.status_code == 503


@pytest.mark.asyncio
async def test_03_imaging_upload_db_failure_rolls_back_and_cleans_orphan_file(
    db_session: AsyncSession, isolated_vault_storage, monkeypatch
):
    patient, _ = await _seed_user(db_session, Role.PATIENT, "rollback_pat", "Rollback Patient")
    db_session.add(PatientProfile(id=uuid.uuid4(), user_id=patient.id))
    await db_session.commit()

    service = ImagingService(db_session)
    # Create an existing valid vault asset that must survive a later failure
    prior_key, _ = service.vault.store(PNG_BYTES)
    prior_path = service.vault.resolve_path(prior_key)
    assert prior_path.exists()

    before_files = set(isolated_vault_storage.iterdir())

    async def _fail_commit():
        raise RuntimeError("simulated database failure during upload persistence")

    monkeypatch.setattr(db_session, "commit", _fail_commit)

    with pytest.raises(RuntimeError, match="simulated database failure"):
        await service.upload_document(
            patient,
            filename="xray_rollback.png",
            data=PNG_BYTES,
            document_type="IMAGING_STUDY",
        )

    after_files = set(isolated_vault_storage.iterdir())
    # Newly created ciphertext blob deleted; prior file intact
    assert after_files == before_files
    assert prior_path.exists()


# ---------------------------------------------------------------------------
# 2. Upload Bounds, Spoofing, Filename Sanitization & Corrupted PDF Verify
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_04_bounded_upload_413_magic_bytes_and_filename_sanitization(
    client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    pat_user, pat_pw = await _seed_user(db_session, Role.PATIENT, "up_sec_pat", "Upload Security Patient")
    db_session.add(PatientProfile(id=uuid.uuid4(), user_id=pat_user.id))
    await db_session.commit()
    token = await _login(client, pat_user.email, pat_pw)

    settings = get_settings()
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_MAX_BYTES", 64)

    oversized_pdf = b"%PDF-1.4\n" + (b"A" * 128) + b"\n%%EOF"
    oversized_png = PNG_BYTES + (b"\x00" * 64)

    # All three upload entrypoints must reject > MAX_DOCUMENT_SIZE_BYTES with 413
    r_doc = await client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("big.pdf", oversized_pdf, "application/pdf")},
        data={"document_type": "MEDICAL_RECORD"},
    )
    assert r_doc.status_code == 413

    r_img = await client.post(
        "/api/v1/imaging/studies",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("big.png", oversized_png, "image/png")},
        data={"modality": "X_RAY"},
    )
    assert r_img.status_code == 413

    r_ai = await client.post(
        "/api/v1/medical-ai/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"document": ("big.png", oversized_png, "image/png")},
    )
    assert r_ai.status_code == 413

    # Restore size limit and verify path-traversal & CRLF sanitization + download headers
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_MAX_BYTES", 10 * 1024 * 1024)
    sanitized_hdr = safe_download_filename('../../evil"\r\nX-Injected: true.pdf')
    assert sanitized_hdr == "evil___X-Injected__true.pdf"
    assert "\r" not in sanitized_hdr and "\n" not in sanitized_hdr and ".." not in sanitized_hdr

    # Spoofed MIME/signature must fail 415
    spoof = await client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("fake.png", b"%PDF-1.4\nfake\n%%EOF", "image/png")},
        data={"document_type": "MEDICAL_RECORD"},
    )
    assert spoof.status_code == 415

    # Traversal filename succeeds safely with sanitized Content-Disposition & security headers
    up_ok = await client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("../../etc/passwd.pdf", PDF_BYTES, "application/pdf")},
        data={"document_type": "MEDICAL_RECORD"},
    )
    assert up_ok.status_code == 201, up_ok.text
    doc_payload = up_ok.json()["data"]
    assert doc_payload["file_name"] == "passwd.pdf"
    doc_id = doc_payload["id"]

    dl = await client.get(
        f"/api/v1/documents/{doc_id}/download",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert dl.status_code == 200
    assert dl.headers.get("content-type", "").startswith("application/pdf")
    assert 'filename="passwd.pdf"' in dl.headers.get("content-disposition", "")
    assert "\r" not in dl.headers.get("content-disposition", "")
    assert "\n" not in dl.headers.get("content-disposition", "")
    assert dl.headers.get("x-content-type-options") == "nosniff"
    assert dl.headers.get("content-security-policy") == "sandbox"
    assert "no-store" in dl.headers.get("cache-control", "")


# ---------------------------------------------------------------------------
# 3. Hospital Isolation, Deleted/Revoked Blocking & PDF Headers
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_05_hospital_admin_and_radiologist_isolation_and_deleted_document_blocking(
    client: AsyncClient, db_session: AsyncSession
):
    # Hospitals A & B admins + unbound admin
    ha_a_user, ha_a_pw = await _seed_user(db_session, Role.HOSPITAL_ADMIN, "ha_a", "Admin Alpha")
    ha_b_user, ha_b_pw = await _seed_user(db_session, Role.HOSPITAL_ADMIN, "ha_b", "Admin Beta")
    ha_unb_user, ha_unb_pw = await _seed_user(db_session, Role.HOSPITAL_ADMIN, "ha_u", "Admin Unbound")
    hosp_a = await _seed_hospital(db_session, ha_a_user.id, "Hospital Alpha")
    hosp_b = await _seed_hospital(db_session, ha_b_user.id, "Hospital Beta")

    # Radiologist bound to Hospital A, Doctor bound to Hospital B
    rad_a_user, rad_a_pw = await _seed_user(db_session, Role.RADIOLOGIST, "rad_a", "Rad Alpha")
    doc_b_user, doc_b_pw = await _seed_user(db_session, Role.DOCTOR, "doc_b", "Doc Beta")
    db_session.add(
        HrStaffMember(
            user_id=rad_a_user.id,
            hospital_id=hosp_a.id,
            employee_code=f"RAD-{uuid.uuid4().hex[:6]}",
            full_name=rad_a_user.full_name,
            email=rad_a_user.email,
            role_title="Radiologist",
            department="Radiology",
        )
    )
    db_session.add(
        DoctorProfile(
            id=uuid.uuid4(),
            user_id=doc_b_user.id,
            hospital_id=hosp_b.id,
            specialty="Radiology",
            registration_number=f"REG-{uuid.uuid4().hex[:6]}",
            verification=VerificationStatus.VERIFIED,
        )
    )

    # Patient admitted/recorded at Hospital A only
    pat_user, pat_pw = await _seed_user(db_session, Role.PATIENT, "iso_pat", "Alpha Patient")
    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_user.id)
    db_session.add(pat)
    await db_session.flush()
    mr_a = MedicalRecord(
        id=uuid.uuid4(),
        patient_id=pat.id,
        hospital_id=hosp_a.id,
        record_type="IMAGING_STUDY",
        title="Alpha Chest Study",
    )
    db_session.add(mr_a)
    await db_session.commit()

    tok_pat = await _login(client, pat_user.email, pat_pw)
    tok_ha_a = await _login(client, ha_a_user.email, ha_a_pw)
    tok_ha_b = await _login(client, ha_b_user.email, ha_b_pw)
    tok_ha_unb = await _login(client, ha_unb_user.email, ha_unb_pw)
    tok_rad_a = await _login(client, rad_a_user.email, rad_a_pw)
    tok_doc_b = await _login(client, doc_b_user.email, doc_b_pw)

    # Upload imaging study linked to Hospital A's medical_record_id
    up_study = await client.post(
        "/api/v1/imaging/studies",
        headers={"Authorization": f"Bearer {tok_pat}"},
        files={"file": ("chest_alpha.png", PNG_BYTES, "image/png")},
        data={
            "modality": "X_RAY",
            "body_site": "CHEST",
            "medical_record_id": str(mr_a.id),
        },
    )
    assert up_study.status_code == 201, up_study.text
    study_id = up_study.json()["id"]
    doc_id = up_study.json()["documentId"]

    # DocumentVault: Admin A allowed; Admin B and Unbound Admin denied 403
    assert (
        await client.get(f"/api/v1/documents/{doc_id}/download", headers={"Authorization": f"Bearer {tok_ha_a}"})
    ).status_code == 200
    assert (
        await client.get(f"/api/v1/documents/{doc_id}/download", headers={"Authorization": f"Bearer {tok_ha_b}"})
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/documents/{doc_id}/download", headers={"Authorization": f"Bearer {tok_ha_unb}"})
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/documents?patient_id={pat.id}", headers={"Authorization": f"Bearer {tok_ha_b}"})
    ).status_code == 403

    # Imaging endpoints: Radiologist A (own hospital) & Admin A allowed; Admin B & Doctor B (cross-hospital) denied 403
    assert (
        await client.get(f"/api/v1/imaging/studies/{study_id}", headers={"Authorization": f"Bearer {tok_rad_a}"})
    ).status_code == 200
    assert (
        await client.get(
            f"/api/v1/medical-ai/documents/{doc_id}/download",
            headers={"Authorization": f"Bearer {tok_rad_a}"},
        )
    ).status_code == 200
    assert (
        await client.get(f"/api/v1/imaging/studies/{study_id}", headers={"Authorization": f"Bearer {tok_doc_b}"})
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/medical-ai/documents/{doc_id}/download",
            headers={"Authorization": f"Bearer {tok_ha_b}"},
        )
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/medical-ai/documents/{doc_id}/download",
            headers={"Authorization": f"Bearer {tok_doc_b}"},
        )
    ).status_code == 403

    # Queue analysis -> creates PENDING_REVIEW result; verify hospital-scoped pending reviews
    an_res = await client.post(
        f"/api/v1/imaging/studies/{study_id}/analyze",
        headers={"Authorization": f"Bearer {tok_pat}"},
    )
    assert an_res.status_code == 200
    pending_rad_a = await client.get(
        "/api/v1/medical-ai/reviews/pending",
        headers={"Authorization": f"Bearer {tok_rad_a}"},
    )
    assert pending_rad_a.status_code == 200
    assert any(item["documentId"] == doc_id for item in pending_rad_a.json()["data"])

    pending_doc_b = await client.get(
        "/api/v1/medical-ai/reviews/pending",
        headers={"Authorization": f"Bearer {tok_doc_b}"},
    )
    assert pending_doc_b.status_code == 200
    assert all(item["documentId"] != doc_id for item in pending_doc_b.json()["data"])

    # Revoke / Soft-delete document -> blocked with 404 across all download/study endpoints
    doc_row = await db_session.get(MedicalDocument, uuid.UUID(doc_id))
    assert doc_row is not None
    doc_row.status = "REVOKED"
    await db_session.commit()

    assert (
        await client.get(f"/api/v1/documents/{doc_id}/download", headers={"Authorization": f"Bearer {tok_pat}"})
    ).status_code == 404
    assert (
        await client.get(
            f"/api/v1/medical-ai/documents/{doc_id}/download",
            headers={"Authorization": f"Bearer {tok_pat}"},
        )
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/imaging/studies/{study_id}", headers={"Authorization": f"Bearer {tok_pat}"})
    ).status_code == 404


# ---------------------------------------------------------------------------
# 4. Signed Lab/Rx PDF Headers, Corrupted PDF Verify & Zero PHI in Audit
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_06_lab_and_rx_pdf_download_headers_corrupted_verify_and_audit_safety(
    client: AsyncClient, db_session: AsyncSession, isolated_vault_storage
):
    pat_user, pat_pw = await _seed_user(db_session, Role.PATIENT, "pdf_pat", "PDF Security Patient")
    other_pat_user, other_pat_pw = await _seed_user(db_session, Role.PATIENT, "pdf_other", "Unrelated Patient")
    doc_user, doc_pw = await _seed_user(db_session, Role.DOCTOR, "pdf_doc", "PDF Ordering Doctor")
    lab_user, lab_pw = await _seed_user(db_session, Role.LAB_ADMIN, "pdf_lab", "Lab Reviewer")

    pat = PatientProfile(id=uuid.uuid4(), user_id=pat_user.id)
    other_pat = PatientProfile(id=uuid.uuid4(), user_id=other_pat_user.id)
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_user.id,
        specialty="Internal Medicine",
        registration_number=f"DOC-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    lab = Laboratory(
        id=uuid.uuid4(),
        name="Precision Lab",
        registration_number=f"NABL-{uuid.uuid4().hex[:6]}",
        address="100 Clinical Way",
        city="Boston",
        state="MA",
        phone="+15550199999",
        email=lab_user.email,
        verification_status="VERIFIED",
    )
    med = Medicine(
        id=uuid.uuid4(),
        name="Metformin",
        generic_name="Metformin HCl",
        strength="500mg",
        dosage_form="Tablet",
        prescription_required=True,
    )
    db_session.add_all([pat, other_pat, doc, lab, med])
    await db_session.flush()

    test = LabTest(
        id=uuid.uuid4(),
        laboratory_id=lab.id,
        name="HbA1c",
        code="HBA1C",
        description="Glycated Hemoglobin",
        price=45.0,
    )
    db_session.add(test)
    await db_session.flush()

    order = LabOrder(
        id=uuid.uuid4(),
        patient_id=pat.id,
        doctor_id=doc.id,
        laboratory_id=lab.id,
        status=LabOrderStatus.COMPLETED.value,
    )
    rx = Prescription(
        id=uuid.uuid4(),
        patient_id=pat.id,
        doctor_id=doc.id,
        status="active",
        notes="Take after meals",
    )
    db_session.add_all([order, rx])
    await db_session.flush()
    db_session.add_all(
        [
            LabResult(
                id=uuid.uuid4(),
                lab_order_id=order.id,
                lab_test_id=test.id,
                result_value="5.6",
                unit="%",
                reference_range="4.0 - 5.6",
                status=LabResultStatus.COMPLETED.value,
            ),
            PrescriptionItem(
                id=uuid.uuid4(),
                prescription_id=rx.id,
                medicine_id=med.id,
                dosage="500mg",
                frequency="Twice daily",
                duration="30 days",
                route="Oral",
                instructions="After food",
            ),
        ]
    )
    await db_session.commit()

    tok_pat = await _login(client, pat_user.email, pat_pw)
    tok_other = await _login(client, other_pat_user.email, other_pat_pw)
    tok_doc = await _login(client, doc_user.email, doc_pw)
    tok_lab = await _login(client, lab_user.email, lab_pw)

    # Finalize Lab PDF & Rx PDF (and verify unauthorized sealing denied)
    lab_fin = await client.post(
        f"/api/v1/diagnostics/orders/{order.id}/report",
        headers={"Authorization": f"Bearer {tok_lab}"},
    )
    assert lab_fin.status_code in (200, 201), lab_fin.text
    report_id = lab_fin.json()["report_id"]

    rx_seal_denied = await client.post(
        f"/api/v1/prescriptions/{rx.id}/report",
        headers={"Authorization": f"Bearer {tok_other}"},
    )
    assert rx_seal_denied.status_code == 403

    rx_seal = await client.post(
        f"/api/v1/prescriptions/{rx.id}/report",
        headers={"Authorization": f"Bearer {tok_doc}"},
    )
    assert rx_seal.status_code in (200, 201), rx_seal.text

    rx_dl = await client.get(
        f"/api/v1/prescriptions/{rx.id}/pdf",
        headers={"Authorization": f"Bearer {tok_pat}"},
    )
    assert rx_dl.status_code == 200
    assert rx_dl.content.startswith(b"%PDF-")
    assert rx_dl.headers.get("x-content-type-options") == "nosniff"
    assert rx_dl.headers.get("content-security-policy") == "sandbox"
    assert "no-store" in rx_dl.headers.get("cache-control", "")

    # Unauthorized patient denied Rx PDF (403) and Lab PDF (403/404 anti-enumeration) endpoints
    assert (
        await client.get(f"/api/v1/prescriptions/{rx.id}/pdf", headers={"Authorization": f"Bearer {tok_other}"})
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/diagnostics/orders/{order.id}/report/pdf",
            headers={"Authorization": f"Bearer {tok_other}"},
        )
    ).status_code in (403, 404)
    assert (
        await client.get(
            f"/api/v1/diagnostics/reports/{report_id}/pdf",
            headers={"Authorization": f"Bearer {tok_other}"},
        )
    ).status_code in (403, 404)
    assert (
        await client.get(
            f"/api/v1/ehr/reports/{report_id}/pdf",
            headers={"Authorization": f"Bearer {tok_other}"},
        )
    ).status_code in (403, 404)

    # Authorized security headers on diagnostics & ehr PDF endpoints
    for path in (
        f"/api/v1/diagnostics/orders/{order.id}/report/pdf",
        f"/api/v1/diagnostics/reports/{report_id}/pdf",
        f"/api/v1/ehr/reports/{report_id}/pdf",
    ):
        res_pdf = await client.get(path, headers={"Authorization": f"Bearer {tok_doc}"})
        assert res_pdf.status_code == 200
        assert res_pdf.headers.get("x-content-type-options") == "nosniff"
        assert res_pdf.headers.get("content-security-policy") == "sandbox"
        assert "no-store" in res_pdf.headers.get("cache-control", "")

    # Upload & corrupt vault PDF ciphertext -> /documents/{id}/verify cleanly flags integrity failure
    up_pdf = await client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {tok_pat}"},
        files={"file": ("verify_test.pdf", PDF_BYTES, "application/pdf")},
        data={"document_type": "MEDICAL_RECORD"},
    )
    assert up_pdf.status_code == 201
    vdoc_id = up_pdf.json()["data"]["id"]
    vdoc_row = await db_session.get(MedicalDocument, uuid.UUID(vdoc_id))
    assert vdoc_row and vdoc_row.storage_key
    vault_file = EncryptedMedicalVault().resolve_path(vdoc_row.storage_key)
    vault_file.write_bytes(b"corrupted-not-valid-mnx1-ciphertext")

    verify_corrupt = await client.get(
        f"/api/v1/documents/{vdoc_id}/verify",
        headers={"Authorization": f"Bearer {tok_pat}"},
    )
    assert verify_corrupt.status_code == 200
    v_body = verify_corrupt.json()["data"]
    assert v_body["verified"] is False
    assert v_body["integrity_status"] == "INTEGRITY_FAILED"

    # Confirm AuditLog records contain zero plaintext PHI or vault secrets
    audit_rows = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.action.in_(
                    (
                        "DOCUMENT_DOWNLOADED",
                        "DOCUMENT_INTEGRITY_VERIFIED",
                        "PRESCRIPTION_PDF_SEALED",
                    )
                )
            )
        )
    ).scalars().all()
    assert len(audit_rows) >= 2
    for entry in audit_rows:
        meta_str = str(entry.log_metadata or {})
        assert "Take after meals" not in meta_str
        assert "Metformin" not in meta_str
        assert "MNX1" not in meta_str
