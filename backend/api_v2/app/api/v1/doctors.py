"""MediNexus AI API v2 - Doctor Domain Router.

Provides doctor self-profile management and public directory discovery.
"""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.doctor import (
    DoctorDirectoryItem,
    DoctorDirectoryResponse,
    DoctorProfileCreate,
    DoctorProfileResponse,
    DoctorProfileUpdate,
)
from app.services.doctor import DoctorService

router = APIRouter()


@router.post(
    "/profile",
    response_model=DoctorProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Doctor Profile",
    description="Initialize professional profile for the authenticated doctor.",
)
async def create_doctor_profile(
    data: DoctorProfileCreate,
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DoctorProfileResponse:
    """Create doctor profile bound strictly to the authenticated doctor user."""
    service = DoctorService(db)
    return await service.create_profile(current_user, data)


@router.get(
    "/profile",
    response_model=DoctorProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Own Doctor Profile",
    description="Retrieve the authenticated doctor's profile and verification status.",
)
async def get_own_doctor_profile(
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DoctorProfileResponse:
    """Fetch doctor profile for the authenticated doctor."""
    service = DoctorService(db)
    return await service.get_own_profile(current_user)


@router.patch(
    "/profile",
    response_model=DoctorProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Own Doctor Profile",
    description="Update permitted self-editable clinical and scheduling fields for the authenticated doctor.",
)
async def update_own_doctor_profile(
    data: DoctorProfileUpdate,
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DoctorProfileResponse:
    """Update profile attributes for the authenticated doctor."""
    service = DoctorService(db)
    return await service.update_own_profile(current_user, data)


@router.get(
    "",
    response_model=DoctorDirectoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Public Doctor Directory",
    description="Discover verified doctors with keyword search, specialty filtering, and bounded pagination.",
)
async def list_doctors(
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page (1-100)"),
    specialty: str | None = Query(default=None, description="Filter by specialty"),
    specialization: str | None = Query(default=None, description="Alias for specialty filter"),
    search: str | None = Query(default=None, description="Search by doctor name or specialty"),
) -> DoctorDirectoryResponse:
    """Public discovery endpoint returning sanitized verified practitioner cards."""
    service = DoctorService(db)
    target_specialty = specialty or specialization
    return await service.list_public_doctors(
        page=page,
        page_size=page_size,
        specialty=target_specialty,
        search=search,
    )


@router.get(
    "/{doctor_id}",
    response_model=DoctorDirectoryItem,
    status_code=status.HTTP_200_OK,
    summary="Get Doctor Public Profile by ID",
    description="Retrieve sanitized public profile for a verified practitioner by doctor ID.",
)
async def get_doctor_by_id(
    doctor_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DoctorDirectoryItem:
    """Fetch sanitized public doctor profile by doctor ID."""
    service = DoctorService(db)
    return await service.get_doctor_by_id(doctor_id)
