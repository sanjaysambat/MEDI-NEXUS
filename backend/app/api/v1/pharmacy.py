import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.core.dependencies import DB, CurrentUser, require_roles
from app.models.user import Role, User
from app.schemas.clinical import (
    DocumentIntegrityOut,
    MedicineIn,
    MedicineOut,
    PharmacyIn,
    PharmacyInventoryOut,
    PharmacyOut,
    PrescriptionDispensePayload,
    PrescriptionIn,
    PrescriptionOut,
    PrescriptionStatusUpdate,
    PrescriptionTokenVerifyIn,
    VaultDocumentOut,
)
from app.schemas.common import ok
from app.services.clinical import PharmacyService
from app.services.document_vault import DocumentVaultService

router = APIRouter(prefix="/pharmacy", tags=["Pharmacy"])

AdminOrHospitalAdmin = Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN))]


# ============================================================================
# Pharmacy & Medicine Catalogue (Public / Discovery)
# ============================================================================

@router.get("", response_model=dict, summary="List registered pharmacies")
async def list_pharmacies(
    db: DB,
    city: str | None = Query(None, description="Filter by city"),
    verification_status: str | None = Query(None, description="Filter by verification status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
):
    pharmacies = await PharmacyService(db).list_pharmacies(
        city=city, verification_status=verification_status, skip=skip, limit=limit
    )
    return ok([PharmacyOut.model_validate(p) for p in pharmacies])


@router.get("/medicines", response_model=dict, summary="Search medicine catalogue / formulary")
async def list_medicines(
    db: DB,
    search: str | None = Query(None, description="Search by name or generic name"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
):
    medicines = await PharmacyService(db).list_medicines(search=search, skip=skip, limit=limit)
    return ok([MedicineOut.model_validate(m) for m in medicines])


# ============================================================================
# Prescriptions (Authenticated, Role & Patient Scoped)
# ============================================================================

@router.get("/prescriptions", response_model=dict, summary="List prescriptions (Patient/Doctor/Staff scoped)")
async def list_prescriptions(
    db: DB,
    user: CurrentUser,
    patient_id: uuid.UUID | None = Query(None, description="Optional target patient ID for authorized doctors"),
    status: str | None = Query(None, description="Filter by prescription status"),
):
    """
    Returns prescriptions and prescribed items:
    - Patients only receive their own prescriptions.
    - Doctors receive prescriptions they issued or for authorized clinical patients.
    - Pharmacy staff / admins receive prescriptions across the facility or system.
    """
    prescriptions = await PharmacyService(db).list_prescriptions(
        user, patient_id=patient_id, status=status
    )
    return ok([PrescriptionOut.model_validate(p) for p in prescriptions])


@router.post("/prescriptions/verify-token", response_model=dict, summary="Verify prescription via secure token (Pharmacy Staff)")
async def verify_prescription_token(
    data: PrescriptionTokenVerifyIn,
    db: DB,
    user: AdminOrHospitalAdmin,
):
    prescription = await PharmacyService(db).verify_prescription_token(user, data.token)
    return ok(PrescriptionOut.model_validate(prescription), "Prescription verified successfully")


@router.get("/prescriptions/{prescription_id}", response_model=dict, summary="Get prescription details")
async def get_prescription(
    prescription_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
):
    prescription = await PharmacyService(db).get_prescription(user, prescription_id)
    return ok(PrescriptionOut.model_validate(prescription))


@router.post("/prescriptions", status_code=201, response_model=dict, summary="Issue a prescription (Doctor only)")
async def create_prescription(
    data: PrescriptionIn,
    db: DB,
    user: CurrentUser,
):
    prescription = await PharmacyService(db).create_prescription(user, data)
    return ok(PrescriptionOut.model_validate(prescription), "Prescription issued successfully")


@router.post("/prescriptions/{prescription_id}/dispense", response_model=dict, summary="Dispense prescription (Pharmacy Staff)")
async def dispense_prescription(
    prescription_id: uuid.UUID,
    db: DB,
    user: AdminOrHospitalAdmin,
    payload: PrescriptionDispensePayload | None = None,
):
    pharmacy_id = payload.pharmacy_id if payload else None
    prescription = await PharmacyService(db).dispense_prescription(
        user, prescription_id, pharmacy_id=pharmacy_id
    )
    return ok(PrescriptionOut.model_validate(prescription), "Prescription dispensed successfully")


@router.patch("/prescriptions/{prescription_id}/status", response_model=dict, summary="Update prescription status (Pharmacy Staff)")
async def update_prescription_status(
    prescription_id: uuid.UUID,
    data: PrescriptionStatusUpdate,
    db: DB,
    user: AdminOrHospitalAdmin,
):
    prescription = await PharmacyService(db).update_prescription_status(
        user, prescription_id, data.status
    )
    return ok(PrescriptionOut.model_validate(prescription), f"Prescription status updated to '{data.status}'")


@router.post("/prescriptions/{prescription_id}/report", status_code=201, response_model=dict, summary="Seal finalized prescription PDF in encrypted vault")
async def finalize_prescription_pdf(
    prescription_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
):
    doc = await DocumentVaultService(db).seal_prescription_pdf(user, prescription_id)
    return ok(VaultDocumentOut.model_validate(doc), "Prescription PDF sealed and linked")


@router.get("/prescriptions/{prescription_id}/pdf", summary="Download or preview finalized prescription PDF")
async def download_prescription_pdf(
    prescription_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
    inline: bool = Query(False, description="Render inline for preview if true"),
):
    vault_svc = DocumentVaultService(db)
    doc_id = await vault_svc.get_document_id_for_prescription(prescription_id)
    disposition = "inline" if inline else "attachment"
    doc, content = await vault_svc.retrieve_document_content(user, doc_id, disposition=disposition)
    filename = doc.file_name.replace('"', "").replace("\r", "").replace("\n", "")
    return Response(
        content=content,
        media_type=doc.mime_type or "application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Prescription-SHA256": doc.checksum or "",
        },
    )


@router.get("/prescriptions/{prescription_id}/verify", response_model=dict, summary="Verify finalized prescription PDF integrity")
async def verify_prescription_pdf(
    prescription_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
    pdf_sha256: str | None = Query(None, description="Optional caller-supplied SHA-256 hex digest"),
):
    vault_svc = DocumentVaultService(db)
    doc_id = await vault_svc.get_document_id_for_prescription(prescription_id)
    res = await vault_svc.verify_document_integrity(user, doc_id, expected_sha256=pdf_sha256)
    return ok(DocumentIntegrityOut.model_validate(res))



# ============================================================================
# Specific Pharmacy Details & Inventory
# ============================================================================

@router.get("/{pharmacy_id}", response_model=dict, summary="Get pharmacy details")
async def get_pharmacy(
    pharmacy_id: uuid.UUID,
    db: DB,
):
    pharmacy = await PharmacyService(db).get_pharmacy(pharmacy_id)
    return ok(PharmacyOut.model_validate(pharmacy))


@router.get("/{pharmacy_id}/inventory", response_model=dict, summary="Get pharmacy stock inventory")
async def get_pharmacy_inventory(
    pharmacy_id: uuid.UUID,
    db: DB,
):
    inventory = await PharmacyService(db).get_pharmacy_inventory(pharmacy_id)
    return ok([PharmacyInventoryOut.model_validate(i) for i in inventory])


@router.post("", status_code=201, response_model=dict, summary="Register a pharmacy (Admin)")
async def create_pharmacy(
    data: PharmacyIn,
    db: DB,
    user: AdminOrHospitalAdmin,
):
    pharmacy = await PharmacyService(db).create_pharmacy(user, data)
    return ok(PharmacyOut.model_validate(pharmacy), "Pharmacy registered successfully")


@router.post("/medicines", status_code=201, response_model=dict, summary="Add a medicine to formulary (Admin)")
async def create_medicine(
    data: MedicineIn,
    db: DB,
    user: AdminOrHospitalAdmin,
):
    medicine = await PharmacyService(db).create_medicine(user, data)
    return ok(MedicineOut.model_validate(medicine), "Medicine added successfully")
