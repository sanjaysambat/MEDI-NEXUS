import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.core.dependencies import DB, CurrentUser, require_roles
from app.models.user import Role, User
from app.schemas.clinical import (
    DocumentIntegrityOut,
    LabOrderIn,
    LabOrderOut,
    LabOrderStatusUpdate,
    LabResultsBatchUpdate,
    LaboratoryDetailOut,
    LaboratoryIn,
    LaboratoryOut,
    LabTestIn,
    LabTestOut,
    VaultDocumentOut,
)
from app.schemas.common import ok
from app.services.clinical import LaboratoryService
from app.services.document_vault import DocumentVaultService

router = APIRouter(prefix="/laboratory", tags=["Laboratory"])

AdminOrHospitalAdmin = Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN))]


# ============================================================================
# Laboratory Service & Test Catalogue (Public / Discovery)
# ============================================================================

@router.get("", response_model=dict, summary="List registered laboratories")
async def list_laboratories(
    db: DB,
    city: str | None = Query(None, description="Filter by city"),
    verification_status: str | None = Query(None, description="Filter by verification status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
):
    labs = await LaboratoryService(db).list_laboratories(
        city=city, verification_status=verification_status, skip=skip, limit=limit
    )
    return ok([LaboratoryOut.model_validate(l) for l in labs])


@router.get("/orders", response_model=dict, summary="List laboratory orders (Patient/Doctor/Staff scoped)")
async def list_orders(
    db: DB,
    user: CurrentUser,
    patient_id: uuid.UUID | None = Query(None, description="Optional target patient ID for authorized doctors"),
    status: str | None = Query(None, description="Filter by order status"),
    laboratory_id: uuid.UUID | None = Query(None, description="Filter by laboratory ID"),
):
    """
    Returns lab orders and test results:
    - Patients only receive their own orders.
    - Doctors receive orders they authored or for patients where a clinical relationship exists.
    - Laboratory staff / admins receive orders across their facility or system.
    """
    orders = await LaboratoryService(db).list_orders(
        user, patient_id=patient_id, status=status, laboratory_id=laboratory_id
    )
    return ok([LabOrderOut.model_validate(o) for o in orders])


@router.get("/orders/{order_id}", response_model=dict, summary="Get laboratory order details")
async def get_order(
    order_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
):
    order = await LaboratoryService(db).get_order(user, order_id)
    return ok(LabOrderOut.model_validate(order))


@router.post("/orders", status_code=201, response_model=dict, summary="Create a laboratory order")
async def create_order(
    data: LabOrderIn,
    db: DB,
    user: CurrentUser,
):
    order = await LaboratoryService(db).create_order(user, data)
    return ok(LabOrderOut.model_validate(order), "Laboratory order placed successfully")


@router.patch("/orders/{order_id}/status", response_model=dict, summary="Update lab order status (Lab Staff)")
async def update_order_status(
    order_id: uuid.UUID,
    data: LabOrderStatusUpdate,
    db: DB,
    user: AdminOrHospitalAdmin,
):
    order = await LaboratoryService(db).update_order_status(user, order_id, data.status)
    return ok(LabOrderOut.model_validate(order), f"Laboratory order status updated to '{data.status}'")


@router.put("/orders/{order_id}/results", response_model=dict, summary="Enter or review lab test results (Lab Staff)")
async def enter_results(
    order_id: uuid.UUID,
    data: LabResultsBatchUpdate,
    db: DB,
    user: AdminOrHospitalAdmin,
):
    order = await LaboratoryService(db).enter_results(user, order_id, data)
    return ok(LabOrderOut.model_validate(order), "Laboratory test results recorded successfully")


@router.post("/orders/{order_id}/publish", response_model=dict, summary="Publish completed lab order to EHR (Lab Staff)")
async def publish_report(
    order_id: uuid.UUID,
    db: DB,
    user: AdminOrHospitalAdmin,
):
    res = await LaboratoryService(db).publish_lab_report(user, order_id)
    return ok(res, "Laboratory report published to EHR successfully")


@router.post("/orders/{order_id}/report", status_code=201, response_model=dict, summary="Seal finalized PDF report in encrypted vault")
async def finalize_order_report_pdf(
    order_id: uuid.UUID,
    db: DB,
    user: AdminOrHospitalAdmin,
):
    doc = await DocumentVaultService(db).seal_lab_report_pdf(user, order_id)
    return ok(VaultDocumentOut.model_validate(doc), "Laboratory PDF report sealed and linked")


@router.get("/orders/{order_id}/report", response_model=dict, summary="Get finalized laboratory report document metadata")
async def get_order_report_metadata(
    order_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
):
    vault_svc = DocumentVaultService(db)
    doc_id = await vault_svc.get_document_id_for_lab_order(order_id)
    doc = await vault_svc.get_document_metadata(user, doc_id)
    return ok(VaultDocumentOut.model_validate(doc))


@router.get("/orders/{order_id}/report/pdf", summary="Download or preview finalized laboratory report PDF")
async def download_order_report_pdf(
    order_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
    inline: bool = Query(False, description="Render inline for preview if true"),
):
    vault_svc = DocumentVaultService(db)
    doc_id = await vault_svc.get_document_id_for_lab_order(order_id)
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
            "X-Report-SHA256": doc.checksum or "",
        },
    )


@router.get("/orders/{order_id}/report/verify", response_model=dict, summary="Verify finalized laboratory report PDF cryptographic integrity")
async def verify_order_report_pdf(
    order_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
    pdf_sha256: str | None = Query(None, description="Optional caller-supplied SHA-256 hex digest"),
):
    vault_svc = DocumentVaultService(db)
    doc_id = await vault_svc.get_document_id_for_lab_order(order_id)
    res = await vault_svc.verify_document_integrity(user, doc_id, expected_sha256=pdf_sha256)
    return ok(DocumentIntegrityOut.model_validate(res))



@router.get("/{laboratory_id}", response_model=dict, summary="Get laboratory details and available test catalogue")
async def get_laboratory(
    laboratory_id: uuid.UUID,
    db: DB,
):
    service = LaboratoryService(db)
    lab = await service.get_laboratory(laboratory_id)
    tests = await service.list_lab_tests(laboratory_id)
    lab_out = LaboratoryDetailOut.model_validate(lab)
    lab_out.tests = [LabTestOut.model_validate(t) for t in tests]
    return ok(lab_out)


@router.get("/{laboratory_id}/tests", response_model=dict, summary="List available tests for a laboratory")
async def list_lab_tests(
    laboratory_id: uuid.UUID,
    db: DB,
):
    tests = await LaboratoryService(db).list_lab_tests(laboratory_id)
    return ok([LabTestOut.model_validate(t) for t in tests])


@router.post("", status_code=201, response_model=dict, summary="Register a laboratory (Admin)")
async def create_laboratory(
    data: LaboratoryIn,
    db: DB,
    user: AdminOrHospitalAdmin,
):
    lab = await LaboratoryService(db).create_laboratory(user, data)
    return ok(LaboratoryOut.model_validate(lab), "Laboratory registered successfully")


@router.post("/{laboratory_id}/tests", status_code=201, response_model=dict, summary="Add a test to laboratory catalogue (Admin)")
async def create_lab_test(
    laboratory_id: uuid.UUID,
    data: LabTestIn,
    db: DB,
    user: AdminOrHospitalAdmin,
):
    test = await LaboratoryService(db).create_lab_test(user, laboratory_id, data)
    return ok(LabTestOut.model_validate(test), "Laboratory test added successfully")
