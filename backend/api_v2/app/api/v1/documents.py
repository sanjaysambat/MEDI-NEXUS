"""MediNexus AI API v2 - Encrypted Medical Document Vault Router.

Preserves `/api/v1/documents*` contracts with AES-256-GCM encryption at rest,
consent-scoped clinical authorization, and SHA-256 + HMAC-SHA256 integrity verification.
"""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.documents import DocumentIntegrityOut, DocumentLinkIn, VaultDocumentOut
from app.services.document_vault import DocumentVaultService
from app.services.medical_vault import read_bounded_upload, safe_download_filename

router = APIRouter()


def _safe_filename(name: str | None) -> str:
    return safe_download_filename(name)


@router.post(
    "",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Upload Encrypted Medical Document",
)
async def upload_document(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    file: Annotated[UploadFile, File()],
    document_type: str = Form("CLINICAL_DOCUMENT"),
    patient_id: uuid.UUID | None = Form(None),
    medical_record_id: uuid.UUID | None = Form(None),
) -> dict:
    """Validate, encrypt with AES-256-GCM, and store a document in the private vault."""
    data = await read_bounded_upload(file)
    doc = await DocumentVaultService(db).upload_document(
        current_user,
        filename=file.filename,
        data=data,
        document_type=document_type,
        patient_id=patient_id,
        medical_record_id=medical_record_id,
    )
    payload = doc.model_dump(mode="json")
    return {
        "success": True,
        "message": "Document encrypted with AES-256-GCM and stored in vault",
        "data": payload,
    }


@router.get(
    "",
    response_model=dict,
    summary="List Authorized Medical Documents",
)
async def list_documents(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    patient_id: uuid.UUID | None = Query(None, description="Target patient ID (required for doctors)"),
    document_type: str | None = Query(
        None,
        description="Category filter e.g. LAB_REPORT, PRESCRIPTION, MEDICAL_RECORD, DISCHARGE_SUMMARY",
    ),
    medical_record_id: uuid.UUID | None = Query(None, description="Filter by linked medical record ID"),
) -> dict:
    """List vault documents scoped by ownership, clinical relationship, or active consent."""
    docs = await DocumentVaultService(db).list_documents(
        current_user,
        patient_id=patient_id,
        document_type=document_type,
        medical_record_id=medical_record_id,
    )
    items = [d.model_dump(mode="json") for d in docs]
    return {"success": True, "items": items, "data": items, "total": len(items)}


@router.post(
    "/link-lab-report/{order_id}",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Finalize and Seal PDF for Completed Lab Order",
)
async def finalize_and_link_lab_report(
    order_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """Seal and link finalized PDF for a completed laboratory order."""
    doc = await DocumentVaultService(db).seal_lab_report_pdf(current_user, order_id)
    return {
        "success": True,
        "message": "Laboratory report PDF sealed and linked to patient vault",
        "data": doc.model_dump(mode="json"),
    }


@router.post(
    "/link-prescription/{prescription_id}",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Finalize and Seal PDF for Issued Prescription",
)
async def finalize_and_link_prescription(
    prescription_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """Seal and link finalized PDF for an issued prescription."""
    doc = await DocumentVaultService(db).seal_prescription_pdf(current_user, prescription_id)
    return {
        "success": True,
        "message": "Prescription PDF sealed and linked to patient vault",
        "data": doc.model_dump(mode="json"),
    }


@router.get(
    "/{document_id}",
    response_model=dict,
    summary="Get Medical Document Metadata",
)
async def get_document_metadata(
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """Get metadata for an authorized medical document."""
    doc = await DocumentVaultService(db).get_document_metadata(current_user, document_id)
    return {"success": True, "data": doc.model_dump(mode="json")}


@router.get(
    "/{document_id}/preview",
    summary="Preview Authorized Decrypted Document Inline",
    response_class=Response,
)
async def preview_document(
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    """Decrypt and return inline preview response for an authorized document."""
    doc, content = await DocumentVaultService(db).retrieve_document_content(
        current_user, document_id, disposition="inline"
    )
    filename = _safe_filename(doc.file_name)
    return Response(
        content=content,
        media_type=doc.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Content-SHA256": doc.checksum or "",
        },
    )


@router.get(
    "/{document_id}/download",
    summary="Download Authorized Decrypted Document",
    response_class=Response,
)
async def download_document(
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    """Decrypt and return attachment download response for an authorized document."""
    doc, content = await DocumentVaultService(db).retrieve_document_content(
        current_user, document_id, disposition="attachment"
    )
    filename = _safe_filename(doc.file_name)
    return Response(
        content=content,
        media_type=doc.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "X-Content-SHA256": doc.checksum or "",
        },
    )


@router.get(
    "/{document_id}/verify",
    response_model=dict,
    summary="Verify Document Cryptographic Integrity and Provenance",
)
async def verify_document_integrity(
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    expected_sha256: str | None = Query(
        None,
        description="Optional caller-supplied SHA-256 hex digest to compare",
    ),
) -> dict:
    """Verify AES-256-GCM decryption, SHA-256 checksum, and HMAC-SHA256 provenance seal."""
    res = await DocumentVaultService(db).verify_document_integrity(
        current_user, document_id, expected_sha256=expected_sha256
    )
    return {"success": True, "data": DocumentIntegrityOut.model_validate(res).model_dump(mode="json")}


@router.post(
    "/{document_id}/link",
    response_model=dict,
    summary="Link Encrypted Vault Document to MedicalRecord",
)
async def link_document_to_record(
    document_id: uuid.UUID,
    data: DocumentLinkIn,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """Link an encrypted vault document to an existing MedicalRecord owned by the same patient."""
    doc = await DocumentVaultService(db).link_document_to_record(
        current_user, document_id, data.medical_record_id
    )
    return {
        "success": True,
        "message": "Document linked to medical record",
        "data": VaultDocumentOut.model_validate(doc).model_dump(mode="json"),
    }
