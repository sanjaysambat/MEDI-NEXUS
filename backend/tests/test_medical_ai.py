import uuid
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.medical_ai import (
    MedicalAIEntity,
    MedicalAIResult,
    MedicalImageStudy,
    MedicalOCRResult,
)
from app.models.production import LabResult, MedicalDocument
from app.models.profiles import DoctorProfile, Verification
from app.models.user import User
from cryptography.fernet import Fernet
from sqlalchemy import func, select

from tests.conftest import auth, signup


def configure_vault(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(
        settings, "medical_document_encryption_key", Fernet.generate_key().decode("ascii")
    )
    monkeypatch.setattr(settings, "medical_document_storage_path", str(tmp_path))


async def upload_text(client, headers, content=b"Patient laboratory report\nHbA1c | 6.3 | %\n"):
    response = await client.post(
        "/api/v1/medical-ai/documents",
        headers=headers,
        files={"document": ("lab.txt", content, "text/plain")},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def grant_context_consent(client, headers):
    response = await client.put(
        "/api/v1/ai/assistant/context-consent",
        headers=headers,
        json={"granted": True},
    )
    assert response.status_code == 200, response.text


async def test_encrypted_upload_is_private_and_validates_content(
    client, monkeypatch, tmp_path
):
    configure_vault(monkeypatch, tmp_path)
    owner = auth(await signup(client, f"medical-vault-{uuid.uuid4()}@example.com"))
    outsider = auth(await signup(client, f"medical-vault-other-{uuid.uuid4()}@example.com"))
    original = b"Private result: hemoglobin 13.2"
    document = await upload_text(client, owner, original)

    assert "storageKey" not in document
    assert "fileUrl" not in document
    encrypted = next(tmp_path.glob("*.enc")).read_bytes()
    assert original not in encrypted

    downloaded = await client.get(
        f"/api/v1/medical-ai/documents/{document['id']}/download", headers=owner
    )
    assert downloaded.status_code == 200
    assert downloaded.content == original
    assert downloaded.headers["cache-control"] == "no-store"

    denied = await client.get(
        f"/api/v1/medical-ai/documents/{document['id']}/download",
        headers=outsider,
    )
    assert denied.status_code == 404

    duplicate = await client.post(
        "/api/v1/medical-ai/documents",
        headers=owner,
        files={"document": ("copy.txt", original, "text/plain")},
    )
    assert duplicate.status_code == 409
    invalid = await client.post(
        "/api/v1/medical-ai/documents",
        headers=owner,
        files={"document": ("fake.pdf", b"not a PDF", "application/pdf")},
    )
    assert invalid.status_code == 415

    async with SessionLocal() as db:
        saved = await db.get(MedicalDocument, uuid.UUID(document["id"]))
        assert saved is not None
        assert saved.patient_id is None
        assert saved.owner_user_id is not None
        assert saved.file_url == "private-vault"


async def test_processing_requires_consent_and_idempotency(client, monkeypatch, tmp_path):
    configure_vault(monkeypatch, tmp_path)
    patient = auth(await signup(client, f"medical-queue-{uuid.uuid4()}@example.com"))
    document = await upload_text(client, patient)
    path = f"/api/v1/medical-ai/documents/{document['id']}/process"
    headers = {**patient, "Idempotency-Key": "process-key-0001"}

    consent_required = await client.post(path, headers=headers)
    assert consent_required.status_code == 403
    assert consent_required.json()["error"]["code"] == "AI_CONTEXT_CONSENT_REQUIRED"

    await grant_context_consent(client, patient)
    queued = await client.post(path, headers=headers)
    assert queued.status_code == 202, queued.text
    repeated = await client.post(path, headers=headers)
    assert repeated.status_code == 202
    assert repeated.json()["data"]["id"] == queued.json()["data"]["id"]
    assert queued.json()["data"]["status"] == "QUEUED"

    another = await upload_text(client, patient, b"Second distinct report text")
    reused_key = await client.post(
        f"/api/v1/medical-ai/documents/{another['id']}/process",
        headers=headers,
    )
    assert reused_key.status_code == 409


async def test_worker_encrypts_extraction_and_doctor_review_is_scoped(
    client, monkeypatch, tmp_path
):
    import app.workers.medical_ai as worker
    from app.ai.document_processing.ocr import OCRPage
    from app.ai.document_processing.readers import DocumentText

    configure_vault(monkeypatch, tmp_path)
    patient_email = f"medical-owner-{uuid.uuid4()}@example.com"
    doctor_email = f"medical-doctor-{uuid.uuid4()}@example.com"
    patient = auth(await signup(client, patient_email))
    doctor = auth(await signup(client, doctor_email, "DOCTOR", "Dr Document Review"))
    outsider = auth(await signup(client, f"medical-outsider-{uuid.uuid4()}@example.com"))
    await grant_context_consent(client, patient)
    document = await upload_text(client, patient)

    async with SessionLocal() as db:
        patient_user = await db.scalar(select(User).where(User.email == patient_email))
        doctor_user = await db.scalar(select(User).where(User.email == doctor_email))
        doctor_profile = await db.scalar(
            select(DoctorProfile).where(DoctorProfile.user_id == doctor_user.id)
        )
        doctor_profile.verification = Verification.VERIFIED
        db.add(
            Appointment(
                patient_user_id=patient_user.id,
                doctor_id=doctor_profile.id,
                start_time=datetime.now(UTC).replace(tzinfo=None),
                end_time=(datetime.now(UTC) + timedelta(minutes=30)).replace(tzinfo=None),
                status=AppointmentStatus.COMPLETED,
                appointment_type=AppointmentType.CONSULTATION,
            )
        )
        await db.commit()

    def fake_extract(data, mime_type, provider):
        page = OCRPage(
            page_number=1,
            text="Laboratory report\nHbA1c | 6.3 | %",
            confidence=0.93,
            engine="test-injected-ocr",
            regions=[{"text": "6.3", "box": {"x": 2, "y": 3, "width": 10, "height": 5}}],
        )
        return DocumentText([page], "test-injected-ocr", [])

    monkeypatch.setattr(worker, "extract_document", fake_extract)
    queued = await client.post(
        f"/api/v1/medical-ai/documents/{document['id']}/process",
        headers={**patient, "Idempotency-Key": "worker-key-0001"},
    )
    assert queued.status_code == 202, queued.text
    job_id = queued.json()["data"]["id"]
    assert await worker.run_one_job() is True

    status = await client.get(f"/api/v1/medical-ai/jobs/{job_id}", headers=patient)
    assert status.json()["data"]["status"] == "COMPLETED"
    extracted = await client.get(
        f"/api/v1/medical-ai/documents/{document['id']}/ocr", headers=patient
    )
    assert extracted.status_code == 200, extracted.text
    assert extracted.json()["data"]["extractedText"] == "Laboratory report\nHbA1c | 6.3 | %"
    assert extracted.json()["data"]["entities"]
    assert all(
        entity["verificationStatus"] == "UNVERIFIED"
        for entity in extracted.json()["data"]["entities"]
    )

    with open(next(tmp_path.glob("*.enc")), "rb") as stream:
        encrypted_original = stream.read()
    assert b"Laboratory report" not in encrypted_original
    async with SessionLocal() as db:
        ocr = await db.scalar(select(MedicalOCRResult))
        assert ocr is not None
        assert "Laboratory report" not in ocr.extracted_text_encrypted
        assert "Laboratory report" not in ocr.pages_encrypted
        result = await db.scalar(select(MedicalAIResult))
        assert result.status == "PENDING_REVIEW"

    pending = await client.get("/api/v1/medical-ai/reviews/pending", headers=doctor)
    assert pending.status_code == 200
    assert [item["id"] for item in pending.json()["data"]] == [
        (await client.get(
            f"/api/v1/medical-ai/documents/{document['id']}/result", headers=patient
        )).json()["data"]["id"]
    ]
    denied = await client.get(
        f"/api/v1/medical-ai/documents/{document['id']}/ocr", headers=outsider
    )
    assert denied.status_code == 404

    result_id = pending.json()["data"][0]["id"]
    reviewed = await client.post(
        f"/api/v1/medical-ai/results/{result_id}/review",
        headers=doctor,
        json={"decision": "ACCEPTED", "notes": "Compared with original report"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["data"]["status"] == "ACCEPTED"
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(LabResult)) == 0
        entities = list((await db.scalars(select(MedicalAIEntity))).all())
        assert entities and all(entity.verification_status == "VERIFIED" for entity in entities)


async def test_report_intelligence_and_chatbot_are_available(client, monkeypatch, tmp_path):
    import app.workers.medical_ai as worker
    from app.ai.document_processing.ocr import OCRPage
    from app.ai.document_processing.readers import DocumentText

    configure_vault(monkeypatch, tmp_path)
    patient = auth(await signup(client, f"medical-report-chat-{uuid.uuid4()}@example.com"))
    await grant_context_consent(client, patient)
    document = await upload_text(
        client,
        patient,
        b"Lab report\nHbA1c 8.1%\nTotal cholesterol 210 mg/dL\nLDL 170 mg/dL\n",
    )

    def fake_extract(data, mime_type, provider):
        page = OCRPage(
            page_number=1,
            text="Lab report\nHbA1c 8.1%\nTotal cholesterol 210 mg/dL\nLDL 170 mg/dL\n",
            confidence=0.94,
            engine="test-report-ai",
            regions=[
                {"text": "8.1", "box": {"x": 2, "y": 3, "width": 8, "height": 5}},
                {"text": "210", "box": {"x": 2, "y": 8, "width": 8, "height": 5}},
                {"text": "170", "box": {"x": 2, "y": 13, "width": 8, "height": 5}},
            ],
        )
        return DocumentText([page], "test-report-ai", [])

    monkeypatch.setattr(worker, "extract_document", fake_extract)
    queued = await client.post(
        f"/api/v1/medical-ai/documents/{document['id']}/process",
        headers={**patient, "Idempotency-Key": "report-ai-key-0001"},
    )
    assert queued.status_code == 202, queued.text
    assert await worker.run_one_job() is True

    summary = await client.get(
        f"/api/v1/medical-ai/documents/{document['id']}/intelligence",
        headers=patient,
    )
    assert summary.status_code == 200, summary.text
    payload = summary.json()["data"]
    assert payload["riskLevel"] in {"LOW", "MODERATE", "HIGH"}
    assert any(signal["label"] == "HbA1c" for signal in payload["signals"])
    assert payload["summary"]

    answer = await client.post(
        f"/api/v1/medical-ai/documents/{document['id']}/chat",
        headers=patient,
        json={"question": "What should I watch next?"},
    )
    assert answer.status_code == 200, answer.text
    content = answer.json()["data"]["answer"]
    assert "watch" in content.lower() or "risk" in content.lower()


async def test_imaging_job_fails_closed_without_a_configured_model(client, monkeypatch, tmp_path):
    from io import BytesIO

    import app.workers.medical_ai as worker
    from PIL import Image

    configure_vault(monkeypatch, tmp_path)
    patient = auth(await signup(client, f"medical-image-{uuid.uuid4()}@example.com"))
    await grant_context_consent(client, patient)
    image_data = BytesIO()
    Image.new("RGB", (3, 3), color="white").save(image_data, format="PNG")
    uploaded = await client.post(
        "/api/v1/medical-ai/documents",
        headers=patient,
        files={"document": ("scan.png", image_data.getvalue(), "image/png")},
    )
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["data"]["id"]
    queued = await client.post(
        f"/api/v1/medical-ai/images/{document_id}/analyze",
        headers={**patient, "Idempotency-Key": "image-key-0001"},
    )
    assert queued.status_code == 202
    assert await worker.run_one_job() is True

    status = await client.get(
        f"/api/v1/medical-ai/jobs/{queued.json()['data']['id']}", headers=patient
    )
    assert status.json()["data"]["status"] == "FAILED"
    assert status.json()["data"]["errorCode"] == "IMAGING_MODEL_UNAVAILABLE"
    async with SessionLocal() as db:
        study = await db.scalar(select(MedicalImageStudy))
        assert study.status == "UNAVAILABLE"
        assert await db.scalar(select(func.count()).select_from(MedicalAIResult)) == 0


async def test_queued_processing_stops_when_patient_withdraws_consent(
    client, monkeypatch, tmp_path
):
    import app.workers.medical_ai as worker

    configure_vault(monkeypatch, tmp_path)
    patient = auth(await signup(client, f"medical-revoke-{uuid.uuid4()}@example.com"))
    await grant_context_consent(client, patient)
    document = await upload_text(client, patient)
    queued = await client.post(
        f"/api/v1/medical-ai/documents/{document['id']}/process",
        headers={**patient, "Idempotency-Key": "revoke-key-0001"},
    )
    assert queued.status_code == 202

    revoked = await client.put(
        "/api/v1/ai/assistant/context-consent",
        headers=patient,
        json={"granted": False},
    )
    assert revoked.status_code == 200
    called = False

    def must_not_extract(*args):
        nonlocal called
        called = True
        raise AssertionError("OCR must not run after consent is withdrawn")

    monkeypatch.setattr(worker, "extract_document", must_not_extract)
    assert await worker.run_one_job() is True
    job = await client.get(
        f"/api/v1/medical-ai/jobs/{queued.json()['data']['id']}", headers=patient
    )
    assert job.json()["data"]["status"] == "FAILED"
    assert job.json()["data"]["errorCode"] == "AI_CONTEXT_CONSENT_REQUIRED"
    assert called is False


def test_scanned_image_ocr_fails_closed_without_local_tesseract(monkeypatch):
    from io import BytesIO

    from app.ai.document_processing.ocr import TesseractOCRProvider
    from app.ai.document_processing.readers import extract_document
    from app.core.exceptions import AppError
    from PIL import Image

    settings = get_settings()
    monkeypatch.setattr(settings, "ocr_provider", "tesseract")
    monkeypatch.setattr(settings, "tesseract_cmd", "medinexus-test-missing-tesseract")
    image_data = BytesIO()
    Image.new("RGB", (4, 4), color="white").save(image_data, format="PNG")

    try:
        extract_document(image_data.getvalue(), "image/png", TesseractOCRProvider())
    except AppError as exc:
        assert exc.code == "OCR_PROVIDER_UNAVAILABLE"
    else:
        raise AssertionError("OCR without a local engine must fail closed")
