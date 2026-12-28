"""MediNexus AI API v2 - Medical AI & Document Processing Router.

Encrypted document vault upload, local pipeline queueing, OCR retrieval,
non-fabricating image screening, clinician reviews, and secure file download.
"""

from typing import Annotated, Any
import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Header,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_active_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.imaging import (
    ApiEnvelope,
    ChatQuestionRequest,
    MedicalAIJobResponse,
    MedicalAIResultResponse,
    MedicalAIReviewInput,
    MedicalAIStatusResponse,
    MedicalDocumentResponse,
    MedicalOCRDataResponse,
    MedicalReportChatAnswerResponse,
    MedicalReportInsightResponse,
    PendingMedicalReviewResponse,
)
from app.services.imaging import ImagingService
from app.services.medical_vault import read_bounded_upload, safe_download_filename

router = APIRouter()


# ---------------------------------------------------------------------------
# Status & Readiness
# ---------------------------------------------------------------------------


@router.get(
    "/status",
    response_model=ApiEnvelope,
    status_code=status.HTTP_200_OK,
    summary="Medical AI Processing Readiness",
)
async def get_medical_ai_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiEnvelope:
    """Return local encryption vault, OCR, and imaging model readiness."""
    service = ImagingService(db)
    st = service.get_status()
    return ApiEnvelope(success=True, message="Medical AI status retrieved", data=st)


# ---------------------------------------------------------------------------
# Document Vault & Upload
# ---------------------------------------------------------------------------


@router.get(
    "/documents",
    response_model=ApiEnvelope,
    status_code=status.HTTP_200_OK,
    summary="List Medical Documents",
)
async def list_medical_documents(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiEnvelope:
    """List encrypted documents owned by current authenticated user."""
    service = ImagingService(db)
    docs = await service.list_documents_for_user(current_user)
    return ApiEnvelope(success=True, message="Documents retrieved", data=docs)


@router.post(
    "/documents",
    response_model=ApiEnvelope,
    status_code=status.HTTP_201_CREATED,
    summary="Upload Medical Document to Vault",
)
async def upload_medical_document(
    document: Annotated[UploadFile, File(description="Medical scan or report file")],
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiEnvelope:
    """Accept, validate, encrypt, and store a medical document in the vault."""
    file_bytes = await read_bounded_upload(document)
    service = ImagingService(db)
    doc, study = await service.upload_document(
        user=current_user,
        filename=document.filename or "document.bin",
        data=file_bytes,
    )
    doc_resp = MedicalDocumentResponse(
        id=doc.id,
        file_name=doc.file_name,
        document_type=doc.document_type,
        mime_type=doc.mime_type,
        file_size=doc.file_size,
        uploaded_at=doc.uploaded_at,
        status=doc.status,
        is_image=bool(doc.mime_type and (doc.mime_type.startswith("image/") or doc.mime_type == "application/dicom")),
        latest_job=None,
    )
    return ApiEnvelope(success=True, message="The original file is encrypted and saved in your private vault.", data=doc_resp)


# ---------------------------------------------------------------------------
# Processing & Image Analysis Jobs
# ---------------------------------------------------------------------------


@router.post(
    "/documents/{document_id}/process",
    response_model=ApiEnvelope,
    status_code=status.HTTP_200_OK,
    summary="Queue Document OCR / Text Extraction",
)
async def process_document(
    document_id: uuid.UUID,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiEnvelope:
    """Queue local text extraction job with idempotency support."""
    key = idempotency_key or uuid.uuid4().hex
    service = ImagingService(db)
    job = await service.queue_document_process(
        user=current_user, document_id=document_id, idempotency_key=key
    )
    return ApiEnvelope(success=True, message="Document processing queued", data=job)


@router.post(
    "/images/{document_id}/analyze",
    response_model=ApiEnvelope,
    status_code=status.HTTP_200_OK,
    summary="Queue Medical Image Screening",
)
async def analyze_image(
    document_id: uuid.UUID,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiEnvelope:
    """Queue imaging evaluation. Enforces non-fabrication safeguards."""
    key = idempotency_key or uuid.uuid4().hex
    service = ImagingService(db)
    job = await service.request_image_analysis(
        user=current_user, document_id=document_id, idempotency_key=key
    )
    return ApiEnvelope(success=True, message="Image analysis queued", data=job)


@router.get(
    "/jobs/{job_id}",
    response_model=ApiEnvelope,
    status_code=status.HTTP_200_OK,
    summary="Get Processing Job Status",
)
async def get_job(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiEnvelope:
    """Retrieve async job status and error codes."""
    service = ImagingService(db)
    job = await service.get_job(user=current_user, job_id=job_id)
    return ApiEnvelope(success=True, message="Job status retrieved", data=job)


@router.post(
    "/jobs/{job_id}/retry",
    response_model=ApiEnvelope,
    status_code=status.HTTP_200_OK,
    summary="Retry Processing Job",
)
async def retry_job(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiEnvelope:
    """Retry a failed async processing job."""
    service = ImagingService(db)
    job = await service.retry_job(user=current_user, job_id=job_id)
    return ApiEnvelope(success=True, message="Job retry queued", data=job)


# ---------------------------------------------------------------------------
# Results, OCR & Intelligence
# ---------------------------------------------------------------------------


@router.get(
    "/documents/{document_id}/ocr",
    response_model=ApiEnvelope,
    status_code=status.HTTP_200_OK,
    summary="Get Document OCR Data",
)
async def get_document_ocr(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiEnvelope:
    """Retrieve extracted OCR text and recognized entities."""
    service = ImagingService(db)
    ocr_data = await service.get_document_ocr(user=current_user, document_id=document_id)
    return ApiEnvelope(success=True, message="OCR extraction retrieved", data=ocr_data)


@router.get(
    "/documents/{document_id}/result",
    response_model=ApiEnvelope,
    status_code=status.HTTP_200_OK,
    summary="Get Document AI Result",
)
async def get_document_result(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiEnvelope:
    """Retrieve structured decision support result with clinical disclaimer."""
    service = ImagingService(db)
    res = await service.get_document_result(user=current_user, document_id=document_id)
    return ApiEnvelope(success=True, message="Result retrieved", data=res)


@router.get(
    "/documents/{document_id}/intelligence",
    response_model=ApiEnvelope,
    status_code=status.HTTP_200_OK,
    summary="Get Document Intelligence Summary",
)
async def get_document_intelligence(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiEnvelope:
    """Retrieve assistive insights without autonomous diagnostic claims."""
    service = ImagingService(db)
    insight = await service.get_document_intelligence(user=current_user, document_id=document_id)
    return ApiEnvelope(success=True, message="Document intelligence retrieved", data=insight)


@router.post(
    "/documents/{document_id}/chat",
    response_model=ApiEnvelope,
    status_code=status.HTTP_200_OK,
    summary="Chat with Document Assistant",
)
async def chat_document(
    document_id: uuid.UUID,
    body: ChatQuestionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ApiEnvelope:
    """Safe, non-diagnostic assistant answering questions regarding document."""
    service = ImagingService(db)
    ans = await service.chat_document(
        user=current_user, document_id=document_id, question=body.question
    )
    return ApiEnvelope(success=True, message="Response generated", data=ans)


# ---------------------------------------------------------------------------
# Clinician Review Queue & Sign-Off
# ---------------------------------------------------------------------------


@router.get(
    "/reviews/pending",
    response_model=ApiEnvelope,
    status_code=status.HTTP_200_OK,
    summary="List Pending Clinician Reviews",
)
async def list_pending_reviews(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.DOCTOR, Role.RADIOLOGIST, Role.SYSTEM_ADMIN)),
) -> ApiEnvelope:
    """List unreviewed documents and studies awaiting practitioner sign-off."""
    service = ImagingService(db)
    pending = await service.get_pending_reviews(doctor_user=current_user)
    return ApiEnvelope(success=True, message="Pending reviews retrieved", data=pending)


@router.post(
    "/results/{result_id}/review",
    response_model=ApiEnvelope,
    status_code=status.HTTP_200_OK,
    summary="Submit Clinician Review",
)
async def submit_result_review(
    result_id: uuid.UUID,
    body: MedicalAIReviewInput,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.DOCTOR, Role.RADIOLOGIST, Role.SYSTEM_ADMIN)),
) -> ApiEnvelope:
    """Record practitioner decision (ACCEPTED, REJECTED, MODIFIED)."""
    service = ImagingService(db)
    outcome = await service.review_by_result_id(
        doctor_user=current_user, result_id=result_id, data=body
    )
    return ApiEnvelope(success=True, message="Review recorded successfully", data=outcome)


# ---------------------------------------------------------------------------
# Secure File Download
# ---------------------------------------------------------------------------


@router.get(
    "/documents/{document_id}/download",
    summary="Download Decrypted Original File",
    response_class=Response,
)
async def download_document(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Response:
    """Retrieve and stream decrypted document content for authorized owner or clinician."""
    service = ImagingService(db)
    doc, content = await service.get_document_for_download(user=current_user, document_id=document_id)
    filename = safe_download_filename(doc.file_name, "medical-document")
    return Response(
        content=content,
        media_type=doc.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "X-Content-SHA256": doc.checksum or "",
        },
    )
