"""MediNexus AI API v2 - Medical Records REST Router.

Exposes direct RESTful endpoints for clinical medical records management,
including clinician documentation, diagnostic records, and patient health history.
"""

from collections.abc import Sequence
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.medical_record import (
    MedicalRecordIn,
    MedicalRecordListResponse,
    MedicalRecordOut,
    MedicalRecordPatch,
)
from app.services.ehr import MedicalRecordService

router = APIRouter()


@router.get(
    "",
    response_model=MedicalRecordListResponse,
    summary="List medical records",
    description="List clinical medical records respecting patient ownership and doctor authorization.",
)
async def list_medical_records(
    patient_id: uuid.UUID | None = Query(default=None, description="Filter by target patient"),
    record_type: str | None = Query(default=None, description="Filter by clinical record type"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MedicalRecordListResponse:
    service = MedicalRecordService(db)
    return await service.list_records(
        user=current_user,
        patient_id=patient_id,
        record_type=record_type,
        skip=skip,
        limit=limit,
    )


@router.post(
    "",
    response_model=MedicalRecordOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create clinical medical record",
    description="Author a clinical medical record for an authorized patient encounter (Doctor or Admin only).",
)
async def create_medical_record(
    payload: MedicalRecordIn,
    current_user: User = Depends(require_roles(Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> MedicalRecordOut:
    service = MedicalRecordService(db)
    return await service.create_record(user=current_user, data=payload)


@router.get(
    "/{record_id}",
    response_model=MedicalRecordOut,
    summary="Get medical record by ID",
    description="Retrieve a single medical record validating patient ownership or clinician authorization.",
)
async def get_medical_record(
    record_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MedicalRecordOut:
    service = MedicalRecordService(db)
    return await service.get_record(user=current_user, record_id=record_id)


@router.patch(
    "/{record_id}",
    response_model=MedicalRecordOut,
    summary="Update clinical medical record",
    description="Update diagnosis notes or clinical observations (authoring clinician or admin only).",
)
async def update_medical_record(
    record_id: uuid.UUID,
    payload: MedicalRecordPatch,
    current_user: User = Depends(require_roles(Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> MedicalRecordOut:
    service = MedicalRecordService(db)
    return await service.update_record(user=current_user, record_id=record_id, data=payload)
