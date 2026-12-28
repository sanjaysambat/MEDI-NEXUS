"""MediNexus AI API v2 - OPD Queue Management Router."""

from datetime import date
from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.opd_queue import (
    OpdCallNextIn,
    OpdCheckInIn,
    OpdPriorityUpdateIn,
    OpdQueueEntryOut,
)
from app.services.opd_queue import OpdQueueService

router = APIRouter()


@router.get("", response_model=list[OpdQueueEntryOut], summary="List Department / Doctor OPD Queue")
async def list_opd_queue(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN, Role.PATIENT)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    hospital_id: uuid.UUID | None = Query(default=None),
    department_id: uuid.UUID | None = Query(default=None),
    doctor_id: uuid.UUID | None = Query(default=None),
    queue_date: date | None = Query(default=None),
) -> list[OpdQueueEntryOut]:
    return await OpdQueueService(db).list_queue(
        current_user,
        hospital_id=hospital_id,
        department_id=department_id,
        doctor_id=doctor_id,
        queue_date=queue_date,
    )


@router.post("/check-in", response_model=OpdQueueEntryOut, status_code=status.HTTP_201_CREATED, summary="Check In Appointment & Generate OPD Token")
async def check_in_opd_appointment(
    payload: OpdCheckInIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OpdQueueEntryOut:
    return await OpdQueueService(db).check_in_appointment(current_user, payload)


@router.post("/{entry_id}/priority", response_model=OpdQueueEntryOut, summary="Authorize Priority / Urgent Queue Escalation")
async def update_opd_priority(
    entry_id: uuid.UUID,
    payload: OpdPriorityUpdateIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OpdQueueEntryOut:
    return await OpdQueueService(db).update_priority(current_user, entry_id, payload)


@router.post("/call-next", response_model=OpdQueueEntryOut, summary="Call Next Priority/Waiting Patient in Queue")
async def call_next_opd_patient(
    payload: OpdCallNextIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.DOCTOR, Role.NURSE, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OpdQueueEntryOut:
    return await OpdQueueService(db).call_next_patient(current_user, payload)


@router.post("/{entry_id}/complete", response_model=OpdQueueEntryOut, summary="Complete OPD Consultation")
async def complete_opd_consultation(
    entry_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OpdQueueEntryOut:
    return await OpdQueueService(db).complete_consultation(current_user, entry_id)
