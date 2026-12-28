"""MediNexus AI API v2 - Medical Imaging & Radiology Router.

Clinical image study registration, encrypted file upload, diagnostic reporting,
assistive decision support without fabricated diagnoses, and clinician verification.
"""

from typing import Annotated, Any
import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_active_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.imaging import (
    ImagingReviewInput,
    ImagingStudyListResponse,
    ImagingStudyReportResponse,
    ImagingStudyResponse,
    ImagingStudyResultResponse,
    MedicalAIJobResponse,
    PaginationMeta,
)
from app.services.imaging import ImagingService
from app.services.medical_vault import read_bounded_upload

router = APIRouter()


# ---------------------------------------------------------------------------
# Imaging Studies Management
# ---------------------------------------------------------------------------


@router.post(
    "/studies",
    response_model=ImagingStudyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register & Upload Imaging Study",
    description="Securely upload a medical imaging scan (X-Ray, CT, MRI, Ultrasound) into the encrypted vault.",
)
async def create_imaging_study(
    file: Annotated[UploadFile, File(description="Imaging scan file (PNG, JPEG, TIFF, DICOM, PDF)")],
    modality: Annotated[str, Form(description="Imaging modality (e.g. X_RAY, CT, MRI)")] = "X_RAY",
    body_site: Annotated[str | None, Form(description="Anatomical body site")] = None,
    medical_record_id: Annotated[uuid.UUID | None, Form(description="Optional linked medical record")] = None,
    patient_id: Annotated[uuid.UUID | None, Form(description="Optional target patient profile UUID (for clinician uploads)")] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ImagingStudyResponse:
    """Accept multipart upload, validate magic bytes, encrypt payload, and create study."""
    file_bytes = await read_bounded_upload(file)
    service = ImagingService(db)
    doc, study = await service.upload_document(
        user=current_user,
        filename=file.filename or "scan.png",
        data=file_bytes,
        modality=modality,
        body_site=body_site,
        patient_id=patient_id,
        medical_record_id=medical_record_id,
    )
    if study is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded file is not a supported imaging format",
        )
    return ImagingStudyResponse(
        id=study.id,
        document_id=doc.id,
        modality=study.modality,
        body_site=study.body_site,
        status=study.status,
        image_metadata=study.image_metadata or {},
        file_name=doc.file_name,
        file_size=doc.file_size,
        mime_type=doc.mime_type,
        uploaded_at=doc.uploaded_at,
        patient_id=doc.patient_id,
        medical_record_id=doc.medical_record_id,
        created_at=study.created_at,
        updated_at=study.updated_at,
    )


@router.post(
    "/studies/{study_id}/upload",
    response_model=ImagingStudyResponse,
    status_code=status.HTTP_200_OK,
    summary="Upload File For Existing Study",
)
async def upload_study_file(
    study_id: uuid.UUID,
    file: Annotated[UploadFile, File(...)],
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ImagingStudyResponse:
    """Upload or update file content for an existing imaging study."""
    file_bytes = await read_bounded_upload(file)
    service = ImagingService(db)
    return await service.attach_file_to_study(
        user=current_user,
        study_id=study_id,
        filename=file.filename or "scan.png",
        data=file_bytes,
    )


@router.get(
    "/studies",
    response_model=ImagingStudyListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Imaging Studies",
    description="List imaging studies for the authenticated patient or supervising clinician.",
)
async def list_imaging_studies(
    page: Annotated[int, Query(ge=1, description="Page index")] = 1,
    limit: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ImagingStudyListResponse:
    """List imaging studies with access-controlled visibility."""
    service = ImagingService(db)
    studies, total = await service.list_imaging_studies(user=current_user, page=page, limit=limit)
    return ImagingStudyListResponse(
        success=True,
        message="Imaging studies retrieved successfully",
        data=studies,
        items=studies,
        meta=PaginationMeta(page=page, limit=limit, total=total),
        page=page,
        page_size=limit,
        total=total,
    )


@router.get(
    "/studies/{study_id}",
    response_model=ImagingStudyResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Imaging Study Details",
)
async def get_imaging_study(
    study_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ImagingStudyResponse:
    """Fetch imaging study with IDOR ownership validation."""
    service = ImagingService(db)
    return await service.get_imaging_study(user=current_user, study_id=study_id)


# ---------------------------------------------------------------------------
# Analysis & Decision Support
# ---------------------------------------------------------------------------


@router.post(
    "/studies/{study_id}/analyze",
    response_model=MedicalAIJobResponse,
    status_code=status.HTTP_200_OK,
    summary="Request Image Analysis",
    description="Initiate image analysis. Safely reports model unavailability without fabricating findings.",
)
async def analyze_imaging_study(
    study_id: uuid.UUID,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> MedicalAIJobResponse:
    """Queue imaging evaluation. Enforces idempotency and clinical safety."""
    key = idempotency_key or uuid.uuid4().hex
    service = ImagingService(db)
    study = await service.get_imaging_study(user=current_user, study_id=study_id)
    return await service.request_image_analysis(
        user=current_user,
        document_id=study.document_id,
        idempotency_key=key,
    )


@router.get(
    "/studies/{study_id}/result",
    response_model=ImagingStudyResultResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Study Decision Support Result",
)
async def get_study_result(
    study_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ImagingStudyResultResponse:
    """Fetch assistive result with mandatory clinical disclaimer."""
    service = ImagingService(db)
    return await service.get_study_result(user=current_user, study_id=study_id)


@router.post(
    "/studies/{study_id}/quality-check",
    status_code=status.HTTP_200_OK,
    summary="Run Deterministic Image Quality Screening",
    description="Validates imaging dimensions, contrast dynamic range, and DICOM header structure without fabricating pathology.",
)
async def quality_check_imaging_study(
    study_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> dict[str, Any]:
    """Run deterministic Phase 22 image quality screening on encrypted vault study bytes."""
    service = ImagingService(db)
    quality_meta = await service.run_quality_screening(user=current_user, study_id=study_id)
    return {
        "success": True,
        "studyId": str(study_id),
        "qualityScreening": quality_meta,
    }


@router.get(
    "/studies/{study_id}/report",
    response_model=ImagingStudyReportResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Imaging Study Diagnostic Report",
)
async def get_study_report(
    study_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ImagingStudyReportResponse:
    """Retrieve structured diagnostic report with clinician verification status."""
    service = ImagingService(db)
    return await service.get_study_report(user=current_user, study_id=study_id)


# ---------------------------------------------------------------------------
# Clinician Review
# ---------------------------------------------------------------------------


@router.post(
    "/studies/{study_id}/review",
    response_model=ImagingStudyResponse,
    status_code=status.HTTP_200_OK,
    summary="Clinician Review & Verification",
    description="Allow a verified doctor or radiologist to record formal clinical impressions.",
)
async def review_imaging_study(
    study_id: uuid.UUID,
    body: ImagingReviewInput,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.DOCTOR, Role.RADIOLOGIST, Role.SYSTEM_ADMIN)),
) -> ImagingStudyResponse:
    """Record clinician verification. Transitions study to CLINICIAN_REVIEWED."""
    service = ImagingService(db)
    return await service.review_study(
        doctor_user=current_user,
        study_id=study_id,
        data=body,
    )
