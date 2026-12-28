"""MediNexus AI API v2 - Phase 20 Disease Surveillance Router (Aggregate, De-Identified)."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.denial_surveillance import (
    CaseDefinitionCreateIn,
    CaseDefinitionOut,
    SurveillanceAggregateOut,
    SurveillanceAggregateSubmitIn,
    SurveillanceSummaryExportOut,
)
from app.services.denial_surveillance import DiseaseSurveillanceService

router = APIRouter()


@router.get("/definitions", response_model=list[CaseDefinitionOut], summary="List Epidemiological Case Definitions")
async def list_case_definitions(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.QUALITY_ADMIN, Role.DOCTOR)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[CaseDefinitionOut]:
    return await DiseaseSurveillanceService(db).list_case_definitions(current_user)


@router.post("/definitions", response_model=CaseDefinitionOut, status_code=status.HTTP_201_CREATED, summary="Create Case Definition")
async def create_case_definition(
    payload: CaseDefinitionCreateIn,
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN, Role.QUALITY_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CaseDefinitionOut:
    return await DiseaseSurveillanceService(db).create_case_definition(current_user, payload)


@router.get("/aggregates", response_model=list[SurveillanceAggregateOut], summary="List De-Identified Aggregate Surveillance Counts")
async def list_aggregates(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.QUALITY_ADMIN, Role.DOCTOR)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SurveillanceAggregateOut]:
    return await DiseaseSurveillanceService(db).list_aggregates(current_user)


@router.post("/aggregates", response_model=SurveillanceAggregateOut, status_code=status.HTTP_201_CREATED, summary="Submit De-Identified Facility Aggregate")
async def submit_aggregate(
    payload: SurveillanceAggregateSubmitIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.QUALITY_ADMIN, Role.DOCTOR)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SurveillanceAggregateOut:
    return await DiseaseSurveillanceService(db).submit_aggregate(current_user, payload)


@router.get("/export", response_model=SurveillanceSummaryExportOut, summary="Export De-Identified Population Health Summary")
async def export_surveillance_summary(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.SYSTEM_ADMIN, Role.QUALITY_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SurveillanceSummaryExportOut:
    return await DiseaseSurveillanceService(db).export_population_summary(current_user)
