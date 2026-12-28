"""MediNexus AI API v2 - Task 23 Laboratory Signed PDF Report Generation & Verification Tests.

Validates:
- Real PDF generation from persisted MediNexus database records (parsed via pypdfium2)
- Patient, laboratory, hospital, ordering clinician, specimen, multiple results & abnormal flags
- Honest display when optional fields are missing (no fabricated reference ranges/data)
- Multi-page pagination with clean continuation & "Page X of Y" footers
- Strict verification & finalization workflow (pending/cancelled rejected, repeated idempotency)
- Cryptographic SHA-256 + HMAC-SHA256 tamper detection (DB results, vault PDF, supplied file)
- Honest disclosure of non-PKI seal vs X.509/PKI legal digital signatures
- Role-based access control, cross-patient IDOR, cross-doctor, cross-lab & cross-hospital isolation
- Encounter-linked laboratory report retrieval and zero secret/PHI leakage in audit/logs/PDF
"""

from datetime import date, datetime, timedelta, timezone
import hashlib
import uuid

from httpx import AsyncClient
import pypdfium2 as pdfium
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.audit import AuditLog
from app.models.diagnostic_order import LabOrder
from app.models.diagnostic_report import LabResult, MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.imaging import MedicalDocument
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.patient import PatientProfile
from app.models.user import Role, User


@pytest.fixture(autouse=True)
def isolated_vault_storage(tmp_path, monkeypatch):
    """Isolate encrypted medical vault files in pytest tmp_path so workspace stays clean."""
    vault_dir = tmp_path / "lab_report_vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    settings = get_settings()
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_STORAGE_PATH", str(vault_dir))
    return vault_dir


async def _get_token(client: AsyncClient, email: str, password: str) -> str:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, f"Login failed for {email}: {res.text}"
    return res.json()["access_token"]


async def _seed_patient(
    db: AsyncSession,
    user_id: uuid.UUID,
    dob: date | None = date(1988, 5, 14),
    gender: str | None = "FEMALE",
    blood_group: str | None = "O+",
) -> PatientProfile:
    pat = PatientProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        date_of_birth=dob,
        gender=gender,
        blood_group=blood_group,
        city="Boston",
    )
    db.add(pat)
    await db.commit()
    await db.refresh(pat)
    return pat


async def _seed_hospital(db: AsyncSession, admin_user_id: uuid.UUID, name: str = "Metro General Hospital") -> Hospital:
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


async def _seed_doctor(
    db: AsyncSession,
    user_id: uuid.UUID,
    hospital_id: uuid.UUID | None = None,
) -> DoctorProfile:
    doc = DoctorProfile(
        id=uuid.uuid4(),
        user_id=user_id,
        hospital_id=hospital_id,
        specialty="Internal Medicine",
        registration_number=f"MED-{uuid.uuid4().hex[:6].upper()}",
        verification=VerificationStatus.VERIFIED,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    return doc


async def _seed_lab(
    db: AsyncSession,
    name: str = "Central Precision Diagnostics",
    email: str = "labadmin@medinexus.org",
) -> Laboratory:
    lab = Laboratory(
        id=uuid.uuid4(),
        name=name,
        registration_number=f"NABL-{uuid.uuid4().hex[:6].upper()}",
        address="420 Science Park Way",
        city="Boston",
        state="MA",
        phone="+15550192834",
        email=email,
        verification_status="VERIFIED",
    )
    db.add(lab)
    await db.commit()
    await db.refresh(lab)
    return lab


async def _seed_lab_test(
    db: AsyncSession,
    lab_id: uuid.UUID,
    name: str,
    code: str,
) -> LabTest:
    test = LabTest(
        id=uuid.uuid4(),
        laboratory_id=lab_id,
        name=name,
        code=code,
        description=f"Diagnostic assay for {name}",
        price=50.0,
    )
    db.add(test)
    await db.commit()
    await db.refresh(test)
    return test


def _extract_pdf_text(pdf_bytes: bytes) -> tuple[int, list[str]]:
    """Open generated PDF bytes using pypdfium2 and return (page_count, page_texts)."""
    assert pdf_bytes.startswith(b"%PDF-"), "Payload must start with %PDF- magic header"
    assert b"%%EOF" in pdf_bytes[-64:], "Payload must end cleanly with %%EOF"
    doc = pdfium.PdfDocument(pdf_bytes)
    try:
        texts = []
        for idx in range(len(doc)):
            page = doc[idx]
            textpage = page.get_textpage()
            texts.append(textpage.get_text_range())
            textpage.close()
            page.close()
        return len(doc), texts
    finally:
        doc.close()


# ============================================================================
# 1. REPORT GENERATION, VERIFICATION & PDF CONTENT VALIDATION
# ============================================================================


@pytest.mark.asyncio
async def test_01_full_verification_pdf_generation_and_content(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
    seed_lab_admin: dict,
    seed_hospital_admin: dict,
):
    """Authorized lab staff verifies findings, generates sealed PDF, and patient/doctor download valid PDF."""
    hospital = await _seed_hospital(db_session, seed_hospital_admin["id"], "St. Jude Research Hospital")
    pat = await _seed_patient(db_session, seed_patient["id"])
    doc = await _seed_doctor(db_session, seed_doctor["id"], hospital_id=hospital.id)
    lab = await _seed_lab(db_session, "Beacon BioLab", email=seed_lab_admin["email"])

    test_glucose = await _seed_lab_test(db_session, lab.id, "Fasting Serum Glucose", "GLU-F")
    test_hba1c = await _seed_lab_test(db_session, lab.id, "Hemoglobin A1c", "HBA1C")
    test_tsh = await _seed_lab_test(db_session, lab.id, "Thyroid Stimulating Hormone (TSH)", "TSH-01")

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    lab_token = await _get_token(client, seed_lab_admin["email"], seed_lab_admin["password"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # Appointment encounter for linking
    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc.id,
        start_time=datetime.now(timezone.utc) + timedelta(days=1),
        end_time=datetime.now(timezone.utc) + timedelta(days=1, minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION,
    )
    db_session.add(appt)
    await db_session.commit()

    # 1. Create order linked to encounter
    order_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "laboratory_id": str(lab.id),
            "patient_id": str(pat.id),
            "appointment_id": str(appt.id),
            "test_ids": [str(test_glucose.id), str(test_hba1c.id), str(test_tsh.id)],
            "order_notes": "Annual metabolic & thyroid screening",
        },
    )
    assert order_res.status_code == 201
    order = order_res.json()
    order_id = order["id"]
    results = order["results"]
    assert len(results) == 3

    # 2. Record specimen
    spec_res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/specimen",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={"specimen_type": "Venous Serum", "collection_notes": "SST Gold Top Tube #4482"},
    )
    assert spec_res.status_code == 200

    # 3. Enter multiple results (1 HIGH abnormal, 1 NORMAL, 1 without optional reference range)
    by_name = {r["test_name"]: r["id"] for r in results}
    put_res = await client.put(
        f"/api/v1/diagnostics/orders/{order_id}/results",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={
            "results": [
                {
                    "result_id": by_name["Fasting Serum Glucose"],
                    "result_value": "142",
                    "unit": "mg/dL",
                    "reference_range": "70 - 99 mg/dL",
                    "status": "completed",
                },
                {
                    "result_id": by_name["Hemoglobin A1c"],
                    "result_value": "5.4",
                    "unit": "%",
                    "reference_range": "< 5.7 %",
                    "status": "completed",
                },
                {
                    "result_id": by_name["Thyroid Stimulating Hormone (TSH)"],
                    "result_value": "2.1",
                    "unit": "mIU/L",
                    # Intentionally omit reference_range to verify no fake range is invented
                    "status": "completed",
                },
            ]
        },
    )
    assert put_res.status_code == 200

    # 4. Finalize & generate sealed PDF report
    fin_res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/report",
        headers={"Authorization": f"Bearer {lab_token}"},
    )
    assert fin_res.status_code == 200
    meta = fin_res.json()
    report_id = meta["report_id"]
    assert meta["order_id"] == order_id
    assert meta["patient_id"] == str(pat.id)
    assert meta["laboratory_name"] == "Beacon BioLab"
    assert meta["hospital_name"] == "St. Jude Research Hospital"
    assert meta["verified_by_name"] == "Chief Lab Director"
    assert meta["reviewed_by"] == str(seed_lab_admin["id"])
    assert meta["reviewed_at"] is not None
    assert meta["pdf_available"] is True
    assert meta["integrity_status"] == "VALID"
    assert meta["signature_scheme"] == "HMAC-SHA256-INTEGRITY-SEAL"
    assert meta["pki_digital_signature_available"] is False
    assert meta["specimen_recorded"] is True
    assert meta["specimen_type"] == "Venous Serum"
    assert meta["abnormal_count"] == 1
    assert meta["result_count"] == 3

    # 5. Repeated finalization is safe and idempotent (preserves report_id, checksum, timestamps)
    fin_again = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/report",
        headers={"Authorization": f"Bearer {lab_token}"},
    )
    assert fin_again.status_code == 200
    meta2 = fin_again.json()
    assert meta2["report_id"] == report_id
    assert meta2["document_id"] == meta["document_id"]
    assert meta2["pdf_sha256"] == meta["pdf_sha256"]
    assert meta2["reviewed_at"] == meta["reviewed_at"]

    # 6. Patient downloads PDF report
    dl_res = await client.get(
        f"/api/v1/diagnostics/reports/{report_id}/pdf",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert dl_res.status_code == 200
    assert dl_res.headers["content-type"] == "application/pdf"
    assert dl_res.headers["x-report-id"] == report_id
    assert dl_res.headers["x-report-sha256"] == meta["pdf_sha256"]
    assert "attachment" in dl_res.headers["content-disposition"].lower()
    assert "no-store" in dl_res.headers["cache-control"].lower()

    pdf_bytes = dl_res.content
    assert len(pdf_bytes) > 800
    assert hashlib.sha256(pdf_bytes).hexdigest() == meta["pdf_sha256"]

    # Parse actual PDF using pypdfium2 and assert persisted content & honest missing fields
    page_count, pages = _extract_pdf_text(pdf_bytes)
    assert page_count >= 1
    full_text = "\n".join(pages)
    assert report_id in full_text
    assert order_id in full_text
    assert "Beacon BioLab" in full_text
    assert "St. Jude Research Hospital" in full_text
    assert "Sarah Connor" in full_text
    assert "1988-05-14" in full_text
    assert "Venous Serum" in full_text
    assert "Fasting Serum Glucose" in full_text
    assert "142" in full_text
    assert "HIGH" in full_text
    assert "Hemoglobin A1c" in full_text
    assert "5.4" in full_text
    assert "NORMAL" in full_text
    assert "Thyroid Stimulating Hormone" in full_text
    assert "Not specified" in full_text  # Honest missing ref range
    assert "Chief Lab Director" in full_text
    assert "Page 1 of" in full_text
    assert "Not an X.509/PKI" in full_text or "Certificate-based X.509/PKI legal digital signature is not configured" in full_text

    # 7. Doctor can download PDF via EHR endpoint and list encounter reports
    enc_res = await client.get(
        f"/api/v1/ehr/encounters/{appt.id}/reports",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert enc_res.status_code == 200
    enc_reports = enc_res.json()
    assert len(enc_reports) == 1
    assert enc_reports[0]["id"] == report_id

    ehr_dl = await client.get(
        f"/api/v1/ehr/reports/{report_id}/pdf",
        headers={"Authorization": f"Bearer {doc_token}"},
    )
    assert ehr_dl.status_code == 200
    assert ehr_dl.content == pdf_bytes

    # 8. Zero secret or password leakage in PDF or metadata
    lower_text = full_text.lower()
    assert "hashed_password" not in lower_text
    assert "argon2" not in lower_text
    assert get_settings().effective_jwt_secret not in full_text


@pytest.mark.asyncio
async def test_02_multipage_pdf_generation_with_many_tests(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
    seed_lab_admin: dict,
):
    """Multi-page pagination generates valid multi-page PDF when many lab tests exist."""
    pat = await _seed_patient(db_session, seed_patient["id"], dob=None, gender=None, blood_group=None)
    await _seed_doctor(db_session, seed_doctor["id"])
    lab = await _seed_lab(db_session, "MultiPage Panel Lab", email=seed_lab_admin["email"])

    tests = []
    for i in range(30):
        t = await _seed_lab_test(db_session, lab.id, f"Comprehensive Biomarker Assay Panel Item #{i + 1}", f"BIO-{i + 1:02d}")
        tests.append(t)

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    lab_token = await _get_token(client, seed_lab_admin["email"], seed_lab_admin["password"])

    order_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "laboratory_id": str(lab.id),
            "patient_id": str(pat.id),
            "test_ids": [str(t.id) for t in tests],
        },
    )
    assert order_res.status_code == 201
    order_id = order_res.json()["id"]
    results = order_res.json()["results"]

    await client.put(
        f"/api/v1/diagnostics/orders/{order_id}/results",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={
            "results": [
                {
                    "result_id": r["id"],
                    "result_value": f"{10 + idx}",
                    "unit": "U/L",
                    "reference_range": "5 - 35 U/L",
                    "status": "completed",
                }
                for idx, r in enumerate(results)
            ]
        },
    )

    fin_res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/report",
        headers={"Authorization": f"Bearer {lab_token}"},
    )
    assert fin_res.status_code == 200
    report_id = fin_res.json()["report_id"]

    pdf_res = await client.get(
        f"/api/v1/diagnostics/reports/{report_id}/pdf",
        headers={"Authorization": f"Bearer {lab_token}"},
    )
    assert pdf_res.status_code == 200
    page_count, pages = _extract_pdf_text(pdf_res.content)
    assert page_count >= 2, f"Expected multi-page PDF for 30 assays, got {page_count} page(s)"
    assert f"Page 1 of {page_count}" in pages[0]
    assert f"Page {page_count} of {page_count}" in pages[-1]
    combined = "\n".join(pages)
    # Missing optional fields handled honestly without invention
    assert "Pending / Not recorded" in combined
    assert "Not recorded" in combined


# ============================================================================
# 2. INVALID / PENDING REPORT REJECTION & TAMPER DETECTION
# ============================================================================


@pytest.mark.asyncio
async def test_03_pending_and_unverified_results_cannot_be_finalized_or_downloaded(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
    seed_lab_admin: dict,
):
    """Pending results reject finalization (400) and unverified draft report rejects PDF download (409)."""
    pat = await _seed_patient(db_session, seed_patient["id"])
    await _seed_doctor(db_session, seed_doctor["id"])
    lab = await _seed_lab(db_session, email=seed_lab_admin["email"])
    test = await _seed_lab_test(db_session, lab.id, "Serum Creatinine", "CREAT")

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    lab_token = await _get_token(client, seed_lab_admin["email"], seed_lab_admin["password"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    order_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )
    order_id = order_res.json()["id"]

    # Attempt to finalize before entering test result -> 400
    fin_res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/report",
        headers={"Authorization": f"Bearer {lab_token}"},
    )
    assert fin_res.status_code == 400
    assert "unrecorded" in fin_res.json()["detail"].lower()

    # Attempt to download order PDF while still pending -> 409
    pdf_res = await client.get(
        f"/api/v1/diagnostics/orders/{order_id}/report/pdf",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert pdf_res.status_code == 409

    # Seed a draft (unverified) MedicalReport directly and attempt PDF download -> 409
    draft = MedicalReport(
        id=uuid.uuid4(),
        patient_id=pat.id,
        report_type="diagnostic_report",
        report_text=f"[LAB_ORDER_ID:{order_id}]\nPreliminary draft",
        status="draft",
    )
    db_session.add(draft)
    await db_session.commit()

    draft_dl = await client.get(
        f"/api/v1/diagnostics/reports/{draft.id}/pdf",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert draft_dl.status_code == 409
    assert "unverified" in draft_dl.json()["detail"].lower()


@pytest.mark.asyncio
async def test_04_tamper_detection_on_db_results_vault_pdf_and_supplied_file(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_doctor: dict,
    seed_lab_admin: dict,
):
    """Integrity verification catches tampering in DB results, encrypted vault file, and uploaded PDF."""
    pat = await _seed_patient(db_session, seed_patient["id"])
    await _seed_doctor(db_session, seed_doctor["id"])
    lab = await _seed_lab(db_session, email=seed_lab_admin["email"])
    test = await _seed_lab_test(db_session, lab.id, "Serum Potassium", "K-01")

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    lab_token = await _get_token(client, seed_lab_admin["email"], seed_lab_admin["password"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    order_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test.id)]},
    )
    order_id = order_res.json()["id"]
    result_id = order_res.json()["results"][0]["id"]

    await client.put(
        f"/api/v1/diagnostics/orders/{order_id}/results",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={"results": [{"result_id": result_id, "result_value": "4.2", "unit": "mmol/L", "reference_range": "3.5 - 5.1", "status": "completed"}]},
    )

    fin_res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/report",
        headers={"Authorization": f"Bearer {lab_token}"},
    )
    assert fin_res.status_code == 200
    report_id = fin_res.json()["report_id"]

    # 1. Verify valid integrity
    v_ok = await client.get(
        f"/api/v1/diagnostics/reports/{report_id}/verify",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert v_ok.status_code == 200
    assert v_ok.json()["verified"] is True
    assert v_ok.json()["integrity_status"] == "VALID"
    assert v_ok.json()["hmac_seal_valid"] is True
    assert v_ok.json()["data_digest_valid"] is True
    assert v_ok.json()["pdf_checksum_valid"] is True

    # 2. Verify with matching vs tampered uploaded file bytes via POST /verify
    dl_ok = await client.get(
        f"/api/v1/diagnostics/reports/{report_id}/pdf",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    valid_pdf_bytes = dl_ok.content

    match_res = await client.post(
        f"/api/v1/diagnostics/reports/{report_id}/verify",
        headers={"Authorization": f"Bearer {pat_token}"},
        files={"file": ("report.pdf", valid_pdf_bytes, "application/pdf")},
    )
    assert match_res.status_code == 200
    assert match_res.json()["verified"] is True
    assert match_res.json()["supplied_file_match"] is True

    tampered_upload = valid_pdf_bytes + b"\n%tampered"
    mismatch_res = await client.post(
        f"/api/v1/diagnostics/reports/{report_id}/verify",
        headers={"Authorization": f"Bearer {pat_token}"},
        files={"file": ("tampered.pdf", tampered_upload, "application/pdf")},
    )
    assert mismatch_res.status_code == 200
    assert mismatch_res.json()["verified"] is False
    assert mismatch_res.json()["supplied_file_match"] is False
    assert mismatch_res.json()["integrity_status"] == "TAMPERED"

    # 3. Simulate unauthorized direct DB modification of LabResult.result_value -> TAMPERED!
    lr = await db_session.get(LabResult, uuid.UUID(result_id))
    assert lr is not None
    lr.result_value = "9.9"
    await db_session.commit()

    v_db_tamper = await client.get(
        f"/api/v1/diagnostics/reports/{report_id}/verify",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert v_db_tamper.status_code == 200
    tamper_json = v_db_tamper.json()
    assert tamper_json["verified"] is False
    assert tamper_json["integrity_status"] == "TAMPERED"
    assert tamper_json["data_digest_valid"] is False
    assert tamper_json["hmac_seal_valid"] is False

    # Download is also blocked when integrity verification fails!
    blocked_dl = await client.get(
        f"/api/v1/diagnostics/reports/{report_id}/pdf",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert blocked_dl.status_code == 422


# ============================================================================
# 3. STRICT RBAC, IDOR & CROSS-HOSPITAL / CROSS-LAB ISOLATION
# ============================================================================


@pytest.mark.asyncio
async def test_05_access_control_idor_and_hospital_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
    seed_patient_two: dict,
    seed_doctor: dict,
    seed_doctor_two: dict,
    seed_lab_admin: dict,
    seed_lab_admin_two: dict,
    seed_hospital_admin: dict,
    seed_pharmacy_admin: dict,
):
    """Enforce strict role authorization, patient IDOR, doctor relationship, lab and hospital scope."""
    hosp_a = await _seed_hospital(db_session, seed_hospital_admin["id"], "Hospital Alpha")
    # Create a second hospital managed by another user
    other_hosp_admin = User(
        id=uuid.uuid4(),
        email="otherhosp@medinexus.org",
        hashed_password=hash_password("OtherHospPass123!"),
        full_name="Other Hospital Director",
        role=Role.HOSPITAL_ADMIN,
        is_active=True,
        email_verified=True,
    )
    db_session.add(other_hosp_admin)
    await db_session.commit()
    hosp_b = await _seed_hospital(db_session, other_hosp_admin.id, "Hospital Beta")

    pat1 = await _seed_patient(db_session, seed_patient["id"])
    await _seed_patient(db_session, seed_patient_two["id"])
    doc1 = await _seed_doctor(db_session, seed_doctor["id"], hospital_id=hosp_a.id)
    await _seed_doctor(db_session, seed_doctor_two["id"], hospital_id=hosp_b.id)
    lab1 = await _seed_lab(db_session, "Lab One", email=seed_lab_admin["email"])
    await _seed_lab(db_session, "Lab Two", email=seed_lab_admin_two["email"])
    test1 = await _seed_lab_test(db_session, lab1.id, "Platelet Count", "PLT-01")

    doc1_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    doc2_token = await _get_token(client, seed_doctor_two["email"], seed_doctor_two["password"])
    pat1_token = await _get_token(client, seed_patient["email"], seed_patient["password"])
    pat2_token = await _get_token(client, seed_patient_two["email"], seed_patient_two["password"])
    lab1_token = await _get_token(client, seed_lab_admin["email"], seed_lab_admin["password"])
    lab2_token = await _get_token(client, seed_lab_admin_two["email"], seed_lab_admin_two["password"])
    hosp_a_token = await _get_token(client, seed_hospital_admin["email"], seed_hospital_admin["password"])
    hosp_b_token = await _get_token(client, "otherhosp@medinexus.org", "OtherHospPass123!")
    pharm_token = await _get_token(client, seed_pharmacy_admin["email"], seed_pharmacy_admin["password"])

    # Order placed by doc1 (Hospital Alpha) for pat1 at lab1
    order_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc1_token}"},
        json={"laboratory_id": str(lab1.id), "patient_id": str(pat1.id), "test_ids": [str(test1.id)]},
    )
    order_id = order_res.json()["id"]
    result_id = order_res.json()["results"][0]["id"]

    await client.put(
        f"/api/v1/diagnostics/orders/{order_id}/results",
        headers={"Authorization": f"Bearer {lab1_token}"},
        json={"results": [{"result_id": result_id, "result_value": "240", "unit": "10^3/uL", "reference_range": "150 - 450", "status": "completed"}]},
    )

    # Unauthorized roles cannot finalize/verify reports -> 403
    for unauthorized_token in (pat1_token, doc1_token, lab2_token, hosp_b_token, pharm_token):
        r = await client.post(
            f"/api/v1/diagnostics/orders/{order_id}/report",
            headers={"Authorization": f"Bearer {unauthorized_token}"},
        )
        assert r.status_code == 403

    # Lab 1 finalizes report -> 200
    fin_res = await client.post(
        f"/api/v1/diagnostics/orders/{order_id}/report",
        headers={"Authorization": f"Bearer {lab1_token}"},
    )
    assert fin_res.status_code == 200
    report_id = fin_res.json()["report_id"]

    # Unauthenticated download -> 401
    anon_dl = await client.get(f"/api/v1/diagnostics/reports/{report_id}/pdf")
    assert anon_dl.status_code == 401

    # Patient 2 IDOR on metadata, verify, PDF download -> 404
    assert (await client.get(f"/api/v1/diagnostics/reports/{report_id}/metadata", headers={"Authorization": f"Bearer {pat2_token}"})).status_code == 404
    assert (await client.get(f"/api/v1/diagnostics/reports/{report_id}/pdf", headers={"Authorization": f"Bearer {pat2_token}"})).status_code == 404
    assert (await client.get(f"/api/v1/diagnostics/reports/{report_id}/verify", headers={"Authorization": f"Bearer {pat2_token}"})).status_code == 404

    # Unrelated Doctor 2 -> 404
    assert (await client.get(f"/api/v1/diagnostics/reports/{report_id}/pdf", headers={"Authorization": f"Bearer {doc2_token}"})).status_code == 404

    # Other Lab 2 -> 404
    assert (await client.get(f"/api/v1/diagnostics/reports/{report_id}/pdf", headers={"Authorization": f"Bearer {lab2_token}"})).status_code == 404

    # Hospital B Admin (cross-hospital) -> 404
    assert (await client.get(f"/api/v1/diagnostics/reports/{report_id}/pdf", headers={"Authorization": f"Bearer {hosp_b_token}"})).status_code == 404

    # Pharmacy Admin (unauthorized role) -> 403
    assert (await client.get(f"/api/v1/diagnostics/reports/{report_id}/pdf", headers={"Authorization": f"Bearer {pharm_token}"})).status_code == 403

    # Hospital A Admin (authorized facility scope) -> 200
    assert (await client.get(f"/api/v1/diagnostics/reports/{report_id}/pdf", headers={"Authorization": f"Bearer {hosp_a_token}"})).status_code == 200
    assert (await client.get(f"/api/v1/diagnostics/reports/{report_id}/verify", headers={"Authorization": f"Bearer {hosp_a_token}"})).status_code == 200

    # Patient 1 can list and download own finalized report
    pat_list = await client.get("/api/v1/diagnostics/reports", headers={"Authorization": f"Bearer {pat1_token}"})
    assert pat_list.status_code == 200
    assert any(r["id"] == report_id and r["pdf_available"] is True for r in pat_list.json())

    # Audit log check: finalize & download logged without plaintext PHI
    audits = (await db_session.execute(select(AuditLog).where(AuditLog.entity_id == report_id))).scalars().all()
    actions = {a.action for a in audits}
    assert "LAB_REPORT_FINALIZED" in actions
    assert "LAB_REPORT_PDF_DOWNLOADED" in actions
    for a in audits:
        meta_str = str(a.log_metadata or {}).lower()
        assert "platelet" not in meta_str
        assert "240" not in meta_str
        assert "sarah connor" not in meta_str


@pytest.mark.asyncio
async def test_06_vault_file_tampering_and_cancelled_order_rejection(
    client: AsyncClient,
    db_session: AsyncSession,
    isolated_vault_storage,
    seed_patient: dict,
    seed_doctor: dict,
    seed_lab_admin: dict,
):
    """Vault encrypted file tampering is detected and cancelled orders cannot be finalized."""
    pat = await _seed_patient(db_session, seed_patient["id"])
    await _seed_doctor(db_session, seed_doctor["id"])
    lab = await _seed_lab(db_session, email=seed_lab_admin["email"])
    test1 = await _seed_lab_test(db_session, lab.id, "Lipid Total Cholesterol", "CHOL-T")
    test2 = await _seed_lab_test(db_session, lab.id, "Triglycerides", "TRIG-1")

    doc_token = await _get_token(client, seed_doctor["email"], seed_doctor["password"])
    lab_token = await _get_token(client, seed_lab_admin["email"], seed_lab_admin["password"])
    pat_token = await _get_token(client, seed_patient["email"], seed_patient["password"])

    # 1. Cancelled order cannot be finalized -> 409
    cancel_ord = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test1.id)]},
    )
    cancel_oid = cancel_ord.json()["id"]
    await client.patch(
        f"/api/v1/diagnostics/orders/{cancel_oid}/status",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={"status": "cancelled"},
    )
    cancel_fin = await client.post(
        f"/api/v1/diagnostics/orders/{cancel_oid}/report",
        headers={"Authorization": f"Bearer {lab_token}"},
    )
    assert cancel_fin.status_code == 409

    # 2. Finalize valid order, then corrupt vault file on disk
    ord_res = await client.post(
        "/api/v1/diagnostics/orders",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"laboratory_id": str(lab.id), "patient_id": str(pat.id), "test_ids": [str(test2.id)]},
    )
    oid = ord_res.json()["id"]
    rid_res = ord_res.json()["results"][0]["id"]
    await client.put(
        f"/api/v1/diagnostics/orders/{oid}/results",
        headers={"Authorization": f"Bearer {lab_token}"},
        json={"results": [{"result_id": rid_res, "result_value": "135", "unit": "mg/dL", "reference_range": "< 150", "status": "completed"}]},
    )
    fin_res = await client.post(
        f"/api/v1/diagnostics/orders/{oid}/report",
        headers={"Authorization": f"Bearer {lab_token}"},
    )
    assert fin_res.status_code == 200
    report_id = fin_res.json()["report_id"]
    doc_id = fin_res.json()["document_id"]

    doc_row = await db_session.get(MedicalDocument, uuid.UUID(doc_id))
    assert doc_row and doc_row.storage_key
    vault_file = isolated_vault_storage / doc_row.storage_key
    assert vault_file.exists()
    vault_file.write_bytes(b"CORRUPTED_ENCRYPTED_PAYLOAD")

    verify_corrupt = await client.get(
        f"/api/v1/diagnostics/reports/{report_id}/verify",
        headers={"Authorization": f"Bearer {pat_token}"},
    )
    assert verify_corrupt.status_code == 200
    v_data = verify_corrupt.json()
    assert v_data["verified"] is False
    assert v_data["integrity_status"] == "TAMPERED"
    assert v_data["pdf_checksum_valid"] is False
    assert v_data["hmac_seal_valid"] is False

