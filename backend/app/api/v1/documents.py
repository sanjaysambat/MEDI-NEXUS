import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import Response

from app.core.config import get_settings
from app.core.dependencies import DB, CurrentUser
from app.core.exceptions import AppError
from app.schemas.clinical import DocumentIntegrityOut, DocumentLinkIn, VaultDocumentOut
from app.schemas.common import ok
from app.services.document_vault import DocumentVaultService

router = APIRouter(prefix="/documents", tags=["Encrypted Medical Document Vault"])


def _safe_filename(name: str) -> str:
    return name.replace('"', "").replace("\r", "").replace("\n", "")


@router.post("", status_code=201, response_model=dict, summary="Upload encrypted medical document")
async def upload_document(
    db: DB,
    user: CurrentUser,
    file: Annotated[UploadFile, File()],
    document_type: str = Form("CLINICAL_DOCUMENT"),
    patient_id: uuid.UUID | None = Form(None),
    medical_record_id: uuid.UUID | None = Form(None),
):
    try:
        data = await file.read(get_settings().medical_document_max_bytes + 1)
    finally:
        await file.close()
    doc = await DocumentVaultService(db).upload_document(
        user,
        filename=file.filename,
        data=data,
        document_type=document_type,
        patient_id=patient_id,
        medical_record_id=medical_record_id,
    )
    return ok(VaultDocumentOut.model_validate(doc), "Document encrypted with AES-256-GCM and stored in vault")


@router.get("", response_model=dict, summary="List authorized medical documents (Patient / Doctor Consent Scoped)")
async def list_documents(
    db: DB,
    user: CurrentUser,
    patient_id: uuid.UUID | None = Query(None, description="Target patient ID (required for doctors)"),
    document_type: str | None = Query(None, description="Category filter e.g. LAB_REPORT, PRESCRIPTION, MEDICAL_RECORD, DISCHARGE_SUMMARY"),
    medical_record_id: uuid.UUID | None = Query(None, description="Filter by linked medical record ID"),
):
    docs = await DocumentVaultService(db).list_documents(
        user,
        patient_id=patient_id,
        document_type=document_type,
        medical_record_id=medical_record_id,
    )
    return ok([VaultDocumentOut.model_validate(d) for d in docs])


@router.post("/link-lab-report/{order_id}", status_code=201, response_model=dict, summary="Finalize and seal PDF for a completed lab order")
async def finalize_and_link_lab_report(
    order_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
):
    doc = await DocumentVaultService(db).seal_lab_report_pdf(user, order_id)
    return ok(VaultDocumentOut.model_validate(doc), "Laboratory report PDF sealed and linked to patient vault")


@router.post("/link-prescription/{prescription_id}", status_code=201, response_model=dict, summary="Finalize and seal PDF for an issued prescription")
async def finalize_and_link_prescription(
    prescription_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
):
    doc = await DocumentVaultService(db).seal_prescription_pdf(user, prescription_id)
    return ok(VaultDocumentOut.model_validate(doc), "Prescription PDF sealed and linked to patient vault")


@router.get("/{document_id}", response_model=dict, summary="Get medical document metadata")
async def get_document_metadata(
    document_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
):
    doc = await DocumentVaultService(db).get_document_metadata(user, document_id)
    return ok(VaultDocumentOut.model_validate(doc))


@router.get("/{document_id}/preview", summary="Preview authorized decrypted document inline")
async def preview_document(
    document_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
):
    doc, content = await DocumentVaultService(db).retrieve_document_content(
        user, document_id, disposition="inline"
    )
    filename = _safe_filename(doc.file_name)
    return Response(
        content=content,
        media_type=doc.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Content-SHA256": doc.checksum or "",
        },
    )


@router.get("/{document_id}/download", summary="Download authorized decrypted document")
async def download_document(
    document_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
):
    doc, content = await DocumentVaultService(db).retrieve_document_content(
        user, document_id, disposition="attachment"
    )
    filename = _safe_filename(doc.file_name)
    return Response(
        content=content,
        media_type=doc.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "X-Content-SHA256": doc.checksum or "",
        },
    )


@router.get("/{document_id}/verify", response_model=dict, summary="Verify document cryptographic integrity and provenance")
async def verify_document_integrity(
    document_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
    expected_sha256: str | None = Query(None, description="Optional caller-supplied SHA-256 hex digest to compare"),
):
    result = await DocumentVaultService(db).verify_document_integrity(
        user, document_id, expected_sha256=expected_sha256
    )
    return ok(DocumentIntegrityOut.model_validate(result))


@router.post("/{document_id}/link", response_model=dict, summary="Link an encrypted vault document to a MedicalRecord")
async def link_document_to_record(
    document_id: uuid.UUID,
    data: DocumentLinkIn,
    db: DB,
    user: CurrentUser,
):
    doc = await DocumentVaultService(db).link_document_to_record(user, document_id, data.medical_record_id)
    return ok(VaultDocumentOut.model_validate(doc), "Document linked to medical record")
