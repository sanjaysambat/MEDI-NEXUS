"""MediNexus AI API v2 - Pharmacy Domain Router.

Provides pharmacy registration, medication catalogue, and pharmacy-facing
prescription fulfillment endpoints.
"""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_active_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.pharmacy import (
    MedicineIn,
    MedicineOut,
    PharmacyIn,
    PharmacyInventoryAddIn,
    PharmacyInventoryAdjustIn,
    PharmacyInventoryOut,
    PharmacyInventoryTransactionListResponse,
    PharmacyOut,
)
from app.schemas.prescription import (
    PrescriptionDispensePayload,
    PrescriptionIn,
    PrescriptionListResponse,
    PrescriptionOut,
    PrescriptionStatusUpdate,
    PrescriptionTokenVerifyIn,
)
from app.api.v1.prescriptions import rx_pdf_router
from app.services.pharmacy import PharmacyService
from app.services.prescription import PrescriptionService

router = APIRouter()

AdminOrPharmacyStaff = Annotated[
    User,
    Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN)),
]


# ============================================================================
# Pharmacy Facilities & Medicines
# ============================================================================


@router.get(
    "",
    response_model=list[PharmacyOut],
    status_code=status.HTTP_200_OK,
    summary="List Registered Pharmacies",
)
async def list_pharmacies(
    db: Annotated[AsyncSession, Depends(get_db)],
    city: str | None = Query(default=None),
    verification_status: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[PharmacyOut]:
    """List pharmacies with optional filters."""
    return await PharmacyService(db).list_pharmacies(
        city=city, verification_status=verification_status, skip=skip, limit=limit
    )


@router.post(
    "",
    response_model=PharmacyOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register Pharmacy (Admin)",
)
async def create_pharmacy(
    data: PharmacyIn,
    current_user: AdminOrPharmacyStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PharmacyOut:
    """Register a new pharmacy facility."""
    return await PharmacyService(db).create_pharmacy(current_user, data)


@router.get(
    "/medicines",
    response_model=list[MedicineOut],
    status_code=status.HTTP_200_OK,
    summary="Search Medicines Formulary",
)
async def list_medicines(
    db: Annotated[AsyncSession, Depends(get_db)],
    search: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[MedicineOut]:
    """Search medicines in the formulary."""
    return await PharmacyService(db).list_medicines(search=search, skip=skip, limit=limit)


@router.post(
    "/medicines",
    response_model=MedicineOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add Medicine to Formulary (Admin)",
)
async def create_medicine(
    data: MedicineIn,
    current_user: AdminOrPharmacyStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MedicineOut:
    """Add a new medication to the formulary."""
    return await PharmacyService(db).create_medicine(current_user, data)


# ============================================================================
# Prescriptions
# ============================================================================


@router.get(
    "/prescriptions",
    response_model=PrescriptionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Prescriptions",
)
async def list_prescriptions(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    patient_id: uuid.UUID | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PrescriptionListResponse:
    """List prescriptions scoped by caller role."""
    return await PrescriptionService(db).list_prescriptions(
        user=current_user,
        patient_id=patient_id,
        status_filter=status,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/prescriptions",
    response_model=PrescriptionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Issue Digital Prescription (Doctor)",
)
async def create_prescription(
    data: PrescriptionIn,
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PrescriptionOut:
    """Doctor issues a digital prescription."""
    return await PrescriptionService(db).create_prescription(current_user, data)


@router.post(
    "/prescriptions/verify-token",
    response_model=PrescriptionOut,
    status_code=status.HTTP_200_OK,
    summary="Verify Prescription Token (Pharmacy Staff)",
)
async def verify_prescription_token(
    data: PrescriptionTokenVerifyIn,
    current_user: AdminOrPharmacyStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PrescriptionOut:
    """Verify prescription token."""
    return await PrescriptionService(db).verify_prescription_token(current_user, data.token)


@router.get(
    "/prescriptions/{prescription_id}",
    response_model=PrescriptionOut,
    status_code=status.HTTP_200_OK,
    summary="Get Prescription Details",
)
async def get_prescription(
    prescription_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PrescriptionOut:
    """Retrieve prescription details."""
    return await PrescriptionService(db).get_prescription(current_user, prescription_id)


@router.post(
    "/prescriptions/{prescription_id}/dispense",
    response_model=PrescriptionOut,
    status_code=status.HTTP_200_OK,
    summary="Dispense Prescription (Pharmacy Staff)",
)
async def dispense_prescription(
    prescription_id: uuid.UUID,
    current_user: AdminOrPharmacyStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: PrescriptionDispensePayload | None = None,
) -> PrescriptionOut:
    """Dispense prescription and deduct pharmacy stock."""
    pharmacy_id = payload.pharmacy_id if payload else None
    return await PrescriptionService(db).dispense_prescription(
        current_user, prescription_id, pharmacy_id=pharmacy_id
    )


@router.patch(
    "/prescriptions/{prescription_id}/status",
    response_model=PrescriptionOut,
    status_code=status.HTTP_200_OK,
    summary="Update Prescription Status (Pharmacy Staff)",
)
async def update_prescription_status(
    prescription_id: uuid.UUID,
    data: PrescriptionStatusUpdate,
    current_user: AdminOrPharmacyStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PrescriptionOut:
    """Update prescription status."""
    return await PrescriptionService(db).update_prescription_status(
        current_user, prescription_id, data.status
    )


router.include_router(rx_pdf_router, prefix="/prescriptions")


# ============================================================================
# Pharmacy Details & Inventory
# ============================================================================


@router.get(
    "/{pharmacy_id}",
    response_model=PharmacyOut,
    status_code=status.HTTP_200_OK,
    summary="Get Pharmacy Details",
)
async def get_pharmacy(
    pharmacy_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PharmacyOut:
    """Get single pharmacy details."""
    p = await PharmacyService(db).get_pharmacy(pharmacy_id)
    return PharmacyOut.model_validate(p)


@router.get(
    "/{pharmacy_id}/inventory",
    response_model=list[PharmacyInventoryOut],
    status_code=status.HTTP_200_OK,
    summary="Get Pharmacy Inventory",
)
async def get_pharmacy_inventory(
    pharmacy_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[PharmacyInventoryOut]:
    """Get pharmacy stock levels."""
    return await PharmacyService(db).get_pharmacy_inventory(pharmacy_id)


@router.post(
    "/{pharmacy_id}/inventory",
    response_model=PharmacyInventoryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add or Restock Pharmacy Inventory (Owned Pharmacy / Admin)",
)
async def add_or_restock_inventory(
    pharmacy_id: uuid.UUID,
    data: PharmacyInventoryAddIn,
    current_user: AdminOrPharmacyStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PharmacyInventoryOut:
    """Atomically add a medicine SKU or replenish stock units with audit trail."""
    return await PharmacyService(db).add_or_restock_inventory(current_user, pharmacy_id, data)


@router.patch(
    "/{pharmacy_id}/inventory/{inventory_id}",
    response_model=PharmacyInventoryOut,
    status_code=status.HTTP_200_OK,
    summary="Adjust Pharmacy Inventory Stock Level",
)
async def adjust_pharmacy_inventory(
    pharmacy_id: uuid.UUID,
    inventory_id: uuid.UUID,
    data: PharmacyInventoryAdjustIn,
    current_user: AdminOrPharmacyStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PharmacyInventoryOut:
    """Adjust inventory quantity (+/-) or metadata while preventing negative stock."""
    return await PharmacyService(db).adjust_inventory(current_user, pharmacy_id, inventory_id, data)


@router.get(
    "/{pharmacy_id}/inventory/transactions",
    response_model=PharmacyInventoryTransactionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Pharmacy Inventory Transaction Ledger",
)
async def list_pharmacy_inventory_transactions(
    pharmacy_id: uuid.UUID,
    current_user: AdminOrPharmacyStaff,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=50, ge=1, le=200),
) -> PharmacyInventoryTransactionListResponse:
    """Return immutable inventory restock, adjustment, and dispensing audit history."""
    return await PharmacyService(db).list_inventory_transactions(current_user, pharmacy_id, limit=limit)
