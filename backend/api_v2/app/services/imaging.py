"""MediNexus AI API v2 - Medical Imaging and Document AI Service.

Secure vault encryption, format validation, clinical image studies management,
strict non-fabrication analysis safeguards, and clinician review workflows.
"""

from datetime import datetime, timezone
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload, selectinload

from app.core.config import get_settings
from app.services.document_intelligence import ValidatedXrayQualityScreeningModel
from app.services.ehr import EHRService
from app.services.medical_vault import EncryptedMedicalVault
from app.models.analytics import HealthTimelineEvent
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital
from app.models.hr_quality import HrStaffMember
from app.models.imaging import (
    MedicalAIJob,
    MedicalAIResult,
    MedicalAIReview,
    MedicalDocument,
    MedicalImageStudy,
)
from app.models.inpatient import InpatientAdmission
from app.models.medical_record import MedicalRecord
from app.models.notification import Notification
from app.models.patient import PatientProfile
from app.models.prescription import Prescription
from app.models.user import Role, User
from app.schemas.imaging import (
    CLINICAL_IMAGING_DISCLAIMER,
    ImagingReviewInput,
    ImagingStudyReportResponse,
    ImagingStudyResponse,
    ImagingStudyResultResponse,
    MedicalAIJobResponse,
    MedicalAIResultResponse,
    MedicalAIReviewInput,
    MedicalAIStatusResponse,
    MedicalDocumentResponse,
    MedicalOCRDataResponse,
    MedicalReportChatAnswerResponse,
    MedicalReportInsightResponse,
    PendingMedicalReviewResponse,
)

settings = get_settings()
log = logging.getLogger("medinexus.imaging")

_ALLOWED_TYPES: dict[str, tuple[str, str]] = {
    ".png": ("image/png", "PNG"),
    ".jpg": ("image/jpeg", "JPEG"),
    ".jpeg": ("image/jpeg", "JPEG"),
    ".tif": ("image/tiff", "TIFF"),
    ".tiff": ("image/tiff", "TIFF"),
    ".dcm": ("application/dicom", "DICOM"),
    ".pdf": ("application/pdf", "PDF"),
}


def sanitize_filename(filename: str | None) -> str:
    """Sanitize uploaded filename to prevent directory traversal."""
    name = (filename or "medical-image").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name).strip("._")
    return name[:255] or "medical-image"


def validate_imaging_file(filename: str | None, data: bytes) -> tuple[str, str]:
    """Validate file extension, size boundary, and magic signature."""
    safe_name = sanitize_filename(filename)
    extension = Path(safe_name).suffix.casefold()

    if not data:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The uploaded image or document is empty",
        )

    if len(data) > settings.MEDICAL_DOCUMENT_MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"The file size exceeds the allowed limit ({settings.MEDICAL_DOCUMENT_MAX_BYTES // (1024 * 1024)} MB)",
        )

    if extension not in _ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported file format. Supported formats: PNG, JPEG, TIFF, DICOM (.dcm), PDF",
        )

    expected_mime, signature = _ALLOWED_TYPES[extension]

    if signature == "PNG":
        valid = data.startswith(b"\x89PNG\r\n\x1a\n")
    elif signature == "JPEG":
        valid = data.startswith(b"\xff\xd8\xff")
    elif signature == "TIFF":
        valid = data.startswith((b"II*\x00", b"MM\x00*"))
    elif signature == "DICOM":
        valid = (len(data) > 132 and data[128:132] == b"DICM") or data.startswith(b"\x00\x00")
    elif signature == "PDF":
        valid = b"%PDF-" in data[:1024]
    else:
        valid = False

    if not valid:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="File content does not match its declared image/document format signature",
        )

    return safe_name, expected_mime


def _evaluate_image_quality(data: bytes, mime_type: str | None) -> dict[str, Any]:
    """Run deterministic Phase 22 image quality screening without fabricating pathology."""
    model = ValidatedXrayQualityScreeningModel()
    try:
        screening = model.evaluate(data, mime_type)
        screening["model_name"] = model.model_name
        screening["model_version"] = model.model_version
        return screening
    except HTTPException as exc:
        return {
            "classification": "HEADER_VALIDATED_UNDECODABLE_PIXEL_DATA",
            "quality_passed": False,
            "modality_format": (mime_type or "IMAGE").upper(),
            "byte_size": len(data),
            "confidence": None,
            "pathology_model_status": "MODEL_WEIGHTS_UNCONFIGURED_FOR_PATHOLOGY",
            "model_name": model.model_name,
            "model_version": model.model_version,
            "summary": str(exc.detail),
        }


class ImagingService:
    """Core domain service for medical image studies and clinical decision support."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.vault = EncryptedMedicalVault()

    # -----------------------------------------------------------------------
    # Authorization & Ownership
    # -----------------------------------------------------------------------

    @staticmethod
    def _is_doctor(user: User) -> bool:
        roles = user.roles_list
        return (
            Role.DOCTOR.value in roles
            or "DOCTOR" in roles
            or Role.RADIOLOGIST.value in roles
            or "RADIOLOGIST" in roles
            or Role.SYSTEM_ADMIN.value in roles
        )

    @staticmethod
    def _is_admin(user: User) -> bool:
        roles = user.roles_list
        return Role.SYSTEM_ADMIN.value in roles or "SYSTEM_ADMIN" in roles

    async def _caller_bound_hospital_ids(self, user: User) -> set[uuid.UUID]:
        hids: set[uuid.UUID] = set()
        if Role.HOSPITAL_ADMIN.value in user.roles_list:
            owned = (
                await self.db.execute(select(Hospital.id).where(Hospital.admin_user_id == user.id))
            ).scalars().all()
            hids.update(owned)
        doc_hid = await self.db.scalar(
            select(DoctorProfile.hospital_id).where(
                DoctorProfile.user_id == user.id,
                DoctorProfile.verification == VerificationStatus.VERIFIED,
            )
        )
        if doc_hid:
            hids.add(doc_hid)
        hr_hids = (
            await self.db.execute(
                select(HrStaffMember.hospital_id).where(
                    HrStaffMember.user_id == user.id,
                    HrStaffMember.hospital_id.is_not(None),
                )
            )
        ).scalars().all()
        hids.update(h for h in hr_hids if h is not None)
        return hids

    async def _document_hospital_ids(self, document: MedicalDocument) -> set[uuid.UUID]:
        hids: set[uuid.UUID] = set()
        if document.medical_record_id:
            mr = await self.db.get(MedicalRecord, document.medical_record_id)
            if mr and mr.hospital_id:
                hids.add(mr.hospital_id)
        if document.uploaded_by:
            up_doc_hid = await self.db.scalar(
                select(DoctorProfile.hospital_id).where(DoctorProfile.user_id == document.uploaded_by)
            )
            if up_doc_hid:
                hids.add(up_doc_hid)
            up_hr_hids = (
                await self.db.execute(
                    select(HrStaffMember.hospital_id).where(
                        HrStaffMember.user_id == document.uploaded_by,
                        HrStaffMember.hospital_id.is_not(None),
                    )
                )
            ).scalars().all()
            hids.update(h for h in up_hr_hids if h is not None)
        if document.patient_id:
            adm_hids = (
                await self.db.execute(
                    select(InpatientAdmission.hospital_id).where(InpatientAdmission.patient_id == document.patient_id)
                )
            ).scalars().all()
            hids.update(h for h in adm_hids if h is not None)
            rec_hids = (
                await self.db.execute(
                    select(MedicalRecord.hospital_id).where(
                        MedicalRecord.patient_id == document.patient_id,
                        MedicalRecord.hospital_id.is_not(None),
                    )
                )
            ).scalars().all()
            hids.update(h for h in rec_hids if h is not None)
        return hids

    async def _verify_document_access(self, user: User, document: MedicalDocument) -> None:
        """Ensure document is active, and verify ownership or facility-isolated clinical authorization."""
        if document.status not in ("ACTIVE", "FINALIZED"):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical document is unavailable or has been revoked",
            )

        if self._is_admin(user):
            return

        if Role.HOSPITAL_ADMIN.value in user.roles_list:
            caller_hids = await self._caller_bound_hospital_ids(user)
            doc_hids = await self._document_hospital_ids(document)
            if caller_hids and doc_hids and (caller_hids & doc_hids):
                return
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access forbidden: Document is outside your managed hospital facility",
            )

        if self._is_doctor(user):
            if document.uploaded_by == user.id or document.owner_user_id == user.id:
                return

            caller_hids = await self._caller_bound_hospital_ids(user)
            doc_hids = await self._document_hospital_ids(document)

            doc_profile = await self.db.scalar(
                select(DoctorProfile).where(
                    DoctorProfile.user_id == user.id,
                    DoctorProfile.verification == VerificationStatus.VERIFIED,
                )
            )
            has_care_rel = False
            if doc_profile and document.patient_id:
                has_care_rel, _ = await EHRService(self.db).check_doctor_patient_access(
                    doc_profile.id, document.patient_id
                )

            if caller_hids:
                if doc_hids:
                    if caller_hids & doc_hids:
                        return
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Access forbidden: Cross-hospital medical document access is not permitted",
                    )
                if has_care_rel:
                    return
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access forbidden: No clinical relationship or active consent exists for this patient",
                )

            # Unbound clinician: fail closed on any hospital-scoped document and unconsented patients
            if doc_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access forbidden: Unbound clinicians cannot access hospital-scoped medical documents",
                )
            if Role.RADIOLOGIST.value in user.roles_list and Role.DOCTOR.value not in user.roles_list:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access forbidden: Radiologist must be bound to an authorized hospital facility",
                )
            if has_care_rel:
                return
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access forbidden: No clinical relationship or active patient consent exists for this document",
            )

        if document.owner_user_id == user.id:
            return

        patient_profile = await self.db.scalar(
            select(PatientProfile).where(PatientProfile.user_id == user.id)
        )
        if Role.PATIENT.value in user.roles_list and patient_profile and document.patient_id == patient_profile.id:
            return

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: You do not own this medical document",
        )

    async def _verify_study_access(self, user: User, study: MedicalImageStudy) -> None:
        """Ensure study's underlying document is active and caller is authorized."""
        await self._verify_document_access(user, study.document)

    async def _can_access_document(self, user: User, document: MedicalDocument | None) -> bool:
        """Non-throwing wrapper around _verify_document_access for filtered listing queries."""
        if document is None:
            return False
        try:
            await self._verify_document_access(user, document)
            return True
        except HTTPException:
            return False

    # -----------------------------------------------------------------------
    # Readiness Status
    # -----------------------------------------------------------------------

    def get_status(self) -> MedicalAIStatusResponse:
        """Return readiness of encryption vault and clinical inference models."""
        return MedicalAIStatusResponse(
            encrypted_storage_ready=True,
            ocr_engine_configured=False,
            imaging_model_configured=False,
            limitations=[
                "Automated X-ray diagnostic classification is disabled: no validated local clinical model is loaded.",
                "Original images are encrypted at rest and accessible only to authorized patients and clinicians.",
                "Assistive evaluations are non-diagnostic decision support and require qualified radiologist review.",
            ],
        )

    # -----------------------------------------------------------------------
    # Document / Image Upload & Creation
    # -----------------------------------------------------------------------

    async def upload_document(
        self,
        user: User,
        filename: str,
        data: bytes,
        document_type: str = "document",
        patient_id: uuid.UUID | None = None,
        medical_record_id: uuid.UUID | None = None,
        modality: str = "X_RAY",
        body_site: str | None = None,
    ) -> tuple[MedicalDocument, MedicalImageStudy | None]:
        """Encrypt, persist, and record a medical document or imaging study."""
        safe_name, mime_type = validate_imaging_file(filename, data)
        storage_key, checksum = self.vault.store(data)
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        # Resolve target patient & owner cleanly enforcing patient anti-IDOR
        resolved_patient_id = patient_id
        resolved_owner_user_id = user.id
        if patient_id is not None:
            target_patient = await self.db.get(PatientProfile, patient_id)
            if target_patient is None:
                self.vault.delete(storage_key)
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Target patient profile not found",
                )
            if not self._is_admin(user) and not self._is_doctor(user) and Role.HOSPITAL_ADMIN.value not in user.roles_list:
                caller_pat = await self.db.scalar(
                    select(PatientProfile).where(PatientProfile.user_id == user.id)
                )
                if not caller_pat or caller_pat.id != patient_id:
                    self.vault.delete(storage_key)
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Cannot upload imaging documents for another patient",
                    )
            resolved_owner_user_id = target_patient.user_id
        else:
            profile = await self.db.scalar(
                select(PatientProfile).where(PatientProfile.user_id == user.id)
            )
            if profile:
                resolved_patient_id = profile.id
                resolved_owner_user_id = user.id

        is_image = mime_type.startswith("image/") or mime_type == "application/dicom"
        doc_type = "X_RAY" if is_image and document_type == "document" else document_type

        document = MedicalDocument(
            patient_id=resolved_patient_id,
            medical_record_id=medical_record_id,
            document_type=doc_type,
            file_name=safe_name,
            file_url=f"/api/v1/medical-ai/documents/{storage_key}",
            mime_type=mime_type,
            file_size=len(data),
            checksum=checksum,
            uploaded_by=user.id,
            uploaded_at=now,
            owner_user_id=resolved_owner_user_id,
            storage_key=storage_key,
            status="ACTIVE",
        )
        try:
            self.db.add(document)
            await self.db.flush()

            study: MedicalImageStudy | None = None
            if is_image:
                quality_meta = _evaluate_image_quality(data, mime_type)
                study = MedicalImageStudy(
                    document_id=document.id,
                    modality=modality,
                    body_site=body_site,
                    status="NOT_ANALYZED",
                    image_metadata={
                        "file_name": safe_name,
                        "mime_type": mime_type,
                        "file_size": len(data),
                        "checksum": checksum,
                        "quality_screening": quality_meta,
                    },
                )
                self.db.add(study)
                await self.db.flush()

            # Audit log creation without logging raw image bytes or PHI
            audit_entry = AuditLog(
                user_id=user.id,
                action="MEDICAL_DOCUMENT_UPLOADED",
                entity_type="medical_document",
                entity_id=str(document.id),
                log_metadata={
                    "mime_type": mime_type,
                    "file_size": len(data),
                    "is_image": is_image,
                    "modality": modality,
                },
            )
            self.db.add(audit_entry)
            await self.db.commit()
            await self.db.refresh(document)
            if study:
                await self.db.refresh(study)
        except Exception:
            await self.db.rollback()
            self.vault.delete(storage_key)
            log.warning("Imaging/document DB persistence failed; rolled back and removed vault object")
            raise

        return document, study

    async def attach_file_to_study(
        self,
        user: User,
        study_id: uuid.UUID,
        filename: str,
        data: bytes,
    ) -> ImagingStudyResponse:
        """Validate, encrypt, and bind a new scan binary directly onto an existing study."""
        study = await self.db.get(MedicalImageStudy, study_id)
        if study is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical imaging study not found",
            )
        await self._verify_study_access(user, study)

        safe_name, mime_type = validate_imaging_file(filename, data)
        is_image = mime_type.startswith("image/") or mime_type == "application/dicom"
        if not is_image:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Uploaded file is not a supported imaging format",
            )

        doc = study.document
        old_storage_key = doc.storage_key
        new_storage_key, checksum = self.vault.store(data)
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        try:
            doc.file_name = safe_name
            doc.file_url = f"/api/v1/medical-ai/documents/{new_storage_key}"
            doc.mime_type = mime_type
            doc.file_size = len(data)
            doc.checksum = checksum
            doc.storage_key = new_storage_key
            doc.uploaded_by = user.id
            doc.uploaded_at = now

            quality_meta = _evaluate_image_quality(data, mime_type)
            study.image_metadata = {
                "file_name": safe_name,
                "mime_type": mime_type,
                "file_size": len(data),
                "checksum": checksum,
                "quality_screening": quality_meta,
            }
            study.updated_at = now

            self.db.add(
                AuditLog(
                    user_id=user.id,
                    action="IMAGING_STUDY_FILE_UPDATED",
                    entity_type="medical_image_study",
                    entity_id=str(study.id),
                    log_metadata={"mime_type": mime_type, "file_size": len(data)},
                )
            )
            await self.db.commit()
            await self.db.refresh(doc)
            await self.db.refresh(study)
        except Exception:
            await self.db.rollback()
            self.vault.delete(new_storage_key)
            raise

        if old_storage_key and old_storage_key != new_storage_key:
            self.vault.delete(old_storage_key)

        return ImagingStudyResponse(
            id=study.id,
            document_id=doc.id,
            modality=study.modality,
            body_site=study.body_site,
            status=study.status,
            image_metadata=study.image_metadata or {},
            file_name=doc.file_name,
            file_size=doc.file_size,
            mime_type=doc.mime_type,
            uploaded_at=doc.uploaded_at,
            patient_id=doc.patient_id,
            medical_record_id=doc.medical_record_id,
            created_at=study.created_at,
            updated_at=study.updated_at,
        )

    # -----------------------------------------------------------------------
    # Dedicated Imaging Studies API (/api/v1/imaging/*)
    # -----------------------------------------------------------------------

    async def list_imaging_studies(
        self,
        user: User,
        *,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[ImagingStudyResponse], int]:
        """List imaging studies belonging to the user or visible to authorized clinician."""
        stmt = (
            select(MedicalImageStudy)
            .join(MedicalDocument, MedicalImageStudy.document_id == MedicalDocument.id)
            .options(selectinload(MedicalImageStudy.document))
            .where(MedicalDocument.status.in_(("ACTIVE", "FINALIZED")))
            .order_by(MedicalImageStudy.created_at.desc())
        )

        if self._is_admin(user):
            count_stmt = select(func.count()).select_from(stmt.subquery())
            total = (await self.db.execute(count_stmt)).scalar_one()
            paginated_stmt = stmt.offset((page - 1) * limit).limit(limit)
            results = (await self.db.execute(paginated_stmt)).scalars().all()
        elif not self._is_doctor(user) and Role.HOSPITAL_ADMIN.value not in user.roles_list:
            patient_profile = await self.db.scalar(
                select(PatientProfile).where(PatientProfile.user_id == user.id)
            )
            if patient_profile:
                stmt = stmt.where(
                    or_(
                        MedicalDocument.owner_user_id == user.id,
                        MedicalDocument.patient_id == patient_profile.id,
                    )
                )
            else:
                stmt = stmt.where(MedicalDocument.owner_user_id == user.id)
            count_stmt = select(func.count()).select_from(stmt.subquery())
            total = (await self.db.execute(count_stmt)).scalar_one()
            paginated_stmt = stmt.offset((page - 1) * limit).limit(limit)
            results = (await self.db.execute(paginated_stmt)).scalars().all()
        else:
            candidates = (await self.db.execute(stmt)).scalars().all()
            authorized = [s for s in candidates if await self._can_access_document(user, s.document)]
            total = len(authorized)
            start = (page - 1) * limit
            results = authorized[start : start + limit]

        output = []
        for s in results:
            doc = s.document
            output.append(
                ImagingStudyResponse(
                    id=s.id,
                    document_id=s.document_id,
                    modality=s.modality,
                    body_site=s.body_site,
                    status=s.status,
                    image_metadata=s.image_metadata or {},
                    file_name=doc.file_name,
                    file_size=doc.file_size,
                    mime_type=doc.mime_type,
                    uploaded_at=doc.uploaded_at,
                    patient_id=doc.patient_id,
                    medical_record_id=doc.medical_record_id,
                    created_at=s.created_at,
                    updated_at=s.updated_at,
                )
            )
        return output, total

    async def get_imaging_study(self, user: User, study_id: uuid.UUID) -> ImagingStudyResponse:
        """Fetch imaging study by ID enforcing IDOR ownership checks."""
        study = await self.db.get(MedicalImageStudy, study_id)
        if study is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical imaging study not found",
            )
        await self._verify_study_access(user, study)
        doc = study.document
        return ImagingStudyResponse(
            id=study.id,
            document_id=study.document_id,
            modality=study.modality,
            body_site=study.body_site,
            status=study.status,
            image_metadata=study.image_metadata or {},
            file_name=doc.file_name,
            file_size=doc.file_size,
            mime_type=doc.mime_type,
            uploaded_at=doc.uploaded_at,
            patient_id=doc.patient_id,
            medical_record_id=doc.medical_record_id,
            created_at=study.created_at,
            updated_at=study.updated_at,
        )

    # -----------------------------------------------------------------------
    # Analysis & Clinical Safety (No fabricated diagnoses)
    # -----------------------------------------------------------------------

    async def request_image_analysis(
        self,
        user: User,
        document_id: uuid.UUID,
        idempotency_key: str,
    ) -> MedicalAIJob:
        """Queue image analysis. Safe non-fabrication handler reports model unavailable."""
        document = await self.db.get(MedicalDocument, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical document not found",
            )
        await self._verify_document_access(user, document)

        if not (document.mime_type or "").startswith("image/") and document.mime_type != "application/dicom":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Image analysis requires an image format (PNG, JPEG, TIFF, DICOM)",
            )

        # Idempotency check
        existing_job = await self.db.scalar(
            select(MedicalAIJob).where(
                MedicalAIJob.requester_id == user.id,
                MedicalAIJob.idempotency_key == idempotency_key,
            )
        )
        if existing_job:
            return existing_job

        # Ensure MedicalImageStudy exists
        study = await self.db.scalar(
            select(MedicalImageStudy).where(MedicalImageStudy.document_id == document_id)
        )
        if study is None:
            study = MedicalImageStudy(document_id=document_id)
            self.db.add(study)
            await self.db.flush()

        now = datetime.now(timezone.utc).replace(tzinfo=None)

        # Model is disabled by default: safely record job without fabricating findings
        job = MedicalAIJob(
            document_id=document_id,
            requester_id=user.id,
            job_type="IMAGE_ANALYSIS",
            status="FAILED",
            stage="ANALYSIS_UNAVAILABLE",
            idempotency_key=idempotency_key,
            attempts=1,
            max_attempts=3,
            error_code="IMAGING_MODEL_UNAVAILABLE",
            completed_at=now,
        )
        self.db.add(job)
        await self.db.flush()

        # Update study status
        study.status = "ANALYSIS_UNAVAILABLE"

        # Record decision support result explicitly marking absence of automated diagnosis
        result = MedicalAIResult(
            job_id=job.id,
            document_id=document_id,
            result_type="IMAGE_ANALYSIS",
            classification="UNANALYZED",
            summary_encrypted=self.vault.encrypt_text(
                "Automated screening unavailable: no validated diagnostic deep learning model is configured. "
                "Consult a certified radiologist or medical practitioner for formal interpretation."
            ),
            status="PENDING_REVIEW",
            model_name="disabled",
            provenance={"provider": "DisabledMedicalImagingProvider", "timestamp": now.isoformat()},
            limitations=[
                "Autonomous AI disease diagnosis is disabled.",
                "No clinical findings are fabricated.",
                "Qualified medical practitioner review is mandatory.",
            ],
        )
        self.db.add(result)

        audit_entry = AuditLog(
            user_id=user.id,
            action="IMAGE_ANALYSIS_REQUESTED",
            entity_type="medical_image_study",
            entity_id=str(study.id),
            log_metadata={"status": "ANALYSIS_UNAVAILABLE", "job_id": str(job.id)},
        )
        self.db.add(audit_entry)
        await self.db.commit()
        await self.db.refresh(job)
        return job

    async def get_study_result(
        self, user: User, study_id: uuid.UUID
    ) -> ImagingStudyResultResponse:
        """Fetch structured decision support result for imaging study."""
        study = await self.db.get(MedicalImageStudy, study_id)
        if study is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical imaging study not found",
            )
        await self._verify_study_access(user, study)

        # Find latest result for document
        result = await self.db.scalar(
            select(MedicalAIResult)
            .where(MedicalAIResult.document_id == study.document_id)
            .order_by(MedicalAIResult.created_at.desc())
        )

        review = None
        if result:
            review = await self.db.scalar(
                select(MedicalAIReview).where(MedicalAIReview.result_id == result.id)
            )

        status_val = study.status
        if status_val not in ("NOT_ANALYZED", "ANALYSIS_UNAVAILABLE", "PENDING_REVIEW", "CLINICIAN_REVIEWED", "COMPLETED"):
            status_val = "ANALYSIS_UNAVAILABLE"

        return ImagingStudyResultResponse(
            study_id=study.id,
            status=status_val,
            model_status="DISABLED",
            classification=result.classification if result else "UNANALYZED",
            clinical_disclaimer=CLINICAL_IMAGING_DISCLAIMER,
            review_status=review.decision if review else (result.status if result else "PENDING_REVIEW"),
            reviewed_by=review.reviewer_user_id if review else None,
            reviewed_at=review.reviewed_at if review else None,
            clinician_notes=self.vault.decrypt_text(review.notes_encrypted) if review else None,
        )

    async def get_study_report(
        self, user: User, study_id: uuid.UUID
    ) -> ImagingStudyReportResponse:
        """Generate clinical imaging report with EHR linkage status."""
        study = await self.db.get(MedicalImageStudy, study_id)
        if study is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical imaging study not found",
            )
        await self._verify_study_access(user, study)

        result = await self.db.scalar(
            select(MedicalAIResult)
            .where(MedicalAIResult.document_id == study.document_id)
            .order_by(MedicalAIResult.created_at.desc())
        )

        review = None
        if result:
            review = await self.db.scalar(
                select(MedicalAIReview).where(MedicalAIReview.result_id == result.id)
            )

        is_verified = review is not None and review.decision in ("ACCEPTED", "MODIFIED")
        findings = []
        decrypted_notes = self.vault.decrypt_text(review.notes_encrypted) if (review and review.notes_encrypted) else None
        if decrypted_notes:
            findings.append(f"Clinician findings: {decrypted_notes}")
        else:
            findings.append("No automated diagnostic conclusions generated; image awaiting clinician review.")

        impression = (
            f"Verified clinical impression by practitioner ({review.decision})"
            if is_verified
            else "Pending formal radiological interpretation by a qualified physician."
        )

        return ImagingStudyReportResponse(
            study_id=study.id,
            report_type="IMAGING_STUDY_REPORT",
            modality=study.modality,
            body_site=study.body_site,
            findings=findings,
            impression=impression,
            status=study.status,
            verification_status="VERIFIED" if is_verified else "UNVERIFIED",
            clinician_notes=decrypted_notes,
            disclaimer=CLINICAL_IMAGING_DISCLAIMER,
            created_at=study.created_at,
            patient_id=study.document.patient_id if study.document else None,
            file_name=study.document.file_name if study.document else None,
            quality_screening=(study.image_metadata or {}).get("quality_screening"),
            reviewed_by=review.reviewer_user_id if review else None,
            reviewed_at=review.reviewed_at if review else None,
        )

    async def run_quality_screening(
        self,
        user: User,
        study_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Run deterministic image quality validation on encrypted vault study bytes."""
        study = await self.db.get(MedicalImageStudy, study_id)
        if study is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical imaging study not found",
            )
        await self._verify_study_access(user, study)
        doc = study.document
        raw_bytes = self.vault.retrieve(doc.storage_key, doc.checksum)
        quality_meta = _evaluate_image_quality(raw_bytes, doc.mime_type)
        updated_meta = dict(study.image_metadata or {})
        updated_meta["quality_screening"] = quality_meta
        study.image_metadata = updated_meta
        study.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        self.db.add(
            AuditLog(
                user_id=user.id,
                action="IMAGING_STUDY_QUALITY_CHECK",
                entity_type="medical_image_study",
                entity_id=str(study.id),
                log_metadata={
                    "quality_passed": quality_meta.get("quality_passed"),
                    "classification": quality_meta.get("classification"),
                },
            )
        )
        await self.db.commit()
        await self.db.refresh(study)
        return quality_meta

    # -----------------------------------------------------------------------
    # Clinician Review & EHR Linkage
    # -----------------------------------------------------------------------

    async def review_study(
        self,
        doctor_user: User,
        study_id: uuid.UUID,
        data: ImagingReviewInput,
    ) -> ImagingStudyResponse:
        """Record formal clinician review and verification for an imaging study."""
        if not self._is_doctor(doctor_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only verified medical practitioners may review and verify imaging studies",
            )

        study = await self.db.get(MedicalImageStudy, study_id)
        if study is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical imaging study not found",
            )
        await self._verify_study_access(doctor_user, study)

        # Locate latest result or create one if none exists
        result = await self.db.scalar(
            select(MedicalAIResult)
            .where(MedicalAIResult.document_id == study.document_id)
            .order_by(MedicalAIResult.created_at.desc())
        )
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        if result is None:
            job = MedicalAIJob(
                document_id=study.document_id,
                requester_id=doctor_user.id,
                job_type="IMAGE_ANALYSIS",
                status="COMPLETED",
                stage="CLINICIAN_REVIEWED",
                idempotency_key=uuid.uuid4().hex,
            )
            self.db.add(job)
            await self.db.flush()

            result = MedicalAIResult(
                job_id=job.id,
                document_id=study.document_id,
                result_type="IMAGE_ANALYSIS",
                classification="CLINICIAN_VERIFIED",
                summary_encrypted=self.vault.encrypt_text(data.notes) if data.notes else None,
                status="VERIFIED",
                provenance={"reviewed_by": str(doctor_user.id)},
                limitations=[],
            )
            self.db.add(result)
            await self.db.flush()

        # Save review (AES-256-GCM encrypted notes and modifications)
        enc_notes = self.vault.encrypt_text(data.notes)
        enc_mods = self.vault.encrypt_text(json.dumps(data.modifications or {}))
        review = await self.db.scalar(
            select(MedicalAIReview).where(MedicalAIReview.result_id == result.id)
        )
        if review is None:
            review = MedicalAIReview(
                result_id=result.id,
                reviewer_user_id=doctor_user.id,
                decision=data.decision,
                notes_encrypted=enc_notes,
                modifications_encrypted=enc_mods,
                reviewed_at=now,
            )
            self.db.add(review)
        else:
            review.decision = data.decision
            review.notes_encrypted = enc_notes
            review.modifications_encrypted = enc_mods
            review.reviewed_at = now

        study.status = "CLINICIAN_REVIEWED"
        result.status = "VERIFIED" if data.decision == "ACCEPTED" else "REJECTED"

        audit_entry = AuditLog(
            user_id=doctor_user.id,
            action="IMAGING_STUDY_REVIEWED",
            entity_type="medical_image_study",
            entity_id=str(study.id),
            log_metadata={"decision": data.decision},
        )
        self.db.add(audit_entry)

        # Link verified radiology impression to Patient EHR & Timeline when patient exists
        doc = study.document
        if data.decision in ("ACCEPTED", "MODIFIED") and doc and doc.patient_id:
            target_patient = await self.db.get(PatientProfile, doc.patient_id)
            if target_patient is not None:
                doc_prof = await self.db.scalar(
                    select(DoctorProfile).where(DoctorProfile.user_id == doctor_user.id)
                )
                hospital_id = doc_prof.hospital_id if doc_prof else None
                if hospital_id is None:
                    hospital_id = await self.db.scalar(
                        select(HrStaffMember.hospital_id).where(
                            HrStaffMember.user_id == doctor_user.id,
                            HrStaffMember.hospital_id.is_not(None),
                        )
                    )
                marker = f"[study:{study.id}]"
                existing_rec = None
                if doc.medical_record_id:
                    existing_rec = await self.db.get(MedicalRecord, doc.medical_record_id)
                if existing_rec is None:
                    existing_rec = await self.db.scalar(
                        select(MedicalRecord).where(
                            MedicalRecord.patient_id == doc.patient_id,
                            MedicalRecord.record_type == "imaging_report",
                            MedicalRecord.description.contains(marker),
                        )
                    )
                report_title = f"{study.modality} Diagnostic Imaging Report ({study.body_site or 'Standard View'})"
                clinical_text = (data.notes or "").strip() or "Verified diagnostic imaging study report recorded by clinician."
                if existing_rec is None:
                    rec = MedicalRecord(
                        patient_id=doc.patient_id,
                        doctor_id=doc_prof.id if doc_prof else None,
                        hospital_id=hospital_id,
                        record_type="imaging_report",
                        title=report_title[:200],
                        description=f"{marker} Imaging study file: {doc.file_name}",
                        diagnosis_notes=f"Imaging Study Decision: {data.decision}",
                        clinical_notes=clinical_text,
                        ai_generated=False,
                        authored_by_clinician=True,
                    )
                    self.db.add(rec)
                    await self.db.flush()
                    if doc.medical_record_id is None:
                        doc.medical_record_id = rec.id
                    self.db.add(
                        HealthTimelineEvent(
                            patient_id=doc.patient_id,
                            event_type="IMAGING",
                            event_date=now,
                            title=report_title[:300],
                            description=clinical_text,
                            source_table="medical_records",
                            source_id=str(rec.id),
                            doctor_id=doc_prof.id if doc_prof else None,
                        )
                    )
                    self.db.add(
                        Notification(
                            user_id=target_patient.user_id,
                            type="IMAGING_REPORT",
                            title="Diagnostic Imaging Report Verified",
                            message=f"Your {study.modality} imaging report has been reviewed and verified.",
                            channel="IN_APP",
                        )
                    )
                else:
                    existing_rec.diagnosis_notes = f"Imaging Study Decision: {data.decision}"
                    existing_rec.clinical_notes = clinical_text
                    existing_rec.updated_at = now

        await self.db.commit()
        await self.db.refresh(study)

        doc = study.document
        return ImagingStudyResponse(
            id=study.id,
            document_id=study.document_id,
            modality=study.modality,
            body_site=study.body_site,
            status=study.status,
            image_metadata=study.image_metadata or {},
            file_name=doc.file_name,
            file_size=doc.file_size,
            mime_type=doc.mime_type,
            uploaded_at=doc.uploaded_at,
            patient_id=doc.patient_id,
            medical_record_id=doc.medical_record_id,
            created_at=study.created_at,
            updated_at=study.updated_at,
        )

    # -----------------------------------------------------------------------
    # Medical AI Frontend Methods (/api/v1/medical-ai/*)
    # -----------------------------------------------------------------------

    async def list_documents_for_user(self, user: User) -> list[MedicalDocumentResponse]:
        """List documents owned by user."""
        stmt = (
            select(MedicalDocument)
            .options(lazyload("*"))
            .where(
                or_(
                    MedicalDocument.owner_user_id == user.id,
                    MedicalDocument.uploaded_by == user.id,
                )
            )
            .order_by(MedicalDocument.created_at.desc())
        )
        docs = (await self.db.execute(stmt)).scalars().all()
        doc_ids = [d.id for d in docs]
        latest_job_by_doc: dict[uuid.UUID, MedicalAIJob] = {}
        if doc_ids:
            all_jobs = (
                await self.db.execute(
                    select(MedicalAIJob)
                    .options(lazyload("*"))
                    .where(MedicalAIJob.document_id.in_(doc_ids))
                    .order_by(MedicalAIJob.created_at.desc())
                )
            ).scalars().all()
            for j in all_jobs:
                latest_job_by_doc.setdefault(j.document_id, j)

        output = []
        for d in docs:
            latest_job = latest_job_by_doc.get(d.id)
            job_out = None
            if latest_job:
                job_out = MedicalAIJobResponse(
                    id=latest_job.id,
                    document_id=latest_job.document_id,
                    job_type=latest_job.job_type,
                    status=latest_job.status,
                    stage=latest_job.stage,
                    attempts=latest_job.attempts,
                    error_code=latest_job.error_code,
                    created_at=latest_job.created_at,
                    updated_at=latest_job.updated_at,
                )

            is_img = bool(d.mime_type and (d.mime_type.startswith("image/") or d.mime_type == "application/dicom"))
            output.append(
                MedicalDocumentResponse(
                    id=d.id,
                    file_name=d.file_name,
                    document_type=d.document_type,
                    mime_type=d.mime_type,
                    file_size=d.file_size,
                    uploaded_at=d.uploaded_at,
                    status=d.status,
                    is_image=is_img,
                    latest_job=job_out,
                )
            )
        return output

    async def get_document_for_download(self, user: User, document_id: uuid.UUID) -> tuple[MedicalDocument, bytes]:
        """Retrieve decrypted document content enforcing access authorization."""
        document = await self.db.get(MedicalDocument, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical document not found",
            )
        await self._verify_document_access(user, document)

        content = self.vault.retrieve(document.storage_key, document.checksum)

        audit_entry = AuditLog(
            user_id=user.id,
            action="MEDICAL_DOCUMENT_DOWNLOADED",
            entity_type="medical_document",
            entity_id=str(document.id),
        )
        self.db.add(audit_entry)
        await self.db.commit()

        return document, content

    async def get_pending_reviews(self, doctor_user: User) -> list[PendingMedicalReviewResponse]:
        """List studies awaiting practitioner clinical review."""
        if not self._is_doctor(doctor_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only verified medical practitioners may review pending studies",
            )

        stmt = (
            select(MedicalAIResult)
            .where(MedicalAIResult.status == "PENDING_REVIEW")
            .order_by(MedicalAIResult.created_at.desc())
        )
        results = (await self.db.execute(stmt)).scalars().all()
        res_doc_ids = list({r.document_id for r in results if r.document_id})
        docs_by_id: dict[uuid.UUID, MedicalDocument] = {}
        if res_doc_ids:
            doc_rows = (await self.db.execute(select(MedicalDocument).where(MedicalDocument.id.in_(res_doc_ids)))).scalars().all()
            docs_by_id = {doc.id: doc for doc in doc_rows}

        output = []
        for r in results:
            doc = docs_by_id.get(r.document_id)
            if not doc or not await self._can_access_document(doctor_user, doc):
                continue
            output.append(
                PendingMedicalReviewResponse(
                    id=r.id,
                    document_id=r.document_id,
                    file_name=doc.file_name,
                    classification=r.classification,
                    summary=self.vault.decrypt_text(r.summary_encrypted),
                    created_at=r.created_at,
                    status=r.status,
                )
            )
        return output

    async def get_document_result(self, user: User, document_id: uuid.UUID) -> MedicalAIResultResponse:
        """Fetch result for document."""
        document = await self.db.get(MedicalDocument, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical document not found",
            )
        await self._verify_document_access(user, document)

        result = await self.db.scalar(
            select(MedicalAIResult)
            .where(MedicalAIResult.document_id == document_id)
            .order_by(MedicalAIResult.created_at.desc())
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No analysis result has been generated for this document yet",
            )

        return MedicalAIResultResponse(
            id=result.id,
            document_id=result.document_id,
            result_type=result.result_type,
            classification=result.classification,
            summary=self.vault.decrypt_text(result.summary_encrypted),
            status=result.status,
            model_name=result.model_name,
            provenance=result.provenance or {},
            limitations=result.limitations or [],
            clinical_disclaimer=CLINICAL_IMAGING_DISCLAIMER,
        )

    async def get_job(self, user: User, job_id: uuid.UUID) -> MedicalAIJobResponse:
        """Fetch status and details of an async processing job."""
        job = await self.db.get(MedicalAIJob, job_id)
        if job is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Processing job not found",
            )
        if job.requester_id != user.id and not self._is_doctor(user) and not self._is_admin(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view this job",
            )
        return MedicalAIJobResponse(
            id=job.id,
            document_id=job.document_id,
            job_type=job.job_type,
            status=job.status,
            stage=job.stage,
            attempts=job.attempts,
            error_code=job.error_code,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )

    async def retry_job(self, user: User, job_id: uuid.UUID) -> MedicalAIJobResponse:
        """Retry a failed async processing job."""
        job = await self.db.get(MedicalAIJob, job_id)
        if job is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Processing job not found",
            )
        if job.requester_id != user.id and not self._is_doctor(user) and not self._is_admin(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to retry this job",
            )
        job.attempts += 1
        job.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await self.db.commit()
        await self.db.refresh(job)
        return MedicalAIJobResponse(
            id=job.id,
            document_id=job.document_id,
            job_type=job.job_type,
            status=job.status,
            stage=job.stage,
            attempts=job.attempts,
            error_code=job.error_code,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )

    async def queue_document_process(
        self, user: User, document_id: uuid.UUID, idempotency_key: str
    ) -> MedicalAIJobResponse:
        """Queue and execute document text extraction, OCR, and unverified entity extraction."""
        from app.services.document_intelligence import DocumentIntelligenceService

        document = await self.db.get(MedicalDocument, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical document not found",
            )
        await self._verify_document_access(user, document)
        return await DocumentIntelligenceService(self.db).process_document_ocr(
            user=user, document=document, idempotency_key=idempotency_key
        )

    async def get_document_ocr(self, user: User, document_id: uuid.UUID) -> MedicalOCRDataResponse:
        """Retrieve extracted OCR text data and clinician-verification status for entities."""
        from app.services.document_intelligence import DocumentIntelligenceService

        document = await self.db.get(MedicalDocument, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical document not found",
            )
        await self._verify_document_access(user, document)
        return await DocumentIntelligenceService(self.db).get_document_ocr_data(document)

    async def get_document_intelligence(
        self, user: User, document_id: uuid.UUID
    ) -> MedicalReportInsightResponse:
        """Retrieve structured non-diagnostic report insight with clinical disclaimer."""
        document = await self.db.get(MedicalDocument, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical document not found",
            )
        await self._verify_document_access(user, document)
        return MedicalReportInsightResponse(
            document_id=document.id,
            summary="Autonomous clinical diagnosis is disabled. Consult a qualified medical practitioner.",
            risk_level="LOW",
            confidence=0.0,
            signals=[],
            follow_up_questions=["Have you reviewed this scan or report with your treating physician?"],
            disclaimer=CLINICAL_IMAGING_DISCLAIMER,
        )

    async def chat_document(
        self, user: User, document_id: uuid.UUID, question: str
    ) -> MedicalReportChatAnswerResponse:
        """Provide safe, non-diagnostic patient guidance regarding document."""
        document = await self.db.get(MedicalDocument, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical document not found",
            )
        await self._verify_document_access(user, document)
        return MedicalReportChatAnswerResponse(
            answer=(
                "I am an assistive AI tool. I cannot provide automated medical diagnoses or interpret radiological scans "
                "independently. Please consult your physician or radiologist for a clinical evaluation."
            ),
            risk_level="LOW",
            relevant_signals=[],
            disclaimer=CLINICAL_IMAGING_DISCLAIMER,
        )

    async def review_by_result_id(
        self, doctor_user: User, result_id: uuid.UUID, data: MedicalAIReviewInput
    ) -> dict[str, Any]:
        """Record clinician review of an AI result by its result ID."""
        if not self._is_doctor(doctor_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only verified medical practitioners may review and verify medical documents",
            )
        result = await self.db.get(MedicalAIResult, result_id)
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical result not found",
            )
        doc = await self.db.get(MedicalDocument, result.document_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medical document not found",
            )
        await self._verify_document_access(doctor_user, doc)

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        enc_notes = self.vault.encrypt_text(data.notes)
        enc_mods = self.vault.encrypt_text(json.dumps(data.modifications or {}))
        review = await self.db.scalar(
            select(MedicalAIReview).where(MedicalAIReview.result_id == result.id)
        )
        if review is None:
            review = MedicalAIReview(
                result_id=result.id,
                reviewer_user_id=doctor_user.id,
                decision=data.decision,
                notes_encrypted=enc_notes,
                modifications_encrypted=enc_mods,
                reviewed_at=now,
            )
            self.db.add(review)
        else:
            review.decision = data.decision
            review.notes_encrypted = enc_notes
            review.modifications_encrypted = enc_mods
            review.reviewed_at = now

        result.status = "VERIFIED" if data.decision == "ACCEPTED" else "REJECTED"

        study = await self.db.scalar(
            select(MedicalImageStudy).where(MedicalImageStudy.document_id == result.document_id)
        )
        if study:
            study.status = "CLINICIAN_REVIEWED"

        audit_entry = AuditLog(
            user_id=doctor_user.id,
            action="RESULT_REVIEWED",
            entity_type="medical_ai_result",
            entity_id=str(result.id),
            log_metadata={"decision": data.decision},
        )
        self.db.add(audit_entry)
        await self.db.commit()
        await self.db.refresh(review)

        return {"id": str(review.id), "status": study.status if study else "CLINICIAN_REVIEWED"}

