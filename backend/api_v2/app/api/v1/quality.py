"""MediNexus AI API v2 - Clinical Quality Governance & CAPA Router."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.enterprise_iam import (
    QualityAuditCreate,
    QualityAuditListResponse,
    QualityAuditOut,
    QualityAuditUpdate,
    QualityCapaCreate,
    QualityCapaListResponse,
    QualityCapaOut,
    QualityCapaUpdate,
    QualityIndicatorCreate,
    QualityIndicatorListResponse,
    QualityIndicatorOut,
    QualityIndicatorUpdate,
)
from app.services.enterprise_iam import ClinicalQualityService

router = APIRouter()

QUALITY_ALLOWED_ROLES = (Role.QUALITY_ADMIN, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)


# --- Clinical Quality Audits ---


@router.get("/audits", response_model=QualityAuditListResponse, summary="List quality audits")
async def list_quality_audits(
    search: Annotated[str | None, Query(max_length=120)] = None,
    status_filter: Annotated[str | None, Query(alias="status", max_length=32)] = None,
    department: Annotated[str | None, Query(max_length=120)] = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*QUALITY_ALLOWED_ROLES)),
) -> QualityAuditListResponse:
    items, meta = await ClinicalQualityService(db).list_audits(
        actor=current_user,
        search=search,
        status_filter=status_filter,
        department=department,
        category=category,
        page=page,
        limit=limit,
    )
    return QualityAuditListResponse(success=True, items=items, meta=meta)


@router.post(
    "/audits",
    response_model=QualityAuditOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create quality audit",
)
async def create_quality_audit(
    payload: QualityAuditCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*QUALITY_ALLOWED_ROLES)),
) -> QualityAuditOut:
    return await ClinicalQualityService(db).create_audit(current_user, payload)


@router.get("/audits/{audit_id}", response_model=QualityAuditOut, summary="Get quality audit detail")
async def get_quality_audit(
    audit_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*QUALITY_ALLOWED_ROLES)),
) -> QualityAuditOut:
    return await ClinicalQualityService(db).get_audit(audit_id, actor=current_user)


@router.patch("/audits/{audit_id}", response_model=QualityAuditOut, summary="Update quality audit")
async def update_quality_audit(
    audit_id: uuid.UUID,
    payload: QualityAuditUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*QUALITY_ALLOWED_ROLES)),
) -> QualityAuditOut:
    return await ClinicalQualityService(db).update_audit(current_user, audit_id, payload)


@router.delete(
    "/audits/{audit_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete quality audit",
)
async def delete_quality_audit(
    audit_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*QUALITY_ALLOWED_ROLES)),
) -> None:
    await ClinicalQualityService(db).delete_audit(current_user, audit_id)


# --- Corrective & Preventive Actions (CAPA) ---


@router.get(
    "/corrective-actions",
    response_model=QualityCapaListResponse,
    summary="List CAPA corrective actions",
)
async def list_quality_capa(
    search: Annotated[str | None, Query(max_length=120)] = None,
    status_filter: Annotated[str | None, Query(alias="status", max_length=32)] = None,
    priority: Annotated[str | None, Query(max_length=24)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*QUALITY_ALLOWED_ROLES)),
) -> QualityCapaListResponse:
    items, meta = await ClinicalQualityService(db).list_capa(
        actor=current_user,
        search=search,
        status_filter=status_filter,
        priority=priority,
        page=page,
        limit=limit,
    )
    return QualityCapaListResponse(success=True, items=items, meta=meta)


@router.post(
    "/corrective-actions",
    response_model=QualityCapaOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create CAPA corrective action",
)
async def create_quality_capa(
    payload: QualityCapaCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*QUALITY_ALLOWED_ROLES)),
) -> QualityCapaOut:
    return await ClinicalQualityService(db).create_capa(current_user, payload)


@router.patch(
    "/corrective-actions/{action_id}",
    response_model=QualityCapaOut,
    summary="Update CAPA corrective action",
)
async def update_quality_capa(
    action_id: uuid.UUID,
    payload: QualityCapaUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*QUALITY_ALLOWED_ROLES)),
) -> QualityCapaOut:
    return await ClinicalQualityService(db).update_capa(current_user, action_id, payload)


@router.delete(
    "/corrective-actions/{action_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete CAPA corrective action",
)
async def delete_quality_capa(
    action_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*QUALITY_ALLOWED_ROLES)),
) -> None:
    await ClinicalQualityService(db).delete_capa(current_user, action_id)


# --- Quality Indicators ---


@router.get(
    "/indicators",
    response_model=QualityIndicatorListResponse,
    summary="List quality benchmark indicators",
)
async def list_quality_indicators(
    search: Annotated[str | None, Query(max_length=120)] = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    status_filter: Annotated[str | None, Query(alias="status", max_length=32)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*QUALITY_ALLOWED_ROLES)),
) -> QualityIndicatorListResponse:
    items, meta = await ClinicalQualityService(db).list_indicators(
        actor=current_user,
        search=search,
        category=category,
        status_filter=status_filter,
        page=page,
        limit=limit,
    )
    return QualityIndicatorListResponse(success=True, items=items, meta=meta)


@router.post(
    "/indicators",
    response_model=QualityIndicatorOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create quality benchmark indicator",
)
async def create_quality_indicator(
    payload: QualityIndicatorCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*QUALITY_ALLOWED_ROLES)),
) -> QualityIndicatorOut:
    return await ClinicalQualityService(db).create_indicator(current_user, payload)


@router.patch(
    "/indicators/{indicator_id}",
    response_model=QualityIndicatorOut,
    summary="Update quality benchmark indicator",
)
async def update_quality_indicator(
    indicator_id: uuid.UUID,
    payload: QualityIndicatorUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*QUALITY_ALLOWED_ROLES)),
) -> QualityIndicatorOut:
    return await ClinicalQualityService(db).update_indicator(current_user, indicator_id, payload)


@router.delete(
    "/indicators/{indicator_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete quality benchmark indicator",
)
async def delete_quality_indicator(
    indicator_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*QUALITY_ALLOWED_ROLES)),
) -> None:
    await ClinicalQualityService(db).delete_indicator(current_user, indicator_id)
