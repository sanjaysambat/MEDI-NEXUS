"""MediNexus AI API v2 - HR Admin Workforce & Credentialing Router."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.enterprise_iam import (
    HrStaffCreate,
    HrStaffListResponse,
    HrStaffOut,
    HrStaffUpdate,
)
from app.services.enterprise_iam import HrDirectoryService

router = APIRouter()

HR_ALLOWED_ROLES = (Role.HR_ADMIN, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)


@router.get("/staff", response_model=HrStaffListResponse, summary="List HR staff records")
async def list_hr_staff(
    search: Annotated[str | None, Query(max_length=120)] = None,
    department: Annotated[str | None, Query(max_length=120)] = None,
    employment_status: Annotated[str | None, Query(max_length=32)] = None,
    verification_status: Annotated[str | None, Query(max_length=32)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*HR_ALLOWED_ROLES)),
) -> HrStaffListResponse:
    items, meta = await HrDirectoryService(db).list_staff(
        actor=current_user,
        search=search,
        department=department,
        employment_status=employment_status,
        verification_status=verification_status,
        page=page,
        limit=limit,
    )
    return HrStaffListResponse(success=True, items=items, meta=meta)


@router.post(
    "/staff",
    response_model=HrStaffOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create HR staff record",
)
async def create_hr_staff(
    payload: HrStaffCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*HR_ALLOWED_ROLES)),
) -> HrStaffOut:
    return await HrDirectoryService(db).create_staff(current_user, payload)


@router.get("/staff/{staff_id}", response_model=HrStaffOut, summary="Get HR staff record")
async def get_hr_staff(
    staff_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*HR_ALLOWED_ROLES)),
) -> HrStaffOut:
    return await HrDirectoryService(db).get_staff(staff_id, actor=current_user)


@router.patch("/staff/{staff_id}", response_model=HrStaffOut, summary="Update HR staff record")
async def update_hr_staff(
    staff_id: uuid.UUID,
    payload: HrStaffUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*HR_ALLOWED_ROLES)),
) -> HrStaffOut:
    return await HrDirectoryService(db).update_staff(current_user, staff_id, payload)


@router.delete(
    "/staff/{staff_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete HR staff record",
)
async def delete_hr_staff(
    staff_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*HR_ALLOWED_ROLES)),
) -> None:
    await HrDirectoryService(db).delete_staff(current_user, staff_id)
