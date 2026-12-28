"""MediNexus AI API v2 - Phase 21 Enterprise Integrations, Background Jobs, HL7, DICOMweb & Observability Router."""

from typing import Annotated, Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.enterprise_integration import NotificationDeliveryLog
from app.models.notification import Notification
from app.models.user import Role, User
from app.schemas.enterprise_integration import (
    BackgroundJobCreateIn,
    BackgroundJobOut,
    DicomPacsStatusOut,
    DicomStudyLinkOut,
    DicomStudyRegisterIn,
    Hl7IngestIn,
    Hl7ReceiptOut,
    IntegrationObservabilityOut,
    JobProcessBatchOut,
    NotificationDeliveryLogOut,
    NotificationDispatchIn,
)
from app.services.background_jobs import BackgroundJobService
from app.services.dicom_pacs import DicomPacsService
from app.services.hl7_service import Hl7InteroperabilityService
from app.services.notification_providers import NotificationProviderDispatcher
from app.services.telemetry_observability import IntegrationObservabilityService

router = APIRouter()

ADMIN_OBSERVABILITY_ROLES = (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.QUALITY_ADMIN)


# ---------------------------------------------------------------------------
# 1. External Integration Observability
# ---------------------------------------------------------------------------


@router.get(
    "/health",
    response_model=IntegrationObservabilityOut,
    summary="Inspect Real External Integration Health, Redis Pooling & Background Queue",
)
async def get_integration_health(
    current_user: Annotated[User, Depends(require_roles(*ADMIN_OBSERVABILITY_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> IntegrationObservabilityOut:
    return await IntegrationObservabilityService(db).inspect_all_integrations()


# ---------------------------------------------------------------------------
# 2. Persistent Background Job Queue
# ---------------------------------------------------------------------------


@router.post(
    "/jobs",
    response_model=BackgroundJobOut,
    status_code=status.HTTP_201_CREATED,
    summary="Enqueue Persistent Background Job (Idempotent)",
)
async def enqueue_background_job(
    payload: BackgroundJobCreateIn,
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> BackgroundJobOut:
    return await BackgroundJobService(db).enqueue(current_user, payload)


@router.post(
    "/jobs/process",
    response_model=JobProcessBatchOut,
    summary="Process Due Background Jobs with Exponential Backoff & Dead-Lettering",
)
async def process_due_background_jobs(
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=20, ge=1, le=100),
) -> JobProcessBatchOut:
    return await BackgroundJobService(db).process_due_jobs(current_user, limit=limit)


@router.get("/jobs", response_model=list[BackgroundJobOut], summary="List Background Jobs")
async def list_background_jobs(
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[BackgroundJobOut]:
    return await BackgroundJobService(db).list_jobs(current_user, status_filter=status_filter, limit=limit)


@router.get("/jobs/{job_id}", response_model=BackgroundJobOut, summary="Get Background Job Status")
async def get_background_job(
    job_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> BackgroundJobOut:
    return await BackgroundJobService(db).get_job(current_user, job_id)


@router.post("/jobs/{job_id}/retry-dlq", response_model=BackgroundJobOut, summary="Requeue Dead-Letter Job")
async def retry_dead_letter_job(
    job_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> BackgroundJobOut:
    return await BackgroundJobService(db).retry_dead_letter(current_user, job_id)


# ---------------------------------------------------------------------------
# 3. HL7 v2 Ingestion & Validation
# ---------------------------------------------------------------------------


@router.post(
    "/hl7/ingest",
    response_model=Hl7ReceiptOut,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest, Validate & Deduplicate HL7 v2 Message with ACK/NACK",
)
async def ingest_hl7_v2_message(
    payload: Hl7IngestIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.LAB_ADMIN, Role.NURSE)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Hl7ReceiptOut:
    return await Hl7InteroperabilityService(db).ingest_message(current_user, payload)


@router.get("/hl7/receipts", response_model=list[Hl7ReceiptOut], summary="List HL7 v2 Message Receipts")
async def list_hl7_receipts(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.LAB_ADMIN, Role.NURSE)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=50, ge=1, le=200),
) -> list[Hl7ReceiptOut]:
    return await Hl7InteroperabilityService(db).list_receipts(current_user, limit=limit)


# ---------------------------------------------------------------------------
# 4. DICOMweb / PACS Integration Foundation (QIDO-RS, WADO-RS, STOW-RS)
# ---------------------------------------------------------------------------


@router.get("/dicomweb/status", response_model=DicomPacsStatusOut, summary="Get External PACS / DICOMweb Configuration Status")
async def get_dicomweb_status(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.RADIOLOGIST, Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DicomPacsStatusOut:
    return DicomPacsService(db).get_pacs_status()


@router.post(
    "/dicomweb/studies",
    response_model=DicomStudyLinkOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register DICOMweb Study Link & Stage STOW-RS against Encrypted Document",
)
async def register_dicom_study(
    payload: DicomStudyRegisterIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.RADIOLOGIST, Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DicomStudyLinkOut:
    return await DicomPacsService(db).register_study_link(current_user, payload)


@router.get(
    "/dicomweb/studies/qido",
    response_model=dict[str, Any],
    summary="QIDO-RS Query Authorized Local Vault Studies & PACS Readiness",
)
async def qido_search_dicom_studies(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.RADIOLOGIST, Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN, Role.PATIENT)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    study_uid: str | None = Query(default=None),
    modality: str | None = Query(default=None),
) -> dict[str, Any]:
    return await DicomPacsService(db).qido_list_links(current_user, study_uid=study_uid, modality=modality)


@router.get(
    "/dicomweb/studies/{study_link_id}/wado",
    summary="WADO-RS Retrieve Encrypted Study Bytes via Authorized Vault",
)
async def wado_retrieve_study(
    study_link_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.RADIOLOGIST, Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN, Role.PATIENT)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    doc, content = await DicomPacsService(db).wado_retrieve_document(current_user, study_link_id)
    return Response(
        content=content,
        media_type=doc.mime_type or "application/dicom",
        headers={"Content-Disposition": f'attachment; filename="{doc.file_name}"'},
    )


# ---------------------------------------------------------------------------
# 5. Notification Provider Adapters & Delivery Logs
# ---------------------------------------------------------------------------


@router.post(
    "/notifications/dispatch",
    response_model=NotificationDeliveryLogOut,
    summary="Dispatch Notification via Channel Provider Adapter with Retry Queueing",
)
async def dispatch_notification_via_adapter(
    payload: NotificationDispatchIn,
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> NotificationDeliveryLogOut:
    notif = await db.get(Notification, payload.notification_id)
    if not notif:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")

    log_row = await NotificationProviderDispatcher(db).dispatch_with_tracking(
        notification_id=notif.id,
        recipient_user_id=notif.user_id,
        channel=payload.channel,
        subject=notif.title,
        body=notif.message,
        attempt_count=1,
        actor_user_id=current_user.id,
    )
    if log_row.status == "FAILED" and payload.enqueue_retry_on_failure:
        await BackgroundJobService(db).enqueue(
            current_user,
            BackgroundJobCreateIn(
                job_type="NOTIFICATION_DISPATCH_RETRY",
                queue_name="notifications",
                idempotency_key=f"notif-retry:{notif.id}:{payload.channel.upper()}",
                payload={"notification_id": str(notif.id), "channel": payload.channel.upper()},
                max_attempts=3,
            ),
        )
    return NotificationDeliveryLogOut.model_validate(log_row)


@router.get(
    "/notifications/{notification_id}/deliveries",
    response_model=list[NotificationDeliveryLogOut],
    summary="List Delivery Logs for Notification",
)
async def list_notification_deliveries(
    notification_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PATIENT, Role.DOCTOR))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[NotificationDeliveryLogOut]:
    notif = await db.get(Notification, notification_id)
    if not notif:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    if current_user.effective_role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN) and notif.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot view another user's notification logs")
    rows = (
        await db.execute(
            select(NotificationDeliveryLog)
            .where(NotificationDeliveryLog.notification_id == notification_id)
            .order_by(desc(NotificationDeliveryLog.last_attempt_at))
        )
    ).scalars().all()
    return [NotificationDeliveryLogOut.model_validate(r) for r in rows]
