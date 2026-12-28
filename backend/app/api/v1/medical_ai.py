import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Header, UploadFile
from fastapi.responses import Response

from app.ai.document_processing.ocr import TesseractOCRProvider
from app.ai.imaging.providers import get_medical_imaging_provider
from app.core.config import get_settings
from app.core.dependencies import DB, CurrentUser, require_roles
from app.core.exceptions import AppError, NotFound
from app.models.production import MedicalDocument
from app.models.user import Role, User
from app.schemas.common import ok
from app.schemas.medical_ai import (
    MedicalAIJobOut,
    MedicalAIReviewInput,
    MedicalReportChatInput,
)
from app.services.audit import AuditService
from app.services.medical_ai import MedicalAIService
from app.services.medical_vault import EncryptedMedicalVault

router = APIRouter(prefix="/medical-ai", tags=["Medical AI"])
Patient = Annotated[User, Depends(require_roles(Role.PATIENT))]
Doctor = Annotated[User, Depends(require_roles(Role.DOCTOR))]


def _document_out(document: MedicalDocument, latest_job=None) -> dict:
    return {
        "id": document.id,
        "fileName": document.file_name,
        "documentType": document.document_type,
        "mimeType": document.mime_type,
        "fileSize": document.file_size,
        "uploadedAt": document.uploaded_at,
        "status": document.status,
        "isImage": bool(document.mime_type and document.mime_type.startswith("image/")),
        "latestJob": _job_out(latest_job).model_dump(by_alias=True) if latest_job else None,
    }


def _job_out(job) -> MedicalAIJobOut:
    return MedicalAIJobOut.model_validate(job)


@router.post("/documents", status_code=201)
async def upload_document(
    db: DB,
    user: Patient,
    document: Annotated[UploadFile, File()],
):
    try:
        data = await document.read(get_settings().medical_document_max_bytes + 1)
    finally:
        await document.close()
    stored = await MedicalAIService(db).upload(user, document.filename, data)
    return ok(_document_out(stored), "Encrypted document added to your private vault")


@router.get("/status")
async def processing_status(user: CurrentUser):
    try:
        EncryptedMedicalVault()
        encrypted_storage_ready = True
    except AppError:
        encrypted_storage_ready = False
    return ok(
        {
            "encryptedStorageReady": encrypted_storage_ready,
            "ocrEngineConfigured": TesseractOCRProvider().available,
            "imagingModelConfigured": get_medical_imaging_provider().configured,
            "limitations": [
                "OCR results are machine-generated and require clinician review.",
                "Imaging analysis is disabled unless a validated local model is configured.",
                "The worker must be running for queued requests to process.",
            ],
        }
    )


@router.get("/documents")
async def list_documents(db: DB, user: Patient):
    service = MedicalAIService(db)
    documents = await service.list_documents(user)
    jobs = await service.latest_jobs([document.id for document in documents])
    return ok([_document_out(document, jobs.get(document.id)) for document in documents])


@router.post("/documents/{document_id}/process", status_code=202)
async def queue_ocr(
    document_id: uuid.UUID,
    db: DB,
    user: Patient,
    idempotency_key: Annotated[str, Header(min_length=8, max_length=100, alias="Idempotency-Key")],
):
    job = await MedicalAIService(db).create_job(
        user, document_id, "OCR", idempotency_key
    )
    return ok(_job_out(job), "Document processing was queued")


@router.post("/images/{document_id}/analyze", status_code=202)
async def queue_image_analysis(
    document_id: uuid.UUID,
    db: DB,
    user: Patient,
    idempotency_key: Annotated[str, Header(min_length=8, max_length=100, alias="Idempotency-Key")],
):
    job = await MedicalAIService(db).create_job(
        user, document_id, "IMAGE_ANALYSIS", idempotency_key
    )
    return ok(_job_out(job), "Image analysis request was queued; model availability will be checked by the worker")


@router.get("/jobs/{job_id}")
async def get_job(job_id: uuid.UUID, db: DB, user: CurrentUser):
    job = await MedicalAIService(db).job_for_user(user, job_id)
    return ok(_job_out(job))


@router.post("/jobs/{job_id}/retry", status_code=202)
async def retry_job(job_id: uuid.UUID, db: DB, user: Patient):
    job = await MedicalAIService(db).retry_job(user, job_id)
    return ok(_job_out(job), "Failed processing was queued for a safe retry")


@router.get("/documents/{document_id}/ocr")
async def get_ocr(document_id: uuid.UUID, db: DB, user: CurrentUser):
    result = await MedicalAIService(db).ocr_for_user(user, document_id)
    return ok(result)


@router.get("/documents/{document_id}/result")
async def get_result(document_id: uuid.UUID, db: DB, user: CurrentUser):
    result = await MedicalAIService(db).result_for_user(user, document_id)
    return ok(result)


@router.get("/documents/{document_id}/intelligence")
async def get_report_intelligence(document_id: uuid.UUID, db: DB, user: CurrentUser):
    analysis = await MedicalAIService(db).report_intelligence_for_user(user, document_id)
    return ok(analysis)


@router.post("/documents/{document_id}/chat")
async def report_chat(
    document_id: uuid.UUID,
    data: MedicalReportChatInput,
    db: DB,
    user: CurrentUser,
):
    answer = await MedicalAIService(db).report_chat_for_user(user, document_id, data.question)
    return ok(answer)


@router.get("/documents/{document_id}/download")
async def download_document(document_id: uuid.UUID, db: DB, user: CurrentUser):
    service = MedicalAIService(db)
    document = await service.document_for_user(user, document_id)
    if document.storage_key is None:
        raise NotFound("Medical document")
    content = EncryptedMedicalVault().retrieve(document.storage_key, document.checksum)
    await AuditService(db).log(
        user.id,
        "MEDICAL_DOCUMENT_DOWNLOADED",
        "medical_document",
        str(document.id),
    )
    filename = document.file_name.replace('"', "").replace("\r", "").replace("\n", "")
    return Response(
        content=content,
        media_type=document.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
        },
    )


@router.get("/reviews/pending")
async def pending_reviews(db: DB, user: Doctor):
    return ok(await MedicalAIService(db).pending_reviews(user))


@router.post("/results/{result_id}/review")
async def review_result(
    result_id: uuid.UUID,
    data: MedicalAIReviewInput,
    db: DB,
    user: Doctor,
):
    result = await MedicalAIService(db).review_result(
        user, result_id, data.decision, data.notes, data.modifications
    )
    return ok(
        {"id": result.id, "status": result.status},
        "Review recorded; source records were not modified",
    )
