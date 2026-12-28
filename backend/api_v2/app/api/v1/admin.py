"""MediNexus AI API v2 - Super Admin Platform User & Role IAM Router."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.enterprise_iam import (
    AdminUserCreate,
    AdminUserListResponse,
    AdminUserOut,
    AdminUserUpdate,
    FacilityAssignmentRequest,
)
from app.services.enterprise_iam import AdminUserGovernanceService

router = APIRouter()


@router.get("/users", response_model=AdminUserListResponse, summary="List platform user accounts")
async def list_platform_users(
    search: Annotated[str | None, Query(max_length=120)] = None,
    role: Annotated[str | None, Query(max_length=32)] = None,
    is_active: Annotated[bool | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN)),
) -> AdminUserListResponse:
    items, meta = await AdminUserGovernanceService(db).list_users(
        search=search,
        role_filter=role,
        is_active=is_active,
        page=page,
        limit=limit,
    )
    return AdminUserListResponse(success=True, items=items, meta=meta)


@router.post(
    "/users",
    response_model=AdminUserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Provision platform user account",
)
async def create_platform_user(
    payload: AdminUserCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN)),
) -> AdminUserOut:
    return await AdminUserGovernanceService(db).create_user(current_user, payload)


@router.patch("/users/{user_id}", response_model=AdminUserOut, summary="Update platform user or role")
async def update_platform_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN)),
) -> AdminUserOut:
    return await AdminUserGovernanceService(db).update_user(current_user, user_id, payload)


@router.post(
    "/users/{user_id}/assignments",
    response_model=AdminUserOut,
    summary="Bind facility or provider ownership to a user account",
)
async def assign_user_facility_ownership(
    user_id: uuid.UUID,
    payload: FacilityAssignmentRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN)),
) -> AdminUserOut:
    return await AdminUserGovernanceService(db).assign_facility_ownership(current_user, user_id, payload)


@router.delete(
    "/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate and soft-delete user account",
)
async def delete_platform_user(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN)),
) -> None:
    await AdminUserGovernanceService(db).delete_user(current_user, user_id)
