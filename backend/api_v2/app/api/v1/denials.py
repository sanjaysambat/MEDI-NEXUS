"""MediNexus AI API v2 - Phase 20 Insurance Denial Management Router."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.denial_surveillance import (
    DenialAnalyticsOut,
    DenialAppealIn,
    DenialCreateIn,
    DenialResolveIn,
    InsuranceDenialOut,
)
from app.services.denial_surveillance import InsuranceDenialService

router = APIRouter()

DENIAL_VIEW_ROLES = (Role.INSURANCE_AGENT, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)


@router.get("", response_model=list[InsuranceDenialOut], summary="List Insurance Claim Denials")
async def list_denials(
    current_user: Annotated[User, Depends(require_roles(*DENIAL_VIEW_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: str | None = Query(default=None, alias="status"),
) -> list[InsuranceDenialOut]:
    return await InsuranceDenialService(db).list_denials(current_user, status_filter=status_filter)


@router.post("", response_model=InsuranceDenialOut, status_code=status.HTTP_201_CREATED, summary="Record Insurance Claim Denial")
async def create_denial(
    payload: DenialCreateIn,
    current_user: Annotated[User, Depends(require_roles(Role.INSURANCE_AGENT, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InsuranceDenialOut:
    return await InsuranceDenialService(db).create_denial(current_user, payload)


@router.post("/{denial_id}/appeal", response_model=InsuranceDenialOut, summary="Appeal or Resubmit Denied Claim")
async def appeal_or_resubmit_denial(
    denial_id: uuid.UUID,
    payload: DenialAppealIn,
    current_user: Annotated[User, Depends(require_roles(*DENIAL_VIEW_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InsuranceDenialOut:
    return await InsuranceDenialService(db).appeal_or_resubmit(current_user, denial_id, payload)


@router.post("/{denial_id}/resolve", response_model=InsuranceDenialOut, summary="Overturn or Write Off Claim Denial")
async def resolve_denial(
    denial_id: uuid.UUID,
    payload: DenialResolveIn,
    current_user: Annotated[User, Depends(require_roles(Role.INSURANCE_AGENT, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InsuranceDenialOut:
    return await InsuranceDenialService(db).resolve_denial(current_user, denial_id, payload)


@router.get("/analytics", response_model=DenialAnalyticsOut, summary="Persisted Denial Analytics & Recovery Metrics")
async def denial_analytics(
    current_user: Annotated[User, Depends(require_roles(*DENIAL_VIEW_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DenialAnalyticsOut:
    return await InsuranceDenialService(db).analytics(current_user)
