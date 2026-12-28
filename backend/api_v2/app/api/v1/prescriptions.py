"""MediNexus AI API v2 - Prescriptions Domain Router.

Provides digital prescription issuance, verification, fulfillment,
and patient/practitioner retrieval.
"""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_active_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.documents import DocumentIntegrityOut, VaultDocumentOut
from app.schemas.pharmacy import (
    MedicineIn,
    MedicineOut,
    PharmacyIn,
    PharmacyInventoryOut,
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
from app.services.document_vault import DocumentVaultService
from app.services.medical_vault import safe_download_filename
from app.services.pharmacy import PharmacyService
from app.services.prescription import PrescriptionService

router = APIRouter()
rx_pdf_router = APIRouter()


# ============================================================================
# Prescriptions Core Workflow
# ============================================================================


@router.post(
    "",
    response_model=PrescriptionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Issue Digital Prescription",
    description="Authorized doctor issues a digital prescription with medication line items.",
)
async def create_prescription(
    data: PrescriptionIn,
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PrescriptionOut:
    """Issue a new prescription bound to the authenticated doctor."""
    service = PrescriptionService(db)
    return await service.create_prescription(current_user, data)


@router.get(
    "",
    response_model=PrescriptionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Prescriptions",
    description="Retrieve paginated prescriptions scoped by caller role and ownership.",
)
async def list_prescriptions(
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.PATIENT,
                Role.DOCTOR,
                Role.NURSE,
                Role.PHARMACY_ADMIN,
                Role.SYSTEM_ADMIN,
                Role.HOSPITAL_ADMIN,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    patient_id: uuid.UUID | None = Query(default=None, description="Filter by target patient profile UUID"),
    status: str | None = Query(default=None, description="Filter by prescription status (active, dispensed, cancelled)"),
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page (1-100)"),
) -> PrescriptionListResponse:
    """List prescriptions enforcing IDOR boundaries."""
    service = PrescriptionService(db)
    return await service.list_prescriptions(
        user=current_user,
        patient_id=patient_id,
        status_filter=status,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/verify-token",
    response_model=PrescriptionOut,
    status_code=status.HTTP_200_OK,
    summary="Verify Prescription Token",
    description="Verify tamper-proof signed prescription verification token (Pharmacy Staff / Admins).",
)
async def verify_prescription_token(
    data: PrescriptionTokenVerifyIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PrescriptionOut:
    """Cryptographically verify token and return full prescription details."""
    service = PrescriptionService(db)
    return await service.verify_prescription_token(current_user, data.token)


@router.get(
    "/{prescription_id}",
    response_model=PrescriptionOut,
    status_code=status.HTTP_200_OK,
    summary="Get Single Prescription",
    description="Retrieve prescription details enforcing dual ownership (Patient / Assigned Doctor / Pharmacy Staff).",
)
async def get_prescription(
    prescription_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.PATIENT,
                Role.DOCTOR,
                Role.NURSE,
                Role.PHARMACY_ADMIN,
                Role.SYSTEM_ADMIN,
                Role.HOSPITAL_ADMIN,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PrescriptionOut:
    """Fetch prescription details validating access rights."""
    service = PrescriptionService(db)
    return await service.get_prescription(current_user, prescription_id)


@router.post(
    "/{prescription_id}/dispense",
    response_model=PrescriptionOut,
    status_code=status.HTTP_200_OK,
    summary="Dispense Prescription",
    description="Fulfill and dispense prescribed medicines, deducting pharmacy stock levels safely.",
)
async def dispense_prescription(
    prescription_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: PrescriptionDispensePayload | None = None,
) -> PrescriptionOut:
    """Dispense medication and update prescription status to 'dispensed'."""
    service = PrescriptionService(db)
    pharmacy_id = payload.pharmacy_id if payload else None
    return await service.dispense_prescription(current_user, prescription_id, pharmacy_id=pharmacy_id)


@router.patch(
    "/{prescription_id}/status",
    response_model=PrescriptionOut,
    status_code=status.HTTP_200_OK,
    summary="Update Prescription Status",
    description="Update lifecycle status (e.g. cancel an active prescription).",
)
async def update_prescription_status(
    prescription_id: uuid.UUID,
    data: PrescriptionStatusUpdate,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PrescriptionOut:
    """Transition prescription status."""
    service = PrescriptionService(db)
    return await service.update_prescription_status(current_user, prescription_id, data.status)


@rx_pdf_router.post(
    "/{prescription_id}/report",
    response_model=VaultDocumentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Seal Finalized Prescription PDF in Encrypted Vault",
)
async def finalize_prescription_pdf(
    prescription_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.DOCTOR, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> VaultDocumentOut:
    """Seal finalized prescription PDF into encrypted document vault."""
    return await DocumentVaultService(db).seal_prescription_pdf(current_user, prescription_id)


@rx_pdf_router.get(
    "/{prescription_id}/pdf",
    summary="Download or Preview Finalized Prescription PDF",
    response_class=Response,
)
async def download_prescription_pdf(
    prescription_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.PATIENT, Role.DOCTOR, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    inline: bool = Query(default=False, description="Render inline for preview if true"),
) -> Response:
    """Decrypt and return authorized prescription PDF document."""
    vault_svc = DocumentVaultService(db)
    doc_id = await vault_svc.get_document_id_for_prescription(prescription_id)
    disposition = "inline" if inline else "attachment"
    doc, content = await vault_svc.retrieve_document_content(
        current_user, doc_id, disposition=disposition
    )
    filename = safe_download_filename(doc.file_name, "prescription.pdf")
    headers = {
        "Content-Disposition": f'{disposition}; filename="{filename}"',
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "X-Prescription-SHA256": doc.checksum or "",
    }
    if disposition == "attachment":
        headers["Content-Security-Policy"] = "sandbox"
    return Response(
        content=content,
        media_type=doc.mime_type or "application/pdf",
        headers=headers,
    )


@rx_pdf_router.get(
    "/{prescription_id}/verify",
    response_model=DocumentIntegrityOut,
    status_code=status.HTTP_200_OK,
    summary="Verify Finalized Prescription PDF Integrity",
)
async def verify_prescription_pdf(
    prescription_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.PATIENT, Role.DOCTOR, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    pdf_sha256: str | None = Query(default=None, description="Optional caller-supplied SHA-256 hex digest"),
) -> DocumentIntegrityOut:
    """Verify integrity and provenance seal of a prescription PDF."""
    vault_svc = DocumentVaultService(db)
    doc_id = await vault_svc.get_document_id_for_prescription(prescription_id)
    return await vault_svc.verify_document_integrity(
        current_user, doc_id, expected_sha256=pdf_sha256
    )


router.include_router(rx_pdf_router)


# ============================================================================
# Medicine Formulary & Pharmacy Management
# ============================================================================


@router.get(
    "/medicines/catalogue",
    response_model=list[MedicineOut],
    status_code=status.HTTP_200_OK,
    summary="Search Medicines Formulary",
)
async def list_medicines(
    db: Annotated[AsyncSession, Depends(get_db)],
    search: str | None = Query(default=None, description="Search term"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[MedicineOut]:
    """Search formulary medications."""
    return await PharmacyService(db).list_medicines(search=search, skip=skip, limit=limit)


@router.post(
    "/medicines/catalogue",
    response_model=MedicineOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add Medicine to Formulary",
)
async def create_medicine(
    data: MedicineIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MedicineOut:
    """Register a new medicine into the formulary."""
    return await PharmacyService(db).create_medicine(current_user, data)


@router.get(
    "/pharmacies/directory",
    response_model=list[PharmacyOut],
    status_code=status.HTTP_200_OK,
    summary="List Pharmacies Directory",
)
async def list_pharmacies(
    db: Annotated[AsyncSession, Depends(get_db)],
    city: str | None = Query(default=None),
    verification_status: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[PharmacyOut]:
    """Discover licensed pharmacies."""
    return await PharmacyService(db).list_pharmacies(
        city=city, verification_status=verification_status, skip=skip, limit=limit
    )


@router.post(
    "/pharmacies/directory",
    response_model=PharmacyOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register Pharmacy",
)
async def create_pharmacy(
    data: PharmacyIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PharmacyOut:
    """Register a new pharmacy facility."""
    return await PharmacyService(db).create_pharmacy(current_user, data)


@router.get(
    "/pharmacies/{pharmacy_id}/inventory",
    response_model=list[PharmacyInventoryOut],
    status_code=status.HTTP_200_OK,
    summary="Get Pharmacy Inventory",
)
async def get_pharmacy_inventory(
    pharmacy_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[PharmacyInventoryOut]:
    """Inspect stock inventory for a pharmacy."""
    return await PharmacyService(db).get_pharmacy_inventory(pharmacy_id)
