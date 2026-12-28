"""MediNexus AI API v2 - Patient Domain Router.

Provides patient profile management for authenticated patients and controlled
read-only patient profile inspection for verified doctors.
"""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.patient import (
    PatientListResponse,
    PatientProfileCreate,
    PatientProfileResponse,
    PatientProfileUpdate,
)
from app.services.patient import PatientService

router = APIRouter()


@router.post(
    "/profile",
    response_model=PatientProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Patient Profile",
    description="Initialize demographic and medical profile for the authenticated patient.",
)
async def create_patient_profile(
    data: PatientProfileCreate,
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatientProfileResponse:
    """Create patient profile bound strictly to the authenticated user ID."""
    service = PatientService(db)
    return await service.create_profile(current_user, data)


@router.get(
    "/profile",
    response_model=PatientProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Own Patient Profile",
    description="Retrieve the authenticated patient's profile details.",
)
@router.get(
    "/me",
    response_model=PatientProfileResponse,
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
async def get_own_patient_profile(
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatientProfileResponse:
    """Fetch patient profile for the authenticated user."""
    service = PatientService(db)
    return await service.get_profile_by_user(current_user)


@router.patch(
    "/profile",
    response_model=PatientProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Own Patient Profile",
    description="Update permitted demographic and medical fields for the authenticated patient.",
)
@router.patch(
    "/me",
    response_model=PatientProfileResponse,
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
@router.put(
    "/profile",
    response_model=PatientProfileResponse,
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
@router.put(
    "/me",
    response_model=PatientProfileResponse,
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
async def update_own_patient_profile(
    data: PatientProfileUpdate,
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatientProfileResponse:
    """Update profile attributes for the authenticated patient."""
    service = PatientService(db)
    return await service.update_profile(current_user, data)


@router.get(
    "",
    response_model=PatientListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Patient Profiles",
    description="Role-scoped patient profile directory for authorized doctors, hospital admins, and system admins.",
)
async def list_patients(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.DOCTOR, Role.NURSE, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    search: str | None = Query(default=None, description="Search by patient full name or email"),
    page: int = Query(default=1, ge=1, description="Page number"),
    limit: int = Query(default=50, ge=1, le=200, description="Items per page (1-200)"),
) -> PatientListResponse:
    """List patient profiles strictly scoped by authenticated role authority."""
    service = PatientService(db)
    return await service.list_patients(current_user, search=search, page=page, limit=limit)


@router.get(
    "/{patient_id}",
    response_model=PatientProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Patient Profile by ID (Doctor Access)",
    description="Clinical read access for verified doctors to inspect a patient profile by patient ID.",
)
async def get_patient_profile_by_id(
    patient_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR, Role.NURSE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatientProfileResponse:
    """Allow doctors to view demographic/profile data only for authorized patients."""
    service = PatientService(db)
    return await service.get_profile_by_patient_id(patient_id, current_user=current_user)
