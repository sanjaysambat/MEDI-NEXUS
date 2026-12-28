"""MediNexus AI API v2 - Consent-Aware Encrypted Medical Document Vault & Signed PDF Service.

Reuses MedicalDocument, MedicalReport, MedicalRecord, ConsentService,
DiagnosticOrderService, and EncryptedMedicalVault (AES-256-GCM) with zero schema drift.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
import hashlib
import hmac
import json
import uuid

from cryptography.exceptions import InvalidTag
from cryptography.fernet import InvalidToken
from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.consent import Consent
from app.models.diagnostic_order import LabOrder
from app.models.diagnostic_report import LabResult, MedicalReport
from app.models.doctor import DoctorProfile
from app.models.hospital import Hospital
from app.models.imaging import MedicalDocument
from app.models.inpatient import InpatientAdmission
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine
from app.models.prescription import Prescription
from app.models.prescription_item import PrescriptionItem
from app.models.user import Role, User
from app.schemas.documents import DocumentIntegrityOut, VaultDocumentOut
from app.services.consent import ConsentService
from app.services.diagnostic_order import DiagnosticOrderService
from app.services.lab_report_pdf import parse_report_integrity_tags
from app.services.medical_vault import (
    EncryptedMedicalVault,
    derive_vault_hmac_signing_key,
    validate_vault_document,
)
from app.services.pdf_generator import render_prescription_pdf

_ALLOWED_DOC_CATEGORIES = {
    "LAB_REPORT",
    "PRESCRIPTION",
    "MEDICAL_RECORD",
    "DISCHARGE_SUMMARY",
    "CLINICAL_DOCUMENT",
    "DIAGNOSIS",
    "UNCLASSIFIED",
}

_ACTIVE_DOC_STATUSES = ("ACTIVE", "FINALIZED")

_SCHEME_NOTICE = (
    "Verified via AES-256-GCM storage authentication, SHA-256 file digest, and "
    "server-side HMAC-SHA256 tamper-evidence seal. This is NOT a legally binding "
    "X.509/PKI certificate digital signature."
)


def _canonical_sha256(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _scope_for_document_type(doc_type: str | None) -> str:
    dt = (doc_type or "CLINICAL_DOCUMENT").strip().upper()
    if dt in ("LAB_REPORT", "LAB_REPORT_PDF", "LAB"):
        return "LAB_REPORT"
    if dt in ("PRESCRIPTION", "MEDICATION"):
        return "PRESCRIPTION"
    if dt == "DIAGNOSIS":
        return "DIAGNOSIS"
    return "MEDICAL_RECORD"


def _doc_types_for_scopes(scopes: set[str]) -> set[str]:
    allowed: set[str] = set()
    normalized = {s.strip().upper() for s in scopes if s}
    if "ALL" in normalized:
        return set(_ALLOWED_DOC_CATEGORIES) | {"LAB_REPORT_PDF"}
    for sc in normalized:
        if sc in ("LAB_REPORT", "LAB", "DIAGNOSTIC_ACCESS"):
            allowed.update(("LAB_REPORT", "LAB_REPORT_PDF"))
        elif sc in ("PRESCRIPTION", "MEDICATION", "PRESCRIPTION_ACCESS"):
            allowed.add("PRESCRIPTION")
        elif sc in ("MEDICAL_RECORD", "CLINICAL", "EHR_ACCESS", "MEDICAL_DATA_USE"):
            allowed.update(
                (
                    "MEDICAL_RECORD",
                    "DISCHARGE_SUMMARY",
                    "CLINICAL_DOCUMENT",
                    "CLINICAL",
                    "UNCLASSIFIED",
                )
            )
        elif sc == "DIAGNOSIS":
            allowed.add("DIAGNOSIS")
    return allowed


def _parse_json_provenance(report_text: str | None) -> dict | None:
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


class DocumentVaultService:
    """Consent-aware Encrypted Medical Document Vault & Signed PDF Interoperability."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.consent_service = ConsentService(db)

    async def _log_audit(
        self,
        *,
        user_id: uuid.UUID,
        action: str,
        entity_id: str | None,
        metadata: dict | None = None,
    ) -> None:
        try:
            self.db.add(
                AuditLog(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    action=action,
                    entity_type="medical_document",
                    entity_id=entity_id,
                    log_metadata=metadata or {},
                )
            )
            await self.db.flush()
        except Exception:
            pass

    async def _log_denial_isolated(
        self,
        user_id: uuid.UUID,
        action: str,
        entity_id: str | None,
        metadata: dict,
    ) -> None:
        """Persist a security denial audit event in an isolated transaction before raising HTTP 403."""
        try:
            bind = self.db.get_bind()
            async with AsyncSession(bind=bind, expire_on_commit=False) as audit_db:
                audit_db.add(
                    AuditLog(
                        id=uuid.uuid4(),
                        user_id=user_id,
                        action=action,
                        entity_type="medical_document",
                        entity_id=entity_id,
                        log_metadata=metadata,
                    )
                )
                await audit_db.commit()
        except Exception:
            pass

    async def _has_clinical_relationship(
        self,
        doctor_profile_id: uuid.UUID,
        patient_profile_id: uuid.UUID,
    ) -> bool:
        """Verify clinical relationship via appointment, authored medical record, or issued prescription."""
        if await self.consent_service._has_clinical_relationship(doctor_profile_id, patient_profile_id):
            return True
        rec_cnt = (
            await self.db.scalar(
                select(func.count(MedicalRecord.id)).where(
                    MedicalRecord.doctor_id == doctor_profile_id,
                    MedicalRecord.patient_id == patient_profile_id,
                )
            )
            or 0
        )
        if rec_cnt > 0:
            return True
        rx_cnt = (
            await self.db.scalar(
                select(func.count(Prescription.id)).where(
                    Prescription.doctor_id == doctor_profile_id,
                    Prescription.patient_id == patient_profile_id,
                )
            )
            or 0
        )
        return rx_cnt > 0

    async def _managed_hospital_ids(self, admin_user_id: uuid.UUID) -> list[uuid.UUID]:
        return list(
            (await self.db.execute(select(Hospital.id).where(Hospital.admin_user_id == admin_user_id))).scalars().all()
        )

    async def _hospital_patient_ids(self, hospital_ids: list[uuid.UUID]) -> set[uuid.UUID]:
        if not hospital_ids:
            return set()
        pat_ids: set[uuid.UUID] = set()
        rec_pids = (
            await self.db.execute(
                select(MedicalRecord.patient_id)
                .outerjoin(DoctorProfile, DoctorProfile.id == MedicalRecord.doctor_id)
                .where(
                    or_(
                        MedicalRecord.hospital_id.in_(hospital_ids),
                        DoctorProfile.hospital_id.in_(hospital_ids),
                    )
                )
            )
        ).scalars().all()
        pat_ids.update(pid for pid in rec_pids if pid is not None)

        adm_pids = (
            await self.db.execute(
                select(InpatientAdmission.patient_id).where(InpatientAdmission.hospital_id.in_(hospital_ids))
            )
        ).scalars().all()
        pat_ids.update(pid for pid in adm_pids if pid is not None)

        appt_pids = (
            await self.db.execute(
                select(PatientProfile.id)
                .join(Appointment, Appointment.patient_user_id == PatientProfile.user_id)
                .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
                .where(DoctorProfile.hospital_id.in_(hospital_ids))
            )
        ).scalars().all()
        pat_ids.update(pid for pid in appt_pids if pid is not None)

        rx_pids = (
            await self.db.execute(
                select(Prescription.patient_id)
                .join(DoctorProfile, DoctorProfile.id == Prescription.doctor_id)
                .where(DoctorProfile.hospital_id.in_(hospital_ids))
            )
        ).scalars().all()
        pat_ids.update(pid for pid in rx_pids if pid is not None)
        return pat_ids

    async def _hospital_admin_owns_patient_scope(
        self,
        admin_user_id: uuid.UUID,
        patient_id: uuid.UUID | None,
    ) -> bool:
        if patient_id is None:
            return False
        hospital_ids = await self._managed_hospital_ids(admin_user_id)
        if not hospital_ids:
            return False
        return patient_id in await self._hospital_patient_ids(hospital_ids)

    async def _get_patient_profile_by_user(self, user_id: uuid.UUID) -> PatientProfile:
        pat = await self.db.scalar(select(PatientProfile).where(PatientProfile.user_id == user_id))
        if not pat:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found",
            )
        return pat

    async def _get_doctor_profile_by_user(self, user_id: uuid.UUID) -> DoctorProfile:
        doc = await self.db.scalar(select(DoctorProfile).where(DoctorProfile.user_id == user_id))
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor profile not found",
            )
        return doc

    async def _resolve_patient_id_for_document(self, doc: MedicalDocument) -> uuid.UUID | None:
        if doc.patient_id:
            return doc.patient_id
        if doc.owner_user_id:
            return await self.db.scalar(
                select(PatientProfile.id).where(PatientProfile.user_id == doc.owner_user_id)
            )
        return None

    async def _get_active_consent_scopes(
        self,
        patient_profile_id: uuid.UUID,
        doctor_profile_id: uuid.UUID,
    ) -> set[str]:
        """Collect all active, unexpired, non-revoked consent scopes for this doctor/patient pair."""
        q = select(Consent).where(
            Consent.patient_id == patient_profile_id,
            Consent.granted.is_(True),
            Consent.revoked_at.is_(None),
        )
        consents = (await self.db.execute(q)).scalars().all()
        now = datetime.now(timezone.utc)
        scopes: set[str] = set()
        for c in consents:
            exp = self.consent_service._extract_expires_at(c)
            if exp and now > exp:
                continue
            if c.source and c.source != "ALL":
                rec_id = self.consent_service._extract_recipient_id(c)
                if rec_id and rec_id != doctor_profile_id:
                    continue
            if c.consent_type:
                scopes.add(c.consent_type.strip().upper())
        return scopes

    async def _authorize_document_access(
        self,
        user: User,
        doc: MedicalDocument,
        *,
        for_download: bool = False,
    ) -> tuple[uuid.UUID | None, str]:
        """Centralized RBAC + ownership + relationship + scope-matched consent check."""
        patient_id = await self._resolve_patient_id_for_document(doc)
        req_scope = _scope_for_document_type(doc.document_type)
        role = user.effective_role

        if role == Role.PATIENT:
            patient = await self._get_patient_profile_by_user(user.id)
            if doc.owner_user_id != user.id and doc.patient_id != patient.id:
                await self._log_denial_isolated(
                    user.id,
                    "DOCUMENT_ACCESS_DENIED",
                    str(doc.id),
                    {"reason": "CROSS_PATIENT_IDOR", "role": role.value},
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: You do not own this medical document",
                )
            return patient.id, "PATIENT_OWNER"

        if role == Role.DOCTOR:
            if not patient_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: Document has no linked patient profile",
                )
            doctor_profile = await self._get_doctor_profile_by_user(user.id)
            has_rel = await self._has_clinical_relationship(
                doctor_profile.id, patient_id
            )
            if has_rel:
                return patient_id, "CLINICAL_RELATIONSHIP"

            has_consent, _ = await self.consent_service._has_active_consent(
                patient_id, doctor_profile.id, req_scope
            )
            if not has_consent:
                patient_user_id = doc.owner_user_id or await self.db.scalar(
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
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied. The patient's consent is missing, expired, or revoked.",
                )

            await self._log_audit(
                user_id=user.id,
                action="CONSENT_ACCESSED",
                entity_id=str(doc.id),
                metadata={
                    "patient_id": str(patient_id),
                    "scope": req_scope,
                    "operation": "download" if for_download else "read",
                },
            )
            return patient_id, "CONSENT_GRANTED"

        if role == Role.SYSTEM_ADMIN:
            return patient_id, "ADMIN_SYSTEM_ADMIN"

        if role == Role.HOSPITAL_ADMIN:
            if not await self._hospital_admin_owns_patient_scope(user.id, patient_id):
                await self._log_denial_isolated(
                    user.id,
                    "DOCUMENT_ACCESS_DENIED",
                    str(doc.id),
                    {"reason": "HOSPITAL_OWNERSHIP_MISMATCH", "patient_id": str(patient_id) if patient_id else None},
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: Document does not belong to a patient in your managed hospital",
                )
            return patient_id, "ADMIN_HOSPITAL_ADMIN"

        if role == Role.LAB_ADMIN:
            if req_scope != "LAB_REPORT":
                await self._log_denial_isolated(
                    user.id,
                    "DOCUMENT_ACCESS_DENIED",
                    str(doc.id),
                    {"reason": "ROLE_SCOPE_MISMATCH", "role": role.value, "scope": req_scope},
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Laboratory administrators can only access laboratory report documents",
                )
            return patient_id, "LAB_ADMIN"

        if role == Role.PHARMACY_ADMIN:
            if req_scope != "PRESCRIPTION":
                await self._log_denial_isolated(
                    user.id,
                    "DOCUMENT_ACCESS_DENIED",
                    str(doc.id),
                    {"reason": "ROLE_SCOPE_MISMATCH", "role": role.value, "scope": req_scope},
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Pharmacy administrators can only access prescription documents",
                )
            return patient_id, "PHARMACY_ADMIN"

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Unauthorized role for medical documents",
        )

    async def _format_document(self, doc: MedicalDocument) -> VaultDocumentOut:
        report = await self.db.scalar(
            select(MedicalReport).where(MedicalReport.document_id == doc.id).limit(1)
        )
        json_prov = _parse_json_provenance(report.report_text) if report else None
        tags = parse_report_integrity_tags(report.report_text) if report else {}
        seal_present = bool((json_prov and json_prov.get("hmac_seal")) or tags.get("hmac_seal"))
        sig_scheme = (
            json_prov.get("signature_scheme")
            if json_prov and json_prov.get("signature_scheme")
            else ("HMAC-SHA256-INTEGRITY-SEAL" if tags.get("hmac_seal") else "AES-256-GCM+SHA256")
        )
        return VaultDocumentOut(
            id=doc.id,
            patient_id=doc.patient_id,
            medical_record_id=doc.medical_record_id,
            document_type=doc.document_type,
            file_name=doc.file_name,
            mime_type=doc.mime_type,
            file_size=doc.file_size,
            checksum=doc.checksum,
            uploaded_by=doc.uploaded_by,
            uploaded_at=doc.uploaded_at,
            status=doc.status,
            report_id=report.id if report else None,
            report_type=report.report_type if report else None,
            signature_scheme=sig_scheme,
            pki_digital_signature_available=False,
            integrity_seal_present=seal_present,
            created_at=doc.created_at,
        )

    async def upload_document(
        self,
        user: User,
        *,
        filename: str | None,
        data: bytes,
        document_type: str = "CLINICAL_DOCUMENT",
        patient_id: uuid.UUID | None = None,
        medical_record_id: uuid.UUID | None = None,
    ) -> VaultDocumentOut:
        norm_type = (document_type or "CLINICAL_DOCUMENT").strip().upper()
        if norm_type not in _ALLOWED_DOC_CATEGORIES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unsupported document category '{document_type}'",
            )

        role = user.effective_role
        target_patient: PatientProfile | None = None
        if role == Role.PATIENT:
            own_patient = await self._get_patient_profile_by_user(user.id)
            if patient_id and patient_id != own_patient.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only upload documents to your own vault",
                )
            target_patient = own_patient
        elif role == Role.DOCTOR:
            if not patient_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="patient_id is required for clinician uploads",
                )
            if role == Role.HOSPITAL_ADMIN:
                if not await self._hospital_admin_owns_patient_scope(user.id, patient_id):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Hospital administrators can only upload documents for patients in their managed hospital",
                    )
            target_patient = await self.db.get(PatientProfile, patient_id)
            if not target_patient:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
            doctor_profile = await self._get_doctor_profile_by_user(user.id)
            if not await self._has_clinical_relationship(doctor_profile.id, target_patient.id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="No active clinical relationship with this patient",
                )
        elif role in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN, Role.PHARMACY_ADMIN):
            if not patient_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="patient_id is required for administrative uploads",
                )
            if role == Role.LAB_ADMIN and norm_type != "LAB_REPORT":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Lab administrators can only upload LAB_REPORT documents",
                )
            if role == Role.PHARMACY_ADMIN and norm_type != "PRESCRIPTION":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Pharmacy administrators can only upload PRESCRIPTION documents",
                )
            if role == Role.HOSPITAL_ADMIN:
                if not await self._hospital_admin_owns_patient_scope(user.id, patient_id):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Hospital administrators can only upload documents for patients in their managed hospital",
                    )
            target_patient = await self.db.get(PatientProfile, patient_id)
            if not target_patient:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role for medical document upload",
            )

        if medical_record_id is not None:
            mr = await self.db.get(MedicalRecord, medical_record_id)
            if not mr:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medical record not found")
            if mr.patient_id != target_patient.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Medical record does not belong to the target patient",
                )

        safe_name, mime_type = validate_vault_document(filename, data)
        vault = EncryptedMedicalVault()
        storage_key, checksum = vault.store(data)

        duplicate = await self.db.scalar(
            select(MedicalDocument).where(
                MedicalDocument.owner_user_id == target_patient.user_id,
                MedicalDocument.checksum == checksum,
                MedicalDocument.status.in_(_ACTIVE_DOC_STATUSES),
            )
        )
        if duplicate:
            vault.delete(storage_key)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This document is already stored in the vault",
            )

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
            await self._log_audit(
                user_id=user.id,
                action="DOCUMENT_UPLOADED",
                entity_id=str(doc.id),
                metadata={
                    "patient_id": str(target_patient.id),
                    "document_type": norm_type,
                    "mime_type": mime_type,
                    "file_size": len(data),
                    "encryption": vault.cipher_algorithm,
                },
            )
            await self.db.commit()
            await self.db.refresh(doc)
        except Exception:
            await self.db.rollback()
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
    ) -> Sequence[VaultDocumentOut]:
        role = user.effective_role
        q = select(MedicalDocument).where(MedicalDocument.status.in_(_ACTIVE_DOC_STATUSES))

        if role == Role.PATIENT:
            patient = await self._get_patient_profile_by_user(user.id)
            if patient_id and patient_id != patient.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access your own medical documents",
                )
            q = q.where(
                or_(
                    MedicalDocument.patient_id == patient.id,
                    MedicalDocument.owner_user_id == user.id,
                )
            )
        elif role == Role.DOCTOR:
            doctor_profile = await self._get_doctor_profile_by_user(user.id)
            if not patient_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="patient_id query parameter is required for doctors",
                )
            q = q.where(MedicalDocument.patient_id == patient_id)
            is_related = await self._has_clinical_relationship(doctor_profile.id, patient_id)
            if not is_related:
                scopes = await self._get_active_consent_scopes(patient_id, doctor_profile.id)
                if not scopes:
                    await self._log_denial_isolated(
                        user.id,
                        "DOCUMENT_ACCESS_DENIED",
                        str(patient_id),
                        {"patient_id": str(patient_id), "reason": "NO_RELATIONSHIP_OR_CONSENT"},
                    )
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Access denied. The patient's consent is missing, expired, or revoked.",
                    )
                if document_type is not None:
                    req_scope = _scope_for_document_type(document_type)
                    allowed_by_scope, _ = await self.consent_service._has_active_consent(
                        patient_id, doctor_profile.id, req_scope
                    )
                    if not allowed_by_scope:
                        await self._log_denial_isolated(
                            user.id,
                            "DOCUMENT_ACCESS_DENIED",
                            str(patient_id),
                            {"patient_id": str(patient_id), "reason": "OUT_OF_SCOPE", "scope": req_scope},
                        )
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Access denied. Active consent does not cover this document category.",
                        )
                else:
                    allowed_doc_types = _doc_types_for_scopes(scopes)
                    if not allowed_doc_types:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Access denied. Active consent does not cover any documents.",
                        )
                    q = q.where(func.upper(MedicalDocument.document_type).in_(allowed_doc_types))
        elif role == Role.LAB_ADMIN:
            q = q.where(func.upper(MedicalDocument.document_type).in_(("LAB_REPORT", "LAB_REPORT_PDF")))
            if patient_id:
                q = q.where(MedicalDocument.patient_id == patient_id)
        elif role == Role.PHARMACY_ADMIN:
            q = q.where(func.upper(MedicalDocument.document_type) == "PRESCRIPTION")
            if patient_id:
                q = q.where(MedicalDocument.patient_id == patient_id)
        elif role == Role.SYSTEM_ADMIN:
            if patient_id:
                q = q.where(MedicalDocument.patient_id == patient_id)
        elif role == Role.HOSPITAL_ADMIN:
            managed_hids = await self._managed_hospital_ids(user.id)
            if not managed_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="No managed hospital facility is assigned to this administrator",
                )
            allowed_pats = await self._hospital_patient_ids(managed_hids)
            if patient_id:
                if patient_id not in allowed_pats:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Access denied: Patient does not belong to your managed hospital",
                    )
                q = q.where(MedicalDocument.patient_id == patient_id)
            elif allowed_pats:
                q = q.where(MedicalDocument.patient_id.in_(allowed_pats))
            else:
                return []
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized role for medical documents")

        if document_type:
            norm_dt = document_type.strip().upper()
            if norm_dt == "LAB_REPORT":
                q = q.where(func.upper(MedicalDocument.document_type).in_(("LAB_REPORT", "LAB_REPORT_PDF")))
            else:
                q = q.where(func.upper(MedicalDocument.document_type) == norm_dt)
        if medical_record_id:
            q = q.where(MedicalDocument.medical_record_id == medical_record_id)

        q = q.order_by(desc(MedicalDocument.created_at))
        docs = (await self.db.execute(q)).scalars().all()
        return [await self._format_document(d) for d in docs]

    async def get_document_metadata(self, user: User, document_id: uuid.UUID) -> VaultDocumentOut:
        doc = await self.db.get(MedicalDocument, document_id)
        if not doc or doc.status not in _ACTIVE_DOC_STATUSES:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medical document not found")
        await self._authorize_document_access(user, doc)
        await self._log_audit(
            user_id=user.id,
            action="DOCUMENT_METADATA_READ",
            entity_id=str(doc.id),
            metadata={"document_type": doc.document_type},
        )
        await self.db.commit()
        return await self._format_document(doc)

    async def retrieve_document_content(
        self,
        user: User,
        document_id: uuid.UUID,
        *,
        disposition: str = "attachment",
    ) -> tuple[MedicalDocument, bytes]:
        doc = await self.db.get(MedicalDocument, document_id)
        if not doc or doc.status not in _ACTIVE_DOC_STATUSES:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medical document not found")
        await self._authorize_document_access(user, doc, for_download=True)
        vault = EncryptedMedicalVault()
        content = vault.retrieve(doc.storage_key, expected_checksum=doc.checksum)
        action = "DOCUMENT_PREVIEWED" if disposition == "inline" else "DOCUMENT_DOWNLOADED"
        await self._log_audit(
            user_id=user.id,
            action=action,
            entity_id=str(doc.id),
            metadata={"document_type": doc.document_type, "file_size": len(content)},
        )
        await self.db.commit()
        return doc, content

    async def link_document_to_record(
        self,
        user: User,
        document_id: uuid.UUID,
        medical_record_id: uuid.UUID,
    ) -> VaultDocumentOut:
        doc = await self.db.get(MedicalDocument, document_id)
        if not doc or doc.status not in _ACTIVE_DOC_STATUSES:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medical document not found")
        patient_id, _ = await self._authorize_document_access(user, doc)
        mr = await self.db.get(MedicalRecord, medical_record_id)
        if not mr:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medical record not found")
        if patient_id and mr.patient_id != patient_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Medical record belongs to a different patient",
            )
        doc.medical_record_id = mr.id
        await self.db.flush()
        await self._log_audit(
            user_id=user.id,
            action="DOCUMENT_LINKED_TO_RECORD",
            entity_id=str(doc.id),
            metadata={"medical_record_id": str(mr.id)},
        )
        await self.db.commit()
        await self.db.refresh(doc)
        return await self._format_document(doc)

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

    async def verify_document_integrity(
        self,
        user: User,
        document_id: uuid.UUID,
        *,
        expected_sha256: str | None = None,
    ) -> DocumentIntegrityOut:
        doc = await self.db.get(MedicalDocument, document_id)
        if not doc or doc.status not in _ACTIVE_DOC_STATUSES:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medical document not found")
        await self._authorize_document_access(user, doc)

        report = await self.db.scalar(
            select(MedicalReport).where(MedicalReport.document_id == doc.id).limit(1)
        )
        json_prov = _parse_json_provenance(report.report_text) if report else None
        tags = parse_report_integrity_tags(report.report_text) if report else {}

        # Delegate lab-order PDFs generated by DiagnosticOrderService directly to its verifier
        if report and not json_prov and tags.get("order_id") and tags.get("hmac_seal"):
            diag_res = await DiagnosticOrderService(self.db).verify_report_integrity(
                user, report.id, supplied_sha256=expected_sha256
            )
            return DocumentIntegrityOut(
                document_id=doc.id,
                report_id=diag_res.report_id,
                order_id=diag_res.order_id,
                prescription_id=None,
                status=report.status,
                verified=diag_res.verified,
                integrity_status=diag_res.integrity_status,
                encryption_algorithm=EncryptedMedicalVault.cipher_algorithm,
                signature_scheme=diag_res.signature_scheme,
                pki_digital_signature_available=diag_res.pki_digital_signature_available,
                scheme_notice=diag_res.scheme_notice,
                recorded_sha256=diag_res.recorded_pdf_sha256,
                actual_sha256=diag_res.actual_pdf_sha256,
                recorded_data_sha256=diag_res.recorded_data_sha256,
                actual_data_sha256=diag_res.actual_data_sha256,
                hmac_seal_valid=diag_res.hmac_seal_valid,
                pdf_checksum_valid=diag_res.pdf_checksum_valid,
                supplied_file_match=diag_res.supplied_file_match,
                reviewed_by=report.reviewed_by,
                verified_by_name=diag_res.verified_by_name,
                reviewed_at=report.reviewed_at,
                failure_reasons=diag_res.failure_reasons,
                verified_checked_at=diag_res.verified_checked_at,
            )

        failure_reasons: list[str] = []
        pdf_checksum_valid = False
        hmac_seal_valid: bool | None = None
        actual_sha256: str | None = None
        actual_data_sha256: str | None = None
        recorded_data_sha256: str | None = json_prov.get("data_sha256") if json_prov else None
        supplied_file_match: bool | None = None

        vault = EncryptedMedicalVault()
        if not doc.storage_key:
            failure_reasons.append("Document storage key is missing.")
        else:
            try:
                encrypted = vault.resolve_path(doc.storage_key).read_bytes()
                plaintext = vault._decrypt_bytes(encrypted)
                actual_sha256 = hashlib.sha256(plaintext).hexdigest()
                if doc.checksum and hmac.compare_digest(actual_sha256, doc.checksum.lower()):
                    pdf_checksum_valid = True
                else:
                    failure_reasons.append("Decrypted file SHA-256 does not match recorded checksum.")
            except FileNotFoundError:
                failure_reasons.append("Encrypted vault file is missing from storage.")
            except (InvalidTag, InvalidToken):
                failure_reasons.append("Authenticated decryption tag failed (ciphertext tampered or wrong key).")
            except HTTPException as exc:
                failure_reasons.append(str(exc.detail))

        if expected_sha256 and actual_sha256:
            supplied_file_match = hmac.compare_digest(actual_sha256, expected_sha256.strip().lower())
            if not supplied_file_match:
                failure_reasons.append("Supplied SHA-256 digest does not match document contents.")

        if report and json_prov:
            recorded_seal = json_prov.get("hmac_seal")
            reviewed_at_iso = json_prov.get("reviewed_at") or (
                report.reviewed_at.isoformat() if report.reviewed_at else ""
            )
            signing_key = derive_vault_hmac_signing_key()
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

            if json_prov.get("prescription_id"):
                actual_data_sha256 = await self._compute_prescription_data_sha256(
                    uuid.UUID(json_prov["prescription_id"])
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

        await self._log_audit(
            user_id=user.id,
            action="DOCUMENT_INTEGRITY_VERIFIED",
            entity_id=str(doc.id),
            metadata={"verified": verified, "failures": len(failure_reasons)},
        )
        await self.db.commit()

        return DocumentIntegrityOut(
            document_id=doc.id,
            report_id=report.id if report else None,
            order_id=uuid.UUID(json_prov["lab_order_id"]) if json_prov and json_prov.get("lab_order_id") else None,
            prescription_id=(
                uuid.UUID(json_prov["prescription_id"])
                if json_prov and json_prov.get("prescription_id")
                else None
            ),
            status=report.status if report else doc.status,
            verified=verified,
            integrity_status="VERIFIED" if verified else "INTEGRITY_FAILED",
            encryption_algorithm=vault.cipher_algorithm,
            signature_scheme=(
                json_prov.get("signature_scheme")
                if json_prov and json_prov.get("signature_scheme")
                else "AES-256-GCM+SHA256"
            ),
            pki_digital_signature_available=False,
            scheme_notice=_SCHEME_NOTICE,
            recorded_sha256=doc.checksum,
            actual_sha256=actual_sha256,
            recorded_data_sha256=recorded_data_sha256,
            actual_data_sha256=actual_data_sha256,
            hmac_seal_valid=hmac_seal_valid,
            pdf_checksum_valid=pdf_checksum_valid,
            supplied_file_match=supplied_file_match,
            reviewed_by=report.reviewed_by if report else None,
            verified_by_name=verified_by_name,
            reviewed_at=report.reviewed_at if report else None,
            failure_reasons=failure_reasons,
            verified_checked_at=datetime.now(timezone.utc),
        )

    async def seal_lab_report_pdf(self, user: User, order_id: uuid.UUID) -> VaultDocumentOut:
        """Delegate lab report sealing cleanly to DiagnosticOrderService and return VaultDocumentOut."""
        meta = await DiagnosticOrderService(self.db).finalize_order_report(user, order_id)
        doc = await self.db.get(MedicalDocument, meta.document_id) if meta.document_id else None
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Finalized laboratory document could not be located",
            )
        return await self._format_document(doc)

    async def seal_prescription_pdf(self, user: User, prescription_id: uuid.UUID) -> VaultDocumentOut:
        """Generate and encrypt a provenance-sealed PDF for an issued prescription (idempotent)."""
        rx = await self.db.get(Prescription, prescription_id)
        if not rx:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found")

        role = user.effective_role
        if role == Role.DOCTOR:
            doc_profile = await self._get_doctor_profile_by_user(user.id)
            if rx.doctor_id != doc_profile.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only the prescribing doctor or authorized staff can finalize this prescription PDF",
                )
        elif role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role to finalize prescription PDF",
            )

        if rx.status == "cancelled":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot finalize a cancelled prescription",
            )

        rx_tag = f"[PRESCRIPTION_ID:{rx.id}]"
        existing_report = await self.db.scalar(
            select(MedicalReport)
            .where(
                MedicalReport.patient_id == rx.patient_id,
                MedicalReport.report_type == "prescription",
                MedicalReport.report_text.like(f"%{rx_tag}%"),
            )
            .limit(1)
        )
        if existing_report and existing_report.document_id:
            existing_doc = await self.db.scalar(
                select(MedicalDocument).where(
                    MedicalDocument.id == existing_report.document_id,
                    MedicalDocument.status.in_(_ACTIVE_DOC_STATUSES),
                )
            )
            if existing_doc:
                return await self._format_document(existing_doc)

        vault = EncryptedMedicalVault()

        patient_profile = await self.db.get(PatientProfile, rx.patient_id)
        if not patient_profile:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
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
            select(MedicalRecord)
            .where(
                MedicalRecord.patient_id == rx.patient_id,
                MedicalRecord.record_type == "prescription",
                MedicalRecord.description.like(f"%{rx_tag}%"),
            )
            .limit(1)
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
                derive_vault_hmac_signing_key(),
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
            await self._log_audit(
                user_id=user.id,
                action="PRESCRIPTION_PDF_SEALED",
                entity_id=str(doc.id),
                metadata={
                    "prescription_id": str(rx.id),
                    "patient_id": str(patient_profile.id),
                    "report_id": str(report_id),
                },
            )
            await self.db.commit()
            await self.db.refresh(doc)
        except Exception:
            await self.db.rollback()
            vault.delete(storage_key)
            raise

        return await self._format_document(doc)

    async def get_document_id_for_prescription(self, prescription_id: uuid.UUID) -> uuid.UUID:
        rx_tag = f"[PRESCRIPTION_ID:{prescription_id}]"
        report = await self.db.scalar(
            select(MedicalReport)
            .where(
                MedicalReport.report_type == "prescription",
                MedicalReport.report_text.like(f"%{rx_tag}%"),
            )
            .limit(1)
        )
        if not report or not report.document_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Finalized prescription PDF not found",
            )
        return report.document_id
