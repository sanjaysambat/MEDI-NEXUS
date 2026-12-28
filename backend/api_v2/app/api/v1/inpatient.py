"""MediNexus AI API v2 - Inpatient Care, Wards, Beds & Admissions Router.

Provides secure REST endpoints for hospital wards, bed management, inpatient admissions,
atomic bed allocations, inter-ward transfers, discharges, and bed occupancy analytics.
"""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.inpatient import (
    AdmissionCreate,
    BedAllocateRequest,
    BedCreate,
    BedListResponse,
    BedResponse,
    BedUpdate,
    HospitalOccupancyResponse,
    InpatientAdmissionListResponse,
    InpatientAdmissionResponse,
    InpatientDischargeRequest,
    InpatientTransferRequest,
    InpatientTransferResponse,
    WardCreate,
    WardListResponse,
    WardResponse,
    WardUpdate,
)
from app.services.inpatient import InpatientService

router = APIRouter()


# ---------------------------------------------------------------------------
# 1. Ward Management Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/wards",
    response_model=list[WardResponse],
    summary="List hospital wards",
    description="Retrieve hospital wards with real-time bed capacity and occupancy metrics.",
)
async def list_wards(
    hospital_id: Annotated[uuid.UUID, Query(description="Target hospital facility")],
    ward_type: Annotated[str | None, Query(description="Filter by ward classification")] = None,
    is_active: Annotated[bool | None, Query(description="Filter active status")] = None,
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[WardResponse]:
    service = InpatientService(db)
    return await service.list_wards(
        user=current_user,
        hospital_id=hospital_id,
        ward_type=ward_type,
        is_active=is_active,
    )


@router.post(
    "/wards",
    response_model=WardResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create hospital ward",
    description="Authorized hospital administrators create a new clinical ward unit.",
)
async def create_ward(
    payload: WardCreate,
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> WardResponse:
    service = InpatientService(db)
    return await service.create_ward(current_user, payload)


@router.get(
    "/wards/{ward_id}",
    response_model=WardResponse,
    summary="Get single ward detail",
)
async def get_ward(
    ward_id: uuid.UUID,
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> WardResponse:
    service = InpatientService(db)
    return await service.get_ward(current_user, ward_id)


@router.patch(
    "/wards/{ward_id}",
    response_model=WardResponse,
    summary="Update ward configuration",
)
async def update_ward(
    ward_id: uuid.UUID,
    payload: WardUpdate,
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> WardResponse:
    service = InpatientService(db)
    return await service.update_ward(current_user, ward_id, payload)


# ---------------------------------------------------------------------------
# 2. Bed Management Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/beds",
    response_model=list[BedResponse],
    summary="List hospital beds",
    description="List beds by hospital, ward, or availability status.",
)
async def list_beds(
    hospital_id: Annotated[uuid.UUID | None, Query(description="Filter by hospital")] = None,
    ward_id: Annotated[uuid.UUID | None, Query(description="Filter by ward")] = None,
    status_filter: Annotated[str | None, Query(alias="status", description="Filter by availability status")] = None,
    is_active: Annotated[bool | None, Query(description="Filter active status")] = None,
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[BedResponse]:
    service = InpatientService(db)
    return await service.list_beds(
        user=current_user,
        hospital_id=hospital_id,
        ward_id=ward_id,
        bed_status=status_filter,
        is_active=is_active,
    )


@router.post(
    "/beds",
    response_model=BedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add new bed to ward",
)
async def create_bed(
    payload: BedCreate,
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> BedResponse:
    service = InpatientService(db)
    return await service.create_bed(current_user, payload)


@router.get(
    "/beds/{bed_id}",
    response_model=BedResponse,
    summary="Get single bed detail",
)
async def get_bed(
    bed_id: uuid.UUID,
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> BedResponse:
    service = InpatientService(db)
    return await service.get_bed(current_user, bed_id)


@router.patch(
    "/beds/{bed_id}",
    response_model=BedResponse,
    summary="Update bed status or configuration",
)
async def update_bed(
    bed_id: uuid.UUID,
    payload: BedUpdate,
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> BedResponse:
    service = InpatientService(db)
    return await service.update_bed(current_user, bed_id, payload)


# ---------------------------------------------------------------------------
# 3. Admission Lifecycle Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/admissions",
    response_model=InpatientAdmissionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create inpatient admission",
    description="Admit a patient to the hospital with optional atomic bed assignment.",
)
async def create_admission(
    payload: AdmissionCreate,
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InpatientAdmissionResponse:
    service = InpatientService(db)
    return await service.create_admission(current_user, payload)


@router.get(
    "/admissions",
    response_model=list[InpatientAdmissionResponse],
    summary="List inpatient admissions",
    description="Role-scoped admission queries (Hospital Admins see facility admissions, Patients see own, Doctors see assigned).",
)
async def list_admissions(
    hospital_id: Annotated[uuid.UUID | None, Query(description="Filter by hospital facility")] = None,
    patient_id: Annotated[uuid.UUID | None, Query(description="Filter by patient")] = None,
    admission_status: Annotated[str | None, Query(alias="status", description="Filter by admission status")] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[InpatientAdmissionResponse]:
    service = InpatientService(db)
    return await service.list_admissions(
        user=current_user,
        hospital_id=hospital_id,
        patient_id=patient_id,
        admission_status=admission_status,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/admissions/{admission_id}",
    response_model=InpatientAdmissionResponse,
    summary="Get single admission detail",
)
async def get_admission(
    admission_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InpatientAdmissionResponse:
    service = InpatientService(db)
    return await service.get_admission(current_user, admission_id)


# ---------------------------------------------------------------------------
# 4. Bed Allocation, Transfer & Discharge State Transitions
# ---------------------------------------------------------------------------


@router.post(
    "/admissions/{admission_id}/allocate-bed",
    response_model=InpatientAdmissionResponse,
    summary="Allocate bed to active admission",
    description="Assigns an admitted patient to an available bed with atomic locking.",
)
async def allocate_bed(
    admission_id: uuid.UUID,
    payload: BedAllocateRequest,
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InpatientAdmissionResponse:
    service = InpatientService(db)
    return await service.allocate_bed(current_user, admission_id, payload)


@router.post(
    "/admissions/{admission_id}/transfer",
    response_model=InpatientTransferResponse,
    summary="Transfer inpatient to new bed/ward",
    description="Executes an atomic transfer, releasing prior bed and occupying destination bed.",
)
async def transfer_patient(
    admission_id: uuid.UUID,
    payload: InpatientTransferRequest,
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InpatientTransferResponse:
    service = InpatientService(db)
    return await service.transfer_patient(current_user, admission_id, payload)


@router.post(
    "/admissions/{admission_id}/discharge",
    response_model=InpatientAdmissionResponse,
    summary="Discharge inpatient",
    description="Formally discharges an admitted patient, releasing their allocated bed to AVAILABLE.",
)
async def discharge_patient(
    admission_id: uuid.UUID,
    payload: InpatientDischargeRequest,
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InpatientAdmissionResponse:
    service = InpatientService(db)
    return await service.discharge_patient(current_user, admission_id, payload)


# ---------------------------------------------------------------------------
# 5. Occupancy Analytics Endpoint
# ---------------------------------------------------------------------------


@router.get(
    "/occupancy",
    response_model=HospitalOccupancyResponse,
    summary="Hospital bed occupancy analytics",
    description="Returns real-time ward and bed occupancy breakdowns, including ICU capacity.",
)
async def get_hospital_occupancy(
    hospital_id: Annotated[uuid.UUID, Query(description="Target hospital facility")],
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> HospitalOccupancyResponse:
    service = InpatientService(db)
    return await service.get_hospital_occupancy(current_user, hospital_id)
