import json
import re
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, Forbidden, NotFound
from app.models.appointment import Appointment, AppointmentStatus
from app.models.base import utcnow
from app.models.medical_ai import (
    MedicalAIEntity,
    MedicalAIJob,
    MedicalAIResult,
    MedicalAIReview,
    MedicalImageStudy,
    MedicalOCRResult,
)
from app.models.production import Consent, MedicalDocument
from app.models.profiles import DoctorProfile, Verification
from app.models.user import Role, User
from app.services.ai_assistant import AI_CONTEXT_CONSENT
from app.services.audit import AuditService
from app.services.medical_vault import EncryptedMedicalVault, validate_document

_DOCTOR_APPOINTMENT_STATUSES = (
    AppointmentStatus.PENDING,
    AppointmentStatus.CONFIRMED,
    AppointmentStatus.CHECKED_IN,
    AppointmentStatus.IN_PROGRESS,
    AppointmentStatus.COMPLETED,
)
class MedicalAIService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def upload(self, user: User, filename: str | None, data: bytes) -> MedicalDocument:
        if user.role is not Role.PATIENT:
            raise Forbidden()
        safe_name, mime_type = validate_document(filename, data)
        import hashlib

        checksum = hashlib.sha256(data).hexdigest()
        duplicate = await self.db.scalar(
            select(MedicalDocument).where(
                MedicalDocument.owner_user_id == user.id,
                MedicalDocument.checksum == checksum,
                MedicalDocument.status == "ACTIVE",
            )
        )
        if duplicate:
            raise AppError("DUPLICATE_DOCUMENT", "This document is already in your vault", 409)

        vault = EncryptedMedicalVault()
        storage_key, checksum = vault.store(data)
        document = MedicalDocument(
            patient_id=None,
            medical_record_id=None,
            document_type="UNCLASSIFIED",
            file_name=safe_name,
            file_url="private-vault",
            mime_type=mime_type,
            file_size=len(data),
            checksum=checksum,
            uploaded_by=user.id,
            uploaded_at=datetime.now(UTC).replace(tzinfo=None),
            owner_user_id=user.id,
            storage_key=storage_key,
            status="ACTIVE",
        )
        try:
            self.db.add(document)
            await self.db.flush()
            if mime_type.startswith("image/"):
                self.db.add(MedicalImageStudy(document_id=document.id))
                await self.db.flush()
            await AuditService(self.db).log(
                user.id,
                "MEDICAL_DOCUMENT_UPLOADED",
                "medical_document",
                str(document.id),
                {"mime_type": mime_type, "file_size": len(data)},
            )
            await self.db.flush()
        except Exception:
            vault.delete(storage_key)
            raise
        return document

    async def list_documents(self, user: User) -> list[MedicalDocument]:
        if user.role is not Role.PATIENT:
            raise Forbidden()
        result = await self.db.scalars(
            select(MedicalDocument)
            .where(
                MedicalDocument.owner_user_id == user.id,
                MedicalDocument.status == "ACTIVE",
            )
            .order_by(MedicalDocument.uploaded_at.desc())
            .limit(200)
        )
        return list(result)

    async def latest_jobs(self, document_ids: list[uuid.UUID]) -> dict[uuid.UUID, MedicalAIJob]:
        if not document_ids:
            return {}
        jobs = await self.db.scalars(
            select(MedicalAIJob)
            .where(MedicalAIJob.document_id.in_(document_ids))
            .order_by(MedicalAIJob.created_at.desc())
        )
        latest: dict[uuid.UUID, MedicalAIJob] = {}
        for job in jobs:
            latest.setdefault(job.document_id, job)
        return latest

    async def create_job(
        self,
        user: User,
        document_id: uuid.UUID,
        job_type: str,
        idempotency_key: str,
    ) -> MedicalAIJob:
        idempotency_key = idempotency_key.strip()
        if not idempotency_key:
            raise AppError("INVALID_IDEMPOTENCY_KEY", "A non-empty idempotency key is required", 422)
        document = await self.document_for_user(user, document_id)
        if user.role is not Role.PATIENT or document.owner_user_id != user.id:
            raise NotFound("Medical document")
        if not await self.has_patient_context_consent(user.id):
            raise AppError(
                "AI_CONTEXT_CONSENT_REQUIRED",
                "Grant AI context consent before requesting document analysis",
                403,
            )
        if job_type == "IMAGE_ANALYSIS" and not (document.mime_type or "").startswith("image/"):
            raise AppError("IMAGE_REQUIRED", "Image analysis requires an image document", 422)
        existing = await self.db.scalar(
            select(MedicalAIJob).where(
                MedicalAIJob.requester_id == user.id,
                MedicalAIJob.idempotency_key == idempotency_key,
            )
        )
        if existing:
            if existing.document_id != document_id or existing.job_type != job_type:
                raise AppError(
                    "IDEMPOTENCY_KEY_REUSED",
                    "This idempotency key was already used for another request",
                    409,
                )
            return existing
        job = MedicalAIJob(
            document_id=document_id,
            requester_id=user.id,
            job_type=job_type,
            status="QUEUED",
            stage="QUEUED",
            idempotency_key=idempotency_key,
            attempts=0,
            max_attempts=3,
        )
        self.db.add(job)
        await self.db.flush()
        if job_type == "IMAGE_ANALYSIS":
            study = await self.db.scalar(
                select(MedicalImageStudy).where(MedicalImageStudy.document_id == document_id)
            )
            if study is None:
                study = MedicalImageStudy(document_id=document_id)
                self.db.add(study)
            study.status = "QUEUED"
        await AuditService(self.db).log(
            user.id,
            "MEDICAL_AI_JOB_QUEUED",
            "medical_ai_job",
            str(job.id),
            {"job_type": job_type},
        )
        return job

    async def retry_job(self, user: User, job_id: uuid.UUID) -> MedicalAIJob:
        job = await self.db.scalar(
            select(MedicalAIJob).where(MedicalAIJob.id == job_id).with_for_update()
        )
        if job is None or job.requester_id != user.id or user.role is not Role.PATIENT:
            raise NotFound("Medical AI job")
        if job.status != "FAILED":
            raise AppError("JOB_NOT_RETRYABLE", "Only failed jobs can be retried", 409)
        if not await self.has_patient_context_consent(user.id):
            raise AppError(
                "AI_CONTEXT_CONSENT_REQUIRED",
                "Grant AI context consent before retrying document analysis",
                403,
            )
        job.status = "QUEUED"
        job.stage = "QUEUED"
        job.attempts = 0
        job.error_code = None
        job.lock_token = None
        job.lease_expires_at = None
        job.completed_at = None
        await AuditService(self.db).log(
            user.id,
            "MEDICAL_AI_JOB_RETRIED",
            "medical_ai_job",
            str(job.id),
            {"job_type": job.job_type},
        )
        return job

    async def document_for_user(self, user: User, document_id: uuid.UUID) -> MedicalDocument:
        document = await self.db.scalar(
            select(MedicalDocument).where(
                MedicalDocument.id == document_id,
                MedicalDocument.status == "ACTIVE",
            )
        )
        if document is None or document.owner_user_id is None:
            raise NotFound("Medical document")
        if document.owner_user_id == user.id:
            return document
        if await self._doctor_can_access(user, document.owner_user_id):
            return document
        raise NotFound("Medical document")

    async def job_for_user(self, user: User, job_id: uuid.UUID) -> MedicalAIJob:
        job = await self.db.get(MedicalAIJob, job_id)
        if job is None:
            raise NotFound("Medical AI job")
        await self.document_for_user(user, job.document_id)
        await AuditService(self.db).log(
            user.id, "MEDICAL_AI_JOB_VIEWED", "medical_ai_job", str(job.id)
        )
        return job

    async def ocr_for_user(self, user: User, document_id: uuid.UUID) -> dict:
        await self.document_for_user(user, document_id)
        result = await self.db.scalar(
            select(MedicalOCRResult)
            .where(MedicalOCRResult.document_id == document_id)
            .order_by(MedicalOCRResult.created_at.desc())
            .limit(1)
        )
        if result is None:
            raise NotFound("OCR result")
        vault = EncryptedMedicalVault()
        entities = await self.db.scalars(
            select(MedicalAIEntity).where(MedicalAIEntity.job_id == result.job_id)
        )
        await AuditService(self.db).log(
            user.id,
            "MEDICAL_DOCUMENT_VIEWED",
            "medical_document",
            str(document_id),
            {"view": "ocr_result"},
        )
        return {
            "extractedText": vault.decrypt_text(result.extracted_text_encrypted),
            "pages": json.loads(vault.decrypt_text(result.pages_encrypted)),
            "language": result.language,
            "engine": result.engine,
            "overallConfidence": result.overall_confidence,
            "warnings": result.warnings,
            "entities": [
                {
                    "id": entity.id,
                    "entityType": entity.entity_type,
                    "value": vault.decrypt_text(entity.value_encrypted),
                    "unit": (
                        vault.decrypt_text(entity.unit_encrypted)
                        if entity.unit_encrypted
                        else None
                    ),
                    "sourcePage": entity.source_page,
                    "confidence": entity.confidence,
                    "sourceExcerpt": vault.decrypt_text(entity.source_excerpt_encrypted),
                    "verificationStatus": entity.verification_status,
                }
                for entity in entities
            ],
        }

    async def result_for_user(self, user: User, document_id: uuid.UUID) -> dict:
        await self.document_for_user(user, document_id)
        result = await self.db.scalar(
            select(MedicalAIResult)
            .where(MedicalAIResult.document_id == document_id)
            .order_by(MedicalAIResult.created_at.desc())
            .limit(1)
        )
        if result is None:
            raise NotFound("Medical AI result")
        await AuditService(self.db).log(
            user.id,
            "MEDICAL_DOCUMENT_VIEWED",
            "medical_document",
            str(document_id),
            {"view": "analysis_result"},
        )
        return {
            "id": result.id,
            "documentId": result.document_id,
            "resultType": result.result_type,
            "classification": result.classification,
            "summary": (
                EncryptedMedicalVault().decrypt_text(result.summary_encrypted)
                if result.summary_encrypted
                else None
            ),
            "status": result.status,
            "modelName": result.model_name,
            "provenance": result.provenance,
            "limitations": result.limitations,
        }

    async def report_intelligence_for_user(self, user: User, document_id: uuid.UUID) -> dict:
        await self.document_for_user(user, document_id)
        ocr = await self.ocr_for_user(user, document_id)
        text = (ocr.get("extractedText") or "").strip()
        signal_map = self._collect_report_signals(text, ocr.get("entities") or [])

        if not signal_map:
            return {
                "documentId": str(document_id),
                "summary": "No numeric clinical values were confidently extracted from this report yet.",
                "riskLevel": "LOW",
                "confidence": 0,
                "signals": [],
                "followUpQuestions": [
                    "Would you like a clinician to review the original report text?",
                    "Would you like to compare this report with a previous result?",
                ],
                "disclaimer": "This local interpretation is not a diagnosis or medical advice.",
            }

        highest = max((signal["severity"] for signal in signal_map), default=0)
        risk_level = "HIGH" if highest >= 3 else "MODERATE" if highest >= 2 else "LOW"
        summary = self._build_report_summary(risk_level, signal_map)
        return {
            "documentId": str(document_id),
            "summary": summary,
            "riskLevel": risk_level,
            "confidence": max(1, min(94, int(round((ocr.get("overallConfidence") or 0.5) * 100)))),
            "signals": signal_map,
            "followUpQuestions": self._follow_up_questions(risk_level),
            "disclaimer": "This report intelligence summary is an evidence-based local interpretation of extracted values and is not a diagnosis, verified laboratory result, or medical advice.",
        }

    async def report_chat_for_user(self, user: User, document_id: uuid.UUID, question: str) -> dict:
        analysis = await self.report_intelligence_for_user(user, document_id)
        query = (question or "").strip().lower()
        if not query:
            answer = analysis["summary"]
        elif any(token in query for token in ("summary", "overview", "what do you see", "what does this show")):
            answer = analysis["summary"]
        elif any(token in query for token in ("risk", "danger", "prediction", "warning", "chance")):
            answer = (
                f"This report is currently rated {analysis['riskLevel']} risk. "
                f"{analysis['summary']} "
                f"The main values to review are {', '.join(signal['label'] for signal in analysis['signals'][:3])}."
            )
        elif any(token in query for token in ("watch", "next", "follow", "priority", "action")):
            watch_list = ", ".join(signal["label"] for signal in analysis["signals"][:3]) or "the reported values"
            answer = (
                f"The main values to watch are {watch_list}. "
                f"{analysis['summary']} "
                f"Review these with a clinician and compare them against the original report."
            )
        else:
            main = ", ".join(signal["label"] for signal in analysis["signals"][:3]) or "no major values"
            answer = (
                f"Based on the extracted report, {analysis['summary']} "
                f"Key values include {main}. "
                f"This is a safety-oriented summary and not a diagnosis."
            )
        return {
            "answer": answer,
            "riskLevel": analysis["riskLevel"],
            "relevantSignals": [signal["label"] for signal in analysis["signals"][:5]],
            "disclaimer": analysis["disclaimer"],
        }

    def _collect_report_signals(self, text: str, entities: list[dict]) -> list[dict]:
        signals: list[dict] = []
        found = set()
        known = [
            ("HbA1c", r"\b(?:hba1c|hb[a1]?c)\b", "%"),
            ("Fasting glucose", r"\b(?:fasting glucose|glucose)\b", "mg/dL"),
            ("Total cholesterol", r"\b(?:total cholesterol|cholesterol)\b", "mg/dL"),
            ("LDL", r"\bldl\b", "mg/dL"),
            ("HDL", r"\bhdl\b", "mg/dL"),
            ("Triglycerides", r"\b(?:triglycerides|tg)\b", "mg/dL"),
            ("Blood pressure", r"\b(?:blood pressure|bp)\b", "mmHg"),
            ("Heart rate", r"\b(?:heart rate|pulse)\b", "bpm"),
        ]

        for label, pattern, unit in known:
            match = re.search(pattern, text, flags=re.IGNORECASE)
            if not match:
                continue
            value_match = re.search(r"(?:(?:=|:|-|\s)\s*)(\d+(?:\.\d+)?)\s*(?:%|mg/dl|mg/dL|mmHg|bpm)?", text[match.end() :], flags=re.IGNORECASE)
            if value_match is None:
                value_match = re.search(r"(\d+(?:\.\d+)?)", text[match.end() :])
            if value_match is None:
                continue
            value = float(value_match.group(1))
            severity = self._severity_for_metric(label, value)
            if label not in found:
                signals.append({
                    "label": label,
                    "value": value,
                    "unit": unit,
                    "severity": severity,
                    "explanation": self._metric_explanation(label, value),
                })
                found.add(label)

        for entity in entities:
            label_text = str(entity.get("entityType", "")).strip()
            if label_text and label_text not in {"LAB_TEST", "LAB_RESULT", "LAB_UNIT", "LAB_REFERENCE_RANGE"}:
                continue
            excerpt = str(entity.get("sourceExcerpt") or "")
            value = str(entity.get("value") or "")
            numeric = self._parse_numeric(value)
            if numeric is None:
                continue
            label = self._infer_metric_label(excerpt, value)
            if not label or label in {entry["label"] for entry in signals}:
                continue
            severity = self._severity_for_metric(label, numeric)
            signals.append({
                "label": label,
                "value": numeric,
                "unit": entity.get("unit") or self._unit_for_metric(label),
                "severity": severity,
                "explanation": self._metric_explanation(label, numeric),
            })

        return sorted(signals, key=lambda item: item["severity"], reverse=True)[:8]

    def _build_report_summary(self, risk_level: str, signals: list[dict]) -> str:
        if not signals:
            return "No clear numeric concerns were extracted from the report."
        highlights = ", ".join(
            f"{signal['label']} {signal['value']}{signal['unit']}" for signal in signals[:3]
        )
        if risk_level == "HIGH":
            return (
                f"This report indicates elevated risk on the extracted values. "
                f"The strongest signals were {highlights}, and they should be reviewed promptly with a clinician."
            )
        if risk_level == "MODERATE":
            return (
                f"This report shows some elevated or borderline findings. "
                f"Key values include {highlights}; these merit clinician review and a comparison with the original document."
            )
        return (
            f"This report appears broadly stable based on the extracted values. "
            f"The main values are {highlights}, with no strong red flags from the local analysis."
        )

    def _follow_up_questions(self, risk_level: str) -> list[str]:
        if risk_level == "HIGH":
            return [
                "Which values should I prioritize for follow-up?",
                "How do these findings compare with my previous report?",
                "Should I prepare questions for my clinician before the next visit?",
            ]
        if risk_level == "MODERATE":
            return [
                "Which metrics look most concerning in this report?",
                "What should I confirm with my clinician before my next review?",
                "Would you like a quick comparison against the last report?",
            ]
        return [
            "Can you summarize the main findings in plain language?",
            "What should I monitor over time in this report?",
            "Would you like a plain-English explanation of the key values?",
        ]

    def _severity_for_metric(self, label: str, value: float) -> int:
        lowered = label.lower()
        if "hba1c" in lowered:
            if value >= 8.0: return 3
            if value >= 6.5: return 2
            return 1
        if "cholesterol" in lowered:
            if value >= 240: return 3
            if value >= 200: return 2
            return 1
        if "ldl" in lowered:
            if value >= 160: return 3
            if value >= 100: return 2
            return 1
        if "hdl" in lowered:
            if value < 40: return 3
            if value < 50: return 2
            return 1
        if "triglycerides" in lowered:
            if value >= 200: return 3
            if value >= 150: return 2
            return 1
        if "glucose" in lowered:
            if value >= 126: return 3
            if value >= 100: return 2
            return 1
        if "blood pressure" in lowered:
            if value >= 140: return 3
            if value >= 120: return 2
            return 1
        if "heart rate" in lowered:
            if value >= 100: return 3
            if value >= 90: return 2
            return 1
        return 1

    def _metric_explanation(self, label: str, value: float) -> str:
        lowered = label.lower()
        if "hba1c" in lowered:
            return "HbA1c reflects average blood sugar over the previous 2–3 months."
        if "cholesterol" in lowered:
            return "Cholesterol is a cardiovascular marker that can indicate future risk when elevated."
        if "ldl" in lowered:
            return "LDL is often described as the 'bad cholesterol' marker in lipid panel interpretation."
        if "hdl" in lowered:
            return "HDL is often called the 'good cholesterol' marker and can offset some cardiovascular risk."
        if "triglycerides" in lowered:
            return "Triglycerides can rise with diet, alcohol, or metabolic stress and are often reviewed alongside HDL and LDL."
        if "glucose" in lowered:
            return "Glucose reflects recent blood sugar and can indicate values requiring clinician review."
        if "blood pressure" in lowered:
            return "Blood pressure is a key cardiovascular risk factor and warrants routine review when elevated."
        if "heart rate" in lowered:
            return "Pulse rate can suggest physiologic stress, illness, or medication effects when elevated."
        return "This value is part of the extracted clinical report and should be interpreted with the original source document."

    def _infer_metric_label(self, excerpt: str, value: str) -> str | None:
        text = (excerpt or "").lower()
        if "hba1c" in text or "hemoglobin a1c" in text:
            return "HbA1c"
        if "ldl" in text:
            return "LDL"
        if "hdl" in text:
            return "HDL"
        if "triglycerides" in text or "tg" in text:
            return "Triglycerides"
        if "cholesterol" in text:
            return "Total cholesterol"
        if "fasting glucose" in text or "glucose" in text:
            return "Fasting glucose"
        if "blood pressure" in text or "bp" in text:
            return "Blood pressure"
        if "heart rate" in text or "pulse" in text:
            return "Heart rate"
        return None

    def _parse_numeric(self, value: str | None) -> float | None:
        if value is None:
            return None
        cleaned = re.sub(r"[^0-9.\-]", "", str(value).strip())
        if not cleaned or cleaned in {"-", "."}:
            return None
        try:
            return float(cleaned)
        except ValueError:
            return None

    def _unit_for_metric(self, label: str) -> str:
        lowered = label.lower()
        if "hba1c" in lowered:
            return "%"
        if "glucose" in lowered or "ldl" in lowered or "hdl" in lowered or "triglycerides" in lowered or "cholesterol" in lowered:
            return "mg/dL"
        if "blood pressure" in lowered:
            return "mmHg"
        if "heart rate" in lowered:
            return "bpm"
        return ""

    async def pending_reviews(self, user: User) -> list[dict]:
        doctor = await self._verified_doctor(user)
        results = await self.db.execute(
            select(MedicalAIResult, MedicalDocument)
            .join(MedicalDocument, MedicalAIResult.document_id == MedicalDocument.id)
            .where(
                MedicalAIResult.status == "PENDING_REVIEW",
                MedicalDocument.status == "ACTIVE",
            )
            .order_by(MedicalAIResult.created_at.asc())
            .limit(100)
        )
        visible = []
        for result, document in results:
            if document.owner_user_id and await self._doctor_can_access(
                user, document.owner_user_id, doctor
            ):
                await AuditService(self.db).log(
                    user.id,
                    "MEDICAL_DOCUMENT_VIEWED",
                    "medical_document",
                    str(document.id),
                    {"view": "review_queue"},
                )
                visible.append(
                    {
                        "id": result.id,
                        "documentId": document.id,
                        "fileName": document.file_name,
                        "classification": result.classification,
                        "summary": (
                            EncryptedMedicalVault().decrypt_text(result.summary_encrypted)
                            if result.summary_encrypted
                            else None
                        ),
                        "createdAt": result.created_at,
                        "status": result.status,
                    }
                )
        return visible

    async def review_result(
        self,
        user: User,
        result_id: uuid.UUID,
        decision: str,
        notes: str | None,
        modifications: dict,
    ) -> MedicalAIResult:
        result = await self.db.scalar(
            select(MedicalAIResult).where(MedicalAIResult.id == result_id).with_for_update()
        )
        if result is None:
            raise NotFound("Medical AI result")
        document = await self.document_for_user(user, result.document_id)
        if user.role is not Role.DOCTOR or not await self._doctor_can_access(
            user, document.owner_user_id
        ):
            raise NotFound("Medical AI result")
        if result.status != "PENDING_REVIEW":
            raise AppError("RESULT_ALREADY_REVIEWED", "This result has already been reviewed", 409)
        review = MedicalAIReview(
            result_id=result.id,
            reviewer_user_id=user.id,
            decision=decision,
            notes_encrypted=(
                EncryptedMedicalVault().encrypt_text(notes) if notes is not None else None
            ),
            modifications_encrypted=EncryptedMedicalVault().encrypt_text(
                json.dumps(modifications, separators=(",", ":"), ensure_ascii=True)
            ),
            reviewed_at=utcnow(),
        )
        self.db.add(review)
        result.status = decision
        entities = await self.db.scalars(
            select(MedicalAIEntity).where(MedicalAIEntity.job_id == result.job_id)
        )
        entity_status = {"ACCEPTED": "VERIFIED", "REJECTED": "REJECTED", "MODIFIED": "MODIFIED"}[
            decision
        ]
        for entity in entities:
            entity.verification_status = entity_status
            entity.verified_by_user_id = user.id
            entity.verified_at = utcnow()
        await AuditService(self.db).log(
            user.id,
            "MEDICAL_AI_RESULT_REVIEWED",
            "medical_ai_result",
            str(result.id),
            {"decision": decision},
        )
        return result

    async def has_patient_context_consent(self, user_id: uuid.UUID) -> bool:
        consent = await self.db.scalar(
            select(Consent)
            .where(Consent.user_id == user_id, Consent.consent_type == AI_CONTEXT_CONSENT)
            .order_by(Consent.updated_at.desc())
            .limit(1)
        )
        return bool(consent and consent.granted and consent.revoked_at is None)

    async def _doctor_can_access(
        self,
        doctor_user: User,
        patient_user_id: uuid.UUID,
        doctor: DoctorProfile | None = None,
    ) -> bool:
        if doctor_user.role is not Role.DOCTOR:
            return False
        doctor = doctor or await self._verified_doctor(doctor_user, optional=True)
        if doctor is None:
            return False
        appointment = await self.db.scalar(
            select(Appointment.id)
            .where(
                Appointment.patient_user_id == patient_user_id,
                Appointment.doctor_id == doctor.id,
                Appointment.status.in_(_DOCTOR_APPOINTMENT_STATUSES),
            )
            .limit(1)
        )
        return bool(appointment and await self.has_patient_context_consent(patient_user_id))

    async def _verified_doctor(
        self, user: User, optional: bool = False
    ) -> DoctorProfile | None:
        if user.role is not Role.DOCTOR:
            if optional:
                return None
            raise Forbidden()
        doctor = await self.db.scalar(
            select(DoctorProfile).where(
                DoctorProfile.user_id == user.id,
                DoctorProfile.verification == Verification.VERIFIED,
            )
        )
        if doctor is None and not optional:
            raise Forbidden("A verified doctor profile is required")
        return doctor
