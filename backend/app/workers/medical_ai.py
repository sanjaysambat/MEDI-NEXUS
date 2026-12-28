import asyncio
import json
import logging
import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.document_processing.extraction import (
    classify_document,
    extract_clinical_entities,
)
from app.ai.document_processing.ocr import TesseractOCRProvider
from app.ai.document_processing.readers import extract_document
from app.ai.imaging.providers import get_medical_imaging_provider
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import AppError
from app.models.base import utcnow
from app.models.medical_ai import (
    MedicalAIEntity,
    MedicalAIJob,
    MedicalAIResult,
    MedicalImageStudy,
    MedicalOCRResult,
)
from app.models.notification import Notification
from app.models.production import Consent, MedicalDocument
from app.services.ai_assistant import AI_CONTEXT_CONSENT
from app.services.audit import AuditService
from app.services.medical_vault import EncryptedMedicalVault
from app.services.notifications import NotificationService

log = logging.getLogger("medinexus.medical_ai_worker")
_LIMITATIONS = [
    "Extracted text and fields are machine-generated and may be inaccurate.",
    "This information is not a diagnosis, prescription, verified laboratory result, or medical advice.",
    "A clinician must review the original document before relying on extracted information.",
]


async def run_one_job() -> bool:
    async with SessionLocal() as db:
        await _requeue_expired(db)
        job_id = await _claim_next(db)
        if job_id is None:
            return False
        job = await db.get(MedicalAIJob, job_id)
        if job is None:
            return False
        token = job.lock_token
        try:
            document = await db.get(MedicalDocument, job.document_id)
            if document is None or document.status != "ACTIVE":
                raise AppError("DOCUMENT_UNAVAILABLE", "The source document is unavailable", 404)
            if not await _has_processing_consent(db, document.owner_user_id):
                raise AppError(
                    "AI_CONTEXT_CONSENT_REQUIRED",
                    "Patient consent is required for document processing",
                    403,
                )
            vault = EncryptedMedicalVault()
            original = vault.retrieve(document.storage_key, document.checksum)
            if job.job_type == "IMAGE_ANALYSIS":
                study = await db.scalar(
                    select(MedicalImageStudy).where(
                        MedicalImageStudy.document_id == document.id
                    )
                )
                if study:
                    study.status = "PROCESSING"
                provider = get_medical_imaging_provider()
                if not provider.configured:
                    raise AppError(
                        "IMAGING_MODEL_UNAVAILABLE",
                        "No validated local medical imaging model is configured",
                        503,
                    )
                raise AppError(
                    "IMAGING_MODEL_UNAVAILABLE",
                    "No validated local medical imaging model is configured",
                    503,
                )
            if job.job_type != "OCR":
                raise AppError("UNSUPPORTED_JOB_TYPE", "This processing job is unsupported", 422)

            extracted = extract_document(
                original,
                document.mime_type or "application/octet-stream",
                TesseractOCRProvider(),
            )
            if not extracted.text.strip():
                raise AppError("NO_TEXT_FOUND", "No readable text was found in the document", 422)
            if not await _has_processing_consent(db, document.owner_user_id):
                raise AppError(
                    "AI_CONTEXT_CONSENT_REQUIRED",
                    "Patient consent is required for document processing",
                    403,
                )
            classification = classify_document(extracted.pages)
            entities = extract_clinical_entities(extracted.pages)
            page_data = [
                {
                    "pageNumber": page.page_number,
                    "text": page.text,
                    "confidence": page.confidence,
                    "engine": page.engine,
                    "regions": page.regions,
                }
                for page in extracted.pages
            ]
            db.add(
                MedicalOCRResult(
                    job_id=job.id,
                    document_id=document.id,
                    extracted_text_encrypted=vault.encrypt_text(extracted.text),
                    pages_encrypted=vault.encrypt_text(
                        json.dumps(page_data, separators=(",", ":"), ensure_ascii=True)
                    ),
                    language=(
                        get_settings().ocr_language
                        if any(page.engine == "tesseract" for page in extracted.pages)
                        else "undetermined"
                    ),
                    engine=extracted.engine,
                    overall_confidence=extracted.confidence,
                    warnings=extracted.warnings,
                )
            )
            for entity in entities:
                db.add(
                    MedicalAIEntity(
                        job_id=job.id,
                        document_id=document.id,
                        entity_type=entity["entity_type"],
                        value_encrypted=vault.encrypt_text(entity["value"]),
                        unit_encrypted=(
                            vault.encrypt_text(entity["unit"])
                            if entity["unit"] is not None
                            else None
                        ),
                        source_page=entity["source_page"],
                        confidence=entity["confidence"],
                        source_excerpt_encrypted=vault.encrypt_text(entity["source_excerpt"]),
                        verification_status="UNVERIFIED",
                    )
                )
            db.add(
                MedicalAIResult(
                    job_id=job.id,
                    document_id=document.id,
                    result_type="DOCUMENT_EXTRACTION",
                    classification=classification,
                    summary_encrypted=None,
                    status="PENDING_REVIEW",
                    model_name=None,
                    provenance={
                        "engine": extracted.engine,
                        "pageCount": len(extracted.pages),
                        "confidence": extracted.confidence,
                        "sourceDocumentId": str(document.id),
                    },
                    limitations=_LIMITATIONS,
                )
            )
            document.document_type = classification
            job.status = "COMPLETED"
            job.stage = "COMPLETED"
            job.error_code = None
            job.lock_token = None
            job.lease_expires_at = None
            job.completed_at = utcnow()
            await AuditService(db).log(
                job.requester_id,
                "MEDICAL_AI_JOB_COMPLETED",
                "medical_ai_job",
                str(job.id),
                {
                    "job_type": job.job_type,
                    "classification": classification,
                    "page_count": len(extracted.pages),
                },
            )
            await db.commit()
            await _notify_once(job.requester_id, job.id, "DONE")
            return True
        except AppError as exc:
            await db.rollback()
            await _finish_failed(db, job_id, token, exc.code)
            return True
        except Exception:
            log.exception("Medical AI processing job failed", extra={"job_id": str(job_id)})
            await db.rollback()
            await _finish_failed(db, job_id, token, "PROCESSING_FAILED")
            return True


async def _claim_next(db: AsyncSession) -> uuid.UUID | None:
    now = utcnow()
    job = await db.scalar(
        select(MedicalAIJob)
        .where(MedicalAIJob.status == "QUEUED")
        .order_by(MedicalAIJob.created_at.asc())
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        return None
    token = str(uuid.uuid4())
    result = await db.execute(
        update(MedicalAIJob)
        .where(MedicalAIJob.id == job.id, MedicalAIJob.status == "QUEUED")
        .values(
            status="PROCESSING",
            stage="READING_DOCUMENT",
            attempts=MedicalAIJob.attempts + 1,
            lock_token=token,
            lease_expires_at=now
            + timedelta(minutes=get_settings().medical_ai_worker_lease_minutes),
        )
    )
    if result.rowcount != 1:
        await db.rollback()
        return None
    await db.commit()
    return job.id


async def _requeue_expired(db: AsyncSession) -> None:
    now = utcnow()
    await db.execute(
        update(MedicalAIJob)
        .where(
            MedicalAIJob.status == "PROCESSING",
            MedicalAIJob.lease_expires_at < now,
            MedicalAIJob.attempts < MedicalAIJob.max_attempts,
        )
        .values(
            status="QUEUED",
            stage="QUEUED",
            lock_token=None,
            lease_expires_at=None,
            error_code="WORKER_LEASE_EXPIRED",
        )
    )
    await db.execute(
        update(MedicalAIJob)
        .where(
            MedicalAIJob.status == "PROCESSING",
            MedicalAIJob.lease_expires_at < now,
            MedicalAIJob.attempts >= MedicalAIJob.max_attempts,
        )
        .values(
            status="FAILED",
            stage="FAILED",
            lock_token=None,
            lease_expires_at=None,
            error_code="WORKER_LEASE_EXPIRED",
            completed_at=now,
        )
    )
    await db.commit()


async def _has_processing_consent(
    db: AsyncSession, patient_user_id: uuid.UUID | None
) -> bool:
    if patient_user_id is None:
        return False
    consent = await db.execute(
        select(Consent.granted, Consent.revoked_at)
        .where(
            Consent.user_id == patient_user_id,
            Consent.consent_type == AI_CONTEXT_CONSENT,
        )
        .order_by(Consent.updated_at.desc())
        .limit(1)
    )
    row = consent.first()
    return bool(row and row.granted and row.revoked_at is None)


async def _finish_failed(
    db: AsyncSession, job_id: uuid.UUID, lock_token: str | None, error_code: str
) -> None:
    job = await db.get(MedicalAIJob, job_id)
    if job is None or job.status != "PROCESSING" or job.lock_token != lock_token:
        return
    job.status = "FAILED"
    job.stage = "FAILED"
    job.error_code = error_code[:60]
    job.lock_token = None
    job.lease_expires_at = None
    job.completed_at = utcnow()
    study = await db.scalar(
        select(MedicalImageStudy).where(MedicalImageStudy.document_id == job.document_id)
    )
    if job.job_type == "IMAGE_ANALYSIS" and study:
        study.status = "UNAVAILABLE" if error_code == "IMAGING_MODEL_UNAVAILABLE" else "FAILED"
    await AuditService(db).log(
        job.requester_id,
        "MEDICAL_AI_JOB_FAILED",
        "medical_ai_job",
        str(job.id),
        {"job_type": job.job_type, "error_code": job.error_code},
    )
    await db.commit()
    await _notify_once(job.requester_id, job.id, "FAILED")


async def _notify_once(user_id: uuid.UUID, job_id: uuid.UUID, event: str) -> None:
    event_code = "DONE" if event == "DONE" else "FAIL"
    notification_type = f"MAI_{job_id.hex[:28]}_{event_code}"
    try:
        async with SessionLocal() as db:
            existing = await db.scalar(
                select(Notification.id).where(
                    Notification.user_id == user_id,
                    Notification.type == notification_type,
                )
            )
            if existing is None:
                title = "Document processing complete" if event_code == "DONE" else "Document processing needs attention"
                message = (
                    "A medical document is ready for review."
                    if event_code == "DONE"
                    else "A medical document could not be processed. Review its status before retrying."
                )
                await NotificationService(db).send(
                    user_id, notification_type, title, message
                )
                await db.commit()
    except Exception:
        log.exception("Could not record medical AI job notification")


async def run_worker(poll_seconds: float = 2.0) -> None:
    while True:
        processed = await run_one_job()
        if not processed:
            await asyncio.sleep(poll_seconds)


if __name__ == "__main__":
    asyncio.run(run_worker())
