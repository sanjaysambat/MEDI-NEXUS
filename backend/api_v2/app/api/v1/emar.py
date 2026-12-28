"""MediNexus AI API v2 - Electronic Medication Administration Record (eMAR) Router."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.emar import (
    EmarAdministrationOut,
    EmarAdministrationRecordIn,
    EmarSafetyCheckOut,
    EmarScheduleCreate,
)
from app.services.emar import EmarService

router = APIRouter()


@router.get(
    "",
    response_model=list[EmarAdministrationOut],
    status_code=status.HTTP_200_OK,
    summary="List eMAR Administration Schedules & Records",
)
async def list_emar_administrations(
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.NURSE,
                Role.DOCTOR,
                Role.HOSPITAL_ADMIN,
                Role.SYSTEM_ADMIN,
                Role.PATIENT,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    patient_id: uuid.UUID | None = Query(default=None),
    prescription_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[EmarAdministrationOut]:
    service = EmarService(db)
    return await service.list_administrations(
        current_user,
        patient_id=patient_id,
        prescription_id=prescription_id,
        status_filter=status_filter,
        limit=limit,
    )


@router.post(
    "/schedules",
    response_model=EmarAdministrationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Schedule eMAR Medication Administration Slot",
)
async def schedule_emar_administration(
    payload: EmarScheduleCreate,
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.NURSE,
                Role.DOCTOR,
                Role.HOSPITAL_ADMIN,
                Role.SYSTEM_ADMIN,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EmarAdministrationOut:
    service = EmarService(db)
    return await service.schedule_administration(current_user, payload)


@router.post(
    "/{emar_id}/safety-check",
    response_model=EmarSafetyCheckOut,
    status_code=status.HTTP_200_OK,
    summary="Run Pre-Administration Allergy & Drug-Interaction Screening",
)
async def run_emar_safety_check(
    emar_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.NURSE, Role.DOCTOR, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EmarSafetyCheckOut:
    service = EmarService(db)
    return await service.run_safety_check(current_user, emar_id)


@router.post(
    "/{emar_id}/administer",
    response_model=EmarAdministrationOut,
    status_code=status.HTTP_200_OK,
    summary="Record Medication Administration Outcome (Administered/Withheld/Refused/Missed/Delayed)",
)
async def record_emar_administration(
    emar_id: uuid.UUID,
    payload: EmarAdministrationRecordIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.NURSE, Role.DOCTOR, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EmarAdministrationOut:
    service = EmarService(db)
    return await service.record_administration(current_user, emar_id, payload)
