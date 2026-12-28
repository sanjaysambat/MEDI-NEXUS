"""MediNexus AI API v2 - Employee Self-Service Router (Strict Identity Ownership)."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.enterprise_iam import (
    EmployeeHrRequestCreate,
    EmployeeHrRequestListResponse,
    EmployeeHrRequestOut,
    EmployeeHrRequestUpdate,
    EmployeeSelfProfileOut,
    EmployeeSelfProfileUpdate,
)
from app.services.enterprise_iam import EmployeeSelfService

router = APIRouter()

EMPLOYEE_PORTAL_ROLES = (
    Role.DOCTOR,
    Role.HOSPITAL_ADMIN,
    Role.LAB_ADMIN,
    Role.PHARMACY_ADMIN,
    Role.INSURANCE_AGENT,
    Role.SYSTEM_ADMIN,
    Role.NURSE,
    Role.PARAMEDIC,
    Role.RADIOLOGIST,
    Role.HR_ADMIN,
    Role.QUALITY_ADMIN,
)


@router.get(
    "/me/profile",
    response_model=EmployeeSelfProfileOut,
    summary="Get authenticated employee's own profile",
)
async def get_my_employee_profile(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*EMPLOYEE_PORTAL_ROLES)),
) -> EmployeeSelfProfileOut:
    return await EmployeeSelfService(db).get_my_profile(current_user)


@router.patch(
    "/me/profile",
    response_model=EmployeeSelfProfileOut,
    summary="Update authenticated employee's permitted profile fields",
)
async def update_my_employee_profile(
    payload: EmployeeSelfProfileUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*EMPLOYEE_PORTAL_ROLES)),
) -> EmployeeSelfProfileOut:
    return await EmployeeSelfService(db).update_my_profile(current_user, payload)


@router.get(
    "/me/requests",
    response_model=EmployeeHrRequestListResponse,
    summary="List authenticated employee's own HR requests",
)
async def list_my_hr_requests(
    search: Annotated[str | None, Query(max_length=120)] = None,
    status_filter: Annotated[str | None, Query(alias="status", max_length=32)] = None,
    request_type: Annotated[str | None, Query(max_length=64)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*EMPLOYEE_PORTAL_ROLES)),
) -> EmployeeHrRequestListResponse:
    items, meta = await EmployeeSelfService(db).list_my_requests(
        current_user,
        search=search,
        status_filter=status_filter,
        request_type=request_type,
        page=page,
        limit=limit,
    )
    return EmployeeHrRequestListResponse(success=True, items=items, meta=meta)


@router.post(
    "/me/requests",
    response_model=EmployeeHrRequestOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create own HR request",
)
async def create_my_hr_request(
    payload: EmployeeHrRequestCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*EMPLOYEE_PORTAL_ROLES)),
) -> EmployeeHrRequestOut:
    return await EmployeeSelfService(db).create_my_request(current_user, payload)


@router.patch(
    "/me/requests/{request_id}",
    response_model=EmployeeHrRequestOut,
    summary="Update own open HR request",
)
async def update_my_hr_request(
    request_id: uuid.UUID,
    payload: EmployeeHrRequestUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*EMPLOYEE_PORTAL_ROLES)),
) -> EmployeeHrRequestOut:
    return await EmployeeSelfService(db).update_my_request(current_user, request_id, payload)


@router.delete(
    "/me/requests/{request_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete own HR request",
)
async def delete_my_hr_request(
    request_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*EMPLOYEE_PORTAL_ROLES)),
) -> None:
    await EmployeeSelfService(db).delete_my_request(current_user, request_id)
