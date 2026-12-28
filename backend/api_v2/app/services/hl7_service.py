"""MediNexus AI API v2 - Phase 21 HL7 v2 Interoperability Ingestion & Validation Service.

Provides safe pipe-delimited HL7 v2 message parsing (MSH, PID, PV1, ORC, OBR, OBX),
configurable message type enforcement, patient/hospital mapping checks, SHA-256 &
MSH-10 deduplication, deterministic HL7 ACK (AA/AE/AR) construction, and audit logs.
External MLLP/TCP socket listeners are NOT claimed active unless externally configured.
"""

from datetime import datetime, timezone
import hashlib
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.audit import AuditLog
from app.models.enterprise_integration import Hl7MessageReceipt
from app.models.hospital import Hospital
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.schemas.enterprise_integration import Hl7IngestIn, Hl7ReceiptOut
from app.services.clinical_access import ClinicalAccessHelper
from app.services.telemetry_observability import IntegrationObservabilityService

DEFAULT_ALLOWED_HL7_TYPES = {"ADT^A01", "ADT^A04", "ADT^A08", "ORM^O01", "ORU^R01"}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def build_hl7_ack(
    *,
    ack_code: str,
    message_control_id: str,
    sending_app: str,
    sending_fac: str,
    error_text: str | None = None,
) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    ack_id = f"ACK-{ts}-{uuid.uuid4().hex[:6].upper()}"
    msh = f"MSH|^~\\&|MEDINEXUS|HOSP|{sending_app or 'EXT'}|{sending_fac or 'FAC'}|{ts}||ACK|{ack_id}|P|2.5"
    if error_text:
        clean_err = error_text.replace("\r", " ").replace("\n", " ").replace("|", "/")[:180]
        msa = f"MSA|{ack_code}|{message_control_id}|{clean_err}"
    else:
        msa = f"MSA|{ack_code}|{message_control_id}"
    return f"{msh}\r{msa}"


class Hl7InteroperabilityService:
    """Service parsing, validating, deduplicating, and acknowledging HL7 v2 clinical messages."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.access = ClinicalAccessHelper(db)
        self.telemetry = IntegrationObservabilityService(db)

    async def _resolve_hospital_id(
        self, actor: User, requested_hospital_id: uuid.UUID | None
    ) -> uuid.UUID:
        role = actor.effective_role
        if role == Role.SYSTEM_ADMIN:
            if not requested_hospital_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="hospital_id is required for SYSTEM_ADMIN HL7 ingestion",
                )
            return requested_hospital_id
        if role == Role.HOSPITAL_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor)
            if not owned:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Hospital admin has no hospital")
            if requested_hospital_id and requested_hospital_id not in owned:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital HL7 ingestion forbidden")
            return requested_hospital_id or next(iter(owned))
        if role in (Role.DOCTOR, Role.LAB_ADMIN, Role.NURSE):
            hids = await self.access.get_staff_hospital_ids(actor)
            if not hids:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff user has no hospital binding")
            if requested_hospital_id and requested_hospital_id not in hids:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital HL7 ingestion forbidden")
            return requested_hospital_id or next(iter(hids))
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for HL7 ingestion")

    async def ingest_message(self, actor: User, payload: Hl7IngestIn) -> Hl7ReceiptOut:
        hospital_id = await self._resolve_hospital_id(actor, payload.hospital_id)
        hospital = await self.db.get(Hospital, hospital_id)
        if not hospital:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")

        raw = payload.raw_message.replace("\r\n", "\r").replace("\n", "\r").strip()
        segments = [seg.strip() for seg in raw.split("\r") if seg.strip()]
        payload_sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()

        # Check exact payload deduplication
        existing_hash = await self.db.scalar(
            select(Hl7MessageReceipt).where(
                Hl7MessageReceipt.hospital_id == hospital_id,
                Hl7MessageReceipt.payload_sha256 == payload_sha,
            )
        )
        if existing_hash is not None:
            return Hl7ReceiptOut.model_validate(existing_hash)

        allowed_types = (
            {t.strip().upper() for t in payload.allowed_message_types if t.strip()}
            if payload.allowed_message_types
            else DEFAULT_ALLOWED_HL7_TYPES
        )

        errors: list[str] = []
        msg_type = "UNKNOWN"
        trigger_event = "UNKNOWN"
        control_id = f"UNPARSED-{uuid.uuid4().hex[:8].upper()}"
        sending_app: str | None = None
        sending_fac: str | None = None
        mapped_patient_id: uuid.UUID | None = None
        parsed_segments: list[str] = []

        if not segments or not segments[0].startswith("MSH|"):
            errors.append("Missing required MSH header segment with '|' delimiter")
        else:
            msh_fields = segments[0].split("|")
            if len(msh_fields) < 12:
                errors.append("MSH segment has fewer than 12 required HL7 v2 fields")
            else:
                if not msh_fields[1].startswith("^~"):
                    errors.append("Invalid MSH-2 encoding characters (expected ^~\\&)")
                sending_app = (msh_fields[2] or "").strip() or None
                sending_fac = (msh_fields[3] or "").strip() or None
                msh9 = (msh_fields[8] or "").strip().split("^")
                msg_type = (msh9[0] if len(msh9) >= 1 and msh9[0] else "UNKNOWN").upper()
                trigger_event = (msh9[1] if len(msh9) >= 2 and msh9[1] else "UNKNOWN").upper()
                composite_type = f"{msg_type}^{trigger_event}"
                if composite_type not in allowed_types:
                    errors.append(f"Unsupported or disallowed HL7 message type '{composite_type}'")
                raw_ctrl = (msh_fields[9] or "").strip()
                if not raw_ctrl:
                    errors.append("Missing MSH-10 Message Control ID")
                else:
                    control_id = raw_ctrl[:80]
                version_id = (msh_fields[11] or "").strip().split("^")[0]
                if not version_id.startswith("2."):
                    errors.append(f"Unsupported HL7 version '{version_id}'; expected 2.x")

        # Deduplicate by hospital + MSH-10 Message Control ID
        existing_ctrl = await self.db.scalar(
            select(Hl7MessageReceipt).where(
                Hl7MessageReceipt.hospital_id == hospital_id,
                Hl7MessageReceipt.message_control_id == control_id,
            )
        )
        if existing_ctrl is not None:
            return Hl7ReceiptOut.model_validate(existing_ctrl)

        pid_segment = next((s for s in segments if s.startswith("PID|")), None)
        if pid_segment is None:
            errors.append("Missing required PID patient identification segment")
        else:
            pid_fields = pid_segment.split("|")
            raw_pid = (pid_fields[3].split("^")[0].strip() if len(pid_fields) > 3 else "")
            if not raw_pid:
                errors.append("Missing PID-3 patient identifier")
            else:
                try:
                    cand_uuid = uuid.UUID(raw_pid)
                    pat = await self.db.get(PatientProfile, cand_uuid)
                    if pat is not None:
                        mapped_patient_id = pat.id
                    else:
                        errors.append(f"PID-3 patient UUID '{raw_pid}' not found in MediNexus")
                except ValueError:
                    errors.append("PID-3 must resolve to a valid MediNexus PatientProfile UUID")

        for seg in segments:
            seg_name = seg.split("|", 1)[0]
            parsed_segments.append(seg_name)
            if msg_type in ("ORM", "ORU") and seg_name == "OBR":
                obr_fields = seg.split("|")
                if len(obr_fields) < 5 or not obr_fields[4].strip():
                    errors.append("OBR-4 Universal Service Identifier is required for ORM/ORU")

        if msg_type in ("ORM", "ORU") and "OBR" not in parsed_segments:
            errors.append(f"OBR observation request segment is required for {msg_type} messages")

        if errors:
            validation_status = "REJECTED"
            ack_code = "AR" if any("Unsupported" in e or "Missing required MSH" in e for e in errors) else "AE"
        else:
            validation_status = "ACCEPTED"
            ack_code = "AA"

        ack_payload = build_hl7_ack(
            ack_code=ack_code,
            message_control_id=control_id,
            sending_app=sending_app or "",
            sending_fac=sending_fac or "",
            error_text="; ".join(errors) if errors else None,
        )

        receipt = Hl7MessageReceipt(
            id=uuid.uuid4(),
            hospital_id=hospital_id,
            patient_id=mapped_patient_id,
            message_control_id=control_id,
            payload_sha256=payload_sha,
            message_type=msg_type,
            trigger_event=trigger_event,
            sending_application=sending_app,
            sending_facility=sending_fac,
            validation_status=validation_status,
            ack_code=ack_code,
            ack_payload=ack_payload,
            parsed_summary_json={
                "segments": parsed_segments,
                "mllp_external_listener_configured": bool(
                    (get_settings().HL7_MLLP_HOST or "").strip() and get_settings().HL7_MLLP_PORT
                ),
            },
            errors_json=errors if errors else None,
            ingested_by_user_id=actor.id,
        )
        self.db.add(receipt)
        try:
            await self.db.flush()
        except IntegrityError:
            await self.db.rollback()
            dup = await self.db.scalar(
                select(Hl7MessageReceipt).where(
                    Hl7MessageReceipt.hospital_id == hospital_id,
                    or_(
                        Hl7MessageReceipt.message_control_id == control_id,
                        Hl7MessageReceipt.payload_sha256 == payload_sha,
                    ),
                )
            )
            if dup is not None:
                return Hl7ReceiptOut.model_validate(dup)
            raise

        await self.telemetry.record_outcome(
            "HL7_MLLP",
            status="HEALTHY" if validation_status == "ACCEPTED" else "DEGRADED",
            error_summary="; ".join(errors)[:250] if errors else None,
        )

        # HIPAA-safe audit entry: zero raw HL7 PHI text
        self.db.add(
            AuditLog(
                id=uuid.uuid4(),
                user_id=actor.id,
                action="HL7_V2_MESSAGE_INGESTED",
                entity_type="hl7_message_receipts",
                entity_id=str(receipt.id),
                log_metadata={
                    "hospital_id": str(hospital_id),
                    "message_type": f"{msg_type}^{trigger_event}",
                    "message_control_id": control_id,
                    "ack_code": ack_code,
                    "validation_status": validation_status,
                },
            )
        )
        await self.db.commit()
        await self.db.refresh(receipt)
        return Hl7ReceiptOut.model_validate(receipt)

    async def list_receipts(self, actor: User, *, limit: int = 50) -> list[Hl7ReceiptOut]:
        stmt = select(Hl7MessageReceipt).order_by(desc(Hl7MessageReceipt.created_at)).limit(limit)
        if actor.effective_role != Role.SYSTEM_ADMIN:
            hospital_id = await self._resolve_hospital_id(actor, None)
            stmt = stmt.where(Hl7MessageReceipt.hospital_id == hospital_id)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [Hl7ReceiptOut.model_validate(r) for r in rows]
