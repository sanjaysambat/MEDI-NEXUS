"""MediNexus AI API v2 - Operation Theatre (OT) Management Router."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.ot import (
    OperationTheatreCreate,
    OperationTheatreOut,
    OperationTheatreUpdate,
    SurgeryCancelIn,
    SurgeryRescheduleIn,
    SurgeryScheduleCreate,
    SurgeryScheduleOut,
    SurgeryTransitionIn,
)
from app.services.ot import OperationTheatreService

router = APIRouter()


@router.get("/theatres", response_model=list[OperationTheatreOut], summary="List Operation Theatres")
async def list_operation_theatres(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    hospital_id: uuid.UUID | None = Query(default=None),
) -> list[OperationTheatreOut]:
    return await OperationTheatreService(db).list_theatres(current_user, hospital_id=hospital_id)


@router.post("/theatres", response_model=OperationTheatreOut, status_code=status.HTTP_201_CREATED, summary="Register Operation Theatre")
async def create_operation_theatre(
    payload: OperationTheatreCreate,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OperationTheatreOut:
    return await OperationTheatreService(db).create_theatre(current_user, payload)


@router.patch("/theatres/{theatre_id}", response_model=OperationTheatreOut, summary="Update Operation Theatre / Equipment")
async def update_operation_theatre(
    theatre_id: uuid.UUID,
    payload: OperationTheatreUpdate,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OperationTheatreOut:
    return await OperationTheatreService(db).update_theatre(current_user, theatre_id, payload)


@router.get("/surgeries", response_model=list[SurgeryScheduleOut], summary="List Surgical Schedules")
async def list_surgeries(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN, Role.PATIENT)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    hospital_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=200),
) -> list[SurgeryScheduleOut]:
    return await OperationTheatreService(db).list_surgeries(
        current_user, hospital_id=hospital_id, status_filter=status_filter, limit=limit
    )


@router.post("/surgeries", response_model=SurgeryScheduleOut, status_code=status.HTTP_201_CREATED, summary="Schedule Surgery with OT & Surgeon Conflict Protection")
async def schedule_surgery(
    payload: SurgeryScheduleCreate,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SurgeryScheduleOut:
    return await OperationTheatreService(db).schedule_surgery(current_user, payload)


@router.post("/surgeries/{surgery_id}/transition", response_model=SurgeryScheduleOut, summary="Advance Pre-Op / In-Theatre / Post-Op / Completed Status")
async def transition_surgery(
    surgery_id: uuid.UUID,
    payload: SurgeryTransitionIn,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SurgeryScheduleOut:
    return await OperationTheatreService(db).transition_surgery(current_user, surgery_id, payload)


@router.post("/surgeries/{surgery_id}/reschedule", response_model=SurgeryScheduleOut, summary="Reschedule Surgery with Conflict Validation")
async def reschedule_surgery(
    surgery_id: uuid.UUID,
    payload: SurgeryRescheduleIn,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SurgeryScheduleOut:
    return await OperationTheatreService(db).reschedule_surgery(current_user, surgery_id, payload)


@router.post("/surgeries/{surgery_id}/cancel", response_model=SurgeryScheduleOut, summary="Cancel Scheduled Surgery")
async def cancel_surgery(
    surgery_id: uuid.UUID,
    payload: SurgeryCancelIn,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SurgeryScheduleOut:
    return await OperationTheatreService(db).cancel_surgery(current_user, surgery_id, payload)
