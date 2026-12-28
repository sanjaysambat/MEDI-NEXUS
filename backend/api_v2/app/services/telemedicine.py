"""MediNexus AI API v2 - Telemedicine & Secure Real-Time Communication Service.

Implements domain business logic for:
- Appointment-linked video consultation session lifecycle (SCHEDULED, WAITING, PATIENT_JOINED, DOCTOR_JOINED, IN_PROGRESS, COMPLETED, CANCELLED, EXPIRED)
- Participant authorization (patient, assigned doctor, facility-scoped hospital admin, system admin)
- Dual-ownership appointment verification and anti-IDOR protections
- Secure session join flow with WebRTC control-plane capability metadata and ICE server parameters
- End-to-end encrypted consultation messaging with idempotency and rate limiting
- Clinician-authored clinical consultation notes (SOAP notes: complaints, symptoms, observations, assessment, plan)
- Clinical evidence linkage (EHR medical records, prescriptions, diagnostic reports) with patient boundary validation
- Emergency consultation escalation integrated with regional EMS guidance
- Comprehensive HIPAA-compliant audit trail recording (strictly omitting raw message bodies)
"""

import base64
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload

from app.core.config import get_settings
from app.core.security import create_signaling_token
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.audit import AuditLog
from app.models.diagnostic_report import DiagnosticReport, MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.prescription import Prescription
from app.models.telemedicine import (
    TelemedicineClinicalNote,
    TelemedicineConversation,
    TelemedicineConversationParticipant,
    TelemedicineMessage,
    TelemedicineSession,
)
from app.models.user import Role, User
from app.schemas.telemedicine import (
    ConversationListResponse,
    ConversationOut,
    DEFAULT_ICE_SERVERS,
    MessageOut,
    MessagePage,
    STANDARD_TELEMEDICINE_DISCLAIMER,
    TelemedicineAppointmentListResponse,
    TelemedicineAppointmentOut,
    TelemedicineClinicalNoteIn,
    TelemedicineClinicalNoteOut,
    TelemedicineEHRLinkIn,
    TelemedicineEHRLinkOut,
    TelemedicineEmergencyEscalationIn,
    TelemedicineEmergencyEscalationOut,
    TelemedicineIceConfigResponse,
    TelemedicineJoinResponse,
    TelemedicineProviderStatus,
    TelemedicineSessionListResponse,
    TelemedicineSessionOut,
)

SESSION_WINDOW_BEFORE = timedelta(minutes=15)
MESSAGE_RATE_WINDOW = timedelta(minutes=1)
MAX_MESSAGES_PER_MINUTE = 30


def _now_utc() -> datetime:
    """Return current naive UTC datetime."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _supports_video(doctor: DoctorProfile) -> bool:
    """Check if practitioner profile indicates telemedicine consultation capability."""
    raw = getattr(doctor, "consultation_modes", None) or ""
    modes = {m.strip().lower() for m in raw.split(",") if m.strip()}
    if not modes:
        return True
    return bool({"video", "both", "telemedicine"} & modes)


def _build_ice_configuration(
    *,
    user_id: uuid.UUID | None = None,
    session_id: uuid.UUID | None = None,
    include_turn_credentials: bool = False,
) -> dict[str, Any]:
    """Build sanitized WebRTC ICE configuration from environment settings.

    Never hardcodes TURN credentials and never emits raw static/shared secrets into
    unauthenticated or non-session endpoints. Uses RFC 5769 / Coturn short-lived HMAC-SHA1
    ephemeral credentials when WEBRTC_TURN_SHARED_SECRET is configured.
    """
    settings = get_settings()

    raw_stun = getattr(settings, "WEBRTC_STUN_URLS", []) or []
    stun_urls = [u for u in raw_stun if isinstance(u, str) and u.lower().startswith(("stun:", "stuns:"))]
    raw_turn = getattr(settings, "WEBRTC_TURN_URLS", []) or []
    turn_urls = [u for u in raw_turn if isinstance(u, str) and u.lower().startswith(("turn:", "turns:"))]

    ice_servers: list[dict[str, Any]] = []
    if stun_urls:
        ice_servers.append({"urls": stun_urls})

    stun_configured = len(stun_urls) > 0
    stun_status = "CONFIGURED" if stun_configured else "NOT CONNECTED"

    shared_secret = (getattr(settings, "WEBRTC_TURN_SHARED_SECRET", None) or "").strip() or None
    static_user = (getattr(settings, "WEBRTC_TURN_USERNAME", None) or "").strip() or None
    static_cred = (getattr(settings, "WEBRTC_TURN_CREDENTIAL", None) or "").strip() or None
    turn_verified = bool(getattr(settings, "WEBRTC_TURN_VERIFIED", False))
    ttl_seconds = max(60, min(int(getattr(settings, "WEBRTC_TURN_CREDENTIAL_TTL_SECONDS", 300) or 300), 3600))

    turn_configured = False
    credential_type = "none"
    expires_at: datetime | None = None

    if turn_urls and shared_secret:
        turn_configured = True
        credential_type = "ephemeral_hmac"
        if include_turn_credentials and user_id is not None and session_id is not None:
            now_utc = datetime.now(timezone.utc)
            exp_dt = now_utc + timedelta(seconds=ttl_seconds)
            expires_at = exp_dt.replace(tzinfo=None)
            turn_username = f"{int(exp_dt.timestamp())}:{user_id}:{session_id}"
            digest = hmac.new(
                shared_secret.encode("utf-8"),
                turn_username.encode("utf-8"),
                hashlib.sha1,
            ).digest()
            turn_credential = base64.b64encode(digest).decode("ascii")
            ice_servers.append(
                {
                    "urls": turn_urls,
                    "username": turn_username,
                    "credential": turn_credential,
                }
            )
    elif turn_urls and static_user and static_cred:
        turn_configured = True
        credential_type = "static_env"
        if include_turn_credentials:
            ice_servers.append(
                {
                    "urls": turn_urls,
                    "username": static_user,
                    "credential": static_cred,
                }
            )

    if not turn_configured:
        turn_status = "NOT CONNECTED"
    elif turn_verified:
        turn_status = "CONNECTED"
    else:
        turn_status = "CONFIGURED_UNVERIFIED"

    return {
        "ice_servers": ice_servers,
        "stun_configured": stun_configured,
        "stun_status": stun_status,
        "turn_configured": turn_configured,
        "turn_status": turn_status,
        "credential_type": credential_type,
        "ttl_seconds": ttl_seconds if credential_type == "ephemeral_hmac" and include_turn_credentials else None,
        "expires_at": expires_at,
    }


class TelemedicineService:
    """Domain service managing telemedicine consultations, WebRTC signaling metadata, and secure chat."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _log_audit(
        self,
        user_id: uuid.UUID | None,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Append an audit log entry for HIPAA / regulatory compliance."""
        entry = AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            log_metadata=metadata,
        )
        self.db.add(entry)

    # -----------------------------------------------------------------------
    # Internal Helpers & Authorization
    # -----------------------------------------------------------------------

    async def _get_doctor_profile(self, user_id: uuid.UUID) -> DoctorProfile | None:
        """Look up doctor profile by user ID."""
        q = select(DoctorProfile).where(DoctorProfile.user_id == user_id)
        return (await self.db.execute(q)).scalar_one_or_none()

    async def _get_patient_profile(self, user_id: uuid.UUID) -> PatientProfile | None:
        """Look up patient profile by user ID."""
        q = select(PatientProfile).where(PatientProfile.user_id == user_id)
        return (await self.db.execute(q)).scalar_one_or_none()

    async def _authorize_session_access(
        self,
        user: User,
        session: TelemedicineSession,
        allow_hospital_admin: bool = True,
    ) -> Appointment:
        """Enforce dual ownership and participant scoping for a telemedicine session.

        Raises HTTP 404 for unrelated users to prevent resource enumeration.
        """
        appointment = await self.db.get(Appointment, session.appointment_id)
        if not appointment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        if user.role == Role.SYSTEM_ADMIN:
            return appointment

        if user.role == Role.PATIENT:
            if session.patient_user_id == user.id:
                return appointment
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        if user.role == Role.DOCTOR:
            doctor = await self._get_doctor_profile(user.id)
            if doctor and session.doctor_id == doctor.id:
                return appointment
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        if user.role == Role.HOSPITAL_ADMIN and allow_hospital_admin:
            # Check hospital facility scoping
            doctor = await self.db.get(DoctorProfile, session.doctor_id)
            if doctor and doctor.hospital_id:
                hosp = await self.db.get(Hospital, doctor.hospital_id)
                if hosp and hosp.admin_user_id == user.id:
                    return appointment
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

    async def _sync_session_status(self, session: TelemedicineSession, appointment: Appointment) -> None:
        """Synchronize session status with scheduled timing and appointment cancellations."""
        now = _now_utc()

        # Check appointment status sync
        if appointment.status == AppointmentStatus.CANCELLED:
            if session.status != "CANCELLED":
                session.status = "CANCELLED"
                session.updated_at = now
            return

        if appointment.status in (AppointmentStatus.COMPLETED, AppointmentStatus.NO_SHOW):
            if session.status in ("SCHEDULED", "WAITING"):
                session.status = "EXPIRED"
                session.updated_at = now
            return

        # Time-based expiration
        if session.status in ("SCHEDULED", "WAITING", "PATIENT_JOINED", "DOCTOR_JOINED"):
            if now > appointment.end_time:
                session.status = "EXPIRED"
                session.updated_at = now
            elif now >= appointment.start_time - SESSION_WINDOW_BEFORE and session.status == "SCHEDULED":
                session.status = "WAITING"
                session.updated_at = now

    # -----------------------------------------------------------------------
    # 1. Provider Status
    # -----------------------------------------------------------------------

    async def get_provider_status(self) -> TelemedicineProviderStatus:
        """Return WebRTC media layer configuration and platform signaling disclaimers."""
        ice_meta = _build_ice_configuration(include_turn_credentials=False)
        return TelemedicineProviderStatus(
            ice_servers=ice_meta["ice_servers"],
            stun_configured=ice_meta["stun_configured"],
            stun_status=ice_meta["stun_status"],
            turn_configured=ice_meta["turn_configured"],
            turn_status=ice_meta["turn_status"],
        )

    # -----------------------------------------------------------------------
    # 2. Eligible Appointments
    # -----------------------------------------------------------------------

    async def list_eligible_appointments(
        self,
        user: User,
        page: int = 1,
        limit: int = 20,
    ) -> TelemedicineAppointmentListResponse:
        """List confirmed telemedicine appointments for the authenticated user."""
        now = _now_utc()
        q = select(Appointment).where(
            func.upper(Appointment.appointment_type) == AppointmentType.TELEMEDICINE.value,
            Appointment.status.not_in([AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW]),
            Appointment.end_time >= now - SESSION_WINDOW_BEFORE,
        )

        if user.role == Role.PATIENT:
            q = q.where(Appointment.patient_user_id == user.id)
        elif user.role == Role.DOCTOR:
            doctor = await self._get_doctor_profile(user.id)
            if not doctor:
                return TelemedicineAppointmentListResponse(items=[], total=0, page=page, page_size=limit)
            q = q.where(Appointment.doctor_id == doctor.id)
        elif user.role != Role.SYSTEM_ADMIN:
            return TelemedicineAppointmentListResponse(items=[], total=0, page=page, page_size=limit)

        q = q.options(lazyload("*")).order_by(Appointment.start_time.asc())
        all_appts = (await self.db.execute(q)).scalars().all()

        # Batch-load related DoctorProfile, User, Hospital, and TelemedicineSession in O(1) queries (without selectin cascades)
        appt_ids = [a.id for a in all_appts]
        doc_ids = list({a.doctor_id for a in all_appts if a.doctor_id})
        patient_uid_set = {a.patient_user_id for a in all_appts if a.patient_user_id}

        doc_map: dict[uuid.UUID, DoctorProfile] = {}
        if doc_ids:
            docs_rows = (
                await self.db.execute(select(DoctorProfile).options(lazyload("*")).where(DoctorProfile.id.in_(doc_ids)))
            ).scalars().all()
            doc_map = {d.id: d for d in docs_rows}

        user_ids_to_load = patient_uid_set | {d.user_id for d in doc_map.values() if d.user_id}
        user_map: dict[uuid.UUID, User] = {}
        if user_ids_to_load:
            u_rows = (
                await self.db.execute(select(User).options(lazyload("*")).where(User.id.in_(user_ids_to_load)))
            ).scalars().all()
            user_map = {u.id: u for u in u_rows}

        hosp_ids = list({d.hospital_id for d in doc_map.values() if d.hospital_id})
        hosp_map: dict[uuid.UUID, Hospital] = {}
        if hosp_ids:
            h_rows = (
                await self.db.execute(select(Hospital).options(lazyload("*")).where(Hospital.id.in_(hosp_ids)))
            ).scalars().all()
            hosp_map = {h.id: h for h in h_rows}

        sess_map: dict[uuid.UUID, TelemedicineSession] = {}
        if appt_ids:
            s_rows = (
                await self.db.execute(
                    select(TelemedicineSession).options(lazyload("*")).where(TelemedicineSession.appointment_id.in_(appt_ids))
                )
            ).scalars().all()
            sess_map = {s.appointment_id: s for s in s_rows}

        items: list[TelemedicineAppointmentOut] = []
        for appt in all_appts:
            doc = doc_map.get(appt.doctor_id)
            if not doc or doc.verification != VerificationStatus.VERIFIED or not _supports_video(doc):
                continue

            doc_user = user_map.get(doc.user_id)
            patient_user = user_map.get(appt.patient_user_id)
            hosp = hosp_map.get(doc.hospital_id) if doc.hospital_id else None

            session = sess_map.get(appt.id)
            if session:
                await self._sync_session_status(session, appt)

            items.append(
                TelemedicineAppointmentOut(
                    appointment_id=appt.id,
                    appointment_status=appt.status.value,
                    appointment_type=appt.appointment_type,
                    scheduled_start=appt.start_time,
                    scheduled_end=appt.end_time,
                    patient_name=patient_user.full_name if patient_user else None,
                    doctor_name=doc_user.full_name if doc_user else "Doctor",
                    doctor_specialty=doc.specialty,
                    hospital_name=hosp.name if hosp else None,
                    session_id=session.id if session else None,
                    session_status=session.status if session else None,
                )
            )

        total = len(items)
        start = (page - 1) * limit
        return TelemedicineAppointmentListResponse(
            items=items[start : start + limit],
            total=total,
            page=page,
            page_size=limit,
        )

    # -----------------------------------------------------------------------
    # 3. Session Domain & Lifecycle
    # -----------------------------------------------------------------------

    async def create_session(
        self,
        user: User,
        appointment_id: uuid.UUID,
    ) -> TelemedicineSessionOut:
        """Create or retrieve a telemedicine session for an authorized appointment."""
        appointment = await self.db.get(Appointment, appointment_id)
        if not appointment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")

        doctor = await self.db.get(DoctorProfile, appointment.doctor_id)
        if not doctor:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor profile not found")

        # Authorization: Must be the patient, assigned doctor, or system admin
        if user.role == Role.PATIENT and appointment.patient_user_id != user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
        elif user.role == Role.DOCTOR and doctor.user_id != user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
        elif user.role not in (Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        # Validate appointment mode
        if appointment.appointment_type.upper() != AppointmentType.TELEMEDICINE.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A telemedicine appointment is required for video consultation sessions",
            )

        # Validate doctor verification and consultation capability
        if doctor.verification != VerificationStatus.VERIFIED:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Practitioner is not verified for telemedicine consultations",
            )
        if not _supports_video(doctor):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Practitioner profile does not list telemedicine consultations",
            )

        # Validate appointment lifecycle state
        if appointment.status in (AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW, AppointmentStatus.COMPLETED):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Appointment is no longer active for consultation",
            )

        # Idempotent: return existing session if already created
        session_q = select(TelemedicineSession).where(TelemedicineSession.appointment_id == appointment.id)
        session = (await self.db.execute(session_q)).scalar_one_or_none()

        now = _now_utc()
        if not session:
            session = TelemedicineSession(
                appointment_id=appointment.id,
                patient_user_id=appointment.patient_user_id,
                doctor_id=appointment.doctor_id,
                provider="WEBRTC",
                provider_session_id=f"medinexus-room-{uuid.uuid4().hex[:12]}",
                status="SCHEDULED",
                scheduled_start=appointment.start_time,
                scheduled_end=appointment.end_time,
                created_at=now,
                updated_at=now,
            )
            self.db.add(session)
            try:
                await self.db.flush()
            except IntegrityError:
                await self.db.rollback()
                session = (await self.db.execute(session_q)).scalar_one_or_none()
                if not session:
                    raise

            # Auto-create consultation conversation thread
            conv_q = select(TelemedicineConversation).where(TelemedicineConversation.appointment_id == appointment.id)
            conv = (await self.db.execute(conv_q)).scalar_one_or_none()
            if not conv:
                conv = TelemedicineConversation(
                    appointment_id=appointment.id,
                    session_id=session.id,
                    patient_user_id=appointment.patient_user_id,
                    doctor_user_id=doctor.user_id,
                    created_at=now,
                    updated_at=now,
                )
                self.db.add(conv)
                await self.db.flush()
                self.db.add_all([
                    TelemedicineConversationParticipant(conversation_id=conv.id, user_id=appointment.patient_user_id, created_at=now, updated_at=now),
                    TelemedicineConversationParticipant(conversation_id=conv.id, user_id=doctor.user_id, created_at=now, updated_at=now),
                ])

            await self._log_audit(
                user.id,
                "TELEMEDICINE_SESSION_CREATED",
                "telemedicine_session",
                str(session.id),
                {"appointment_id": str(appointment.id)},
            )
            await self.db.commit()
            await self.db.refresh(session)
        else:
            await self._sync_session_status(session, appointment)
            await self.db.commit()
            await self.db.refresh(session)

        return await self._build_session_out(session, appointment, doctor)

    async def get_session(self, user: User, session_id: uuid.UUID) -> TelemedicineSessionOut:
        """Retrieve details of an authorized telemedicine session."""
        session = await self.db.get(TelemedicineSession, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        appointment = await self._authorize_session_access(user, session)
        doctor = await self.db.get(DoctorProfile, session.doctor_id)

        await self._sync_session_status(session, appointment)
        await self._log_audit(
            user.id,
            "TELEMEDICINE_SESSION_VIEWED",
            "telemedicine_session",
            str(session.id),
        )
        await self.db.commit()

        return await self._build_session_out(session, appointment, doctor)

    async def list_sessions(
        self,
        user: User,
        page: int = 1,
        limit: int = 20,
    ) -> TelemedicineSessionListResponse:
        """List telemedicine sessions scoped to user role."""
        q = select(TelemedicineSession)

        if user.role == Role.PATIENT:
            q = q.where(TelemedicineSession.patient_user_id == user.id)
        elif user.role == Role.DOCTOR:
            doctor = await self._get_doctor_profile(user.id)
            if not doctor:
                return TelemedicineSessionListResponse(items=[], total=0, page=page, page_size=limit)
            q = q.where(TelemedicineSession.doctor_id == doctor.id)
        elif user.role == Role.HOSPITAL_ADMIN:
            # Facility-scoped sessions
            hosp_q = select(Hospital).where(Hospital.admin_user_id == user.id)
            hosp = (await self.db.execute(hosp_q)).scalar_one_or_none()
            if not hosp:
                return TelemedicineSessionListResponse(items=[], total=0, page=page, page_size=limit)
            doc_ids_q = select(DoctorProfile.id).where(DoctorProfile.hospital_id == hosp.id)
            doc_ids = (await self.db.execute(doc_ids_q)).scalars().all()
            q = q.where(TelemedicineSession.doctor_id.in_(doc_ids))
        elif user.role != Role.SYSTEM_ADMIN:
            return TelemedicineSessionListResponse(items=[], total=0, page=page, page_size=limit)

        q = q.order_by(TelemedicineSession.scheduled_start.desc())
        all_sessions = (await self.db.execute(q)).scalars().all()

        items: list[TelemedicineSessionOut] = []
        for s in all_sessions:
            appt = s.appointment
            if appt:
                await self._sync_session_status(s, appt)
                doc = s.doctor
                items.append(await self._build_session_out(s, appt, doc))

        await self.db.commit()
        total = len(items)
        start = (page - 1) * limit
        return TelemedicineSessionListResponse(
            items=items[start : start + limit],
            total=total,
            page=page,
            page_size=limit,
        )

    async def start_session(self, user: User, session_id: uuid.UUID) -> TelemedicineSessionOut:
        """Explicitly transition session to IN_PROGRESS state."""
        session = await self.db.get(TelemedicineSession, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        appointment = await self._authorize_session_access(user, session, allow_hospital_admin=False)
        doctor = await self.db.get(DoctorProfile, session.doctor_id)

        if session.status in ("COMPLETED", "CANCELLED", "EXPIRED"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot start session in terminal state '{session.status}'",
            )

        now = _now_utc()
        session.status = "IN_PROGRESS"
        if not session.actual_start:
            session.actual_start = now
        session.updated_at = now

        await self._log_audit(
            user.id,
            "TELEMEDICINE_SESSION_STARTED",
            "telemedicine_session",
            str(session.id),
        )
        await self.db.commit()
        await self.db.refresh(session)

        return await self._build_session_out(session, appointment, doctor)

    async def join_session(self, user: User, session_id: uuid.UUID) -> TelemedicineJoinResponse:
        """Authorize participant join flow and return WebRTC room configuration."""
        session = await self.db.get(TelemedicineSession, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        appointment = await self._authorize_session_access(user, session, allow_hospital_admin=False)
        await self._sync_session_status(session, appointment)

        if session.status in ("COMPLETED", "CANCELLED"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"This consultation has been {session.status.lower()} and is no longer joinable",
            )
        if session.status == "EXPIRED":
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="The scheduled consultation window has ended",
            )

        now = _now_utc()
        # Enforce waiting room opening 15 minutes before scheduled start
        if now < appointment.start_time - SESSION_WINDOW_BEFORE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The consultation waiting room opens 15 minutes before the scheduled start time",
            )
        if now > appointment.end_time:
            session.status = "EXPIRED"
            await self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="The scheduled consultation window has ended",
            )

        # Update participant join presence and transition lifecycle
        participant_role = "patient" if user.id == session.patient_user_id else "doctor"
        if participant_role == "patient":
            session.patient_joined_at = now
            if session.doctor_joined_at:
                session.status = "IN_PROGRESS"
                if not session.actual_start:
                    session.actual_start = now
            else:
                session.status = "PATIENT_JOINED"
        else:
            session.doctor_joined_at = now
            if session.patient_joined_at:
                session.status = "IN_PROGRESS"
                if not session.actual_start:
                    session.actual_start = now
            else:
                session.status = "DOCTOR_JOINED"

        session.updated_at = now

        await self._log_audit(
            user.id,
            "TELEMEDICINE_SESSION_JOINED",
            "telemedicine_session",
            str(session.id),
            {"role": participant_role, "status": session.status},
        )
        await self.db.commit()
        await self.db.refresh(session)

        signaling_token = create_signaling_token(user.id, session.id, participant_role)
        ice_meta = _build_ice_configuration(
            user_id=user.id,
            session_id=session.id,
            include_turn_credentials=True,
        )

        return TelemedicineJoinResponse(
            session_id=session.id,
            room_id=session.provider_session_id or f"medinexus-{session.id}",
            role=participant_role,
            authorized=True,
            media_provider="WEBRTC",
            media_plane_status="MEDIA_PLANE_DEFERRED",
            ice_servers=ice_meta["ice_servers"],
            stun_configured=ice_meta["stun_configured"],
            stun_status=ice_meta["stun_status"],
            turn_configured=ice_meta["turn_configured"],
            turn_status=ice_meta["turn_status"],
            signaling_transport="WEBSOCKET_OR_HTTP_POLLING",
            signaling_endpoint=f"/ws/telemedicine/{session.id}",
            signaling_token=signaling_token,
            notice="WebRTC peer media streaming is orchestrated via client signaling. Ensure camera and microphone access are granted.",
        )

    async def get_session_ice_config(
        self,
        user: User,
        session_id: uuid.UUID,
    ) -> TelemedicineIceConfigResponse:
        """Issue participant-authorized STUN/TURN ICE configuration without logging secrets."""
        session = await self.db.get(TelemedicineSession, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        appointment = await self._authorize_session_access(user, session, allow_hospital_admin=False)
        await self._sync_session_status(session, appointment)

        if session.status in ("COMPLETED", "CANCELLED"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"This consultation has been {session.status.lower()} and cannot issue ICE credentials",
            )
        if session.status == "EXPIRED":
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="The scheduled consultation window has ended",
            )

        now = _now_utc()
        if now < appointment.start_time - SESSION_WINDOW_BEFORE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="ICE configuration is available once the consultation waiting room opens",
            )
        if now > appointment.end_time:
            session.status = "EXPIRED"
            await self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="The scheduled consultation window has ended",
            )

        ice_meta = _build_ice_configuration(
            user_id=user.id,
            session_id=session.id,
            include_turn_credentials=True,
        )

        # Audit ICE config issuance strictly omitting usernames, credentials, and secrets
        await self._log_audit(
            user.id,
            "TELEMEDICINE_ICE_CONFIG_ISSUED",
            "telemedicine_session",
            str(session.id),
            {
                "stun_configured": ice_meta["stun_configured"],
                "turn_configured": ice_meta["turn_configured"],
                "turn_status": ice_meta["turn_status"],
                "credential_type": ice_meta["credential_type"],
            },
        )
        await self.db.commit()

        notice = (
            "ICE configuration includes verified TURN relay."
            if ice_meta["turn_status"] == "CONNECTED"
            else "TURN relay is configured in environment (unverified)."
            if ice_meta["turn_configured"]
            else "STUN-only WebRTC ICE configuration active. TURN relay server is NOT CONNECTED."
        )

        return TelemedicineIceConfigResponse(
            session_id=session.id,
            ice_servers=ice_meta["ice_servers"],
            ice_transport_policy="all",
            stun_configured=ice_meta["stun_configured"],
            stun_status=ice_meta["stun_status"],
            turn_configured=ice_meta["turn_configured"],
            turn_status=ice_meta["turn_status"],
            credential_type=ice_meta["credential_type"],
            ttl_seconds=ice_meta["ttl_seconds"],
            expires_at=ice_meta["expires_at"],
            notice=notice,
        )

    async def leave_session(self, user: User, session_id: uuid.UUID) -> dict[str, Any]:
        """Record participant leaving consultation."""
        session = await self.db.get(TelemedicineSession, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        await self._authorize_session_access(user, session, allow_hospital_admin=False)
        now = _now_utc()

        # Update status if in progress
        if session.status == "IN_PROGRESS":
            session.status = "DISCONNECTED"
            session.updated_at = now

        await self._log_audit(
            user.id,
            "TELEMEDICINE_SESSION_LEFT",
            "telemedicine_session",
            str(session.id),
        )
        await self.db.commit()
        return {"session_id": session.id, "left": True, "status": session.status}

    async def end_session(self, user: User, session_id: uuid.UUID) -> TelemedicineSessionOut:
        """Conclude consultation session (Doctor or System Admin only)."""
        session = await self.db.get(TelemedicineSession, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        if user.role not in (Role.DOCTOR, Role.SYSTEM_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the assigned clinician or administrator can conclude a consultation",
            )

        appointment = await self._authorize_session_access(user, session, allow_hospital_admin=False)
        doctor = await self.db.get(DoctorProfile, session.doctor_id)

        now = _now_utc()
        session.status = "COMPLETED"
        session.actual_end = now
        session.updated_at = now

        # Also complete appointment if still in progress
        if appointment.status in (AppointmentStatus.CONFIRMED, AppointmentStatus.IN_PROGRESS, AppointmentStatus.CHECKED_IN):
            appointment.status = AppointmentStatus.COMPLETED
            appointment.updated_at = now

        await self._log_audit(
            user.id,
            "TELEMEDICINE_SESSION_ENDED",
            "telemedicine_session",
            str(session.id),
        )
        await self.db.commit()
        await self.db.refresh(session)

        return await self._build_session_out(session, appointment, doctor)

    async def cancel_session(self, user: User, session_id: uuid.UUID) -> TelemedicineSessionOut:
        """Cancel consultation session prior to completion."""
        session = await self.db.get(TelemedicineSession, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        appointment = await self._authorize_session_access(user, session, allow_hospital_admin=False)
        doctor = await self.db.get(DoctorProfile, session.doctor_id)

        if session.status == "COMPLETED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Completed consultations cannot be cancelled",
            )

        now = _now_utc()
        session.status = "CANCELLED"
        session.updated_at = now

        if appointment.status != AppointmentStatus.CANCELLED:
            appointment.status = AppointmentStatus.CANCELLED
            appointment.updated_at = now

        await self._log_audit(
            user.id,
            "TELEMEDICINE_SESSION_CANCELLED",
            "telemedicine_session",
            str(session.id),
        )
        await self.db.commit()
        await self.db.refresh(session)

        return await self._build_session_out(session, appointment, doctor)

    # -----------------------------------------------------------------------
    # 4. Clinical Consultation Notes
    # -----------------------------------------------------------------------

    async def get_clinical_note(
        self,
        user: User,
        session_id: uuid.UUID,
    ) -> TelemedicineClinicalNoteOut:
        """Retrieve clinician consultation notes for a session."""
        session = await self.db.get(TelemedicineSession, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        await self._authorize_session_access(user, session)

        note_q = select(TelemedicineClinicalNote).where(TelemedicineClinicalNote.session_id == session.id)
        note = (await self.db.execute(note_q)).scalar_one_or_none()
        if not note:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clinical note not found for this consultation")

        await self._log_audit(
            user.id,
            "TELEMEDICINE_CLINICAL_NOTE_VIEWED",
            "telemedicine_clinical_note",
            str(note.id),
        )
        await self.db.commit()
        return TelemedicineClinicalNoteOut.model_validate(note)

    async def save_clinical_note(
        self,
        user: User,
        session_id: uuid.UUID,
        data: TelemedicineClinicalNoteIn,
    ) -> TelemedicineClinicalNoteOut:
        """Author or update clinical consultation notes (Doctor only)."""
        session = await self.db.get(TelemedicineSession, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        if user.role != Role.DOCTOR:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the assigned clinician may author clinical consultation notes",
            )

        appointment = await self._authorize_session_access(user, session, allow_hospital_admin=False)
        doctor = await self._get_doctor_profile(user.id)
        if not doctor or session.doctor_id != doctor.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        if session.status in ("CANCELLED", "EXPIRED"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot add clinical notes to a consultation that is {session.status.lower()}",
            )

        note_q = select(TelemedicineClinicalNote).where(TelemedicineClinicalNote.session_id == session.id)
        note = (await self.db.execute(note_q)).scalar_one_or_none()
        now = _now_utc()

        if not note:
            note = TelemedicineClinicalNote(
                session_id=session.id,
                appointment_id=appointment.id,
                patient_user_id=session.patient_user_id,
                doctor_id=session.doctor_id,
                chief_complaint=data.chief_complaint,
                symptoms=data.symptoms,
                observations=data.observations,
                assessment=data.assessment,
                plan=data.plan,
                follow_up=data.follow_up,
                authored_by_user_id=user.id,
                created_at=now,
                updated_at=now,
            )
            self.db.add(note)
            action = "TELEMEDICINE_CLINICAL_NOTE_CREATED"
        else:
            for field in data.model_fields_set:
                setattr(note, field, getattr(data, field))
            note.updated_at = now
            action = "TELEMEDICINE_CLINICAL_NOTE_UPDATED"

        await self._log_audit(
            user.id,
            action,
            "telemedicine_clinical_note",
            str(session.id),
        )
        await self.db.commit()
        await self.db.refresh(note)

        return TelemedicineClinicalNoteOut.model_validate(note)

    # -----------------------------------------------------------------------
    # 5. Secure Conversations & Chat Messaging
    # -----------------------------------------------------------------------

    async def get_or_create_conversation(
        self,
        user: User,
        appointment_id: uuid.UUID,
    ) -> ConversationOut:
        """Get or initialize conversation thread for a confirmed telemedicine appointment."""
        appointment = await self.db.get(Appointment, appointment_id)
        if not appointment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")

        doctor = await self.db.get(DoctorProfile, appointment.doctor_id)
        if not doctor:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor profile not found")

        # Authorization
        if user.role == Role.PATIENT and appointment.patient_user_id != user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
        elif user.role == Role.DOCTOR and doctor.user_id != user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
        elif user.role not in (Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        if appointment.appointment_type.upper() != AppointmentType.TELEMEDICINE.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Conversations are available only for telemedicine appointments",
            )
        if appointment.status in (AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This appointment is not available for messaging",
            )

        conv_q = select(TelemedicineConversation).where(TelemedicineConversation.appointment_id == appointment.id)
        conv = (await self.db.execute(conv_q)).scalar_one_or_none()

        now = _now_utc()
        if not conv:
            session_q = select(TelemedicineSession).where(TelemedicineSession.appointment_id == appointment.id)
            session = (await self.db.execute(session_q)).scalar_one_or_none()

            conv = TelemedicineConversation(
                appointment_id=appointment.id,
                session_id=session.id if session else None,
                patient_user_id=appointment.patient_user_id,
                doctor_user_id=doctor.user_id,
                created_at=now,
                updated_at=now,
            )
            self.db.add(conv)
            try:
                await self.db.flush()
            except IntegrityError:
                await self.db.rollback()
                conv = (await self.db.execute(conv_q)).scalar_one_or_none()
                if not conv:
                    raise

            self.db.add_all([
                TelemedicineConversationParticipant(conversation_id=conv.id, user_id=appointment.patient_user_id, created_at=now, updated_at=now),
                TelemedicineConversationParticipant(conversation_id=conv.id, user_id=doctor.user_id, created_at=now, updated_at=now),
            ])
            await self._log_audit(
                user.id,
                "TELEMEDICINE_CONVERSATION_CREATED",
                "telemedicine_conversation",
                str(conv.id),
                {"appointment_id": str(appointment.id)},
            )
            await self.db.commit()
            await self.db.refresh(conv)

        return await self._build_conversation_out(conv, user)

    async def list_conversations(
        self,
        user: User,
        page: int = 1,
        limit: int = 20,
    ) -> ConversationListResponse:
        """List active conversation threads for authenticated user."""
        q = select(TelemedicineConversation)
        if user.role == Role.PATIENT:
            q = q.where(TelemedicineConversation.patient_user_id == user.id)
        elif user.role == Role.DOCTOR:
            q = q.where(TelemedicineConversation.doctor_user_id == user.id)
        elif user.role != Role.SYSTEM_ADMIN:
            return ConversationListResponse(items=[], total=0, page=page, page_size=limit)

        q = q.order_by(TelemedicineConversation.updated_at.desc())
        all_convs = (await self.db.execute(q)).scalars().all()

        items: list[ConversationOut] = []
        for c in all_convs:
            items.append(await self._build_conversation_out(c, user))

        total = len(items)
        start = (page - 1) * limit
        return ConversationListResponse(
            items=items[start : start + limit],
            total=total,
            page=page,
            page_size=limit,
        )

    async def get_conversation(
        self,
        user: User,
        conversation_id: uuid.UUID,
    ) -> ConversationOut:
        """Retrieve conversation by ID with participant access verification."""
        conv = await self.db.get(TelemedicineConversation, conversation_id)
        if not conv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

        if user.role != Role.SYSTEM_ADMIN and user.id not in (conv.patient_user_id, conv.doctor_user_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

        return await self._build_conversation_out(conv, user)

    async def get_messages_for_conversation(
        self,
        user: User,
        conversation_id: uuid.UUID,
        before: datetime | None = None,
        limit: int = 50,
    ) -> MessagePage:
        """Retrieve messages in a conversation."""
        return await self._get_messages_for_conversation(user, conversation_id, before, limit)

    async def send_message_in_conversation(
        self,
        user: User,
        conversation_id: uuid.UUID,
        client_message_id: uuid.UUID,
        body: str,
    ) -> MessageOut:
        """Send a message to a conversation."""
        return await self._send_message_in_conversation(user, conversation_id, client_message_id, body)

    async def get_messages_for_session(
        self,
        user: User,
        session_id: uuid.UUID,
        before: datetime | None = None,
        limit: int = 50,
    ) -> MessagePage:
        """Retrieve chronologically ordered chat messages for a session."""
        session = await self.db.get(TelemedicineSession, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        # Hospital admin restricted from reading confidential clinical chat messages
        await self._authorize_session_access(user, session, allow_hospital_admin=False)

        conv_q = select(TelemedicineConversation).where(
            or_(
                TelemedicineConversation.session_id == session.id,
                TelemedicineConversation.appointment_id == session.appointment_id,
            )
        )
        conv = (await self.db.execute(conv_q)).scalar_one_or_none()
        if not conv:
            return MessagePage(items=[], next_before=None, has_more=False)

        return await self._get_messages_for_conversation(user, conv.id, before, limit)

    async def send_message_in_session(
        self,
        user: User,
        session_id: uuid.UUID,
        client_message_id: uuid.UUID,
        body: str,
    ) -> MessageOut:
        """Send a message within an active consultation session."""
        session = await self.db.get(TelemedicineSession, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        # Hospital admin cannot post in clinical consultations
        await self._authorize_session_access(user, session, allow_hospital_admin=False)

        conv_q = select(TelemedicineConversation).where(
            or_(
                TelemedicineConversation.session_id == session.id,
                TelemedicineConversation.appointment_id == session.appointment_id,
            )
        )
        conv = (await self.db.execute(conv_q)).scalar_one_or_none()
        now = _now_utc()
        if not conv:
            doctor = await self.db.get(DoctorProfile, session.doctor_id)
            conv = TelemedicineConversation(
                appointment_id=session.appointment_id,
                session_id=session.id,
                patient_user_id=session.patient_user_id,
                doctor_user_id=doctor.user_id if doctor else user.id,
                created_at=now,
                updated_at=now,
            )
            self.db.add(conv)
            await self.db.flush()
            self.db.add_all([
                TelemedicineConversationParticipant(conversation_id=conv.id, user_id=session.patient_user_id, created_at=now, updated_at=now),
                TelemedicineConversationParticipant(conversation_id=conv.id, user_id=conv.doctor_user_id, created_at=now, updated_at=now),
            ])

        return await self._send_message_in_conversation(user, conv.id, client_message_id, body)

    async def _send_message_in_conversation(
        self,
        user: User,
        conversation_id: uuid.UUID,
        client_message_id: uuid.UUID,
        body: str,
    ) -> MessageOut:
        """Send a text message with idempotency and rate limiting."""
        conv = await self.db.get(TelemedicineConversation, conversation_id)
        if not conv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

        # Check participant
        if user.role != Role.SYSTEM_ADMIN and user.id not in (conv.patient_user_id, conv.doctor_user_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

        # Idempotency check: if message already submitted with same client_message_id
        existing_q = select(TelemedicineMessage).where(
            TelemedicineMessage.conversation_id == conv.id,
            TelemedicineMessage.sender_user_id == user.id,
            TelemedicineMessage.client_message_id == str(client_message_id),
        )
        existing = (await self.db.execute(existing_q)).scalar_one_or_none()
        if existing:
            sender_user = await self.db.get(User, existing.sender_user_id)
            return MessageOut(
                id=existing.id,
                conversation_id=existing.conversation_id,
                sender_user_id=existing.sender_user_id,
                sender_name=sender_user.full_name if sender_user else None,
                message_type=existing.message_type,
                body=existing.body,
                created_at=existing.created_at,
                read_by_recipient=False,
            )

        # Rate-limiting: maximum 30 messages per minute
        now = _now_utc()
        one_min_ago = now - MESSAGE_RATE_WINDOW
        rate_q = select(func.count(TelemedicineMessage.id)).where(
            TelemedicineMessage.sender_user_id == user.id,
            TelemedicineMessage.created_at >= one_min_ago,
        )
        cnt = (await self.db.execute(rate_q)).scalar_one()
        if cnt >= MAX_MESSAGES_PER_MINUTE:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Message rate limit exceeded. Please wait before sending another message.",
            )

        msg = TelemedicineMessage(
            conversation_id=conv.id,
            sender_user_id=user.id,
            client_message_id=str(client_message_id),
            message_type="TEXT",
            body=body,
            created_at=now,
            updated_at=now,
        )
        self.db.add(msg)
        conv.updated_at = now

        # Security & Privacy: Do NOT write raw message body to audit logs
        await self._log_audit(
            user.id,
            "TELEMEDICINE_MESSAGE_SENT",
            "telemedicine_message",
            str(msg.id),
            {"conversation_id": str(conv.id), "message_type": "TEXT"},
        )
        await self.db.commit()
        await self.db.refresh(msg)

        sender_user = await self.db.get(User, user.id)
        return MessageOut(
            id=msg.id,
            conversation_id=msg.conversation_id,
            sender_user_id=msg.sender_user_id,
            sender_name=sender_user.full_name if sender_user else None,
            message_type=msg.message_type,
            body=msg.body,
            created_at=msg.created_at,
            read_by_recipient=False,
        )

    async def _get_messages_for_conversation(
        self,
        user: User,
        conversation_id: uuid.UUID,
        before: datetime | None = None,
        limit: int = 50,
    ) -> MessagePage:
        """Retrieve messages in a conversation."""
        conv = await self.db.get(TelemedicineConversation, conversation_id)
        if not conv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

        if user.role != Role.SYSTEM_ADMIN and user.id not in (conv.patient_user_id, conv.doctor_user_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

        q = select(TelemedicineMessage).where(TelemedicineMessage.conversation_id == conv.id)
        if before:
            q = q.where(TelemedicineMessage.created_at < before)

        q = q.order_by(TelemedicineMessage.created_at.desc()).limit(limit + 1)
        messages = (await self.db.execute(q)).scalars().all()

        has_more = len(messages) > limit
        result_messages = list(messages[:limit])
        result_messages.reverse()

        # Check read status
        other_user_id = conv.doctor_user_id if user.id == conv.patient_user_id else conv.patient_user_id
        part_q = select(TelemedicineConversationParticipant).where(
            TelemedicineConversationParticipant.conversation_id == conv.id,
            TelemedicineConversationParticipant.user_id == other_user_id,
        )
        other_part = (await self.db.execute(part_q)).scalar_one_or_none()
        read_through = other_part.last_read_at if other_part else None

        sender_ids = list({m.sender_user_id for m in result_messages if m.sender_user_id})
        sender_map: dict = {}
        if sender_ids:
            senders_res = await self.db.execute(select(User).where(User.id.in_(sender_ids)))
            sender_map = {u.id: u for u in senders_res.scalars().all()}

        items: list[MessageOut] = []
        for m in result_messages:
            sender = sender_map.get(m.sender_user_id)
            is_read = read_through is not None and m.created_at <= read_through
            items.append(
                MessageOut(
                    id=m.id,
                    conversation_id=m.conversation_id,
                    sender_user_id=m.sender_user_id,
                    sender_name=sender.full_name if sender else None,
                    message_type=m.message_type,
                    body=m.body,
                    created_at=m.created_at,
                    read_by_recipient=is_read,
                )
            )

        next_before = result_messages[0].created_at if (has_more and result_messages) else None

        await self._log_audit(
            user.id,
            "TELEMEDICINE_MESSAGES_VIEWED",
            "telemedicine_conversation",
            str(conv.id),
        )
        await self.db.commit()

        return MessagePage(items=items, next_before=next_before, has_more=has_more)

    async def mark_conversation_read(
        self,
        user: User,
        conversation_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Update participant's last_read_at timestamp."""
        conv = await self.db.get(TelemedicineConversation, conversation_id)
        if not conv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

        part_q = select(TelemedicineConversationParticipant).where(
            TelemedicineConversationParticipant.conversation_id == conv.id,
            TelemedicineConversationParticipant.user_id == user.id,
        )
        part = (await self.db.execute(part_q)).scalar_one_or_none()
        if not part:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation participant not found")

        now = _now_utc()
        part.last_read_at = now
        part.updated_at = now
        await self.db.commit()
        return {"conversation_id": conv.id, "read_at": now}

    # -----------------------------------------------------------------------
    # 6. Emergency Consultation Escalation
    # -----------------------------------------------------------------------

    async def escalate_emergency(
        self,
        user: User,
        session_id: uuid.UUID,
        data: TelemedicineEmergencyEscalationIn,
    ) -> TelemedicineEmergencyEscalationOut:
        """Trigger in-session emergency escalation for acute clinical distress."""
        session = await self.db.get(TelemedicineSession, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        await self._authorize_session_access(user, session, allow_hospital_admin=False)

        patient = await self.db.get(User, session.patient_user_id)
        now = _now_utc()

        await self._log_audit(
            user.id,
            "TELEMEDICINE_EMERGENCY_ESCALATED",
            "telemedicine_session",
            str(session.id),
            {
                "severity": data.severity,
                "notes": data.notes,
                "patient_id": str(session.patient_user_id),
                "cad_dispatch": "DEFERRED",
            },
        )
        await self.db.commit()

        return TelemedicineEmergencyEscalationOut(
            session_id=session.id,
            patient_id=session.patient_user_id,
            patient_name=patient.full_name if patient else None,
            escalated_by_user_id=user.id,
            severity=data.severity,
            status="ESCALATED",
            emergency_instructions=(
                "Emergency escalation recorded on the platform. Live CAD dispatch is deferred. "
                "Instruct the patient or family to immediately dial 911 or proceed to the nearest emergency trauma center."
            ),
            cad_dispatch_available=False,
            timestamp=now,
        )

    # -----------------------------------------------------------------------
    # 7. EHR Evidence Linkage
    # -----------------------------------------------------------------------

    async def link_ehr_evidence(
        self,
        user: User,
        session_id: uuid.UUID,
        data: TelemedicineEHRLinkIn,
    ) -> TelemedicineEHRLinkOut:
        """Link completed consultation to medical record, prescription, or diagnostic report."""
        session = await self.db.get(TelemedicineSession, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Telemedicine session not found")

        appointment = await self._authorize_session_access(user, session, allow_hospital_admin=False)
        pat_profile = await self._get_patient_profile(session.patient_user_id)

        # 1. Validate Medical Record belongs to this patient
        if data.medical_record_id:
            record = await self.db.get(MedicalRecord, data.medical_record_id)
            if not record:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medical record not found")
            if pat_profile and record.patient_id != pat_profile.id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Foreign patient clinical evidence cannot be linked to this consultation",
                )

        # 2. Validate Prescription belongs to this patient
        if data.prescription_id:
            rx = await self.db.get(Prescription, data.prescription_id)
            if not rx:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prescription not found")
            if pat_profile and rx.patient_id != pat_profile.id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Foreign patient prescription cannot be linked to this consultation",
                )

        # 3. Validate Diagnostic Report belongs to this patient
        if data.diagnostic_report_id:
            report = await self.db.get(DiagnosticReport, data.diagnostic_report_id)
            if not report:
                report = await self.db.get(MedicalReport, data.diagnostic_report_id)
            if not report:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Diagnostic report not found")
            if pat_profile and hasattr(report, "patient_id") and report.patient_id != pat_profile.id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Foreign patient diagnostic report cannot be linked to this consultation",
                )

        now = _now_utc()
        await self._log_audit(
            user.id,
            "TELEMEDICINE_EHR_LINKED",
            "telemedicine_session",
            str(session.id),
            {
                "medical_record_id": str(data.medical_record_id) if data.medical_record_id else None,
                "prescription_id": str(data.prescription_id) if data.prescription_id else None,
                "diagnostic_report_id": str(data.diagnostic_report_id) if data.diagnostic_report_id else None,
            },
        )
        await self.db.commit()

        return TelemedicineEHRLinkOut(
            session_id=session.id,
            appointment_id=appointment.id,
            patient_id=session.patient_user_id,
            medical_record_id=data.medical_record_id,
            prescription_id=data.prescription_id,
            diagnostic_report_id=data.diagnostic_report_id,
            linked_at=now,
        )

    # -----------------------------------------------------------------------
    # Output Model Formatters
    # -----------------------------------------------------------------------

    async def _build_session_out(
        self,
        session: TelemedicineSession,
        appointment: Appointment,
        doctor: DoctorProfile | None,
    ) -> TelemedicineSessionOut:
        """Format a TelemedicineSessionOut payload with practitioner and facility metadata."""
        patient_user = await self.db.get(User, session.patient_user_id)
        doctor_user = await self.db.get(User, doctor.user_id) if doctor else None
        hosp = await self.db.get(Hospital, doctor.hospital_id) if (doctor and doctor.hospital_id) else None

        conv_q = select(TelemedicineConversation.id).where(TelemedicineConversation.appointment_id == appointment.id)
        conv_id = (await self.db.execute(conv_q)).scalar_one_or_none()

        note_q = select(func.count(TelemedicineClinicalNote.id)).where(TelemedicineClinicalNote.session_id == session.id)
        note_count = (await self.db.execute(note_q)).scalar_one()

        duration = None
        if session.actual_start:
            end = session.actual_end or _now_utc()
            duration = max(0, int((end - session.actual_start).total_seconds()))

        return TelemedicineSessionOut(
            id=session.id,
            appointment_id=session.appointment_id,
            patient_user_id=session.patient_user_id,
            patient_name=patient_user.full_name if patient_user else None,
            doctor_id=session.doctor_id,
            doctor_name=doctor_user.full_name if doctor_user else "Doctor",
            doctor_specialty=doctor.specialty if doctor else "General",
            hospital_name=hosp.name if hosp else None,
            status=session.status,
            provider=session.provider,
            provider_session_id=session.provider_session_id,
            media_available=False,
            scheduled_start=session.scheduled_start,
            scheduled_end=session.scheduled_end,
            actual_start=session.actual_start,
            actual_end=session.actual_end,
            duration_seconds=duration,
            conversation_id=conv_id,
            clinical_note_available=note_count > 0,
        )

    async def _build_conversation_out(
        self,
        conv: TelemedicineConversation,
        user: User,
    ) -> ConversationOut:
        """Format a ConversationOut model with unread count and latest message snippet."""
        appointment = await self.db.get(Appointment, conv.appointment_id)
        doctor = await self.db.get(DoctorProfile, appointment.doctor_id) if appointment else None
        doctor_user = await self.db.get(User, doctor.user_id) if doctor else None
        patient_user = await self.db.get(User, conv.patient_user_id)

        # Latest message
        last_msg_q = (
            select(TelemedicineMessage.body)
            .where(TelemedicineMessage.conversation_id == conv.id)
            .order_by(TelemedicineMessage.created_at.desc())
            .limit(1)
        )
        last_body = (await self.db.execute(last_msg_q)).scalar_one_or_none()

        # Unread count
        part_q = select(TelemedicineConversationParticipant.last_read_at).where(
            TelemedicineConversationParticipant.conversation_id == conv.id,
            TelemedicineConversationParticipant.user_id == user.id,
        )
        last_read_at = (await self.db.execute(part_q)).scalar_one_or_none()

        unread_q = select(func.count(TelemedicineMessage.id)).where(
            TelemedicineMessage.conversation_id == conv.id,
            TelemedicineMessage.sender_user_id != user.id,
        )
        if last_read_at:
            unread_q = unread_q.where(TelemedicineMessage.created_at > last_read_at)
        unread = (await self.db.execute(unread_q)).scalar_one()

        return ConversationOut(
            id=conv.id,
            appointment_id=conv.appointment_id,
            session_id=conv.session_id,
            patient_name=patient_user.full_name if patient_user else None,
            doctor_name=doctor_user.full_name if doctor_user else "Doctor",
            doctor_specialty=doctor.specialty if doctor else "General",
            last_message=last_body,
            unread_count=unread,
            updated_at=conv.updated_at,
        )
