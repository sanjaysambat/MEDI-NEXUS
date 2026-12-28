"""MediNexus AI API v2 - Phase 6 Document Vault, Consent Alias & Rx PDF Interoperability Tests."""

from datetime import datetime, timedelta, timezone
import hashlib
import uuid

from cryptography.fernet import Fernet
from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.audit import AuditLog
from app.models.consent import Consent
from app.models.diagnostic_order import LabOrder
from app.models.diagnostic_report import LabResult
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.imaging import MedicalDocument
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine
from app.models.prescription import Prescription
from app.models.prescription_item import PrescriptionItem
from app.models.user import Role, User
from app.services.medical_vault import EncryptedMedicalVault


@pytest.fixture(autouse=True)
def isolated_vault_and_key(tmp_path, monkeypatch):
    vault_dir = tmp_path / "phase6_vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    key = Fernet.generate_key().decode("ascii")
    settings = get_settings()
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_STORAGE_PATH", str(vault_dir))
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_ENCRYPTION_KEY", key)
    return vault_dir, key


async def _login(client: AsyncClient, email: str, password: str) -> str:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


async def _seed_user(
    db: AsyncSession, role: Role, prefix: str, full_name: str
) -> tuple[User, str]:
    pw = "ValidPassword#123"
    u = User(
        id=uuid.uuid4(),
        email=f"{prefix}_{uuid.uuid4().hex[:6]}@medinexus.org",
        hashed_password=hash_password(pw),
        full_name=full_name,
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u, pw


@pytest.mark.asyncio
async def test_01_aes256gcm_upload_preview_download_and_verify(
    client: AsyncClient, db_session: AsyncSession, isolated_vault_and_key
):
    vault_dir, _ = isolated_vault_and_key
    p_user, p_pw = await _seed_user(db_session, Role.PATIENT, "pat1", "Alice Patient")
    patient = PatientProfile(id=uuid.uuid4(), user_id=p_user.id, gender="FEMALE")
    db_session.add(patient)
    await db_session.commit()

    token = await _login(client, p_user.email, p_pw)
    pdf_payload = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
    expected_hash = hashlib.sha256(pdf_payload).hexdigest()

    up = await client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("discharge_summary.pdf", pdf_payload, "application/pdf")},
        data={"document_type": "DISCHARGE_SUMMARY"},
    )
    assert up.status_code == 201, up.text
    doc_data = up.json()["data"]
    assert doc_data["checksum"] == expected_hash
    assert doc_data["patient_id"] == str(patient.id)

    # Encrypted file on disk must use AES-256-GCM MNX1 envelope, not plaintext
    doc_row = await db_session.get(MedicalDocument, uuid.UUID(doc_data["id"]))
    assert doc_row is not None and doc_row.storage_key
    raw_disk = (vault_dir / doc_row.storage_key).read_bytes()
    assert raw_disk.startswith(b"MNX1")
    assert b"%PDF-1.4" not in raw_disk

    # Preview & download return exact decrypted bytes
    dl = await client.get(
        f"/api/v1/documents/{doc_row.id}/download",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert dl.status_code == 200
    assert dl.content == pdf_payload

    prev = await client.get(
        f"/api/v1/documents/{doc_row.id}/preview",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert prev.status_code == 200
    assert prev.content == pdf_payload

    # Cryptographic integrity check
    ver = await client.get(
        f"/api/v1/documents/{doc_row.id}/verify?expected_sha256={expected_hash}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ver.status_code == 200
    assert ver.json()["data"]["verified"] is True
    assert ver.json()["data"]["pdf_checksum_valid"] is True
    assert ver.json()["data"]["supplied_file_match"] is True


@pytest.mark.asyncio
async def test_02_legacy_fernet_backward_compatibility(isolated_vault_and_key):
    vault_dir, key = isolated_vault_and_key
    legacy_fernet = Fernet(key.encode("ascii"))
    plaintext = b"%PDF-1.4 legacy-encrypted-content %%EOF"
    legacy_cipher = legacy_fernet.encrypt(plaintext)
    key_hex = f"{uuid.uuid4().hex}.enc"
    (vault_dir / key_hex).write_bytes(legacy_cipher)

    vault = EncryptedMedicalVault()
    decrypted = vault.retrieve(key_hex, expected_checksum=hashlib.sha256(plaintext).hexdigest())
    assert decrypted == plaintext


@pytest.mark.asyncio
async def test_03_invalid_file_and_cross_patient_idor_blocked(
    client: AsyncClient, db_session: AsyncSession
):
    p1_user, p1_pw = await _seed_user(db_session, Role.PATIENT, "idor1", "Patient One")
    p2_user, p2_pw = await _seed_user(db_session, Role.PATIENT, "idor2", "Patient Two")
    db_session.add(PatientProfile(id=uuid.uuid4(), user_id=p1_user.id))
    db_session.add(PatientProfile(id=uuid.uuid4(), user_id=p2_user.id))
    await db_session.commit()

    t1 = await _login(client, p1_user.email, p1_pw)
    t2 = await _login(client, p2_user.email, p2_pw)

    # Executable masquerading as PDF must fail 415
    bad = await client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {t1}"},
        files={"file": ("malware.pdf", b"MZ\x90\x00not-a-pdf", "application/pdf")},
        data={"document_type": "MEDICAL_RECORD"},
    )
    assert bad.status_code == 415

    good = await client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {t1}"},
        files={"file": ("valid.txt", b"Patient clinical notes", "text/plain")},
        data={"document_type": "CLINICAL_DOCUMENT"},
    )
    assert good.status_code == 201
    doc_id = good.json()["data"]["id"]

    # Cross-patient access denied & audited
    idor = await client.get(
        f"/api/v1/documents/{doc_id}/download",
        headers={"Authorization": f"Bearer {t2}"},
    )
    assert idor.status_code == 403


@pytest.mark.asyncio
async def test_04_consent_alias_scope_filtering_and_revocation(
    client: AsyncClient, db_session: AsyncSession
):
    p_user, p_pw = await _seed_user(db_session, Role.PATIENT, "c_pat", "Consent Patient")
    d_user, d_pw = await _seed_user(db_session, Role.DOCTOR, "c_doc", "External Doctor")
    pat = PatientProfile(id=uuid.uuid4(), user_id=p_user.id)
    doc_prof = DoctorProfile(
        id=uuid.uuid4(),
        user_id=d_user.id,
        specialty="Internal Medicine",
        registration_number=f"REG-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    db_session.add_all([pat, doc_prof])
    await db_session.commit()

    p_tok = await _login(client, p_user.email, p_pw)
    d_tok = await _login(client, d_user.email, d_pw)

    up_lab = await client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {p_tok}"},
        files={"file": ("cbc.pdf", b"%PDF-1.4\n%lab\n%%EOF", "application/pdf")},
        data={"document_type": "LAB_REPORT"},
    )
    assert up_lab.status_code == 201
    lab_doc_id = up_lab.json()["data"]["id"]

    up_rx = await client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {p_tok}"},
        files={"file": ("rx.pdf", b"%PDF-1.4\n%rx\n%%EOF", "application/pdf")},
        data={"document_type": "PRESCRIPTION"},
    )
    assert up_rx.status_code == 201
    rx_doc_id = up_rx.json()["data"]["id"]

    # No consent yet -> external doctor blocked
    denied = await client.get(
        f"/api/v1/documents?patient_id={pat.id}",
        headers={"Authorization": f"Bearer {d_tok}"},
    )
    assert denied.status_code == 403

    # Grant LAB_REPORT-only consent via singular /api/v1/consent + duration_days
    grant = await client.post(
        "/api/v1/consent",
        headers={"Authorization": f"Bearer {p_tok}"},
        json={
            "recipient_doctor_id": str(doc_prof.id),
            "consent_type": "LAB_REPORT",
            "purpose": "Second opinion on blood panel",
            "duration_days": 14,
        },
    )
    assert grant.status_code == 201, grant.text
    consent_id = grant.json()["id"]

    # External doctor can list & access LAB_REPORT, cannot download PRESCRIPTION
    allowed_list = await client.get(
        f"/api/v1/documents?patient_id={pat.id}",
        headers={"Authorization": f"Bearer {d_tok}"},
    )
    assert allowed_list.status_code == 200
    listed_ids = {item["id"] for item in allowed_list.json()["items"]}
    assert lab_doc_id in listed_ids
    assert rx_doc_id not in listed_ids

    dl_rx = await client.get(
        f"/api/v1/documents/{rx_doc_id}/download",
        headers={"Authorization": f"Bearer {d_tok}"},
    )
    assert dl_rx.status_code == 403

    # Revoke via singular /api/v1/consent/{id}/revoke -> immediate block
    rev = await client.post(
        f"/api/v1/consent/{consent_id}/revoke",
        headers={"Authorization": f"Bearer {p_tok}"},
    )
    assert rev.status_code == 200
    assert rev.json()["is_active"] is False

    dl_after = await client.get(
        f"/api/v1/documents/{lab_doc_id}/download",
        headers={"Authorization": f"Bearer {d_tok}"},
    )
    assert dl_after.status_code == 403


@pytest.mark.asyncio
async def test_05_rx_pdf_seal_download_verify_and_idempotency(
    client: AsyncClient, db_session: AsyncSession
):
    p_user, p_pw = await _seed_user(db_session, Role.PATIENT, "rx_pat", "Rx Patient")
    d_user, d_pw = await _seed_user(db_session, Role.DOCTOR, "rx_doc", "Rx Doctor")
    ph_user, ph_pw = await _seed_user(db_session, Role.PHARMACY_ADMIN, "rx_ph", "Pharmacist")

    pat = PatientProfile(id=uuid.uuid4(), user_id=p_user.id)
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=d_user.id,
        specialty="Cardiology",
        registration_number=f"DOC-{uuid.uuid4().hex[:6]}",
        verification=VerificationStatus.VERIFIED,
    )
    med = Medicine(
        id=uuid.uuid4(),
        name="Atorvastatin",
        generic_name="Atorvastatin Calcium",
        strength="20mg",
        dosage_form="Tablet",
        prescription_required=True,
    )
    db_session.add_all([pat, doc, med])
    await db_session.flush()

    rx = Prescription(
        id=uuid.uuid4(),
        patient_id=pat.id,
        doctor_id=doc.id,
        status="active",
        issued_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        notes="Take once nightly",
    )
    db_session.add(rx)
    await db_session.flush()
    db_session.add(
        PrescriptionItem(
            id=uuid.uuid4(),
            prescription_id=rx.id,
            medicine_id=med.id,
            dosage="20mg",
            frequency="Once daily",
            duration="30 days",
            route="Oral",
            instructions="Take after dinner",
        )
    )
    mr = MedicalRecord(
        id=uuid.uuid4(),
        patient_id=pat.id,
        doctor_id=doc.id,
        record_type="clinical",
        title="Lipid Follow-Up",
    )
    db_session.add(mr)
    await db_session.commit()

    d_tok = await _login(client, d_user.email, d_pw)
    p_tok = await _login(client, p_user.email, p_pw)
    ph_tok = await _login(client, ph_user.email, ph_pw)

    # Seal Rx PDF via /pharmacy/prescriptions/{id}/report
    seal1 = await client.post(
        f"/api/v1/pharmacy/prescriptions/{rx.id}/report",
        headers={"Authorization": f"Bearer {d_tok}"},
    )
    assert seal1.status_code == 201, seal1.text
    doc_id = seal1.json()["id"]

    # Repeat seal is idempotent and does not overwrite original finalized PDF
    seal2 = await client.post(
        f"/api/v1/prescriptions/{rx.id}/report",
        headers={"Authorization": f"Bearer {ph_tok}"},
    )
    assert seal2.status_code == 201
    assert seal2.json()["id"] == doc_id

    # Patient downloads & verifies PDF integrity
    pdf_res = await client.get(
        f"/api/v1/pharmacy/prescriptions/{rx.id}/pdf",
        headers={"Authorization": f"Bearer {p_tok}"},
    )
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-1.4")

    ver = await client.get(
        f"/api/v1/prescriptions/{rx.id}/verify",
        headers={"Authorization": f"Bearer {p_tok}"},
    )
    assert ver.status_code == 200
    vbody = ver.json()
    assert vbody["verified"] is True
    assert vbody["hmac_seal_valid"] is True
    assert vbody["pki_digital_signature_available"] is False

    # Link document to MedicalRecord
    lnk = await client.post(
        f"/api/v1/documents/{doc_id}/link",
        headers={"Authorization": f"Bearer {d_tok}"},
        json={"medical_record_id": str(mr.id)},
    )
    assert lnk.status_code == 200
    assert lnk.json()["data"]["medical_record_id"] == str(mr.id)


@pytest.mark.asyncio
async def test_06_link_lab_report_and_verify_via_documents(
    client: AsyncClient, db_session: AsyncSession
):
    p_user, p_pw = await _seed_user(db_session, Role.PATIENT, "lr_pat", "Lab Patient")
    l_user, l_pw = await _seed_user(db_session, Role.LAB_ADMIN, "lr_lab", "Lab Admin")
    pat = PatientProfile(id=uuid.uuid4(), user_id=p_user.id)
    lab = Laboratory(
        id=uuid.uuid4(),
        name="Metro Clinical Lab",
        registration_number=f"LAB-{uuid.uuid4().hex[:6]}",
        email=l_user.email,
        verification_status="verified",
    )
    test = LabTest(
        id=uuid.uuid4(),
        laboratory_id=lab.id,
        name="Fasting Glucose",
        code="GLU",
    )
    db_session.add_all([pat, lab, test])
    await db_session.flush()

    order = LabOrder(
        id=uuid.uuid4(),
        patient_id=pat.id,
        laboratory_id=lab.id,
        status="completed",
        order_notes="Routine metabolic screen",
    )
    db_session.add(order)
    await db_session.flush()
    db_session.add(
        LabResult(
            id=uuid.uuid4(),
            lab_order_id=order.id,
            lab_test_id=test.id,
            result_value="92",
            unit="mg/dL",
            reference_range="70 - 99 mg/dL",
            status="verified",
        )
    )
    await db_session.commit()

    l_tok = await _login(client, l_user.email, l_pw)
    p_tok = await _login(client, p_user.email, p_pw)

    sealed = await client.post(
        f"/api/v1/documents/link-lab-report/{order.id}",
        headers={"Authorization": f"Bearer {l_tok}"},
    )
    assert sealed.status_code == 201, sealed.text
    doc_id = sealed.json()["data"]["id"]

    # Patient lists via /api/v1/documents and verifies integrity
    listed = await client.get(
        "/api/v1/documents?document_type=LAB_REPORT",
        headers={"Authorization": f"Bearer {p_tok}"},
    )
    assert listed.status_code == 200
    assert any(d["id"] == doc_id for d in listed.json()["items"])

    ver = await client.get(
        f"/api/v1/documents/{doc_id}/verify",
        headers={"Authorization": f"Bearer {p_tok}"},
    )
    assert ver.status_code == 200
    assert ver.json()["data"]["verified"] is True
    assert ver.json()["data"]["hmac_seal_valid"] is True
