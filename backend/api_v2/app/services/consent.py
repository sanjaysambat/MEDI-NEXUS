"""MediNexus AI API v2 - Patient Consent, Governance & Regulatory Compliance Service.

Provides complete patient consent management, lifecycle revocation, anti-IDOR access,
granular scope checking, verification tokens, and compliance audit trail logging.
Zero PostgreSQL schema drift - fully compatible with the existing 'consents' table.
"""

from datetime import datetime, timedelta, timezone
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_consent_token, decode_consent_token
from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.consent import Consent
from app.models.doctor import DoctorProfile
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.schemas.consent import (
    ConsentCheckRequest,
    ConsentCheckResponse,
    ConsentCreate,
    ConsentListResponse,
    ConsentOut,
    ConsentRevokeRequest,
    ConsentScope,
    RegulatoryAttestationIn,
    RegulatoryAttestationOut,
    STANDARD_CONSENT_DISCLAIMER,
)


class ConsentService:
    """Service layer managing patient consent lifecycle, governance, and compliance."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # -------------------------------------------------------------------------
    # Internal Helpers
    # -------------------------------------------------------------------------

    async def _log_audit(
        self,
        user_id: uuid.UUID | None,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Write an immutable entry to the audit_logs table."""
        try:
            entry = AuditLog(
                id=uuid.uuid4(),
                user_id=user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                log_metadata=details,
            )
            self.db.add(entry)
            await self.db.commit()
        except Exception:
            # Audit logging failure must not crash primary query in case of rollback
            await self.db.rollback()

    async def _get_patient_profile(self, user_id: uuid.UUID) -> PatientProfile | None:
        """Fetch patient profile associated with user_id."""
        q = select(PatientProfile).where(PatientProfile.user_id == user_id)
        return (await self.db.execute(q)).scalar_one_or_none()

    async def _get_doctor_profile(self, user_id: uuid.UUID) -> DoctorProfile | None:
        """Fetch doctor profile associated with user_id."""
        q = select(DoctorProfile).where(DoctorProfile.user_id == user_id)
        return (await self.db.execute(q)).scalar_one_or_none()

    async def _has_clinical_relationship(
        self, doctor_profile_id: uuid.UUID, patient_profile_id: uuid.UUID | None
    ) -> bool:
        """Verify if doctor has an active or past appointment with patient."""
        if not patient_profile_id:
            return False
        pat = await self.db.get(PatientProfile, patient_profile_id)
        if not pat:
            return False
        q = select(func.count(Appointment.id)).where(
            Appointment.doctor_id == doctor_profile_id,
            Appointment.patient_user_id == pat.user_id,
        )
        count = (await self.db.execute(q)).scalar() or 0
        return count > 0

    def _extract_expires_at(self, consent: Consent) -> datetime | None:
        """Extract expiration timestamp from version or calculate from granted_at."""
        if consent.version and consent.version.startswith("exp:"):
            parts = consent.version[4:].split("|", 1)
            ts_str = parts[0].strip()
            if ts_str.isdigit():
                return datetime.fromtimestamp(int(ts_str), tz=timezone.utc)
        if consent.granted_at:
            base = (
                consent.granted_at
                if consent.granted_at.tzinfo
                else consent.granted_at.replace(tzinfo=timezone.utc)
            )
            return base + timedelta(days=30)
        return None

    def _extract_purpose(self, consent: Consent) -> str | None:
        """Extract consent purpose from version string."""
        if not consent.version:
            return None
        if consent.version.startswith("exp:"):
            parts = consent.version[4:].split("|", 1)
            if len(parts) > 1 and parts[1]:
                return parts[1]
            return "Clinical consultation and care coordination"
        return consent.version

    def _extract_recipient_id(self, consent: Consent) -> uuid.UUID | None:
        """Extract recipient doctor UUID from consent source field."""
        if not consent.source:
            return None
        if consent.source.startswith("doctor:"):
            raw = consent.source.split("doctor:")[1]
            try:
                return uuid.UUID(raw)
            except (ValueError, IndexError):
                return None
        try:
            return uuid.UUID(consent.source)
        except ValueError:
            return None

    def _is_active(self, consent: Consent, expires_at: datetime | None) -> bool:
        """Determine whether consent is currently valid, unrevoked, and unexpired."""
        if not consent.granted:
            return False
        if consent.revoked_at is not None:
            return False
        if expires_at is not None:
            now = datetime.now(timezone.utc)
            exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
            if now > exp:
                return False
        return True

    async def _format_consent(self, consent: Consent) -> ConsentOut:
        """Transform ORM Consent model into full client-facing ConsentOut schema."""
        recipient_doctor_id = self._extract_recipient_id(consent)
        doctor_name: str | None = None
        doctor_specialty: str | None = None

        if recipient_doctor_id:
            doc_q = (
                select(DoctorProfile, User)
                .outerjoin(User, DoctorProfile.user_id == User.id)
                .where(DoctorProfile.id == recipient_doctor_id)
            )
            res = (await self.db.execute(doc_q)).first()
            if res:
                doc_prof, doc_usr = res
                doctor_specialty = doc_prof.specialty
                if doc_usr:
                    doctor_name = (
                        doc_usr.full_name
                        if doc_usr.full_name.startswith("Dr.")
                        else f"Dr. {doc_usr.full_name}"
                    )

        expires_at = self._extract_expires_at(consent)
        purpose = self._extract_purpose(consent)
        is_active = self._is_active(consent, expires_at)

        token: str | None = None
        if is_active and consent.patient_id and recipient_doctor_id:
            try:
                token = create_consent_token(
                    consent_id=consent.id,
                    patient_id=consent.patient_id,
                    recipient_doctor_id=recipient_doctor_id,
                    scope=consent.consent_type,
                    expires_at=expires_at,
                )
            except Exception:
                token = None

        # Standardize created_at and updated_at to UTC
        created_at = (
            consent.created_at
            if consent.created_at.tzinfo
            else consent.created_at.replace(tzinfo=timezone.utc)
        )
        updated_at = (
            consent.updated_at
            if consent.updated_at.tzinfo
            else consent.updated_at.replace(tzinfo=timezone.utc)
        )
        granted_at = (
            consent.granted_at
            if (consent.granted_at is None or consent.granted_at.tzinfo)
            else consent.granted_at.replace(tzinfo=timezone.utc)
        )
        revoked_at = (
            consent.revoked_at
            if (consent.revoked_at is None or consent.revoked_at.tzinfo)
            else consent.revoked_at.replace(tzinfo=timezone.utc)
        )

        return ConsentOut(
            id=consent.id,
            user_id=consent.user_id,
            patient_id=consent.patient_id,
            consent_type=consent.consent_type,
            granted=consent.granted,
            version=consent.version,
            purpose=purpose,
            granted_at=granted_at,
            expires_at=expires_at,
            revoked_at=revoked_at,
            is_active=is_active,
            source=consent.source,
            recipient_doctor_id=recipient_doctor_id,
            recipient_doctor_name=doctor_name,
            recipient_specialty=doctor_specialty,
            verification_token=token,
            created_at=created_at,
            updated_at=updated_at,
        )

    # -------------------------------------------------------------------------
    # Public Domain Operations
    # -------------------------------------------------------------------------

    async def grant_consent(self, user: User, data: ConsentCreate) -> ConsentOut:
        """Grant a new patient-controlled consent.
        
        Enforces patient ownership, clinician validation, expiration encoding,
        and immutable audit trail recording.
        """
        patient = await self._get_patient_profile(user.id)
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found. Complete patient profile registration first.",
            )

        source: str
        if data.recipient_doctor_id:
            # Validate target doctor exists
            doc_q = select(DoctorProfile).where(DoctorProfile.id == data.recipient_doctor_id)
            doctor = (await self.db.execute(doc_q)).scalar_one_or_none()
            if not doctor:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Target doctor profile not found.",
                )
            source = f"doctor:{data.recipient_doctor_id}"
        elif data.source:
            source = data.source
        else:
            source = "ALL"

        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(days=data.validity_days)
        exp_ts = int(expires_at.timestamp())
        purpose_tag = (data.purpose or "1.0").strip()[:18]
        version = f"exp:{exp_ts}|{purpose_tag}"[:40]

        # Check for existing active consent with identical scope and target
        existing_q = select(Consent).where(
            Consent.user_id == user.id,
            Consent.consent_type == data.consent_type,
            Consent.source == source,
            Consent.granted.is_(True),
            Consent.revoked_at.is_(None),
        )
        existing = (await self.db.execute(existing_q)).scalar_one_or_none()

        if existing:
            existing.version = version
            existing.granted_at = now
            existing.updated_at = now.replace(tzinfo=None)
            consent = existing
        else:
            consent = Consent(
                id=uuid.uuid4(),
                user_id=user.id,
                patient_id=patient.id,
                consent_type=data.consent_type,
                granted=True,
                version=version,
                granted_at=now,
                revoked_at=None,
                source=source,
                created_at=now.replace(tzinfo=None),
                updated_at=now.replace(tzinfo=None),
            )
            self.db.add(consent)

        await self.db.commit()
        await self.db.refresh(consent)

        await self._log_audit(
            user_id=user.id,
            action="CONSENT_GRANTED",
            entity_type="CONSENT",
            entity_id=str(consent.id),
            details={
                "patient_id": str(patient.id),
                "consent_type": consent.consent_type,
                "recipient_doctor_id": str(data.recipient_doctor_id) if data.recipient_doctor_id else None,
                "validity_days": data.validity_days,
            },
        )

        return await self._format_consent(consent)

    async def revoke_consent(
        self, user: User, consent_id: uuid.UUID, reason: str | None = None
    ) -> ConsentOut:
        """Revoke an active consent record.
        
        Enforces strict anti-IDOR: Patients can only revoke their own consents.
        """
        consent = await self.db.get(Consent, consent_id)
        if not consent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Consent record not found.",
            )

        actor_role = user.effective_role
        if actor_role == Role.PATIENT:
            if consent.user_id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Consent record not found.",
                )
        elif actor_role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized to revoke consent records.",
            )

        # Idempotent: If already revoked, return current state
        if not consent.granted or consent.revoked_at is not None:
            return await self._format_consent(consent)

        now = datetime.now(timezone.utc)
        consent.granted = False
        consent.revoked_at = now
        consent.updated_at = now.replace(tzinfo=None)

        self.db.add(consent)
        await self.db.commit()
        await self.db.refresh(consent)

        await self._log_audit(
            user_id=user.id,
            action="CONSENT_REVOKED",
            entity_type="CONSENT",
            entity_id=str(consent.id),
            details={"reason": reason, "revoked_by": str(user.id)},
        )

        return await self._format_consent(consent)

    async def get_consent(self, user: User, consent_id: uuid.UUID) -> ConsentOut:
        """Retrieve a single consent record with strict anti-IDOR validation."""
        consent = await self.db.get(Consent, consent_id)
        if not consent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Consent record not found.",
            )

        actor_role = user.effective_role
        if actor_role == Role.PATIENT:
            if consent.user_id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Consent record not found.",
                )
        elif actor_role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if not doc:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Doctor profile not found.",
                )
            rec_id = self._extract_recipient_id(consent)
            if rec_id and rec_id != doc.id and consent.source != "ALL":
                has_rel = await self._has_clinical_relationship(doc.id, consent.patient_id)
                if not has_rel:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Consent record not found.",
                    )
        elif actor_role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized to view consent records.",
            )

        await self._log_audit(
            user_id=user.id,
            action="CONSENT_VIEWED",
            entity_type="CONSENT",
            entity_id=str(consent.id),
            details={"viewer_role": user.role.value},
        )

        return await self._format_consent(consent)

    async def list_consents(
        self,
        user: User,
        active_only: bool = False,
        consent_type: str | None = None,
        doctor_id: uuid.UUID | None = None,
        patient_id: uuid.UUID | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> ConsentListResponse:
        """List consent records accessible to the authenticated caller."""
        q = select(Consent)

        actor_role = user.effective_role
        if actor_role == Role.PATIENT:
            q = q.where(Consent.user_id == user.id)
        elif actor_role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if not doc:
                return ConsentListResponse(
                    items=[], total=0, page=page, limit=limit, active_count=0
                )
            q = q.where(
                or_(
                    Consent.source == f"doctor:{doc.id}",
                    Consent.source == str(doc.id),
                    Consent.source == "ALL",
                    Consent.source.is_(None),
                )
            )
            if patient_id:
                q = q.where(Consent.patient_id == patient_id)
        elif user.role in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            if patient_id:
                q = q.where(Consent.patient_id == patient_id)
            if doctor_id:
                q = q.where(
                    or_(
                        Consent.source == f"doctor:{doctor_id}",
                        Consent.source == str(doctor_id),
                    )
                )
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized to list consent records.",
            )

        if consent_type:
            q = q.where(func.lower(Consent.consent_type) == consent_type.lower())

        q = q.order_by(Consent.created_at.desc())
        raw_rows = (await self.db.execute(q)).scalars().all()

        formatted_items: list[ConsentOut] = []
        active_count = 0

        for r in raw_rows:
            formatted = await self._format_consent(r)
            if formatted.is_active:
                active_count += 1
            if active_only and not formatted.is_active:
                continue
            formatted_items.append(formatted)

        total = len(formatted_items)
        offset = (page - 1) * limit
        sliced = formatted_items[offset : offset + limit]

        return ConsentListResponse(
            items=sliced,
            total=total,
            page=page,
            limit=limit,
            active_count=active_count,
        )

    async def get_consent_history(
        self,
        user: User,
        patient_id: uuid.UUID | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> ConsentListResponse:
        """Retrieve full consent history including revoked and expired records."""
        return await self.list_consents(
            user=user,
            active_only=False,
            patient_id=patient_id,
            page=page,
            limit=limit,
        )

    async def _has_active_consent(
        self,
        patient_profile_id: uuid.UUID,
        doctor_profile_id: uuid.UUID,
        required_scope: str,
    ) -> tuple[bool, Consent | None]:
        """Check whether valid active consent exists for doctor and scope."""
        q = select(Consent).where(
            Consent.patient_id == patient_profile_id,
            Consent.granted.is_(True),
            Consent.revoked_at.is_(None),
        )
        consents = (await self.db.execute(q)).scalars().all()
        now = datetime.now(timezone.utc)

        for c in consents:
            exp = self._extract_expires_at(c)
            if exp and now > exp:
                continue

            # Check doctor scoping
            if c.source and c.source != "ALL":
                rec_id = self._extract_recipient_id(c)
                if rec_id and rec_id != doctor_profile_id:
                    continue

            # Check scope (supporting canonical & legacy scope aliases)
            c_scope = c.consent_type.upper()
            r_scope = required_scope.upper()
            if c_scope == "ALL" or self._scopes_compatible(c_scope, r_scope):
                return True, c

        return False, None

    @staticmethod
    def _scopes_compatible(granted_scope: str, required_scope: str) -> bool:
        """Check whether granted consent scope satisfies the requested clinical scope."""
        g = granted_scope.strip().upper()
        r = required_scope.strip().upper()
        if g == "ALL" or g == r:
            return True
        aliases = {
            "LAB_REPORT": {"LAB_REPORT", "LAB", "DIAGNOSTIC_ACCESS"},
            "DIAGNOSTIC_ACCESS": {"LAB_REPORT", "LAB", "DIAGNOSTIC_ACCESS"},
            "PRESCRIPTION": {"PRESCRIPTION", "MEDICATION", "PRESCRIPTION_ACCESS"},
            "PRESCRIPTION_ACCESS": {"PRESCRIPTION", "MEDICATION", "PRESCRIPTION_ACCESS"},
            "MEDICAL_RECORD": {"MEDICAL_RECORD", "CLINICAL", "EHR_ACCESS", "MEDICAL_DATA_USE"},
            "CLINICAL": {"MEDICAL_RECORD", "CLINICAL", "EHR_ACCESS", "MEDICAL_DATA_USE"},
            "EHR_ACCESS": {"MEDICAL_RECORD", "CLINICAL", "EHR_ACCESS", "MEDICAL_DATA_USE", "DIAGNOSIS"},
            "MEDICAL_DATA_USE": {"MEDICAL_RECORD", "CLINICAL", "EHR_ACCESS", "MEDICAL_DATA_USE", "DIAGNOSIS"},
            "DIAGNOSIS": {"DIAGNOSIS", "EHR_ACCESS", "MEDICAL_RECORD", "MEDICAL_DATA_USE"},
        }
        return r in aliases.get(g, {g})

    async def check_consent(
        self, user: User, check_data: ConsentCheckRequest
    ) -> ConsentCheckResponse:
        """Perform a read-only authorization and consent evaluation.
        
        Evaluates hierarchy: Caller Self -> Admin -> Doctor Relationship -> Active Consent.
        Does NOT mutate database state.
        """
        now = datetime.now(timezone.utc)

        # 1. Self check: Patient accessing own profile
        if user.role == Role.PATIENT:
            patient = await self._get_patient_profile(user.id)
            if patient and patient.id == check_data.patient_id:
                resp = ConsentCheckResponse(
                    authorized=True,
                    basis="PATIENT_SELF",
                    scope=check_data.scope,
                    patient_id=check_data.patient_id,
                    doctor_id=None,
                    checked_at=now,
                )
            else:
                resp = ConsentCheckResponse(
                    authorized=False,
                    basis="FORBIDDEN_CROSS_PATIENT",
                    scope=check_data.scope,
                    patient_id=check_data.patient_id,
                    doctor_id=None,
                    checked_at=now,
                )
        # 2. System Admin check
        elif user.role == Role.SYSTEM_ADMIN:
            resp = ConsentCheckResponse(
                authorized=True,
                basis="ADMIN_GOVERNANCE",
                scope=check_data.scope,
                patient_id=check_data.patient_id,
                doctor_id=check_data.doctor_id,
                checked_at=now,
            )
        # 3. Doctor check
        elif user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            if not doc:
                resp = ConsentCheckResponse(
                    authorized=False,
                    basis="DOCTOR_PROFILE_NOT_FOUND",
                    scope=check_data.scope,
                    patient_id=check_data.patient_id,
                    doctor_id=None,
                    checked_at=now,
                )
            else:
                target_doc_id = check_data.doctor_id or doc.id
                # Check direct relationship
                has_rel = await self._has_clinical_relationship(doc.id, check_data.patient_id)
                if has_rel:
                    resp = ConsentCheckResponse(
                        authorized=True,
                        basis="DIRECT_RELATIONSHIP",
                        scope=check_data.scope,
                        patient_id=check_data.patient_id,
                        doctor_id=target_doc_id,
                        checked_at=now,
                    )
                else:
                    # Check active consent
                    has_consent, _ = await self._has_active_consent(
                        check_data.patient_id, doc.id, check_data.scope
                    )
                    if has_consent:
                        resp = ConsentCheckResponse(
                            authorized=True,
                            basis="CONSENT_GRANTED",
                            scope=check_data.scope,
                            patient_id=check_data.patient_id,
                            doctor_id=target_doc_id,
                            checked_at=now,
                        )
                    else:
                        resp = ConsentCheckResponse(
                            authorized=False,
                            basis="NO_RELATIONSHIP_OR_CONSENT",
                            scope=check_data.scope,
                            patient_id=check_data.patient_id,
                            doctor_id=target_doc_id,
                            checked_at=now,
                        )
        else:
            resp = ConsentCheckResponse(
                authorized=False,
                basis="UNAUTHORIZED_ROLE",
                scope=check_data.scope,
                patient_id=check_data.patient_id,
                doctor_id=None,
                checked_at=now,
            )

        # Audit check attempt
        await self._log_audit(
            user_id=user.id,
            action="CONSENT_CHECKED",
            entity_type="CONSENT",
            entity_id=str(check_data.patient_id),
            details={
                "scope": check_data.scope,
                "authorized": resp.authorized,
                "basis": resp.basis,
                "doctor_id": str(resp.doctor_id) if resp.doctor_id else None,
            },
        )

        return resp

    async def verify_consent_token(self, user: User, token: str) -> ConsentOut:
        """Verify a signed cryptographic consent verification token."""
        try:
            payload = decode_consent_token(token)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid or expired consent token: {exc}",
            )

        cid_str = payload.get("sub")
        if not cid_str:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Malformed consent verification token.",
            )

        try:
            consent_id = uuid.UUID(cid_str)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid consent identifier in token.",
            )

        consent = await self.db.get(Consent, consent_id)
        if not consent:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Consent record not found.",
            )

        if not consent.granted or consent.revoked_at is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Consent has been revoked or is inactive.",
            )

        if user.role == Role.DOCTOR:
            doc = await self._get_doctor_profile(user.id)
            rec_id = payload.get("recipient_id")
            if doc and rec_id and rec_id != str(doc.id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Consent token was granted to another clinician.",
                )

        return await self._format_consent(consent)

    async def record_attestation(
        self, user: User, data: RegulatoryAttestationIn
    ) -> RegulatoryAttestationOut:
        """Record an immutable compliance attestation entry in the audit log."""
        attestation_id = uuid.uuid4()
        now = datetime.now(timezone.utc)

        await self._log_audit(
            user_id=user.id,
            action="REGULATORY_ATTESTATION",
            entity_type="CONSENT",
            entity_id=str(attestation_id),
            details={
                "framework": data.framework,
                "attestation_statement": data.attestation_statement,
                "version": data.version,
                "recorded_at": now.isoformat(),
            },
        )

        return RegulatoryAttestationOut(
            attestation_id=attestation_id,
            framework=data.framework,
            user_id=user.id,
            attestation_statement=data.attestation_statement,
            version=data.version,
            recorded_at=now,
        )
