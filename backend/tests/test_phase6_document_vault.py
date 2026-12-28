import uuid
from datetime import datetime, timedelta, timezone

import pypdfium2 as pdfium
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.clinical import Consent, LabResult, MedicalRecord, MedicalReport
from app.models.medical_ai import MedicalDocument
from app.models.profiles import DoctorProfile, PatientProfile, Verification
from app.models.user import Role, User
from tests.conftest import auth, signup


def _configure_vault(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(
        settings,
        "medical_document_encryption_key",
        Fernet.generate_key().decode("ascii"),
    )
    monkeypatch.setattr(settings, "medical_document_storage_path", str(tmp_path))


def _minimal_valid_pdf(text: str = "Clinical Discharge Summary") -> bytes:
    from app.services.pdf_generator import _PdfLine, _build_pdf_document

    return _build_pdf_document(text, [_PdfLine(text, bold=True, size=12)])


@pytest.fixture
async def vault_setup(client, monkeypatch, tmp_path):
    _configure_vault(monkeypatch, tmp_path)

    admin_tok = await signup(client, "admin.v@medinexus.health", "PATIENT", "Sys Admin")
    lab_admin_tok = await signup(client, "labadmin.v@medinexus.health", "PATIENT", "Lab Admin")
    pharm_admin_tok = await signup(client, "pharm.v@medinexus.health", "PATIENT", "Pharm Admin")
    doc_primary_tok = await signup(client, "dr.primary.v@medinexus.health", "DOCTOR", "Dr. Primary")
    doc_ext_tok = await signup(client, "dr.external.v@medinexus.health", "DOCTOR", "Dr. External")
    alice_tok = await signup(client, "alice.v@medinexus.health", "PATIENT", "Alice Vault")
    bob_tok = await signup(client, "bob.v@medinexus.health", "PATIENT", "Bob Other")

    async with SessionLocal() as s:
        u_admin = (await s.execute(select(User).where(User.email == "admin.v@medinexus.health"))).scalar_one()
        u_admin.role = Role.SYSTEM_ADMIN

        u_lab = (await s.execute(select(User).where(User.email == "labadmin.v@medinexus.health"))).scalar_one()
        u_lab.role = Role.LAB_ADMIN

        u_pharm = (await s.execute(select(User).where(User.email == "pharm.v@medinexus.health"))).scalar_one()
        u_pharm.role = Role.PHARMACY_ADMIN

        d_pri = (await s.execute(select(DoctorProfile).join(User).where(User.email == "dr.primary.v@medinexus.health"))).scalar_one()
        d_pri.verification = Verification.VERIFIED

        d_ext = (await s.execute(select(DoctorProfile).join(User).where(User.email == "dr.external.v@medinexus.health"))).scalar_one()
        d_ext.verification = Verification.VERIFIED

        p_a = (await s.execute(select(PatientProfile).join(User).where(User.email == "alice.v@medinexus.health"))).scalar_one()
        p_b = (await s.execute(select(PatientProfile).join(User).where(User.email == "bob.v@medinexus.health"))).scalar_one()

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
        alice_id = str(p_a.id)
        bob_id = str(p_b.id)
        appt_id = str(appt.id)

    # Seed Lab + Test + Order + Completed/Published Lab Report (auto-seals PDF!)
    lab_res = await client.post(
        "/api/v1/laboratory",
        json={"name": "Vault Diagnostics", "registrationNumber": "VLAB-01", "city": "Chennai", "state": "TN"},
        headers=auth(admin_tok),
    )
    assert lab_res.status_code == 201, lab_res.text
    lab_id = lab_res.json()["data"]["id"]

    test_res = await client.post(
        f"/api/v1/laboratory/{lab_id}/tests",
        json={"name": "Complete Blood Count", "code": "CBC-V1", "price": 400.0},
        headers=auth(admin_tok),
    )
    assert test_res.status_code == 201, test_res.text
    test_id = test_res.json()["data"]["id"]

    order_res = await client.post(
        "/api/v1/laboratory/orders",
        json={"patientId": alice_id, "laboratoryId": lab_id, "testIds": [test_id], "orderNotes": "Routine CBC"},
        headers=auth(doc_primary_tok),
    )
    assert order_res.status_code == 201, order_res.text
    lab_order_id = order_res.json()["data"]["id"]
    lab_result_id = order_res.json()["data"]["results"][0]["id"]

    assert (
        await client.put(
            f"/api/v1/laboratory/orders/{lab_order_id}/results",
            json={"results": [{"resultId": lab_result_id, "resultValue": "13.8", "unit": "g/dL", "referenceRange": "12-16", "status": "completed"}]},
            headers=auth(lab_admin_tok),
        )
    ).status_code == 200
    assert (
        await client.patch(
            f"/api/v1/laboratory/orders/{lab_order_id}/status",
            json={"status": "in_progress"},
            headers=auth(lab_admin_tok),
        )
    ).status_code == 200
    assert (
        await client.patch(
            f"/api/v1/laboratory/orders/{lab_order_id}/status",
            json={"status": "completed"},
            headers=auth(lab_admin_tok),
        )
    ).status_code == 200

    # Seed Medicine + Issued Prescription (auto-seals PDF!)
    med_res = await client.post(
        "/api/v1/pharmacy/medicines",
        json={"name": "Metformin 500mg", "genericName": "Metformin", "strength": "500mg", "dosageForm": "Tablet"},
        headers=auth(admin_tok),
    )
    assert med_res.status_code == 201, med_res.text
    med_id = med_res.json()["data"]["id"]

    rx_res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={
            "patientId": alice_id,
            "appointmentId": appt_id,
            "notes": "After meals",
            "items": [{"medicineId": med_id, "dosage": "500mg", "frequency": "BD", "duration": "30 days", "route": "Oral"}],
        },
        headers=auth(doc_primary_tok),
    )
    assert rx_res.status_code == 201, rx_res.text
    rx_id = rx_res.json()["data"]["id"]

    # Retrieve sealed Lab & Rx Document IDs
    async with SessionLocal() as s:
        lab_doc = (
            await s.execute(
                select(MedicalDocument).where(
                    MedicalDocument.patient_id == uuid.UUID(alice_id),
                    MedicalDocument.document_type == "LAB_REPORT",
                )
            )
        ).scalar_one()
        rx_doc = (
            await s.execute(
                select(MedicalDocument).where(
                    MedicalDocument.patient_id == uuid.UUID(alice_id),
                    MedicalDocument.document_type == "PRESCRIPTION",
                )
            )
        ).scalar_one()

    return {
        "tmp_path": tmp_path,
        "admin_tok": admin_tok,
        "lab_admin_tok": lab_admin_tok,
        "pharm_admin_tok": pharm_admin_tok,
        "doc_primary_tok": doc_primary_tok,
        "doc_primary_id": doc_primary_id,
        "doc_ext_tok": doc_ext_tok,
        "doc_ext_id": doc_ext_id,
        "alice_tok": alice_tok,
        "alice_id": alice_id,
        "bob_tok": bob_tok,
        "bob_id": bob_id,
        "lab_order_id": lab_order_id,
        "lab_result_id": lab_result_id,
        "rx_id": rx_id,
        "lab_doc_id": str(lab_doc.id),
        "rx_doc_id": str(rx_doc.id),
    }


# ============================================================================
# 1. Encrypted AES-256-GCM Upload & 2. Invalid File Rejection
# ============================================================================

async def test_valid_encrypted_upload_uses_aes256gcm_and_hides_storage_path(client, vault_setup):
    secret_payload = _minimal_valid_pdf("Confidential Discharge Summary: Patient Alice")
    res = await client.post(
        "/api/v1/documents",
        headers=auth(vault_setup["alice_tok"]),
        data={"document_type": "DISCHARGE_SUMMARY"},
        files={"file": ("../../etc/discharge.pdf", secret_payload, "application/pdf")},
    )
    assert res.status_code == 201, res.text
    doc = res.json()["data"]
    assert doc["documentType"] == "DISCHARGE_SUMMARY"
    assert doc["patientId"] == vault_setup["alice_id"]
    assert doc["fileName"] == "discharge.pdf"  # Path traversal stripped
    assert "storageKey" not in doc
    assert "fileUrl" not in doc

    # Verify disk file uses MNX1 AES-256-GCM envelope and does not leak plaintext
    async with SessionLocal() as s:
        saved = await s.get(MedicalDocument, uuid.UUID(doc["id"]))
        assert saved is not None
        raw_disk = (vault_setup["tmp_path"] / saved.storage_key).read_bytes()
        assert raw_disk.startswith(b"MNX1")
        assert b"Confidential Discharge Summary" not in raw_disk


async def test_invalid_files_are_rejected(client, vault_setup):
    headers = auth(vault_setup["alice_tok"])

    # Unsupported extension
    r_exe = await client.post(
        "/api/v1/documents",
        headers=headers,
        data={"document_type": "CLINICAL_DOCUMENT"},
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert r_exe.status_code == 415

    # Spoofed PDF extension with non-PDF bytes
    r_fake_pdf = await client.post(
        "/api/v1/documents",
        headers=headers,
        data={"document_type": "LAB_REPORT"},
        files={"file": ("fake.pdf", b"not actually pdf content", "application/pdf")},
    )
    assert r_fake_pdf.status_code == 415

    # Empty file
    r_empty = await client.post(
        "/api/v1/documents",
        headers=headers,
        data={"document_type": "LAB_REPORT"},
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert r_empty.status_code == 422

    # Invalid category
    r_cat = await client.post(
        "/api/v1/documents",
        headers=headers,
        data={"document_type": "ADMIN_SECRETS"},
        files={"file": ("ok.pdf", _minimal_valid_pdf(), "application/pdf")},
    )
    assert r_cat.status_code == 422


# ============================================================================
# 3. Patient Ownership & 4. Cross-Patient IDOR Prevention
# ============================================================================

async def test_patient_ownership_preview_download_and_cross_patient_idor(client, vault_setup):
    alice_headers = auth(vault_setup["alice_tok"])
    bob_headers = auth(vault_setup["bob_tok"])
    lab_doc_id = vault_setup["lab_doc_id"]

    # Patient A lists, reads metadata, previews, and downloads
    r_list = await client.get("/api/v1/documents", headers=alice_headers)
    assert r_list.status_code == 200
    assert any(d["id"] == lab_doc_id for d in r_list.json()["data"])

    r_meta = await client.get(f"/api/v1/documents/{lab_doc_id}", headers=alice_headers)
    assert r_meta.status_code == 200

    r_prev = await client.get(f"/api/v1/documents/{lab_doc_id}/preview", headers=alice_headers)
    assert r_prev.status_code == 200
    assert "inline;" in r_prev.headers["content-disposition"]
    assert r_prev.headers["cache-control"] == "no-store"
    assert r_prev.content.startswith(b"%PDF-")

    r_dl = await client.get(f"/api/v1/documents/{lab_doc_id}/download", headers=alice_headers)
    assert r_dl.status_code == 200
    assert "attachment;" in r_dl.headers["content-disposition"]
    assert r_dl.headers["content-security-policy"] == "sandbox"

    # Cross-patient IDOR: Bob cannot upload to Alice, list Alice, or read/preview/download/verify
    assert (
        await client.post(
            "/api/v1/documents",
            headers=bob_headers,
            data={"patient_id": vault_setup["alice_id"], "document_type": "LAB_REPORT"},
            files={"file": ("hack.pdf", _minimal_valid_pdf(), "application/pdf")},
        )
    ).status_code == 403
    assert (await client.get(f"/api/v1/documents?patient_id={vault_setup['alice_id']}", headers=bob_headers)).status_code == 403
    assert (await client.get(f"/api/v1/documents/{lab_doc_id}", headers=bob_headers)).status_code == 403
    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/preview", headers=bob_headers)).status_code == 403
    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/download", headers=bob_headers)).status_code == 403
    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/verify", headers=bob_headers)).status_code == 403


# ============================================================================
# 5, 6, 7. Unauthorized Doctor, Consent Access & Granular Scope Enforcement
# ============================================================================

async def test_doctor_requires_relationship_or_scoped_consent(client, vault_setup):
    ext_headers = auth(vault_setup["doc_ext_tok"])
    pri_headers = auth(vault_setup["doc_primary_tok"])
    alice_id = vault_setup["alice_id"]
    lab_doc_id = vault_setup["lab_doc_id"]
    rx_doc_id = vault_setup["rx_doc_id"]

    # Primary doctor (has appointment) accesses both without consent
    assert (await client.get(f"/api/v1/documents?patient_id={alice_id}", headers=pri_headers)).status_code == 200
    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/download", headers=pri_headers)).status_code == 200

    # External doctor WITHOUT consent is denied everywhere
    assert (await client.get(f"/api/v1/documents?patient_id={alice_id}", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/preview", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/download", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/laboratory/orders/{vault_setup['lab_order_id']}/report/pdf", headers=ext_headers)).status_code == 403

    # Alice uploads a DISCHARGE_SUMMARY and grants LAB_REPORT-only consent to Dr. External
    dis_res = await client.post(
        "/api/v1/documents",
        headers=auth(vault_setup["alice_tok"]),
        data={"document_type": "DISCHARGE_SUMMARY"},
        files={"file": ("discharge.pdf", _minimal_valid_pdf("Ward Discharge"), "application/pdf")},
    )
    assert dis_res.status_code == 201
    dis_doc_id = dis_res.json()["data"]["id"]

    c_res = await client.post(
        "/api/v1/consent",
        headers=auth(vault_setup["alice_tok"]),
        json={"recipientDoctorId": vault_setup["doc_ext_id"], "consentType": "LAB_REPORT", "durationDays": 7},
    )
    assert c_res.status_code == 201

    # Permitted: LAB_REPORT list, preview, download, and lab report PDF
    scoped_list = await client.get(f"/api/v1/documents?patient_id={alice_id}", headers=ext_headers)
    assert scoped_list.status_code == 200
    returned_ids = {d["id"] for d in scoped_list.json()["data"]}
    assert lab_doc_id in returned_ids
    assert rx_doc_id not in returned_ids
    assert dis_doc_id not in returned_ids

    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/preview", headers=ext_headers)).status_code == 200
    assert (await client.get(f"/api/v1/laboratory/orders/{vault_setup['lab_order_id']}/report/pdf", headers=ext_headers)).status_code == 200

    # Denied by scope: PRESCRIPTION & DISCHARGE_SUMMARY
    assert (await client.get(f"/api/v1/documents?patient_id={alice_id}&document_type=PRESCRIPTION", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/documents/{rx_doc_id}/download", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/documents/{dis_doc_id}/download", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/pharmacy/prescriptions/{vault_setup['rx_id']}/pdf", headers=ext_headers)).status_code == 403


# ============================================================================
# 8 & 9. Expired & Revoked Consent Denial + Denial Auditing
# ============================================================================

async def test_expired_and_revoked_consent_denies_vault_access_and_audits(client, vault_setup):
    alice_headers = auth(vault_setup["alice_tok"])
    ext_headers = auth(vault_setup["doc_ext_tok"])
    lab_doc_id = vault_setup["lab_doc_id"]

    # Grant ALL consent
    c_res = await client.post(
        "/api/v1/consent",
        headers=alice_headers,
        json={"recipientDoctorId": vault_setup["doc_ext_id"], "consentType": "ALL", "durationDays": 7},
    )
    cid = uuid.UUID(c_res.json()["data"]["id"])

    # Backdate expiry
    past_ts = int((datetime.now(timezone.utc) - timedelta(minutes=30)).timestamp())
    async with SessionLocal() as s:
        c = await s.get(Consent, cid)
        c.version = f"exp:{past_ts}|Expired doc check"
        await s.commit()

    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/download", headers=ext_headers)).status_code == 403

    # Renew consent, verify access works, then revoke and verify immediate denial + audit log
    await client.post(
        "/api/v1/consent",
        headers=alice_headers,
        json={"recipientDoctorId": vault_setup["doc_ext_id"], "consentType": "ALL", "durationDays": 7},
    )
    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/download", headers=ext_headers)).status_code == 200

    assert (await client.post(f"/api/v1/consent/{cid}/revoke", headers=alice_headers)).status_code == 200
    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/download", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/preview", headers=ext_headers)).status_code == 403
    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/verify", headers=ext_headers)).status_code == 403

    async with SessionLocal() as s:
        denied_logs = (
            await s.execute(
                select(AuditLog).where(AuditLog.action == "CONSENT_REVOKED_ACCESS_DENIED")
            )
        ).scalars().all()
        assert len(denied_logs) >= 1


# ============================================================================
# 10. Unauthorized Downloads (Unauthenticated & Role-Scoped Admins)
# ============================================================================

async def test_unauthorized_downloads_rejected(client, vault_setup):
    lab_doc_id = vault_setup["lab_doc_id"]
    rx_doc_id = vault_setup["rx_doc_id"]

    # Unauthenticated
    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/download")).status_code == 401

    # Lab admin cannot download prescription PDF; Pharmacy admin cannot download lab PDF
    assert (await client.get(f"/api/v1/documents/{rx_doc_id}/download", headers=auth(vault_setup["lab_admin_tok"]))).status_code == 403
    assert (await client.get(f"/api/v1/documents/{lab_doc_id}/download", headers=auth(vault_setup["pharm_admin_tok"]))).status_code == 403
    # Pharmacy admin CAN download prescription PDF
    assert (await client.get(f"/api/v1/documents/{rx_doc_id}/download", headers=auth(vault_setup["pharm_admin_tok"]))).status_code == 200


# ============================================================================
# 11. Cryptographic Integrity Verification & Tamper Detection
# ============================================================================

async def test_integrity_verification_and_tamper_detection(client, vault_setup):
    alice_headers = auth(vault_setup["alice_tok"])
    lab_doc_id = vault_setup["lab_doc_id"]

    # Valid report verifies cleanly with explicit non-PKI notice
    v_ok = await client.get(f"/api/v1/documents/{lab_doc_id}/verify", headers=alice_headers)
    assert v_ok.status_code == 200, v_ok.text
    v_data = v_ok.json()["data"]
    assert v_data["verified"] is True
    assert v_data["integrityStatus"] == "VERIFIED"
    assert v_data["encryptionAlgorithm"] == "AES-256-GCM"
    assert v_data["signatureScheme"] == "SHA256+HMAC-SHA256-INTEGRITY-SEAL"
    assert v_data["pkiDigitalSignatureAvailable"] is False
    assert v_data["hmacSealValid"] is True
    assert v_data["pdfChecksumValid"] is True
    assert "NOT a legally binding" in v_data["schemeNotice"]

    # Order-level verify endpoint also works
    v_ord = await client.get(f"/api/v1/laboratory/orders/{vault_setup['lab_order_id']}/report/verify", headers=alice_headers)
    assert v_ord.status_code == 200
    assert v_ord.json()["data"]["verified"] is True

    # Tamper underlying clinical result in DB -> integrity check MUST detect mismatch
    async with SessionLocal() as s:
        lr = await s.get(LabResult, uuid.UUID(vault_setup["lab_result_id"]))
        lr.result_value = "99.9"
        await s.commit()

    v_tampered_data = await client.get(f"/api/v1/documents/{lab_doc_id}/verify", headers=alice_headers)
    assert v_tampered_data.status_code == 200
    assert v_tampered_data.json()["data"]["verified"] is False
    assert v_tampered_data.json()["data"]["integrityStatus"] == "INTEGRITY_FAILED"

    # Tamper encrypted blob on disk -> AEAD tag check detects tampering
    async with SessionLocal() as s:
        doc = await s.get(MedicalDocument, uuid.UUID(lab_doc_id))
        enc_path = vault_setup["tmp_path"] / doc.storage_key
        blob = bytearray(enc_path.read_bytes())
        blob[-1] ^= 0xFF
        enc_path.write_bytes(bytes(blob))

    v_tampered_disk = await client.get(f"/api/v1/documents/{lab_doc_id}/verify", headers=alice_headers)
    assert v_tampered_disk.status_code == 200
    assert v_tampered_disk.json()["data"]["verified"] is False
    assert v_tampered_disk.json()["data"]["pdfChecksumValid"] is False


# ============================================================================
# 12. PDF Artifact Linking, pypdfium2 Parsing & Non-Overwrite Immutability
# ============================================================================

async def test_pdf_linking_immutability_and_valid_pdf_rendering(client, vault_setup):
    alice_headers = auth(vault_setup["alice_tok"])

    # Download both lab & rx PDFs and verify they parse as real PDFs with expected clinical facts
    lab_pdf = await client.get(f"/api/v1/laboratory/orders/{vault_setup['lab_order_id']}/report/pdf", headers=alice_headers)
    assert lab_pdf.status_code == 200
    pdf_doc_lab = pdfium.PdfDocument(lab_pdf.content)
    lab_text = pdf_doc_lab[0].get_textpage().get_text_range()
    assert "Complete Blood Count" in lab_text
    assert "13.8" in lab_text

    rx_pdf = await client.get(f"/api/v1/pharmacy/prescriptions/{vault_setup['rx_id']}/pdf", headers=alice_headers)
    assert rx_pdf.status_code == 200
    pdf_doc_rx = pdfium.PdfDocument(rx_pdf.content)
    rx_text = pdf_doc_rx[0].get_textpage().get_text_range()
    assert "Metformin 500mg" in rx_text

    # Re-finalizing does NOT overwrite the sealed artifact
    re_lab = await client.post(
        f"/api/v1/documents/link-lab-report/{vault_setup['lab_order_id']}",
        headers=auth(vault_setup["lab_admin_tok"]),
    )
    assert re_lab.status_code == 201
    assert re_lab.json()["data"]["id"] == vault_setup["lab_doc_id"]

    re_rx = await client.post(
        f"/api/v1/documents/link-prescription/{vault_setup['rx_id']}",
        headers=auth(vault_setup["doc_primary_tok"]),
    )
    assert re_rx.status_code == 201
    assert re_rx.json()["data"]["id"] == vault_setup["rx_doc_id"]

    # Verify provenance linkage in DB: MedicalReport -> MedicalDocument -> MedicalRecord
    async with SessionLocal() as s:
        doc = await s.get(MedicalDocument, uuid.UUID(vault_setup["lab_doc_id"]))
        assert doc.medical_record_id is not None
        mr = await s.get(MedicalRecord, doc.medical_record_id)
        assert mr is not None and mr.record_type == "lab_report"
        rep = (await s.execute(select(MedicalReport).where(MedicalReport.document_id == doc.id))).scalar_one()
        assert rep.status == "finalized"


# ============================================================================
# 13. Audit Log Generation Across Vault Lifecycle
# ============================================================================

async def test_vault_audit_trail_records_all_critical_operations(client, vault_setup):
    alice_headers = auth(vault_setup["alice_tok"])
    up = await client.post(
        "/api/v1/documents",
        headers=alice_headers,
        data={"document_type": "MEDICAL_RECORD"},
        files={"file": ("summary.pdf", _minimal_valid_pdf("Audit Test PDF"), "application/pdf")},
    )
    assert up.status_code == 201
    doc_id = up.json()["data"]["id"]

    assert (await client.get(f"/api/v1/documents/{doc_id}", headers=alice_headers)).status_code == 200
    assert (await client.get(f"/api/v1/documents/{doc_id}/preview", headers=alice_headers)).status_code == 200
    assert (await client.get(f"/api/v1/documents/{doc_id}/download", headers=alice_headers)).status_code == 200
    assert (await client.get(f"/api/v1/documents/{doc_id}/verify", headers=alice_headers)).status_code == 200

    async with SessionLocal() as s:
        actions = {
            row.action
            for row in (await s.execute(select(AuditLog))).scalars().all()
        }
        assert "LAB_REPORT_PDF_SEALED" in actions
        assert "PRESCRIPTION_PDF_SEALED" in actions
        assert "DOCUMENT_UPLOADED" in actions
        assert "DOCUMENT_METADATA_ACCESSED" in actions
        assert "DOCUMENT_PREVIEWED" in actions
        assert "DOCUMENT_DOWNLOADED" in actions
        assert "DOCUMENT_INTEGRITY_VERIFIED" in actions
