"""MediNexus AI API v2 - Electronic Health Record (EHR) Router.

Consolidates patient timeline, clinical encounters, diagnostic reports,
prescriptions, and consultation records into a unified clinical interface.
"""

from collections.abc import Sequence
from datetime import datetime
import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.diagnostic_report import DiagnosticReportOut, LabReportVerificationOut
from app.schemas.ehr import EHROverviewResponse, TimelineResponse
from app.schemas.medical_record import (
    MedicalRecordIn,
    MedicalRecordListResponse,
    MedicalRecordOut,
    MedicalRecordPatch,
)
from app.services.diagnostic_order import DiagnosticOrderService
from app.services.ehr import EHRService
from app.services.medical_vault import safe_download_filename

router = APIRouter()


@router.get(
    "",
    response_model=EHROverviewResponse,
    summary="Get patient EHR overview",
    description="Consolidated electronic health record summary for authenticated patient.",
)
@router.get(
    "/overview",
    response_model=EHROverviewResponse,
    summary="Get patient EHR overview (alias)",
    description="Consolidated electronic health record summary for authenticated patient.",
)
async def get_ehr_overview(
    current_user: User = Depends(require_roles(Role.PATIENT)),
    db: AsyncSession = Depends(get_db),
) -> EHROverviewResponse:
    service = EHRService(db)
    return await service.get_patient_ehr_overview(current_user)


@router.get(
    "/timeline",
    response_model=TimelineResponse,
    summary="Unified patient clinical timeline",
    description="Chronological stream of clinical records, lab reports, prescriptions, and appointments.",
)
async def get_patient_timeline(
    patient_id: uuid.UUID | None = Query(
        default=None, description="Target patient ID (required for doctors/admins; patients see own)"
    ),
    event_type: str | None = Query(
        default=None, description="Filter by event type (e.g. CLINICAL_RECORD, LAB_REPORT, PRESCRIPTION, APPOINTMENT)"
    ),
    date_from: datetime | None = Query(default=None, description="Filter events on or after this timestamp"),
    date_to: datetime | None = Query(default=None, description="Filter events on or before this timestamp"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TimelineResponse:
    service = EHRService(db)
    return await service.get_patient_timeline(
        user=current_user,
        patient_id=patient_id,
        event_type_filter=event_type,
        date_from=date_from,
        date_to=date_to,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/records",
    response_model=MedicalRecordListResponse,
    summary="List clinical medical records",
    description="Query clinical medical records respecting patient ownership and doctor authorization.",
)
async def list_medical_records(
    patient_id: uuid.UUID | None = Query(default=None, description="Target patient ID (clinicians/admins)"),
    record_type: str | None = Query(default=None, description="Filter by clinical record type"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MedicalRecordListResponse:
    service = EHRService(db)
    return await service.list_records(
        user=current_user,
        patient_id=patient_id,
        record_type=record_type,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/patients/{patient_id}/records",
    response_model=MedicalRecordListResponse,
    summary="List patient medical records for authorized clinician",
    description="Query clinical records for a specific patient (Doctor or Admin only).",
)
async def list_patient_records_for_clinician(
    patient_id: uuid.UUID,
    record_type: str | None = Query(default=None, description="Filter by clinical record type"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(require_roles(Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> MedicalRecordListResponse:
    service = EHRService(db)
    return await service.list_records(
        user=current_user,
        patient_id=patient_id,
        record_type=record_type,
        skip=skip,
        limit=limit,
    )


@router.post(
    "/records",
    response_model=MedicalRecordOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create clinician-authored medical record",
    description="Author a clinical medical record for an authorized patient encounter (Doctor or Admin).",
)
async def create_medical_record(
    payload: MedicalRecordIn,
    current_user: User = Depends(require_roles(Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> MedicalRecordOut:
    service = EHRService(db)
    return await service.create_record(user=current_user, data=payload)


@router.get(
    "/records/{record_id}",
    response_model=MedicalRecordOut,
    summary="Get single clinical medical record",
    description="Retrieve a single medical record validating strict patient ownership or clinician authorization.",
)
async def get_medical_record(
    record_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MedicalRecordOut:
    service = EHRService(db)
    return await service.get_record(user=current_user, record_id=record_id)


@router.patch(
    "/records/{record_id}",
    response_model=MedicalRecordOut,
    summary="Update clinical notes on medical record",
    description="Update diagnosis notes or clinical observations (authoring clinician or admin only).",
)
async def update_medical_record(
    record_id: uuid.UUID,
    payload: MedicalRecordPatch,
    current_user: User = Depends(require_roles(Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> MedicalRecordOut:
    service = EHRService(db)
    return await service.update_record(user=current_user, record_id=record_id, data=payload)


@router.get(
    "/reports",
    response_model=Sequence[DiagnosticReportOut],
    summary="List verified diagnostic reports via EHR",
    description="Review formal verified diagnostic reports linked to the electronic health record.",
)
async def list_ehr_diagnostic_reports(
    patient_id: uuid.UUID | None = Query(default=None, description="Target patient ID (clinicians/admins)"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Sequence[DiagnosticReportOut]:
    service = EHRService(db)
    return await service.list_reports(
        user=current_user,
        patient_id=patient_id,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/reports/{report_id}",
    response_model=DiagnosticReportOut,
    summary="Get single verified diagnostic report via EHR",
    description="Retrieve verified diagnostic report with strict relationship/consent verification.",
)
async def get_ehr_diagnostic_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DiagnosticReportOut:
    service = EHRService(db)
    return await service.get_report(user=current_user, report_id=report_id)


@router.get(
    "/reports/{report_id}/pdf",
    summary="Download verified diagnostic report PDF via EHR",
    response_class=Response,
)
async def download_ehr_diagnostic_report_pdf(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    service = DiagnosticOrderService(db)
    filename, pdf_bytes, pdf_sha256 = await service.download_report_pdf(current_user, report_id)
    safe_name = safe_download_filename(filename, "lab-report.pdf")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "Cache-Control": "private, no-store, no-cache, must-revalidate",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "X-Report-Id": str(report_id),
            "X-Report-SHA256": pdf_sha256,
        },
    )


@router.get(
    "/reports/{report_id}/verify",
    response_model=LabReportVerificationOut,
    summary="Verify diagnostic report cryptographic integrity via EHR",
)
async def verify_ehr_diagnostic_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LabReportVerificationOut:
    service = DiagnosticOrderService(db)
    return await service.verify_report_integrity(current_user, report_id)


@router.get(
    "/encounters/{encounter_id}/reports",
    response_model=Sequence[DiagnosticReportOut],
    summary="List diagnostic reports linked to a clinical encounter via EHR",
)
async def list_ehr_encounter_reports(
    encounter_id: uuid.UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Sequence[DiagnosticReportOut]:
    service = DiagnosticOrderService(db)
    return await service.list_encounter_reports(
        user=current_user,
        encounter_id=encounter_id,
        skip=skip,
        limit=limit,
    )
