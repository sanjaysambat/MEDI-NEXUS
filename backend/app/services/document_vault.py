import base64
import binascii
import hashlib
import hmac
import json
import uuid
from datetime import datetime, timezone
from typing import Sequence

from cryptography.exceptions import InvalidTag
from cryptography.fernet import InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import AppError, Forbidden, NotFound
from app.models.audit import AuditLog
from app.models.clinical import (
    Consent,
    LaboratoryRecord,
    LabOrder,
    LabResult,
    LabTest,
    MedicalRecord,
    MedicalReport,
    Medicine,
    Prescription,
    PrescriptionItem,
)
from app.models.medical_ai import MedicalDocument
from app.models.profiles import DoctorProfile, PatientProfile
from app.models.user import Role, User
from app.services.audit import AuditService
from app.services.clinical import BaseClinicalService
from app.services.medical_vault import EncryptedMedicalVault, validate_document
from app.services.pdf_generator import render_lab_report_pdf, render_prescription_pdf

_ALLOWED_DOC_CATEGORIES = {
    "LAB_REPORT",
    "PRESCRIPTION",
    "MEDICAL_RECORD",
    "DISCHARGE_SUMMARY",
    "CLINICAL_DOCUMENT",
    "DIAGNOSIS",
    "UNCLASSIFIED",
}

_SCHEME_NOTICE = (
    "Verified via AES-256-GCM storage authentication, SHA-256 file digest, and "
    "server-side HMAC-SHA256 tamper-evidence seal. This is NOT a legally binding "
    "X.509/PKI certificate digital signature."
)


def _derive_hmac_signing_key() -> bytes:
    """Derives an isolated HMAC signing key outside DB and source code."""
    s = get_settings()
    raw: bytes | None = None
    if s.medical_document_encryption_key:
        key_str = s.medical_document_encryption_key.strip()
        try:
            raw = base64.urlsafe_b64decode(key_str.encode("ascii"))
        except (ValueError, binascii.Error, UnicodeEncodeError):
            if len(key_str) == 64:
                try:
                    raw = bytes.fromhex(key_str)
                except ValueError:
                    raw = None
    if not raw:
        raw = s.jwt_secret.encode("utf-8")
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"medinexus-report-seal-salt-v1",
        info=b"medinexus-hmac-sha256-seal-v1",
    ).derive(raw)


def _canonical_sha256(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _scope_for_document_type(doc_type: str | None) -> str:
    dt = (doc_type or "CLINICAL_DOCUMENT").upper()
    if dt in ("LAB_REPORT", "LAB"):
        return "LAB_REPORT"
    if dt in ("PRESCRIPTION", "MEDICATION"):
        return "PRESCRIPTION"
    if dt == "DIAGNOSIS":
        return "DIAGNOSIS"
    return "MEDICAL_RECORD"


def _doc_types_for_scopes(scopes: set[str]) -> set[str]:
    allowed: set[str] = set()
    if "ALL" in scopes:
        return set(_ALLOWED_DOC_CATEGORIES)
    for sc in scopes:
        if sc in ("LAB_REPORT", "LAB"):
            allowed.add("LAB_REPORT")
        elif sc in ("PRESCRIPTION", "MEDICATION"):
            allowed.add("PRESCRIPTION")
        elif sc in ("MEDICAL_RECORD", "CLINICAL"):
            allowed.update(
                ("MEDICAL_RECORD", "DISCHARGE_SUMMARY", "CLINICAL_DOCUMENT", "CLINICAL", "UNCLASSIFIED")
            )
        elif sc == "DIAGNOSIS":
            allowed.add("DIAGNOSIS")
    return allowed


def _parse_report_provenance(report_text: str | None) -> dict | None:
    if not report_text:
        return None
    idx = report_text.find("{")
    if idx == -1:
        return None
    try:
        data = json.loads(report_text[idx:])
        return data if isinstance(data, dict) else None
    except Exception:
        return None


class DocumentVaultService(BaseClinicalService):
    """
    Phase 6 Step 4: Consent-aware Encrypted Medical Document Vault & Signed PDF Interoperability.
    Reuses MedicalDocument, MedicalReport, MedicalRecord, EncryptedMedicalVault (AES-256-GCM),
    BaseClinicalService consent checks, and AuditService.
    """

    async def _log_denial_isolated(
        self,
        user_id: uuid.UUID,
        action: str,
        entity_id: str | None,
        metadata: dict,
    ) -> None:
        """Persists a security denial audit event in an isolated session before raising 403."""
        try:
            async with SessionLocal() as audit_db:
                entry = AuditLog(
                    user_id=user_id,
                    action=action,
                    entity_type="medical_document",
                    entity_id=entity_id,
                    log_metadata=metadata,
                )
                audit_db.add(entry)
                await audit_db.commit()
        except Exception:
            pass

    async def _resolve_patient_id_for_document(self, doc: MedicalDocument) -> uuid.UUID | None:
        if doc.patient_id:
            return doc.patient_id
        if doc.owner_user_id:
            p = await self.db.scalar(
                select(PatientProfile.id).where(PatientProfile.user_id == doc.owner_user_id)
            )
            return p
        return None

    async def _authorize_document_access(
        self,
        user: User,
        doc: MedicalDocument,
        *,
        for_download: bool = False,
    ) -> tuple[uuid.UUID | None, str]:
        """
        Centralized RBAC + ownership + relationship + scope-matched consent authorization.
        Returns (patient_profile_id, access_reason).
        """
        patient_id = await self._resolve_patient_id_for_document(doc)
        req_scope = _scope_for_document_type(doc.document_type)

        if user.role == Role.PATIENT:
            patient = await self.get_patient_profile(user.id)
            if doc.owner_user_id != user.id and doc.patient_id != patient.id:
                await self._log_denial_isolated(
                    user.id,
                    "DOCUMENT_ACCESS_DENIED",
                    str(doc.id),
                    {"reason": "CROSS_PATIENT_IDOR", "role": user.role.value},
                )
                raise Forbidden("Access denied: You do not own this medical document")
            return patient.id, "PATIENT_OWNER"

        if user.role == Role.DOCTOR:
            if not patient_id:
                raise Forbidden("Access denied: Document has no linked patient profile")
            doctor_profile = await self.get_doctor_profile(user.id)
            allowed, reason = await self.check_doctor_patient_access(
                doctor_profile.id, patient_id, req_scope
            )
            if not allowed:
                # Check if a previously granted consent was revoked or expired for precise denial auditing
                patient_user_id = doc.owner_user_id
                if not patient_user_id:
                    patient_user_id = await self.db.scalar(
                        select(PatientProfile.user_id).where(PatientProfile.id == patient_id)
                    )
                denial_action = "DOCUMENT_ACCESS_DENIED"
                denial_reason = "NO_RELATIONSHIP_OR_CONSENT"
                if patient_user_id:
                    prior_c = await self.db.scalar(
                        select(Consent)
                        .where(
                            Consent.user_id == patient_user_id,
                            or_(
                                Consent.source == f"doctor:{doctor_profile.id}",
                                Consent.source == str(doctor_profile.id),
                            ),
                        )
                        .order_by(desc(Consent.updated_at))
                        .limit(1)
                    )
                    if prior_c:
                        if prior_c.revoked_at is not None or not prior_c.granted:
                            denial_action = "CONSENT_REVOKED_ACCESS_DENIED"
                            denial_reason = "CONSENT_REVOKED"
                        else:
                            denial_action = "CONSENT_EXPIRED_OR_SCOPE_DENIED"
                            denial_reason = "CONSENT_EXPIRED_OR_OUT_OF_SCOPE"
                await self._log_denial_isolated(
                    user.id,
                    denial_action,
                    str(doc.id),
                    {
                        "patient_id": str(patient_id),
                        "required_scope": req_scope,
                        "reason": denial_reason,
                    },
                )
                raise Forbidden("Access denied. The patient's consent is missing, expired, or revoked.")

            if reason == "CONSENT_GRANTED":
                await AuditService(self.db).log(
                    user_id=user.id,
                    action="CONSENT_ACCESSED",
                    entity_type="medical_document",
                    entity_id=str(doc.id),
                    metadata={
                        "patient_id": str(patient_id),
                        "scope": req_scope,
                        "operation": "download" if for_download else "read",
                    },
                )
            return patient_id, reason

        if user.role in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            return patient_id, f"ADMIN_{user.role.value}"

        if user.role == Role.LAB_ADMIN:
            if req_scope != "LAB_REPORT":
                await self._log_denial_isolated(
                    user.id,
                    "DOCUMENT_ACCESS_DENIED",
                    str(doc.id),
                    {"reason": "ROLE_SCOPE_MISMATCH", "role": user.role.value, "scope": req_scope},
                )
                raise Forbidden("Laboratory administrators can only access laboratory report documents")
            return patient_id, "LAB_ADMIN"

        if user.role == Role.PHARMACY_ADMIN:
            if req_scope != "PRESCRIPTION":
                await self._log_denial_isolated(
                    user.id,
                    "DOCUMENT_ACCESS_DENIED",
                    str(doc.id),
                    {"reason": "ROLE_SCOPE_MISMATCH", "role": user.role.value, "scope": req_scope},
                )
                raise Forbidden("Pharmacy administrators can only access prescription documents")
            return patient_id, "PHARMACY_ADMIN"

        raise Forbidden("Unauthorized role for medical documents")

    async def _format_document(self, doc: MedicalDocument) -> dict:
        report = await self.db.scalar(
            select(MedicalReport).where(MedicalReport.document_id == doc.id).limit(1)
        )
        provenance = _parse_report_provenance(report.report_text) if report else None
        return {
            "id": doc.id,
            "patientId": doc.patient_id,
            "medicalRecordId": doc.medical_record_id,
            "documentType": doc.document_type,
            "fileName": doc.file_name,
            "mimeType": doc.mime_type,
            "fileSize": doc.file_size,
            "checksum": doc.checksum,
            "uploadedBy": doc.uploaded_by,
            "uploadedAt": doc.uploaded_at,
            "status": doc.status,
            "reportId": report.id if report else None,
            "reportType": report.report_type if report else None,
            "signatureScheme": (
                provenance.get("signature_scheme")
                if provenance
                else "AES-256-GCM+SHA256"
            ),
            "pkiDigitalSignatureAvailable": False,
            "integritySealPresent": bool(provenance and provenance.get("hmac_seal")),
            "createdAt": doc.created_at,
        }

    async def upload_document(
        self,
        user: User,
        *,
        filename: str | None,
        data: bytes,
        document_type: str = "CLINICAL_DOCUMENT",
        patient_id: uuid.UUID | None = None,
        medical_record_id: uuid.UUID | None = None,
    ) -> dict:
        norm_type = (document_type or "CLINICAL_DOCUMENT").strip().upper()
        if norm_type not in _ALLOWED_DOC_CATEGORIES:
            raise AppError(
                "INVALID_DOCUMENT_CATEGORY",
                f"Unsupported document category '{document_type}'",
                422,
            )

        target_patient: PatientProfile | None = None
        if user.role == Role.PATIENT:
            own_patient = await self.get_patient_profile(user.id)
            if patient_id and patient_id != own_patient.id:
                raise Forbidden("You can only upload documents to your own vault")
            target_patient = own_patient
        elif user.role == Role.DOCTOR:
            if not patient_id:
                raise AppError("PATIENT_ID_REQUIRED", "patient_id is required for clinician uploads", 422)
            target_patient = await self.db.get(PatientProfile, patient_id)
            if not target_patient:
                raise NotFound("Patient profile")
            doctor_profile = await self.get_doctor_profile(user.id)
            if not await self.verify_doctor_patient_relationship(doctor_profile.id, target_patient.id):
                raise Forbidden("No active clinical relationship with this patient")
        elif user.role in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN, Role.PHARMACY_ADMIN):
            if not patient_id:
                raise AppError("PATIENT_ID_REQUIRED", "patient_id is required for administrative uploads", 422)
            if user.role == Role.LAB_ADMIN and norm_type != "LAB_REPORT":
                raise Forbidden("Lab administrators can only upload LAB_REPORT documents")
            if user.role == Role.PHARMACY_ADMIN and norm_type != "PRESCRIPTION":
                raise Forbidden("Pharmacy administrators can only upload PRESCRIPTION documents")
            target_patient = await self.db.get(PatientProfile, patient_id)
            if not target_patient:
                raise NotFound("Patient profile")
        else:
            raise Forbidden("Unauthorized role for medical document upload")

        if medical_record_id is not None:
            mr = await self.db.get(MedicalRecord, medical_record_id)
            if not mr:
                raise NotFound("Medical record")
            if mr.patient_id != target_patient.id:
                raise Forbidden("Medical record does not belong to the target patient")

        safe_name, mime_type = validate_document(filename, data)
        vault = EncryptedMedicalVault()
        storage_key, checksum = vault.store(data)

        duplicate = await self.db.scalar(
            select(MedicalDocument).where(
                MedicalDocument.owner_user_id == target_patient.user_id,
                MedicalDocument.checksum == checksum,
                MedicalDocument.status == "ACTIVE",
            )
        )
        if duplicate:
            vault.delete(storage_key)
            raise AppError("DUPLICATE_DOCUMENT", "This document is already stored in the vault", 409)

        doc = MedicalDocument(
            patient_id=target_patient.id,
            medical_record_id=medical_record_id,
            document_type=norm_type,
            file_name=safe_name,
            file_url="private-vault",
            mime_type=mime_type,
            file_size=len(data),
            checksum=checksum,
            uploaded_by=user.id,
            uploaded_at=datetime.now(timezone.utc),
            owner_user_id=target_patient.user_id,
            storage_key=storage_key,
            status="ACTIVE",
        )
        try:
            self.db.add(doc)
            await self.db.flush()
            await AuditService(self.db).log(
                user_id=user.id,
                action="DOCUMENT_UPLOADED",
                entity_type="medical_document",
                entity_id=str(doc.id),
                metadata={
                    "patient_id": str(target_patient.id),
                    "document_type": norm_type,
                    "mime_type": mime_type,
                    "file_size": len(data),
                    "encryption": vault.cipher_algorithm,
                },
            )
            await self.db.flush()
        except Exception:
            vault.delete(storage_key)
            raise

        return await self._format_document(doc)

    async def list_documents(
        self,
        user: User,
        *,
        patient_id: uuid.UUID | None = None,
        document_type: str | None = None,
        medical_record_id: uuid.UUID | None = None,
    ) -> Sequence[dict]:
        q = select(MedicalDocument).where(MedicalDocument.status == "ACTIVE")

        if user.role == Role.PATIENT:
            patient = await self.get_patient_profile(user.id)
            if patient_id and patient_id != patient.id:
                raise Forbidden("You can only access your own medical documents")
            q = q.where(
                or_(
                    MedicalDocument.patient_id == patient.id,
                    MedicalDocument.owner_user_id == user.id,
                )
            )
        elif user.role == Role.DOCTOR:
            doctor_profile = await self.get_doctor_profile(user.id)
            if not patient_id:
                raise AppError("PATIENT_ID_REQUIRED", "patient_id query parameter is required for doctors", 422)
            req_scope = _scope_for_document_type(document_type) if document_type else None
            is_related = await self.verify_doctor_patient_relationship(doctor_profile.id, patient_id)
            if not is_related:
                scopes = await self.get_active_consent_scopes(doctor_profile.id, patient_id)
                if not scopes:
                    await self._log_denial_isolated(
                        user.id,
                        "DOCUMENT_ACCESS_DENIED",
                        str(patient_id),
                        {"patient_id": str(patient_id), "reason": "NO_RELATIONSHIP_OR_CONSENT"},
                    )
                    raise Forbidden("Access denied. The patient's consent is missing, expired, or revoked.")
                if req_scope is not None:
                    allowed_by_scope = await self.has_active_consent(
                        doctor_profile.id, patient_id, req_scope
                    )
                    if not allowed_by_scope:
                        await self._log_denial_isolated(
                            user.id,
                            "DOCUMENT_ACCESS_DENIED",
                            str(patient_id),
                            {"patient_id": str(patient_id), "reason": "OUT_OF_SCOPE", "scope": req_scope},
                        )
                        raise Forbidden("Access denied. Active consent does not cover this document category.")
                else:
                    allowed_doc_types = _doc_types_for_scopes(scopes)
                    if not allowed_doc_types:
                        raise Forbidden("Access denied. Active consent does not cover any documents.")
                    q = q.where(func.upper(MedicalDocument.document_type).in_(allowed_doc_types))
                await AuditService(self.db).log(
                    user_id=user.id,
                    action="CONSENT_ACCESSED",
                    entity_type="medical_document",
                    entity_id=str(patient_id),
                    metadata={"patient_id": str(patient_id), "scopes": sorted(scopes)},
                )
            patient_user_id = await self.db.scalar(
                select(PatientProfile.user_id).where(PatientProfile.id == patient_id)
            )
            if not patient_user_id:
                raise NotFound("Patient profile")
            q = q.where(
                or_(
                    MedicalDocument.patient_id == patient_id,
                    MedicalDocument.owner_user_id == patient_user_id,
                )
            )
        elif user.role in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            if patient_id:
                q = q.where(MedicalDocument.patient_id == patient_id)
        elif user.role == Role.LAB_ADMIN:
            q = q.where(MedicalDocument.document_type == "LAB_REPORT")
            if patient_id:
                q = q.where(MedicalDocument.patient_id == patient_id)
        elif user.role == Role.PHARMACY_ADMIN:
            q = q.where(MedicalDocument.document_type == "PRESCRIPTION")
            if patient_id:
                q = q.where(MedicalDocument.patient_id == patient_id)
        else:
            raise Forbidden("Unauthorized role for medical documents")

        if document_type:
            q = q.where(func.upper(MedicalDocument.document_type) == document_type.strip().upper())
        if medical_record_id:
            q = q.where(MedicalDocument.medical_record_id == medical_record_id)

        q = q.order_by(desc(MedicalDocument.uploaded_at), desc(MedicalDocument.created_at)).limit(200)
        docs = (await self.db.execute(q)).scalars().all()
        return [await self._format_document(d) for d in docs]

    async def get_document_metadata(self, user: User, document_id: uuid.UUID) -> dict:
        doc = await self.db.scalar(
            select(MedicalDocument).where(
                MedicalDocument.id == document_id,
                MedicalDocument.status == "ACTIVE",
            )
        )
        if not doc:
            raise NotFound("Medical document")
        await self._authorize_document_access(user, doc, for_download=False)
        await AuditService(self.db).log(
            user_id=user.id,
            action="DOCUMENT_METADATA_ACCESSED",
            entity_type="medical_document",
            entity_id=str(doc.id),
            metadata={"document_type": doc.document_type},
        )
        return await self._format_document(doc)

    async def retrieve_document_content(
        self, user: User, document_id: uuid.UUID, *, disposition: str = "attachment"
    ) -> tuple[MedicalDocument, bytes]:
        doc = await self.db.scalar(
            select(MedicalDocument).where(
                MedicalDocument.id == document_id,
                MedicalDocument.status == "ACTIVE",
            )
        )
        if not doc:
            raise NotFound("Medical document")

        await self._authorize_document_access(user, doc, for_download=(disposition == "attachment"))
        content = EncryptedMedicalVault().retrieve(doc.storage_key, doc.checksum)
        action = "DOCUMENT_PREVIEWED" if disposition == "inline" else "DOCUMENT_DOWNLOADED"
        await AuditService(self.db).log(
            user_id=user.id,
            action=action,
            entity_type="medical_document",
            entity_id=str(doc.id),
            metadata={"document_type": doc.document_type, "disposition": disposition},
        )
        return doc, content

    async def link_document_to_record(
        self, user: User, document_id: uuid.UUID, medical_record_id: uuid.UUID
    ) -> dict:
        doc = await self.db.scalar(
            select(MedicalDocument).where(
                MedicalDocument.id == document_id,
                MedicalDocument.status == "ACTIVE",
            )
        )
        if not doc:
            raise NotFound("Medical document")

        patient_id, _ = await self._authorize_document_access(user, doc)
        mr = await self.db.get(MedicalRecord, medical_record_id)
        if not mr:
            raise NotFound("Medical record")
        if patient_id and mr.patient_id != patient_id:
            raise Forbidden("Cannot link document to another patient's medical record")

        if doc.medical_record_id is not None and doc.medical_record_id != medical_record_id:
            raise AppError(
                "DOCUMENT_ALREADY_LINKED",
                "Finalized document provenance cannot be silently overwritten",
                409,
            )

        doc.medical_record_id = medical_record_id
        if not doc.patient_id:
            doc.patient_id = mr.patient_id
        await self.db.flush()
        await AuditService(self.db).log(
            user_id=user.id,
            action="DOCUMENT_LINKED_TO_RECORD",
            entity_type="medical_document",
            entity_id=str(doc.id),
            metadata={"medical_record_id": str(medical_record_id)},
        )
        return await self._format_document(doc)

    async def verify_document_integrity(
        self,
        user: User,
        document_id: uuid.UUID,
        expected_sha256: str | None = None,
    ) -> dict:
        doc = await self.db.scalar(
            select(MedicalDocument).where(
                MedicalDocument.id == document_id,
                MedicalDocument.status == "ACTIVE",
            )
        )
        if not doc:
            raise NotFound("Medical document")

        await self._authorize_document_access(user, doc)

        report = await self.db.scalar(
            select(MedicalReport).where(MedicalReport.document_id == doc.id).limit(1)
        )
        provenance = _parse_report_provenance(report.report_text) if report else None

        failure_reasons: list[str] = []
        actual_sha256: str | None = None
        pdf_checksum_valid = False
        hmac_seal_valid: bool | None = None
        actual_data_sha256: str | None = None
        recorded_data_sha256: str | None = provenance.get("data_sha256") if provenance else None
        supplied_file_match: bool | None = None

        vault = EncryptedMedicalVault()
        if not doc.storage_key:
            failure_reasons.append("Document storage key is missing.")
        else:
            try:
                encrypted = vault._path(doc.storage_key).read_bytes()
                plaintext = vault._decrypt_bytes(encrypted)
                actual_sha256 = hashlib.sha256(plaintext).hexdigest()
                if doc.checksum and hmac.compare_digest(actual_sha256, doc.checksum):
                    pdf_checksum_valid = True
                else:
                    failure_reasons.append("Decrypted file SHA-256 does not match recorded checksum.")
            except FileNotFoundError:
                failure_reasons.append("Encrypted vault file is missing from storage.")
            except (InvalidTag, InvalidToken):
                failure_reasons.append("Authenticated decryption tag failed (ciphertext tampered or wrong key).")
            except AppError as exc:
                failure_reasons.append(exc.message)

        if expected_sha256 and actual_sha256:
            supplied_file_match = hmac.compare_digest(actual_sha256, expected_sha256.strip().lower())
            if not supplied_file_match:
                failure_reasons.append("Supplied SHA-256 digest does not match document contents.")

        if report and provenance:
            recorded_seal = provenance.get("hmac_seal")
            reviewed_at_iso = provenance.get("reviewed_at") or (
                report.reviewed_at.isoformat() if report.reviewed_at else ""
            )
            signing_key = _derive_hmac_signing_key()
            expected_seal = hmac.new(
                signing_key,
                f"{report.id}|{doc.id}|{recorded_data_sha256 or ''}|{doc.checksum or ''}|{reviewed_at_iso}".encode(
                    "utf-8"
                ),
                hashlib.sha256,
            ).hexdigest()
            hmac_seal_valid = bool(recorded_seal and hmac.compare_digest(recorded_seal, expected_seal))
            if not hmac_seal_valid:
                failure_reasons.append("Server-side HMAC-SHA256 provenance seal mismatch.")

            # Recompute canonical data SHA-256 if lab order or prescription provenance exists
            if provenance.get("lab_order_id"):
                actual_data_sha256 = await self._compute_lab_order_data_sha256(
                    uuid.UUID(provenance["lab_order_id"])
                )
            elif provenance.get("prescription_id"):
                actual_data_sha256 = await self._compute_prescription_data_sha256(
                    uuid.UUID(provenance["prescription_id"])
                )
            if recorded_data_sha256 and actual_data_sha256:
                if not hmac.compare_digest(recorded_data_sha256, actual_data_sha256):
                    failure_reasons.append("Underlying clinical record data modified after PDF sealing.")

        verified = (
            len(failure_reasons) == 0
            and pdf_checksum_valid
            and (hmac_seal_valid is not False)
            and (supplied_file_match is not False)
        )

        verified_by_name: str | None = None
        if report and report.reviewed_by:
            verified_by_name = await self.db.scalar(
                select(User.full_name).where(User.id == report.reviewed_by)
            )

        await AuditService(self.db).log(
            user_id=user.id,
            action="DOCUMENT_INTEGRITY_VERIFIED",
            entity_type="medical_document",
            entity_id=str(doc.id),
            metadata={"verified": verified, "failures": len(failure_reasons)},
        )

        return {
            "documentId": doc.id,
            "reportId": report.id if report else None,
            "orderId": uuid.UUID(provenance["lab_order_id"]) if provenance and provenance.get("lab_order_id") else None,
            "prescriptionId": uuid.UUID(provenance["prescription_id"]) if provenance and provenance.get("prescription_id") else None,
            "status": report.status if report else doc.status,
            "verified": verified,
            "integrityStatus": "VERIFIED" if verified else "INTEGRITY_FAILED",
            "encryptionAlgorithm": vault.cipher_algorithm,
            "signatureScheme": (
                provenance.get("signature_scheme")
                if provenance
                else "AES-256-GCM+SHA256"
            ),
            "pkiDigitalSignatureAvailable": False,
            "schemeNotice": _SCHEME_NOTICE,
            "recordedSha256": doc.checksum,
            "actualSha256": actual_sha256,
            "recordedDataSha256": recorded_data_sha256,
            "actualDataSha256": actual_data_sha256,
            "hmacSealValid": hmac_seal_valid,
            "pdfChecksumValid": pdf_checksum_valid,
            "suppliedFileMatch": supplied_file_match,
            "reviewedBy": report.reviewed_by if report else None,
            "verifiedByName": verified_by_name,
            "reviewedAt": report.reviewed_at if report else None,
            "failureReasons": failure_reasons,
            "verifiedCheckedAt": datetime.now(timezone.utc),
        }

    async def _compute_lab_order_data_sha256(self, order_id: uuid.UUID) -> str | None:
        order = await self.db.get(LabOrder, order_id)
        if not order:
            return None
        rows = (
            await self.db.execute(
                select(LabResult, LabTest.name)
                .join(LabTest, LabTest.id == LabResult.lab_test_id)
                .where(LabResult.lab_order_id == order_id)
                .order_by(LabResult.id)
            )
        ).all()
        payload = {
            "orderId": str(order.id),
            "patientId": str(order.patient_id),
            "doctorId": str(order.doctor_id) if order.doctor_id else None,
            "laboratoryId": str(order.laboratory_id) if order.laboratory_id else None,
            "results": [
                {
                    "id": str(r.id),
                    "testName": t_name,
                    "resultValue": r.result_value,
                    "unit": r.unit,
                    "referenceRange": r.reference_range,
                }
                for r, t_name in rows
            ],
        }
        return _canonical_sha256(payload)

    async def _compute_prescription_data_sha256(self, prescription_id: uuid.UUID) -> str | None:
        rx = await self.db.get(Prescription, prescription_id)
        if not rx:
            return None
        rows = (
            await self.db.execute(
                select(PrescriptionItem, Medicine.name)
                .join(Medicine, Medicine.id == PrescriptionItem.medicine_id)
                .where(PrescriptionItem.prescription_id == prescription_id)
                .order_by(PrescriptionItem.id)
            )
        ).all()
        payload = {
            "prescriptionId": str(rx.id),
            "patientId": str(rx.patient_id),
            "doctorId": str(rx.doctor_id),
            "items": [
                {
                    "id": str(it.id),
                    "medicineName": med_name,
                    "dosage": it.dosage,
                    "frequency": it.frequency,
                    "duration": it.duration,
                    "route": it.route,
                    "instructions": it.instructions,
                }
                for it, med_name in rows
            ],
        }
        return _canonical_sha256(payload)

    async def seal_lab_report_pdf(self, user: User, order_id: uuid.UUID) -> dict:
        """
        Generates and encrypts a provenance-sealed PDF for a completed lab order,
        linking MedicalReport -> MedicalDocument -> MedicalRecord without overwriting
        already-finalized artifacts.
        """
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN):
            raise Forbidden("Only laboratory staff and administrators can finalize lab report PDFs")

        order = await self.db.get(LabOrder, order_id)
        if not order:
            raise NotFound("Lab order")
        if order.status != "completed":
            raise AppError(
                "ORDER_NOT_COMPLETED",
                "Only completed laboratory orders can be sealed as finalized PDFs",
                400,
            )

        order_tag = f"[LAB_ORDER_ID:{order.id}]"
        existing_report = await self.db.scalar(
            select(MedicalReport).where(
                MedicalReport.patient_id == order.patient_id,
                MedicalReport.report_type == "lab_report",
                MedicalReport.report_text.like(f"%{order_tag}%"),
            ).limit(1)
        )
        if existing_report and existing_report.document_id:
            existing_doc = await self.db.scalar(
                select(MedicalDocument).where(
                    MedicalDocument.id == existing_report.document_id,
                    MedicalDocument.status == "ACTIVE",
                )
            )
            if existing_doc:
                return await self._format_document(existing_doc)

        # Ensure vault is configured before making changes
        vault = EncryptedMedicalVault()

        patient_profile = await self.db.get(PatientProfile, order.patient_id)
        if not patient_profile:
            raise NotFound("Patient profile")
        patient_user = await self.db.get(User, patient_profile.user_id)
        patient_name = patient_user.full_name if patient_user else "Patient"

        lab_name = "Authorized Diagnostic Laboratory"
        if order.laboratory_id:
            lab = await self.db.get(LaboratoryRecord, order.laboratory_id)
            if lab and lab.name:
                lab_name = lab.name

        ordering_doctor = None
        if order.doctor_id:
            ordering_doctor = await self.db.scalar(
                select(User.full_name)
                .join(DoctorProfile, DoctorProfile.user_id == User.id)
                .where(DoctorProfile.id == order.doctor_id)
            )

        rows = (
            await self.db.execute(
                select(LabResult, LabTest.name)
                .join(LabTest, LabTest.id == LabResult.lab_test_id)
                .where(LabResult.lab_order_id == order.id)
                .order_by(LabResult.id)
            )
        ).all()
        if not rows:
            raise AppError("NO_RESULTS", "Cannot finalize lab report without test results", 400)

        results_list = [
            {
                "testName": t_name,
                "resultValue": r.result_value,
                "unit": r.unit,
                "referenceRange": r.reference_range,
                "status": r.status,
            }
            for r, t_name in rows
        ]
        data_sha256 = await self._compute_lab_order_data_sha256(order.id) or ""

        # Link to published MedicalRecord if present
        medical_record = await self.db.scalar(
            select(MedicalRecord).where(
                MedicalRecord.patient_id == order.patient_id,
                MedicalRecord.record_type == "lab_report",
                MedicalRecord.description.like(f"%{order_tag}%"),
            ).limit(1)
        )

        report_id = existing_report.id if existing_report else uuid.uuid4()
        reviewed_at = datetime.now(timezone.utc)
        reviewed_at_iso = reviewed_at.isoformat()

        pdf_bytes = render_lab_report_pdf(
            report_id=str(report_id),
            order_id=str(order.id),
            laboratory_name=lab_name,
            patient_name=patient_name,
            patient_id=str(patient_profile.id),
            ordering_doctor=ordering_doctor,
            verified_by=user.full_name,
            verified_at_iso=reviewed_at_iso,
            order_notes=order.order_notes,
            results=results_list,
            data_sha256=data_sha256,
        )
        storage_key, pdf_sha256 = vault.store(pdf_bytes)

        doc = MedicalDocument(
            patient_id=patient_profile.id,
            medical_record_id=medical_record.id if medical_record else None,
            document_type="LAB_REPORT",
            file_name=f"lab-report-{str(order.id)[:8]}.pdf",
            file_url="private-vault",
            mime_type="application/pdf",
            file_size=len(pdf_bytes),
            checksum=pdf_sha256,
            uploaded_by=user.id,
            uploaded_at=reviewed_at,
            owner_user_id=patient_profile.user_id,
            storage_key=storage_key,
            status="ACTIVE",
        )
        try:
            self.db.add(doc)
            await self.db.flush()

            hmac_seal = hmac.new(
                _derive_hmac_signing_key(),
                f"{report_id}|{doc.id}|{data_sha256}|{pdf_sha256}|{reviewed_at_iso}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()

            provenance_json = json.dumps(
                {
                    "lab_order_id": str(order.id),
                    "medical_record_id": str(medical_record.id) if medical_record else None,
                    "data_sha256": data_sha256,
                    "pdf_sha256": pdf_sha256,
                    "hmac_seal": hmac_seal,
                    "reviewed_at": reviewed_at_iso,
                    "signature_scheme": "SHA256+HMAC-SHA256-INTEGRITY-SEAL",
                    "pki_digital_signature_available": False,
                },
                separators=(",", ":"),
            )
            report_text = f"{order_tag}\n{provenance_json}"

            if existing_report:
                existing_report.document_id = doc.id
                existing_report.report_text = report_text
                existing_report.status = "finalized"
                existing_report.reviewed_by = user.id
                existing_report.reviewed_at = reviewed_at
            else:
                self.db.add(
                    MedicalReport(
                        id=report_id,
                        patient_id=patient_profile.id,
                        doctor_id=order.doctor_id,
                        document_id=doc.id,
                        report_type="lab_report",
                        report_text=report_text,
                        status="finalized",
                        reviewed_by=user.id,
                        reviewed_at=reviewed_at,
                    )
                )
            await self.db.flush()
            await AuditService(self.db).log(
                user_id=user.id,
                action="LAB_REPORT_PDF_SEALED",
                entity_type="medical_document",
                entity_id=str(doc.id),
                metadata={
                    "lab_order_id": str(order.id),
                    "patient_id": str(patient_profile.id),
                    "report_id": str(report_id),
                },
            )
        except Exception:
            vault.delete(storage_key)
            raise

        return await self._format_document(doc)

    async def seal_prescription_pdf(self, user: User, prescription_id: uuid.UUID) -> dict:
        """
        Generates and encrypts a provenance-sealed PDF for an issued digital prescription,
        linking MedicalReport -> MedicalDocument -> MedicalRecord without overwriting
        already-finalized artifacts.
        """
        rx = await self.db.get(Prescription, prescription_id)
        if not rx:
            raise NotFound("Prescription")

        if user.role == Role.DOCTOR:
            doc_profile = await self.get_doctor_profile(user.id)
            if rx.doctor_id != doc_profile.id:
                raise Forbidden("Only the prescribing doctor or authorized staff can finalize this prescription PDF")
        elif user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN):
            raise Forbidden("Unauthorized role to finalize prescription PDF")

        if rx.status == "cancelled":
            raise AppError("CANCELLED_PRESCRIPTION", "Cannot finalize a cancelled prescription", 400)

        rx_tag = f"[PRESCRIPTION_ID:{rx.id}]"
        existing_report = await self.db.scalar(
            select(MedicalReport).where(
                MedicalReport.patient_id == rx.patient_id,
                MedicalReport.report_type == "prescription",
                MedicalReport.report_text.like(f"%{rx_tag}%"),
            ).limit(1)
        )
        if existing_report and existing_report.document_id:
            existing_doc = await self.db.scalar(
                select(MedicalDocument).where(
                    MedicalDocument.id == existing_report.document_id,
                    MedicalDocument.status == "ACTIVE",
                )
            )
            if existing_doc:
                return await self._format_document(existing_doc)

        vault = EncryptedMedicalVault()

        patient_profile = await self.db.get(PatientProfile, rx.patient_id)
        if not patient_profile:
            raise NotFound("Patient profile")
        patient_user = await self.db.get(User, patient_profile.user_id)
        patient_name = patient_user.full_name if patient_user else "Patient"

        doctor_name = (
            await self.db.scalar(
                select(User.full_name)
                .join(DoctorProfile, DoctorProfile.user_id == User.id)
                .where(DoctorProfile.id == rx.doctor_id)
            )
            or "Attending Physician"
        )

        rows = (
            await self.db.execute(
                select(PrescriptionItem, Medicine.name)
                .join(Medicine, Medicine.id == PrescriptionItem.medicine_id)
                .where(PrescriptionItem.prescription_id == rx.id)
                .order_by(PrescriptionItem.id)
            )
        ).all()
        items_list = [
            {
                "medicineName": med_name,
                "dosage": it.dosage,
                "frequency": it.frequency,
                "duration": it.duration,
                "route": it.route,
                "instructions": it.instructions,
            }
            for it, med_name in rows
        ]
        data_sha256 = await self._compute_prescription_data_sha256(rx.id) or ""

        medical_record = await self.db.scalar(
            select(MedicalRecord).where(
                MedicalRecord.patient_id == rx.patient_id,
                MedicalRecord.record_type == "prescription",
                MedicalRecord.description.like(f"%{rx_tag}%"),
            ).limit(1)
        )

        report_id = existing_report.id if existing_report else uuid.uuid4()
        reviewed_at = datetime.now(timezone.utc)
        reviewed_at_iso = reviewed_at.isoformat()

        pdf_bytes = render_prescription_pdf(
            report_id=str(report_id),
            prescription_id=str(rx.id),
            patient_name=patient_name,
            patient_id=str(patient_profile.id),
            doctor_name=doctor_name,
            issued_at_iso=rx.issued_at.isoformat() if rx.issued_at else reviewed_at_iso,
            expires_at_iso=rx.expires_at.isoformat() if rx.expires_at else None,
            status=rx.status,
            notes=rx.notes,
            items=items_list,
            data_sha256=data_sha256,
        )
        storage_key, pdf_sha256 = vault.store(pdf_bytes)

        doc = MedicalDocument(
            patient_id=patient_profile.id,
            medical_record_id=medical_record.id if medical_record else None,
            document_type="PRESCRIPTION",
            file_name=f"prescription-{str(rx.id)[:8]}.pdf",
            file_url="private-vault",
            mime_type="application/pdf",
            file_size=len(pdf_bytes),
            checksum=pdf_sha256,
            uploaded_by=user.id,
            uploaded_at=reviewed_at,
            owner_user_id=patient_profile.user_id,
            storage_key=storage_key,
            status="ACTIVE",
        )
        try:
            self.db.add(doc)
            await self.db.flush()

            hmac_seal = hmac.new(
                _derive_hmac_signing_key(),
                f"{report_id}|{doc.id}|{data_sha256}|{pdf_sha256}|{reviewed_at_iso}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()

            provenance_json = json.dumps(
                {
                    "prescription_id": str(rx.id),
                    "medical_record_id": str(medical_record.id) if medical_record else None,
                    "data_sha256": data_sha256,
                    "pdf_sha256": pdf_sha256,
                    "hmac_seal": hmac_seal,
                    "reviewed_at": reviewed_at_iso,
                    "signature_scheme": "SHA256+HMAC-SHA256-INTEGRITY-SEAL",
                    "pki_digital_signature_available": False,
                },
                separators=(",", ":"),
            )
            report_text = f"{rx_tag}\n{provenance_json}"

            if existing_report:
                existing_report.document_id = doc.id
                existing_report.report_text = report_text
                existing_report.status = "finalized"
                existing_report.reviewed_by = user.id
                existing_report.reviewed_at = reviewed_at
            else:
                self.db.add(
                    MedicalReport(
                        id=report_id,
                        patient_id=patient_profile.id,
                        doctor_id=rx.doctor_id,
                        document_id=doc.id,
                        report_type="prescription",
                        report_text=report_text,
                        status="finalized",
                        reviewed_by=user.id,
                        reviewed_at=reviewed_at,
                    )
                )
            await self.db.flush()
            await AuditService(self.db).log(
                user_id=user.id,
                action="PRESCRIPTION_PDF_SEALED",
                entity_type="medical_document",
                entity_id=str(doc.id),
                metadata={
                    "prescription_id": str(rx.id),
                    "patient_id": str(patient_profile.id),
                    "report_id": str(report_id),
                },
            )
        except Exception:
            vault.delete(storage_key)
            raise

        return await self._format_document(doc)

    async def get_document_id_for_lab_order(self, order_id: uuid.UUID) -> uuid.UUID:
        order_tag = f"[LAB_ORDER_ID:{order_id}]"
        report = await self.db.scalar(
            select(MedicalReport).where(
                MedicalReport.report_type == "lab_report",
                MedicalReport.report_text.like(f"%{order_tag}%"),
            ).limit(1)
        )
        if not report or not report.document_id:
            raise NotFound("Finalized laboratory report PDF")
        return report.document_id

    async def get_document_id_for_prescription(self, prescription_id: uuid.UUID) -> uuid.UUID:
        rx_tag = f"[PRESCRIPTION_ID:{prescription_id}]"
        report = await self.db.scalar(
            select(MedicalReport).where(
                MedicalReport.report_type == "prescription",
                MedicalReport.report_text.like(f"%{rx_tag}%"),
            ).limit(1)
        )
        if not report or not report.document_id:
            raise NotFound("Finalized prescription PDF")
        return report.document_id

