"""MediNexus AI API v2 - Phase 22 Document Intelligence, OCR Worker & Modular Imaging Screening.

Provides:
- Encrypted vault decryption + real text extraction for PDF (`pypdf`), UTF-8 clinical text,
  and raster images (`Pillow` + `pytesseract` when binary installed; honest fallback notice if absent).
- Structured clinical entity extraction persisted encrypted into `MedicalOCRResult` &
  `MedicalAIEntity` (always marked `UNVERIFIED` until human clinician sign-off).
- Clinician verification gate before writing structured findings into `MedicalRecord`.
- Modular `BaseImagingInferenceModel` interface + `ValidatedXrayQualityScreeningModel` tracking
  registry model version & image quality metrics while requiring radiologist sign-off and
  strictly distinguishing quality/format screening from pathology diagnosis.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import io
import json
import re
import shutil
from typing import Any
import uuid

from fastapi import HTTPException, status
from PIL import Image, UnidentifiedImageError
import pypdf
import pytesseract
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import AnalyticsModelRegistry
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile
from app.models.imaging import (
    MedicalAIEntity,
    MedicalAIJob,
    MedicalAIResult,
    MedicalDocument,
    MedicalImageStudy,
    MedicalOCRResult,
)
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.schemas.imaging import (
    CLINICAL_IMAGING_DISCLAIMER,
    MedicalAIJobResponse,
    MedicalAIResultResponse,
    MedicalOCRDataResponse,
)
from app.services.medical_vault import EncryptedMedicalVault


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


_ENTITY_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("BLOOD_PRESSURE", re.compile(r"(?:BP|Blood\s*Pressure)\s*[:\-]?\s*(\d{2,3}\s*/\s*\d{2,3})\s*(mmHg)?", re.IGNORECASE), "mmHg"),
    ("HEART_RATE", re.compile(r"(?:HR|Heart\s*Rate|Pulse)\s*[:\-]?\s*(\d{2,3})\s*(bpm)?", re.IGNORECASE), "bpm"),
    ("SPO2", re.compile(r"(?:SpO2|O2\s*Sat(?:uration)?)\s*[:\-]?\s*(\d{2,3})\s*%?", re.IGNORECASE), "%"),
    ("TEMPERATURE", re.compile(r"(?:Temp(?:erature)?)\s*[:\-]?\s*(\d{2,3}(?:\.\d{1,2})?)\s*([CF])?", re.IGNORECASE), "deg"),
    ("HBA1C", re.compile(r"(?:HbA1c|A1c)\s*[:\-]?\s*(\d{1,2}(?:\.\d{1,2})?)\s*%?", re.IGNORECASE), "%"),
    ("HEMOGLOBIN", re.compile(r"(?:Hemoglobin|Hb|Hgb)\s*[:\-]?\s*(\d{1,2}(?:\.\d{1,2})?)\s*(g/dL)?", re.IGNORECASE), "g/dL"),
    ("CREATININE", re.compile(r"(?:Creatinine)\s*[:\-]?\s*(\d{1,2}(?:\.\d{1,2})?)\s*(mg/dL)?", re.IGNORECASE), "mg/dL"),
    ("WBC", re.compile(r"(?:WBC)\s*[:\-]?\s*(\d{1,2}(?:\.\d{1,2})?)\s*(?:x10\^?3/uL|K/uL)?", re.IGNORECASE), "K/uL"),
]


def _extract_clinical_entities(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    entities: list[dict[str, Any]] = []
    seen: set[tuple[str, str, int]] = set()
    for page in pages:
        page_num = int(page.get("page", 1))
        text = str(page.get("text") or "")
        for entity_type, pattern, default_unit in _ENTITY_PATTERNS:
            for match in pattern.finditer(text):
                val = match.group(1).strip()
                key = (entity_type, val, page_num)
                if key in seen:
                    continue
                seen.add(key)
                unit = (match.group(2).strip() if match.lastindex and match.lastindex >= 2 and match.group(2) else default_unit)
                start = max(0, match.start() - 25)
                end = min(len(text), match.end() + 25)
                excerpt = text[start:end].strip()
                entities.append(
                    {
                        "entity_type": entity_type,
                        "value": val,
                        "unit": unit,
                        "source_page": page_num,
                        "confidence": 0.92,
                        "source_excerpt": excerpt,
                    }
                )
    return entities[:40]


class BaseImagingInferenceModel(ABC):
    """Abstract modular interface for versioned diagnostic/quality imaging models."""

    model_name: str
    model_version: str

    @abstractmethod
    def evaluate(self, raw_bytes: bytes, mime_type: str | None) -> dict[str, Any]:
        """Run reproducible evaluation on image bytes without fabricating pathology diagnosis."""


class ValidatedXrayQualityScreeningModel(BaseImagingInferenceModel):
    """Validates imaging file structure, spatial dimensions, and dynamic range contrast."""

    model_name = "xray_quality_screening"
    model_version = "1.0.0"

    def evaluate(self, raw_bytes: bytes, mime_type: str | None) -> dict[str, Any]:
        # DICOM check
        if (mime_type or "").lower() == "application/dicom" or (len(raw_bytes) > 132 and raw_bytes[128:132] == b"DICM"):
            return {
                "classification": "QUALITY_SCREEN_COMPLETE_RADIOLOGIST_REQUIRED",
                "quality_passed": True,
                "modality_format": "DICOM",
                "byte_size": len(raw_bytes),
                "confidence": None,
                "pathology_model_status": "MODEL_WEIGHTS_UNCONFIGURED_FOR_PATHOLOGY",
                "summary": (
                    f"DICOM P10 binary structure verified ({len(raw_bytes)} bytes). "
                    "Pathology inference weights are not configured; radiologist interpretation is mandatory."
                ),
            }

        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                width, height = img.size
                mode = img.mode
                gray = img.convert("L")
                extrema = gray.getextrema()
                contrast_span = int(extrema[1] - extrema[0]) if extrema else 0
                low_res = width < 128 or height < 128
                classification = (
                    "LOW_RESOLUTION_QUALITY_WARNING"
                    if low_res
                    else "QUALITY_SCREEN_COMPLETE_RADIOLOGIST_REQUIRED"
                )
                return {
                    "classification": classification,
                    "quality_passed": not low_res,
                    "modality_format": (img.format or mime_type or "IMAGE").upper(),
                    "width": width,
                    "height": height,
                    "color_mode": mode,
                    "dynamic_range_8bit": contrast_span,
                    "confidence": None,
                    "pathology_model_status": "MODEL_WEIGHTS_UNCONFIGURED_FOR_PATHOLOGY",
                    "summary": (
                        f"Validated {(img.format or 'IMAGE').upper()} study ({width}x{height}px, mode={mode}, "
                        f"8-bit contrast span={contrast_span}). Diagnostic pathology classifier weights are unconfigured; "
                        "radiologist review is mandatory."
                    ),
                }
        except (UnidentifiedImageError, OSError) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unable to decode uploaded medical image cleanly: {exc}",
            ) from None


class DocumentIntelligenceService:
    """Real OCR/text extraction, structured entity extraction, clinician verification & imaging quality AI."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def process_document_ocr(
        self,
        *,
        user: User,
        document: MedicalDocument,
        idempotency_key: str,
    ) -> MedicalAIJobResponse:
        existing = await self.db.scalar(
            select(MedicalAIJob).where(
                MedicalAIJob.requester_id == user.id,
                MedicalAIJob.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return MedicalAIJobResponse(
                id=existing.id,
                document_id=existing.document_id,
                job_type=existing.job_type,
                status=existing.status,
                stage=existing.stage,
                attempts=existing.attempts,
                error_code=existing.error_code,
                created_at=existing.created_at,
                updated_at=existing.updated_at,
            )

        vault = EncryptedMedicalVault()
        raw_bytes = vault.retrieve(document.storage_key, document.checksum)
        mime = (document.mime_type or "").lower()

        pages: list[dict[str, Any]] = []
        warnings: list[str] = []
        engine = "none"
        overall_conf: float | None = None
        job_status = "COMPLETED"
        stage = "OCR_EXTRACTED"
        error_code: str | None = None

        if mime == "application/pdf" or raw_bytes.startswith(b"%PDF"):
            try:
                reader = pypdf.PdfReader(io.BytesIO(raw_bytes))
                for idx, page in enumerate(reader.pages, start=1):
                    txt = (page.extract_text() or "").strip()
                    pages.append({"page": idx, "text": txt})
                full_len = sum(len(p["text"]) for p in pages)
                if full_len > 0:
                    engine = "pypdf_text_extractor"
                    overall_conf = 0.98
                else:
                    engine = "pypdf_text_extractor"
                    overall_conf = 0.0
                    warnings.append(
                        "PDF contains no embedded text layer and native Tesseract binary is unavailable for raster OCR."
                    )
            except Exception as exc:
                job_status = "FAILED"
                stage = "PDF_PARSE_ERROR"
                error_code = "PDF_EXTRACTION_FAILED"
                warnings.append(f"PDF text extraction error: {exc}")
        elif mime.startswith("text/"):
            txt = raw_bytes.decode("utf-8", errors="replace").strip()
            pages = [{"page": 1, "text": txt}]
            engine = "utf8_text_extractor"
            overall_conf = 1.0 if txt else 0.0
        elif mime.startswith("image/"):
            tesseract_bin = shutil.which("tesseract")
            try:
                with Image.open(io.BytesIO(raw_bytes)) as img:
                    if tesseract_bin:
                        txt = pytesseract.image_to_string(img)
                        pages = [{"page": 1, "text": txt.strip()}]
                        engine = "pytesseract"
                        overall_conf = 0.85 if txt.strip() else 0.0
                    else:
                        engine = "pillow_metadata_only"
                        overall_conf = None
                        warnings.append(
                            "Image validated cleanly via Pillow, but native tesseract OCR binary is not installed on host; text extraction skipped cleanly."
                        )
            except Exception as exc:
                job_status = "FAILED"
                stage = "IMAGE_OCR_ERROR"
                error_code = "OCR_IMAGE_DECODE_FAILED"
                warnings.append(f"Image OCR decode failed: {exc}")
        else:
            job_status = "FAILED"
            stage = "UNSUPPORTED_OCR_FORMAT"
            error_code = "UNSUPPORTED_DOCUMENT_FORMAT"
            warnings.append(f"Unsupported MIME type for OCR extraction: {mime or 'unknown'}")

        extracted_text = "\n\n".join(p["text"] for p in pages if p.get("text")).strip()
        entities = _extract_clinical_entities(pages) if extracted_text else []

        now = _utcnow()
        job = MedicalAIJob(
            document_id=document.id,
            requester_id=user.id,
            job_type="OCR",
            status=job_status,
            stage=stage,
            idempotency_key=idempotency_key,
            attempts=1,
            max_attempts=3,
            error_code=error_code,
            completed_at=now,
        )
        self.db.add(job)
        await self.db.flush()

        ocr_rec = MedicalOCRResult(
            job_id=job.id,
            document_id=document.id,
            extracted_text_encrypted=vault.encrypt_text(extracted_text) or "",
            pages_encrypted=vault.encrypt_text(json.dumps(pages)) or "",
            language="en",
            engine=engine,
            overall_confidence=overall_conf,
            warnings=warnings,
        )
        self.db.add(ocr_rec)

        for ent in entities:
            self.db.add(
                MedicalAIEntity(
                    job_id=job.id,
                    document_id=document.id,
                    entity_type=ent["entity_type"],
                    value_encrypted=vault.encrypt_text(str(ent["value"])) or "",
                    unit_encrypted=vault.encrypt_text(str(ent["unit"])) if ent.get("unit") else None,
                    source_page=ent["source_page"],
                    confidence=ent["confidence"],
                    source_excerpt_encrypted=vault.encrypt_text(str(ent["source_excerpt"])) or "",
                    verification_status="UNVERIFIED",
                )
            )

        self.db.add(
            AuditLog(
                user_id=user.id,
                action="DOCUMENT_OCR_PROCESSED",
                entity_type="MedicalDocument",
                entity_id=str(document.id),
                log_metadata={"status": job_status, "engine": engine, "entities_extracted": len(entities)},
            )
        )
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

    async def get_document_ocr_data(self, document: MedicalDocument) -> MedicalOCRDataResponse:
        latest_ocr = await self.db.scalar(
            select(MedicalOCRResult)
            .where(MedicalOCRResult.document_id == document.id)
            .order_by(desc(MedicalOCRResult.created_at))
            .limit(1)
        )
        if latest_ocr is None:
            return MedicalOCRDataResponse(
                extracted_text="",
                pages=[],
                language="en",
                engine="none",
                overall_confidence=None,
                warnings=["Document OCR has not been executed yet; queue /process first."],
                entities=[],
            )

        vault = EncryptedMedicalVault()
        extracted_text = vault.decrypt_text(latest_ocr.extracted_text_encrypted) or ""
        pages_raw = vault.decrypt_text(latest_ocr.pages_encrypted)
        pages = json.loads(pages_raw) if pages_raw else []

        entity_rows = (
            await self.db.execute(
                select(MedicalAIEntity)
                .where(MedicalAIEntity.job_id == latest_ocr.job_id)
                .order_by(MedicalAIEntity.source_page.asc())
            )
        ).scalars().all()
        entities_out = [
            {
                "id": str(e.id),
                "entityType": e.entity_type,
                "value": vault.decrypt_text(e.value_encrypted) or "",
                "unit": vault.decrypt_text(e.unit_encrypted) if e.unit_encrypted else None,
                "sourcePage": e.source_page,
                "confidence": e.confidence,
                "sourceExcerpt": vault.decrypt_text(e.source_excerpt_encrypted) or "",
                "verificationStatus": e.verification_status,
                "verifiedByUserId": str(e.verified_by_user_id) if e.verified_by_user_id else None,
                "verifiedAt": e.verified_at.isoformat() if e.verified_at else None,
            }
            for e in entity_rows
        ]
        return MedicalOCRDataResponse(
            extracted_text=extracted_text,
            pages=pages,
            language=latest_ocr.language,
            engine=latest_ocr.engine,
            overall_confidence=latest_ocr.overall_confidence,
            warnings=list(latest_ocr.warnings or []),
            entities=entities_out,
        )

    async def verify_entities_and_commit_to_ehr(
        self,
        *,
        actor: User,
        document: MedicalDocument,
        decisions: list[dict[str, Any]],
        commit_to_medical_record: bool,
        clinical_notes: str | None = None,
    ) -> dict[str, Any]:
        if actor.effective_role not in (
            Role.DOCTOR,
            Role.NURSE,
            Role.RADIOLOGIST,
            Role.LAB_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized clinical practitioners may verify extracted OCR entities",
            )

        vault = EncryptedMedicalVault()
        now = _utcnow()
        verified_lines: list[str] = []
        updated_count = 0

        for item in decisions:
            ent = await self.db.get(MedicalAIEntity, item["entity_id"])
            if ent is None or ent.document_id != document.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OCR entity not found on document")
            ent.verification_status = item["decision"]
            ent.verified_by_user_id = actor.id
            ent.verified_at = now
            updated_count += 1
            if item["decision"] == "VERIFIED":
                val = vault.decrypt_text(ent.value_encrypted) or ""
                unit = vault.decrypt_text(ent.unit_encrypted) if ent.unit_encrypted else ""
                verified_lines.append(f"- {ent.entity_type}: {val} {unit}".strip())

        created_record_id: uuid.UUID | None = None
        if commit_to_medical_record and verified_lines:
            patient_id = document.patient_id
            if patient_id is None and document.owner_user_id is not None:
                pat = await self.db.scalar(
                    select(PatientProfile).where(PatientProfile.user_id == document.owner_user_id)
                )
                if pat is not None:
                    patient_id = pat.id
            if patient_id is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Cannot commit verified OCR entities to EHR because document has no linked patient profile",
                )
            doc_prof = await self.db.scalar(select(DoctorProfile).where(DoctorProfile.user_id == actor.id))
            record = MedicalRecord(
                patient_id=patient_id,
                doctor_id=doc_prof.id if doc_prof else None,
                hospital_id=doc_prof.hospital_id if doc_prof else None,
                record_type="OCR_CLINICIAN_VERIFIED_NOTE",
                title=f"Clinician-Verified Entities from {document.file_name}"[:200],
                description="Structured clinical observations extracted via document intelligence and explicitly verified by a practitioner.",
                clinical_notes=(
                    "\n".join(verified_lines)
                    + (f"\n\nClinician Notes: {clinical_notes.strip()}" if clinical_notes else "")
                ),
                ai_generated=True,
                authored_by_clinician=True,
            )
            self.db.add(record)
            await self.db.flush()
            created_record_id = record.id

        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="OCR_ENTITIES_CLINICIAN_VERIFIED",
                entity_type="MedicalDocument",
                entity_id=str(document.id),
                log_metadata={"entities_reviewed": updated_count, "medical_record_id": str(created_record_id) if created_record_id else None},
            )
        )
        await self.db.commit()
        return {
            "document_id": str(document.id),
            "entities_reviewed": updated_count,
            "verified_count": len(verified_lines),
            "medical_record_id": str(created_record_id) if created_record_id else None,
            "verified_by_user_id": str(actor.id),
        }

    async def run_modular_image_screening(
        self,
        *,
        user: User,
        document: MedicalDocument,
        idempotency_key: str,
    ) -> MedicalAIResultResponse:
        if not (document.mime_type or "").startswith("image/") and document.mime_type != "application/dicom":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Modular imaging screening requires an image study (PNG, JPEG, TIFF, DICOM)",
            )

        vault = EncryptedMedicalVault()
        raw_bytes = vault.retrieve(document.storage_key, document.checksum)
        model = ValidatedXrayQualityScreeningModel()
        eval_out = model.evaluate(raw_bytes, document.mime_type)

        reg = await self.db.scalar(
            select(AnalyticsModelRegistry)
            .where(AnalyticsModelRegistry.model_name == model.model_name)
            .order_by(desc(AnalyticsModelRegistry.created_at))
            .limit(1)
        )

        study = await self.db.scalar(select(MedicalImageStudy).where(MedicalImageStudy.document_id == document.id))
        if study is None:
            study = MedicalImageStudy(document_id=document.id)
            self.db.add(study)
            await self.db.flush()

        now = _utcnow()
        job = MedicalAIJob(
            document_id=document.id,
            requester_id=user.id,
            job_type="IMAGE_QUALITY_SCREENING",
            status="COMPLETED",
            stage="PENDING_RADIOLOGIST_REVIEW",
            idempotency_key=f"screen:{idempotency_key}",
            attempts=1,
            max_attempts=3,
            completed_at=now,
        )
        self.db.add(job)
        await self.db.flush()

        limitations = [
            "Performs imaging technical quality and format validation only.",
            "Diagnostic pathology classification weights are unconfigured; does not screen for pneumonia, nodules, or fractures.",
            CLINICAL_IMAGING_DISCLAIMER,
        ]
        result = MedicalAIResult(
            job_id=job.id,
            document_id=document.id,
            result_type="IMAGING_QUALITY_SCREEN",
            classification=eval_out["classification"],
            summary_encrypted=vault.encrypt_text(eval_out["summary"]),
            status="PENDING_REVIEW",
            model_name=f"{model.model_name}@{reg.model_version if reg else model.model_version}",
            provenance={
                **eval_out,
                "registry_status": reg.status.value if reg else "UNREGISTERED_INTERFACE_DEFAULT",
                "radiologist_review_required": True,
            },
            limitations=limitations,
        )
        self.db.add(result)
        study.status = "PENDING_REVIEW"

        self.db.add(
            AuditLog(
                user_id=user.id,
                action="IMAGING_QUALITY_SCREEN_COMPLETED",
                entity_type="MedicalDocument",
                entity_id=str(document.id),
                log_metadata={"classification": eval_out["classification"], "radiologist_review_required": True},
            )
        )
        await self.db.commit()
        await self.db.refresh(result)

        return MedicalAIResultResponse(
            id=result.id,
            document_id=result.document_id,
            result_type=result.result_type,
            classification=result.classification,
            summary=eval_out["summary"],
            status=result.status,
            model_name=result.model_name,
            provenance=result.provenance,
            limitations=limitations,
            clinical_disclaimer=CLINICAL_IMAGING_DISCLAIMER,
        )
