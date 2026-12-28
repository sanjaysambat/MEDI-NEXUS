"""MediNexus AI API v2 - Diagnostics and Laboratory Orders Router.

Exposes endpoints for placing diagnostic orders, tracking specimen intake,
submitting test findings, verifying results, generating sealed PDF laboratory reports,
verifying cryptographic report integrity, and reviewing diagnostic reports.
"""

from collections.abc import Sequence
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.diagnostic_order import (
    DiagnosticOrderIn,
    DiagnosticOrderListResponse,
    DiagnosticOrderOut,
    DiagnosticOrderStatusUpdate,
    SpecimenCollectionIn,
    SpecimenCollectionOut,
)
from app.schemas.diagnostic_report import (
    DiagnosticReportOut,
    LabReportMetadataOut,
    LabReportVerificationOut,
    LabReportVerifyIn,
    LabResultsBatchUpdate,
)
from app.services.diagnostic_order import DiagnosticOrderService
from app.services.medical_vault import read_bounded_upload, safe_download_filename

router = APIRouter()


@router.post(
    "/orders",
    response_model=DiagnosticOrderOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a diagnostic laboratory order",
    description="Authorized clinicians place diagnostic orders for validated patients.",
)
async def create_diagnostic_order(
    payload: DiagnosticOrderIn,
    current_user: User = Depends(require_roles(Role.DOCTOR, Role.PATIENT, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> DiagnosticOrderOut:
    service = DiagnosticOrderService(db)
    return await service.create_order(current_user, payload)


@router.get(
    "/orders",
    response_model=DiagnosticOrderListResponse,
    summary="List diagnostic orders",
    description="Role-scoped listing of diagnostic orders (Patients see own, Doctors see authored, Labs see assigned).",
)
async def list_diagnostic_orders(
    patient_id: uuid.UUID | None = Query(default=None, description="Filter by target patient (clinicians/admins)"),
    laboratory_id: uuid.UUID | None = Query(default=None, description="Filter by laboratory facility"),
    order_status: str | None = Query(default=None, alias="status", description="Filter by lifecycle status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DiagnosticOrderListResponse:
    service = DiagnosticOrderService(db)
    return await service.list_orders(
        user=current_user,
        patient_id=patient_id,
        laboratory_id=laboratory_id,
        status_filter=order_status,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/orders/doctor",
    response_model=DiagnosticOrderListResponse,
    summary="List diagnostic orders authored by current doctor",
)
async def list_doctor_diagnostic_orders(
    patient_id: uuid.UUID | None = Query(default=None),
    order_status: str | None = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(require_roles(Role.DOCTOR)),
    db: AsyncSession = Depends(get_db),
) -> DiagnosticOrderListResponse:
    service = DiagnosticOrderService(db)
    return await service.list_orders(
        user=current_user,
        patient_id=patient_id,
        status_filter=order_status,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/lab/orders",
    response_model=DiagnosticOrderListResponse,
    summary="List diagnostic orders assigned to laboratory facility",
)
async def list_lab_assigned_orders(
    order_status: str | None = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(require_roles(Role.LAB_ADMIN, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> DiagnosticOrderListResponse:
    service = DiagnosticOrderService(db)
    return await service.list_orders(
        user=current_user,
        status_filter=order_status,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/orders/{order_id}",
    response_model=DiagnosticOrderOut,
    summary="Get single diagnostic order details",
)
async def get_diagnostic_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DiagnosticOrderOut:
    service = DiagnosticOrderService(db)
    return await service.get_order(current_user, order_id)


@router.post(
    "/orders/{order_id}/specimen",
    response_model=SpecimenCollectionOut,
    summary="Record biological specimen collection for order",
    description="Laboratory staff logs specimen intake, advancing order status to IN_PROGRESS.",
)
async def record_specimen_collection(
    order_id: uuid.UUID,
    payload: SpecimenCollectionIn,
    current_user: User = Depends(require_roles(Role.LAB_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> SpecimenCollectionOut:
    service = DiagnosticOrderService(db)
    return await service.record_specimen_collection(current_user, order_id, payload)


@router.patch(
    "/orders/{order_id}/status",
    response_model=DiagnosticOrderOut,
    summary="Update diagnostic order lifecycle status",
    description="Transitions order status following valid state machine rules.",
)
async def update_diagnostic_order_status(
    order_id: uuid.UUID,
    payload: DiagnosticOrderStatusUpdate,
    current_user: User = Depends(require_roles(Role.LAB_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> DiagnosticOrderOut:
    service = DiagnosticOrderService(db)
    return await service.update_order_status(current_user, order_id, payload.status)


@router.put(
    "/orders/{order_id}/results",
    response_model=DiagnosticOrderOut,
    summary="Submit or review diagnostic test findings (Lab Staff)",
)
@router.post(
    "/orders/{order_id}/results",
    response_model=DiagnosticOrderOut,
    summary="Submit diagnostic test findings (Lab Staff alias)",
)
async def submit_test_results(
    order_id: uuid.UUID,
    payload: LabResultsBatchUpdate,
    current_user: User = Depends(require_roles(Role.LAB_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> DiagnosticOrderOut:
    service = DiagnosticOrderService(db)
    return await service.enter_results(current_user, order_id, payload)


@router.post(
    "/orders/{order_id}/publish",
    response_model=DiagnosticOrderOut,
    summary="Verify findings and publish completed diagnostic report to EHR",
)
@router.post(
    "/orders/{order_id}/verify",
    response_model=DiagnosticOrderOut,
    summary="Verify and publish diagnostic report (alias)",
)
async def publish_diagnostic_report(
    order_id: uuid.UUID,
    current_user: User = Depends(require_roles(Role.LAB_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> DiagnosticOrderOut:
    service = DiagnosticOrderService(db)
    return await service.update_order_status(current_user, order_id, "completed")


@router.get(
    "/reports",
    response_model=list[DiagnosticReportOut],
    summary="List verified diagnostic reports",
    description="Review formal verified diagnostic reports (Patient, Doctor, Lab Admin, Hospital Admin, System Admin).",
)
async def list_diagnostic_reports(
    patient_id: uuid.UUID | None = Query(default=None),
    order_id: uuid.UUID | None = Query(default=None, description="Filter by laboratory order ID"),
    appointment_id: uuid.UUID | None = Query(default=None, description="Filter by clinical encounter/appointment ID"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Sequence[DiagnosticReportOut]:
    service = DiagnosticOrderService(db)
    return await service.list_reports(
        user=current_user,
        patient_id=patient_id,
        order_id=order_id,
        appointment_id=appointment_id,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/encounters/{encounter_id}/reports",
    response_model=list[DiagnosticReportOut],
    summary="List laboratory reports associated with a clinical encounter",
    description="Retrieve authorized verified diagnostic reports linked to an appointment or clinical record encounter.",
)
async def list_encounter_laboratory_reports(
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


@router.post(
    "/orders/{order_id}/report",
    response_model=LabReportMetadataOut,
    status_code=status.HTTP_200_OK,
    summary="Verify results and finalize laboratory PDF report",
    description="Verify recorded findings, generate encrypted sealed PDF report, and publish to patient EHR.",
)
@router.post(
    "/orders/{order_id}/reports/finalize",
    response_model=LabReportMetadataOut,
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
async def finalize_order_laboratory_report(
    order_id: uuid.UUID,
    current_user: User = Depends(require_roles(Role.LAB_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> LabReportMetadataOut:
    service = DiagnosticOrderService(db)
    return await service.finalize_order_report(current_user, order_id)


@router.get(
    "/orders/{order_id}/report",
    response_model=LabReportMetadataOut,
    summary="Get finalized laboratory report metadata for an order",
)
async def get_order_laboratory_report_metadata(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LabReportMetadataOut:
    service = DiagnosticOrderService(db)
    return await service.get_order_report_metadata(current_user, order_id)


@router.get(
    "/orders/{order_id}/report/pdf",
    summary="Download finalized laboratory report PDF by order ID",
    response_class=Response,
)
async def download_order_laboratory_report_pdf(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    service = DiagnosticOrderService(db)
    filename, pdf_bytes, pdf_sha256 = await service.download_order_report_pdf(current_user, order_id)
    safe_name = safe_download_filename(filename, "lab-report.pdf")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "Cache-Control": "private, no-store, no-cache, must-revalidate",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "X-Report-SHA256": pdf_sha256,
        },
    )


@router.get(
    "/reports/{report_id}",
    response_model=DiagnosticReportOut,
    summary="Get single verified diagnostic report",
)
async def get_diagnostic_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DiagnosticReportOut:
    service = DiagnosticOrderService(db)
    return await service.get_report(current_user, report_id)


@router.get(
    "/reports/{report_id}/metadata",
    response_model=LabReportMetadataOut,
    summary="Get comprehensive finalized report metadata and verification status",
)
async def get_diagnostic_report_metadata(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LabReportMetadataOut:
    service = DiagnosticOrderService(db)
    return await service.get_report_metadata(current_user, report_id)


@router.get(
    "/reports/{report_id}/pdf",
    summary="Download authorized finalized laboratory report PDF",
    response_class=Response,
)
async def download_diagnostic_report_pdf(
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
    summary="Verify cryptographic integrity of stored laboratory report",
)
async def verify_diagnostic_report_get(
    report_id: uuid.UUID,
    pdf_sha256: str | None = Query(default=None, min_length=64, max_length=64),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LabReportVerificationOut:
    service = DiagnosticOrderService(db)
    return await service.verify_report_integrity(
        current_user,
        report_id,
        supplied_sha256=pdf_sha256,
    )


@router.post(
    "/reports/{report_id}/verify",
    response_model=LabReportVerificationOut,
    summary="Verify cryptographic integrity of laboratory report or uploaded PDF",
)
async def verify_diagnostic_report_post(
    report_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LabReportVerificationOut:
    supplied_pdf_bytes: bytes | None = None
    supplied_sha256: str | None = None
    content_type = (request.headers.get("content-type") or "").lower()

    if "multipart/form-data" in content_type:
        form = await request.form()
        uploaded = form.get("file")
        if uploaded is not None and hasattr(uploaded, "read"):
            supplied_pdf_bytes = await read_bounded_upload(uploaded)  # type: ignore[arg-type]
        raw_sha = form.get("pdf_sha256")
        if isinstance(raw_sha, str) and raw_sha.strip():
            supplied_sha256 = raw_sha.strip()
    elif "application/json" in content_type:
        body_bytes = await request.body()
        if body_bytes.strip():
            try:
                parsed = LabReportVerifyIn.model_validate_json(body_bytes)
                supplied_sha256 = parsed.pdf_sha256
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Invalid verification payload: {exc}",
                ) from exc

    service = DiagnosticOrderService(db)
    return await service.verify_report_integrity(
        current_user,
        report_id,
        supplied_pdf_bytes=supplied_pdf_bytes,
        supplied_sha256=supplied_sha256,
    )
