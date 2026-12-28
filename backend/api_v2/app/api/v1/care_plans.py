"""MediNexus AI API v2 - Multidisciplinary Clinical Care Plans Router."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.care_plan import (
    CarePlanCloseIn,
    CarePlanCreate,
    CarePlanItemCreate,
    CarePlanItemOut,
    CarePlanItemUpdate,
    CarePlanOut,
    CarePlanUpdate,
)
from app.services.care_plan import CarePlanService

router = APIRouter()


@router.get(
    "",
    response_model=list[CarePlanOut],
    status_code=status.HTTP_200_OK,
    summary="List Clinical Care Plans",
)
async def list_care_plans(
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.DOCTOR,
                Role.NURSE,
                Role.HOSPITAL_ADMIN,
                Role.SYSTEM_ADMIN,
                Role.PATIENT,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    patient_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[CarePlanOut]:
    service = CarePlanService(db)
    return await service.list_care_plans(
        current_user,
        patient_id=patient_id,
        status_filter=status_filter,
        limit=limit,
    )


@router.post(
    "",
    response_model=CarePlanOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create Multidisciplinary Clinical Care Plan",
)
async def create_care_plan(
    payload: CarePlanCreate,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CarePlanOut:
    service = CarePlanService(db)
    return await service.create_care_plan(current_user, payload)


@router.get(
    "/{plan_id}",
    response_model=CarePlanOut,
    status_code=status.HTTP_200_OK,
    summary="Get Care Plan Detail",
)
async def get_care_plan(
    plan_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.DOCTOR,
                Role.NURSE,
                Role.HOSPITAL_ADMIN,
                Role.SYSTEM_ADMIN,
                Role.PATIENT,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CarePlanOut:
    service = CarePlanService(db)
    return await service.get_care_plan(current_user, plan_id)


@router.patch(
    "/{plan_id}",
    response_model=CarePlanOut,
    status_code=status.HTTP_200_OK,
    summary="Update Care Plan Metadata & Review Schedule",
)
async def update_care_plan(
    plan_id: uuid.UUID,
    payload: CarePlanUpdate,
    current_user: Annotated[
        User,
        Depends(
            require_roles(Role.DOCTOR, Role.NURSE, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CarePlanOut:
    service = CarePlanService(db)
    return await service.update_care_plan(current_user, plan_id, payload)


@router.post(
    "/{plan_id}/items",
    response_model=CarePlanItemOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add Goal or Intervention to Care Plan",
)
async def add_care_plan_item(
    plan_id: uuid.UUID,
    payload: CarePlanItemCreate,
    current_user: Annotated[
        User,
        Depends(
            require_roles(Role.DOCTOR, Role.NURSE, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CarePlanItemOut:
    service = CarePlanService(db)
    return await service.add_item(current_user, plan_id, payload)


@router.patch(
    "/{plan_id}/items/{item_id}",
    response_model=CarePlanItemOut,
    status_code=status.HTTP_200_OK,
    summary="Update Goal or Intervention Progress & Outcome",
)
async def update_care_plan_item(
    plan_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: CarePlanItemUpdate,
    current_user: Annotated[
        User,
        Depends(
            require_roles(Role.DOCTOR, Role.NURSE, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CarePlanItemOut:
    service = CarePlanService(db)
    return await service.update_item(current_user, plan_id, item_id, payload)


@router.post(
    "/{plan_id}/close",
    response_model=CarePlanOut,
    status_code=status.HTTP_200_OK,
    summary="Close Care Plan with Clinical Outcome Summary",
)
async def close_care_plan(
    plan_id: uuid.UUID,
    payload: CarePlanCloseIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CarePlanOut:
    service = CarePlanService(db)
    return await service.close_care_plan(current_user, plan_id, payload)
