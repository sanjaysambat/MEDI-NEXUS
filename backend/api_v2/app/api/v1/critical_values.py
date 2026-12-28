"""MediNexus AI API v2 - Laboratory Critical Value Escalation Router."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.critical_value import (
    CriticalAlertAcknowledgeIn,
    CriticalAlertEscalateIn,
    CriticalAlertResolveIn,
    CriticalThresholdCreate,
    CriticalThresholdOut,
    LabCriticalAlertOut,
)
from app.services.critical_value import CriticalValueService

router = APIRouter()


@router.get(
    "/thresholds",
    response_model=list[CriticalThresholdOut],
    status_code=status.HTTP_200_OK,
    summary="List Configured Critical-Value Thresholds",
)
async def list_critical_thresholds(
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.LAB_ADMIN,
                Role.DOCTOR,
                Role.NURSE,
                Role.HOSPITAL_ADMIN,
                Role.QUALITY_ADMIN,
                Role.SYSTEM_ADMIN,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    active_only: bool = Query(default=True),
) -> list[CriticalThresholdOut]:
    service = CriticalValueService(db)
    return await service.list_thresholds(current_user, active_only=active_only)


@router.post(
    "/thresholds",
    response_model=CriticalThresholdOut,
    status_code=status.HTTP_201_CREATED,
    summary="Configure Validated Critical-Value Threshold",
)
async def create_critical_threshold(
    payload: CriticalThresholdCreate,
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.LAB_ADMIN,
                Role.DOCTOR,
                Role.HOSPITAL_ADMIN,
                Role.QUALITY_ADMIN,
                Role.SYSTEM_ADMIN,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CriticalThresholdOut:
    service = CriticalValueService(db)
    return await service.create_threshold(current_user, payload)


@router.post(
    "/evaluate/{order_id}",
    response_model=list[LabCriticalAlertOut],
    status_code=status.HTTP_200_OK,
    summary="Evaluate Lab Order Results Against Active Critical Thresholds",
)
async def evaluate_order_critical_values(
    order_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.LAB_ADMIN,
                Role.DOCTOR,
                Role.HOSPITAL_ADMIN,
                Role.SYSTEM_ADMIN,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[LabCriticalAlertOut]:
    service = CriticalValueService(db)
    return await service.evaluate_order_results(order_id, actor_user=current_user)


@router.get(
    "/alerts",
    response_model=list[LabCriticalAlertOut],
    status_code=status.HTTP_200_OK,
    summary="List Critical-Value Alerts",
)
async def list_critical_alerts(
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.LAB_ADMIN,
                Role.DOCTOR,
                Role.NURSE,
                Role.HOSPITAL_ADMIN,
                Role.SYSTEM_ADMIN,
                Role.PATIENT,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: str | None = Query(default=None, alias="status"),
    order_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[LabCriticalAlertOut]:
    service = CriticalValueService(db)
    return await service.list_alerts(
        current_user,
        status_filter=status_filter,
        order_id=order_id,
        limit=limit,
    )


@router.post(
    "/alerts/{alert_id}/retry-notification",
    response_model=LabCriticalAlertOut,
    status_code=status.HTTP_200_OK,
    summary="Retry Failed Critical-Value Clinician Notification",
)
async def retry_critical_alert_notification(
    alert_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.LAB_ADMIN,
                Role.DOCTOR,
                Role.HOSPITAL_ADMIN,
                Role.SYSTEM_ADMIN,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LabCriticalAlertOut:
    service = CriticalValueService(db)
    return await service.retry_notification(current_user, alert_id)


@router.post(
    "/alerts/{alert_id}/escalate",
    response_model=LabCriticalAlertOut,
    status_code=status.HTTP_200_OK,
    summary="Escalate Unacknowledged Critical-Value Alert",
)
async def escalate_critical_alert(
    alert_id: uuid.UUID,
    payload: CriticalAlertEscalateIn,
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.LAB_ADMIN,
                Role.DOCTOR,
                Role.NURSE,
                Role.HOSPITAL_ADMIN,
                Role.SYSTEM_ADMIN,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LabCriticalAlertOut:
    service = CriticalValueService(db)
    return await service.escalate_alert(current_user, alert_id, payload)


@router.post(
    "/alerts/{alert_id}/acknowledge",
    response_model=LabCriticalAlertOut,
    status_code=status.HTTP_200_OK,
    summary="Acknowledge Critical-Value Alert (Authorized Clinician)",
)
async def acknowledge_critical_alert(
    alert_id: uuid.UUID,
    payload: CriticalAlertAcknowledgeIn,
    current_user: Annotated[
        User,
        Depends(
            require_roles(Role.DOCTOR, Role.NURSE, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LabCriticalAlertOut:
    service = CriticalValueService(db)
    return await service.acknowledge_alert(current_user, alert_id, payload)


@router.post(
    "/alerts/{alert_id}/resolve",
    response_model=LabCriticalAlertOut,
    status_code=status.HTTP_200_OK,
    summary="Resolve Acknowledged Critical-Value Alert with Resolution Evidence",
)
async def resolve_critical_alert(
    alert_id: uuid.UUID,
    payload: CriticalAlertResolveIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LabCriticalAlertOut:
    service = CriticalValueService(db)
    return await service.resolve_alert(current_user, alert_id, payload)
