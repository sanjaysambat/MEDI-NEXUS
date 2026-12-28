"""MediNexus AI API v2 - Patient Vitals Time-Series Router.

Exposes REST endpoints for clinical vitals observation recording (ingestion),
time-series history retrieval, and inpatient admission timeline integration.
"""

from datetime import datetime
from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.vitals import (
    VitalsCreate,
    VitalsHistoryResponse,
    VitalsResponse,
)
from app.services.vitals import CLINICAL_STAFF_ROLES, VitalsService

router = APIRouter()


@router.post(
    "",
    response_model=VitalsResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record clinical vitals observation",
    description="Authorized ingestion endpoint for nurses, doctors, and hospital staff to record physiological vitals observations.",
)
async def record_vitals(
    payload: VitalsCreate,
    current_user: Annotated[User, Depends(require_roles(*CLINICAL_STAFF_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> VitalsResponse:
    """Record patient vitals observation."""
    service = VitalsService(db)
    return await service.record_vitals(current_user, payload)


@router.get(
    "/patient/{patient_id}",
    response_model=VitalsHistoryResponse,
    summary="Get patient vitals time-series history",
    description="Retrieve paginated, timestamped physiological observations in reverse chronological order.",
)
async def get_patient_vitals_history(
    patient_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    start_date: datetime | None = Query(None, description="Optional filter: earliest observation timestamp"),
    end_date: datetime | None = Query(None, description="Optional filter: latest observation timestamp"),
    encounter_id: uuid.UUID | None = Query(None, description="Optional filter: outpatient encounter ID"),
    inpatient_admission_id: uuid.UUID | None = Query(None, description="Optional filter: inpatient admission ID"),
    admission_id: uuid.UUID | None = Query(None, description="Optional alias: inpatient admission ID"),
    source: str | None = Query(None, description="Optional filter: observation source (MANUAL, DEVICE, IMPORT)"),
    limit: int = Query(50, ge=1, le=200, description="Page size"),
    skip: int = Query(0, ge=0, description="Offset"),
) -> VitalsHistoryResponse:
    """Get time-series history for a patient with IDOR protection."""
    service = VitalsService(db)
    target_admission_id = inpatient_admission_id or admission_id
    return await service.get_patient_vitals_history(
        user=current_user,
        patient_id=patient_id,
        start_date=start_date,
        end_date=end_date,
        encounter_id=encounter_id,
        inpatient_admission_id=target_admission_id,
        source=source,
        limit=limit,
        skip=skip,
    )


@router.get(
    "/patient/{patient_id}/latest",
    response_model=VitalsResponse | None,
    summary="Get latest patient vitals observation",
    description="Retrieve the single most recent verified clinical vitals observation.",
)
async def get_latest_patient_vitals(
    patient_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    allow_empty: bool = Query(
        default=False,
        description="When true, returns null (HTTP 200) instead of 404 when no vitals observations exist yet.",
    ),
) -> VitalsResponse | None:
    """Retrieve latest vitals reading for patient."""
    service = VitalsService(db)
    result = await service.get_latest_vitals(user=current_user, patient_id=patient_id)
    if result is None:
        if allow_empty:
            return None
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No vitals recorded for patient {patient_id}",
        )
    return result


@router.get(
    "/admission/{admission_id}",
    response_model=list[VitalsResponse],
    summary="Get vitals observations for an inpatient stay",
    description="Retrieve chronological observations recorded during an inpatient admission encounter.",
)
async def get_admission_vitals(
    admission_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[VitalsResponse]:
    """Retrieve inpatient admission stay vitals observations."""
    service = VitalsService(db)
    return await service.get_admission_vitals(user=current_user, admission_id=admission_id)
