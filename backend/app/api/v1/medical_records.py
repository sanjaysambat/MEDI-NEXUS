import uuid

from fastapi import APIRouter, Query

from app.core.dependencies import DB, CurrentUser
from app.schemas.clinical import (
    MedicalRecordIn,
    MedicalRecordOut,
    MedicalRecordPatch,
)
from app.schemas.common import ok
from app.services.clinical import MedicalRecordService

router = APIRouter(prefix="/medical-records", tags=["Medical Records"])


@router.get("", response_model=dict, summary="List medical records (Patient/Doctor scoped)")
async def list_records(
    db: DB,
    user: CurrentUser,
    patient_id: uuid.UUID | None = Query(None, description="Optional target patient ID for authorized doctors"),
    record_type: str | None = Query(None, description="Filter by record type (e.g. clinical, discharge, lab)"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
):
    """
    Returns clinical medical records:
    - Patients only receive their own records. Cross-patient requests are denied with 403 Forbidden.
    - Doctors receive records they authored, or records of patients with an active appointment relationship.
    - Public / unauthenticated access is strictly rejected with 401 Unauthorized.
    """
    records = await MedicalRecordService(db).list_records(
        user=user,
        patient_id=patient_id,
        record_type=record_type,
        skip=skip,
        limit=limit,
    )
    return ok([MedicalRecordOut.model_validate(r) for r in records])


@router.get("/{record_id}", response_model=dict, summary="Get medical record details")
async def get_record(
    record_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
):
    """
    Retrieves a single medical record with ownership and relationship verification.
    """
    record = await MedicalRecordService(db).get_record(user, record_id)
    return ok(MedicalRecordOut.model_validate(record))


@router.post("", status_code=201, response_model=dict, summary="Create a medical record (Clinician / Admin only)")
async def create_record(
    data: MedicalRecordIn,
    db: DB,
    user: CurrentUser,
):
    """
    Clinicians (Doctors) or Administrators create a new medical record for a patient.
    Patients cannot self-author clinician medical records.
    """
    record = await MedicalRecordService(db).create_record(user, data)
    return ok(MedicalRecordOut.model_validate(record), "Medical record created successfully")


@router.patch("/{record_id}", response_model=dict, summary="Update a medical record (Authoring Clinician / Admin only)")
async def update_record(
    record_id: uuid.UUID,
    data: MedicalRecordPatch,
    db: DB,
    user: CurrentUser,
):
    """
    Updates clinical notes or metadata. Restricted strictly to the authoring doctor or an administrator.
    """
    record = await MedicalRecordService(db).update_record(user, record_id, data)
    return ok(MedicalRecordOut.model_validate(record), "Medical record updated successfully")
