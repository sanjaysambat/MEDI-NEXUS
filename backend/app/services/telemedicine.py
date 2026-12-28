import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, Forbidden, NotFound
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.base import utcnow
from app.models.profiles import DoctorProfile, Hospital, Verification
from app.models.telemedicine import (
    TelemedicineClinicalNote,
    TelemedicineConversation,
    TelemedicineConversationParticipant,
    TelemedicineMessage,
    TelemedicineSession,
)
from app.models.user import Role, User
from app.repositories.telemedicine import TelemedicineRepository
from app.schemas.telemedicine import (
    ConversationOut,
    MessageOut,
    TelemedicineAppointmentOut,
    TelemedicineClinicalNoteIn,
    TelemedicineClinicalNoteOut,
    TelemedicineSessionOut,
)
from app.services.audit import AuditService
from app.services.notifications import NotificationService
from app.services.telemedicine_provider import get_telemedicine_provider

SESSION_WINDOW_BEFORE = timedelta(minutes=15)
MESSAGE_RATE_WINDOW = timedelta(minutes=1)
MAX_MESSAGES_PER_MINUTE = 30


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _iso_datetime(value: datetime) -> datetime:
    return _aware_utc(value)


class TelemedicineService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = TelemedicineRepository(db)

    async def provider_status(self) -> dict:
        provider = get_telemedicine_provider()
        return {
            "configured": provider.available,
            "provider": provider.name,
            "media_available": provider.available,
            "attachments_available": False,
            "realtime_transport": "HTTP polling",
            "limitations": [
                "No compliant video provider is configured; no room or join token is issued.",
                "Secure Document Vault upload/download endpoints are not available in this application.",
                "Realtime updates use authenticated polling because no WebSocket service exists.",
            ],
        }

    async def appointments(
        self, user: User, page: int, limit: int
    ) -> tuple[list[TelemedicineAppointmentOut], int]:
        self._require_participant_role(user)
        rows, total = await self.repo.appointment_rows(user, page, limit)
        items = []
        for appointment, doctor, doctor_user, patient_user, hospital, session in rows:
            if appointment.status in (
                AppointmentStatus.CANCELLED,
                AppointmentStatus.NO_SHOW,
            ):
                continue
            if doctor.verification != Verification.VERIFIED or not _supports_video(doctor):
                continue
            if _aware_utc(appointment.end_time) < _now_utc() - SESSION_WINDOW_BEFORE:
                continue
            if session is not None:
                await self._sync_session(session, appointment)
            items.append(
                TelemedicineAppointmentOut(
                    appointment_id=appointment.id,
                    appointment_status=appointment.status.value,
                    appointment_type=appointment.appointment_type,
                    scheduled_start=_iso_datetime(appointment.start_time),
                    scheduled_end=_iso_datetime(appointment.end_time),
                    patient_name=patient_user.full_name if patient_user else None,
                    doctor_name=doctor_user.full_name,
                    doctor_specialty=doctor.specialty,
                    hospital_name=hospital.name if hospital else None,
                    session_id=session.id if session else None,
                    session_status=session.status if session else None,
                )
            )
        return items, total

    async def create_session(
        self, user: User, appointment_id: uuid.UUID
    ) -> TelemedicineSessionOut:
        self._require_participant_role(user)
        appointment = await self.repo.appointment(appointment_id)
        if appointment is None:
            raise NotFound("Appointment")
        doctor = await self.db.get(DoctorProfile, appointment.doctor_id)
        await self._authorize_appointment(user, appointment, doctor)
        self._validate_appointment(appointment, doctor)
        session = await self.repo.session_for_appointment(appointment.id)
        if session is None:
            provider = get_telemedicine_provider()
            session = TelemedicineSession(
                appointment_id=appointment.id,
                patient_user_id=appointment.patient_user_id,
                doctor_id=appointment.doctor_id,
                provider=provider.name,
                status="SCHEDULED",
                scheduled_start=appointment.start_time,
                scheduled_end=appointment.end_time,
            )
            self.db.add(session)
            try:
                await self.db.flush()
            except IntegrityError:
                await self.db.rollback()
                session = await self.repo.session_for_appointment(appointment.id)
                if session is None:
                    raise
                await self._sync_session(session, appointment)
                return await self._session_out(session)
            if provider.available:
                session.provider_session_id = await provider.create_session(
                    str(session.id)
                )
            await AuditService(self.db).log(
                user.id,
                "TELEMEDICINE_SESSION_CREATED",
                "telemedicine_session",
                str(session.id),
            )
        else:
            await self._sync_session(session, appointment)
        return await self._session_out(session)

    async def my_sessions(
        self, user: User, page: int, limit: int
    ) -> tuple[list[TelemedicineSessionOut], int]:
        self._require_participant_role(user)
        rows, total = await self.repo.session_rows(user, page, limit)
        conversation_ids, note_session_ids = await self.repo.session_extras(
            [row[0].id for row in rows],
            [row[1].id for row in rows],
        ) if rows else ({}, set())
        output = []
        for session, appointment, doctor, doctor_user, patient_user, hospital in rows:
            await self._sync_session(session, appointment)
            output.append(
                self._session_out_from_rows(
                    session,
                    doctor,
                    doctor_user,
                    patient_user,
                    hospital,
                    conversation_ids.get(appointment.id),
                    session.id in note_session_ids,
                )
            )
        return output, total

    async def get_session(
        self, user: User, session_id: uuid.UUID
    ) -> TelemedicineSessionOut:
        self._require_participant_role(user)
        session = await self.repo.session(session_id)
        if session is None:
            raise NotFound("Telemedicine session")
        appointment = await self.repo.appointment(session.appointment_id)
        if appointment is None:
            raise NotFound("Telemedicine session")
        doctor = await self.db.get(DoctorProfile, session.doctor_id)
        await self._authorize_appointment(user, appointment, doctor)
        await self._sync_session(session, appointment)
        return await self._session_out(session)

    async def join_session(self, user: User, session_id: uuid.UUID) -> dict:
        session, appointment = await self._authorized_session(user, session_id)
        await self._sync_session(session, appointment)
        if session.status in ("CANCELLED", "COMPLETED", "EXPIRED"):
            raise AppError("SESSION_NOT_JOINABLE", "This consultation is no longer joinable", 409)
        now = _now_utc()
        if now < _aware_utc(appointment.start_time) - SESSION_WINDOW_BEFORE:
            raise AppError(
                "SESSION_NOT_OPEN",
                "The waiting room opens 15 minutes before the scheduled consultation.",
                409,
            )
        if now > _aware_utc(appointment.end_time):
            raise AppError("SESSION_EXPIRED", "The scheduled consultation window has ended", 410)
        provider = get_telemedicine_provider()
        if not provider.available or not session.provider_session_id:
            await AuditService(self.db).log(
                user.id,
                "TELEMEDICINE_JOIN_UNAVAILABLE",
                "telemedicine_session",
                str(session.id),
                {"provider": session.provider},
            )
            return await provider.generate_join_token(
                session.provider_session_id or "", str(user.id), user.role.value
            )
        if not await provider.validate_session(session.provider_session_id):
            raise AppError(
                "VIDEO_SESSION_UNAVAILABLE",
                "The video provider could not verify this consultation session.",
                503,
            )
        await AuditService(self.db).log(
            user.id,
            "TELEMEDICINE_JOIN_UNAVAILABLE",
            "telemedicine_session",
            str(session.id),
            {"provider": session.provider},
        )
        return await provider.generate_join_token(
            session.provider_session_id or "", str(user.id), user.role.value
        )

    async def leave_session(self, user: User, session_id: uuid.UUID) -> dict:
        session, _ = await self._authorized_session(user, session_id)
        if session.provider_session_id is None:
            raise AppError(
                "VIDEO_PROVIDER_UNAVAILABLE",
                "There is no active video connection to leave.",
                503,
            )
        await get_telemedicine_provider().end_session(session.provider_session_id)
        return {"left": True}

    async def end_session(self, user: User, session_id: uuid.UUID) -> TelemedicineSessionOut:
        if user.role != Role.DOCTOR:
            raise Forbidden("Only the assigned doctor can end a consultation")
        session, appointment = await self._authorized_session(user, session_id)
        if session.provider_session_id is None:
            raise AppError(
                "VIDEO_PROVIDER_UNAVAILABLE",
                "No video consultation is active because no provider is configured.",
                503,
            )
        await get_telemedicine_provider().end_session(session.provider_session_id)
        session.actual_end = utcnow()
        session.status = "COMPLETED"
        await AuditService(self.db).log(
            user.id,
            "TELEMEDICINE_SESSION_ENDED",
            "telemedicine_session",
            str(session.id),
        )
        return await self._session_out(session)

    async def save_clinical_note(
        self,
        user: User,
        session_id: uuid.UUID,
        data: TelemedicineClinicalNoteIn,
    ) -> TelemedicineClinicalNoteOut:
        if user.role != Role.DOCTOR:
            raise Forbidden("Only the assigned doctor can author consultation notes")
        session, appointment = await self._authorized_session(user, session_id)
        self._sync_appointment_status(session, appointment)
        if session.status in ("CANCELLED", "EXPIRED"):
            raise AppError("SESSION_NOT_ACTIVE", "Notes cannot be added to this consultation", 409)
        note = await self.db.scalar(
            select(TelemedicineClinicalNote).where(
                TelemedicineClinicalNote.session_id == session.id
            )
        )
        action = "TELEMEDICINE_CLINICAL_NOTE_UPDATED"
        if note is None:
            note = TelemedicineClinicalNote(
                session_id=session.id,
                appointment_id=appointment.id,
                patient_user_id=appointment.patient_user_id,
                doctor_id=appointment.doctor_id,
                authored_by_user_id=user.id,
            )
            self.db.add(note)
            action = "TELEMEDICINE_CLINICAL_NOTE_CREATED"
        for field in data.model_fields_set:
            setattr(note, field, getattr(data, field))
        await self.db.flush()
        await AuditService(self.db).log(
            user.id,
            action,
            "telemedicine_clinical_note",
            str(note.id),
            {"session_id": str(session.id), "appointment_id": str(appointment.id)},
        )
        return TelemedicineClinicalNoteOut.model_validate(note)

    async def clinical_note(
        self, user: User, session_id: uuid.UUID
    ) -> TelemedicineClinicalNoteOut | None:
        session, _ = await self._authorized_session(user, session_id)
        note = await self.db.scalar(
            select(TelemedicineClinicalNote).where(
                TelemedicineClinicalNote.session_id == session.id
            )
        )
        if note is None:
            return None
        await AuditService(self.db).log(
            user.id,
            "TELEMEDICINE_CLINICAL_NOTE_VIEWED",
            "telemedicine_clinical_note",
            str(note.id),
        )
        return TelemedicineClinicalNoteOut.model_validate(note)

    async def create_conversation(
        self, user: User, appointment_id: uuid.UUID
    ) -> ConversationOut:
        self._require_participant_role(user)
        appointment = await self.repo.appointment(appointment_id)
        if appointment is None:
            raise NotFound("Appointment")
        doctor = await self.db.get(DoctorProfile, appointment.doctor_id)
        await self._authorize_appointment(user, appointment, doctor)
        if appointment.appointment_type != AppointmentType.TELEMEDICINE:
            raise AppError(
                "TELEMEDICINE_APPOINTMENT_REQUIRED",
                "Secure telemedicine conversations are available only for video appointments.",
            )
        if appointment.status in (AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW):
            raise AppError("APPOINTMENT_UNAVAILABLE", "This appointment is not available for messaging", 409)
        conversation = await self.repo.conversation_for_appointment(appointment.id)
        if conversation is None:
            doctor_user = await self.db.get(User, doctor.user_id)
            if doctor_user is None:
                raise NotFound("Doctor")
            session = await self.repo.session_for_appointment(appointment.id)
            conversation = TelemedicineConversation(
                appointment_id=appointment.id,
                session_id=session.id if session else None,
                patient_user_id=appointment.patient_user_id,
                doctor_user_id=doctor_user.id,
            )
            self.db.add(conversation)
            try:
                await self.db.flush()
            except IntegrityError:
                await self.db.rollback()
                conversation = await self.repo.conversation_for_appointment(
                    appointment.id
                )
                if conversation is None:
                    raise
                return await self._conversation_out(conversation.id, user)
            self.db.add_all(
                [
                    TelemedicineConversationParticipant(
                        conversation_id=conversation.id,
                        user_id=appointment.patient_user_id,
                    ),
                    TelemedicineConversationParticipant(
                        conversation_id=conversation.id,
                        user_id=doctor_user.id,
                    ),
                ]
            )
            await self.db.flush()
            await AuditService(self.db).log(
                user.id,
                "TELEMEDICINE_CONVERSATION_CREATED",
                "telemedicine_conversation",
                str(conversation.id),
                {"appointment_id": str(appointment.id)},
            )
        return await self._conversation_out(conversation.id, user)

    async def list_conversations(
        self, user: User, page: int, limit: int
    ) -> tuple[list[ConversationOut], int]:
        self._require_participant_role(user)
        rows, total = await self.repo.conversations(user, page, limit)
        output = []
        for conversation, appointment, doctor, doctor_user, patient_user, _, unread, last_message in rows:
            output.append(
                ConversationOut(
                    id=conversation.id,
                    appointment_id=appointment.id,
                    session_id=conversation.session_id,
                    patient_name=patient_user.full_name if patient_user else None,
                    doctor_name=doctor_user.full_name,
                    doctor_specialty=doctor.specialty,
                    last_message=last_message,
                    unread_count=unread or 0,
                    updated_at=_iso_datetime(conversation.updated_at),
                )
            )
        return output, total

    async def conversation(self, user: User, conversation_id: uuid.UUID) -> ConversationOut:
        self._require_participant_role(user)
        return await self._conversation_out(conversation_id, user)

    async def messages(
        self,
        user: User,
        conversation_id: uuid.UUID,
        before: datetime | None,
        limit: int,
    ) -> tuple[list[MessageOut], datetime | None, bool]:
        conversation, _ = await self._authorized_conversation(user, conversation_id)
        rows = await self.repo.messages(
            conversation_id,
            before=_as_naive_utc(before) if before else None,
            limit=limit,
        )
        has_more = len(rows) > limit
        rows = rows[:limit]
        rows.reverse()
        recipient = await self.repo.other_participant(conversation_id, user.id)
        read_through = (
            _aware_utc(recipient.last_read_at) if recipient and recipient.last_read_at else None
        )
        await AuditService(self.db).log(
            user.id,
            "TELEMEDICINE_CHAT_OPENED",
            "telemedicine_conversation",
            str(conversation.id),
        )
        items = [
            MessageOut(
                id=message.id,
                conversation_id=message.conversation_id,
                sender_user_id=message.sender_user_id,
                message_type=message.message_type,
                body=message.body,
                created_at=_iso_datetime(message.created_at),
                read_by_recipient=(
                    read_through is not None
                    and _aware_utc(message.created_at) <= read_through
                ),
            )
            for message in rows
        ]
        next_before = _iso_datetime(rows[0].created_at) if has_more and rows else None
        return items, next_before, has_more

    async def send_message(
        self,
        user: User,
        conversation_id: uuid.UUID,
        client_message_id: uuid.UUID,
        body: str,
    ) -> MessageOut:
        conversation, _ = await self._authorized_conversation(user, conversation_id)
        existing = await self.repo.message_by_idempotency_key(
            conversation.id, user.id, str(client_message_id)
        )
        if existing is not None:
            return await self._message_out(existing, conversation.id)
        recent_count = await self.repo.recent_message_count(
            user.id, utcnow() - MESSAGE_RATE_WINDOW
        )
        if recent_count >= MAX_MESSAGES_PER_MINUTE:
            raise AppError(
                "MESSAGE_RATE_LIMITED",
                "Too many messages were sent. Please wait before sending another.",
                429,
            )
        message = TelemedicineMessage(
            conversation_id=conversation.id,
            sender_user_id=user.id,
            client_message_id=str(client_message_id),
            message_type="TEXT",
            body=body,
        )
        self.db.add(message)
        conversation.updated_at = utcnow()
        try:
            await self.db.flush()
        except IntegrityError:
            await self.db.rollback()
            existing = await self.repo.message_by_idempotency_key(
                conversation_id, user.id, str(client_message_id)
            )
            if existing is None:
                raise
            return await self._message_out(existing, conversation_id)
        other_user_id = (
            conversation.doctor_user_id
            if user.id == conversation.patient_user_id
            else conversation.patient_user_id
        )
        await NotificationService(self.db).send(
            other_user_id,
            "SECURE_MESSAGE",
            "New secure message",
            "You have a new secure message. Sign in to MediNexus AI to view it.",
        )
        await AuditService(self.db).log(
            user.id,
            "TELEMEDICINE_MESSAGE_SENT",
            "telemedicine_message",
            str(message.id),
            {"conversation_id": str(conversation.id), "message_type": "TEXT"},
        )
        return await self._message_out(message, conversation.id)

    async def mark_read(self, user: User, conversation_id: uuid.UUID) -> dict:
        conversation, _ = await self._authorized_conversation(user, conversation_id)
        participant = await self.repo.participant(conversation.id, user.id)
        if participant is None:
            raise NotFound("Conversation")
        participant.last_read_at = utcnow()
        await AuditService(self.db).log(
            user.id,
            "TELEMEDICINE_MESSAGES_MARKED_READ",
            "telemedicine_conversation",
            str(conversation.id),
        )
        return {"conversation_id": conversation.id, "read_at": _iso_datetime(participant.last_read_at)}

    async def _session_out(self, session: TelemedicineSession) -> TelemedicineSessionOut:
        rows = await self.repo.appointment_details(session.appointment_id)
        if rows is None:
            raise NotFound("Appointment")
        appointment, doctor, doctor_user, patient_user, hospital = rows
        conversation = await self.repo.conversation_for_appointment(appointment.id)
        note = await self.db.scalar(
            select(TelemedicineClinicalNote).where(
                TelemedicineClinicalNote.session_id == session.id
            )
        )
        return self._session_out_from_rows(
            session,
            doctor,
            doctor_user,
            patient_user,
            hospital,
            conversation.id if conversation else None,
            note is not None,
        )

    @staticmethod
    def _session_out_from_rows(
        session: TelemedicineSession,
        doctor: DoctorProfile,
        doctor_user: User,
        patient_user: User | None,
        hospital: Hospital | None,
        conversation_id: uuid.UUID | None,
        has_note: bool,
    ) -> TelemedicineSessionOut:
        now = _now_utc()
        duration = None
        if session.actual_start:
            end = session.actual_end or now.replace(tzinfo=None)
            duration = max(
                0,
                int((_aware_utc(end) - _aware_utc(session.actual_start)).total_seconds()),
            )
        return TelemedicineSessionOut(
            id=session.id,
            appointment_id=session.appointment_id,
            patient_name=patient_user.full_name if patient_user else None,
            doctor_name=doctor_user.full_name,
            doctor_specialty=doctor.specialty,
            hospital_name=hospital.name if hospital else None,
            status=session.status,
            provider=session.provider,
            media_available=False,
            scheduled_start=_iso_datetime(session.scheduled_start),
            scheduled_end=_iso_datetime(session.scheduled_end),
            actual_start=(
                _iso_datetime(session.actual_start) if session.actual_start else None
            ),
            actual_end=_iso_datetime(session.actual_end) if session.actual_end else None,
            duration_seconds=duration,
            conversation_id=conversation_id,
            clinical_note_available=has_note,
        )

    async def _conversation_out(
        self, conversation_id: uuid.UUID, user: User
    ) -> ConversationOut:
        conversation_rows = await self.repo.conversation(conversation_id)
        if conversation_rows is None:
            raise NotFound("Conversation")
        conversation, appointment, doctor, doctor_user, patient_user = conversation_rows
        await self._authorize_appointment(user, appointment, doctor)
        participant = await self.repo.participant(conversation.id, user.id)
        if participant is None:
            raise NotFound("Conversation")
        latest = await self.repo.latest_message(conversation.id)
        count = await self._unread_count(conversation.id, user.id, participant.last_read_at)
        return ConversationOut(
            id=conversation.id,
            appointment_id=appointment.id,
            session_id=conversation.session_id,
            patient_name=patient_user.full_name if patient_user else None,
            doctor_name=doctor_user.full_name,
            doctor_specialty=doctor.specialty,
            last_message=latest.body if latest else None,
            unread_count=count,
            updated_at=_iso_datetime(conversation.updated_at),
        )

    async def _unread_count(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        last_read_at: datetime | None,
    ) -> int:
        from sqlalchemy import func

        query = select(func.count(TelemedicineMessage.id)).where(
            TelemedicineMessage.conversation_id == conversation_id,
            TelemedicineMessage.sender_user_id != user_id,
        )
        if last_read_at is not None:
            query = query.where(TelemedicineMessage.created_at > last_read_at)
        return (await self.db.execute(query)).scalar_one()

    async def _message_out(
        self, message: TelemedicineMessage, conversation_id: uuid.UUID
    ) -> MessageOut:
        recipient = await self.repo.other_participant(conversation_id, message.sender_user_id)
        read_through = (
            _aware_utc(recipient.last_read_at) if recipient and recipient.last_read_at else None
        )
        return MessageOut(
            id=message.id,
            conversation_id=message.conversation_id,
            sender_user_id=message.sender_user_id,
            message_type=message.message_type,
            body=message.body,
            created_at=_iso_datetime(message.created_at),
            read_by_recipient=(
                read_through is not None
                and _aware_utc(message.created_at) <= read_through
            ),
        )

    async def _authorized_session(
        self, user: User, session_id: uuid.UUID
    ) -> tuple[TelemedicineSession, Appointment]:
        self._require_participant_role(user)
        session = await self.repo.lock_session(session_id)
        if session is None:
            raise NotFound("Telemedicine session")
        appointment = await self.repo.appointment(session.appointment_id)
        if appointment is None:
            raise NotFound("Telemedicine session")
        doctor = await self.db.get(DoctorProfile, session.doctor_id)
        await self._authorize_appointment(user, appointment, doctor)
        if (
            session.patient_user_id != appointment.patient_user_id
            or session.doctor_id != appointment.doctor_id
        ):
            raise NotFound("Telemedicine session")
        if appointment.appointment_type != AppointmentType.TELEMEDICINE:
            raise NotFound("Telemedicine session")
        return session, appointment

    async def _authorized_conversation(
        self, user: User, conversation_id: uuid.UUID
    ) -> tuple[TelemedicineConversation, Appointment]:
        self._require_participant_role(user)
        rows = await self.repo.conversation(conversation_id)
        if rows is None:
            raise NotFound("Conversation")
        conversation, appointment, doctor, _, _ = rows
        await self._authorize_appointment(user, appointment, doctor)
        if appointment.appointment_type != AppointmentType.TELEMEDICINE:
            raise NotFound("Conversation")
        if appointment.status in (AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW):
            raise AppError("APPOINTMENT_UNAVAILABLE", "This appointment is not available for messaging", 409)
        if await self.repo.participant(conversation.id, user.id) is None:
            raise NotFound("Conversation")
        return conversation, appointment

    async def _authorize_appointment(
        self,
        user: User,
        appointment: Appointment,
        doctor: DoctorProfile | None,
    ) -> None:
        if doctor is None:
            raise NotFound("Appointment")
        if user.role == Role.PATIENT and appointment.patient_user_id == user.id:
            return
        if user.role == Role.DOCTOR and doctor.user_id == user.id:
            return
        raise NotFound("Appointment")

    def _validate_appointment(
        self, appointment: Appointment, doctor: DoctorProfile | None
    ) -> None:
        if appointment.appointment_type != AppointmentType.TELEMEDICINE:
            raise AppError(
                "TELEMEDICINE_APPOINTMENT_REQUIRED",
                "A video consultation appointment is required.",
            )
        if doctor is None or doctor.verification != Verification.VERIFIED:
            raise AppError(
                "DOCTOR_NOT_AVAILABLE",
                "This doctor is not currently verified for consultations.",
                409,
            )
        if not _supports_video(doctor):
            raise AppError(
                "TELEMEDICINE_NOT_SUPPORTED",
                "This doctor's profile does not list video consultations.",
                409,
            )
        if appointment.status in (
            AppointmentStatus.CANCELLED,
            AppointmentStatus.COMPLETED,
            AppointmentStatus.NO_SHOW,
        ):
            raise AppError("APPOINTMENT_UNAVAILABLE", "This appointment is no longer active", 409)

    async def _sync_session(
        self, session: TelemedicineSession, appointment: Appointment
    ) -> None:
        session.scheduled_start = appointment.start_time
        session.scheduled_end = appointment.end_time
        self._sync_appointment_status(session, appointment)
        if session.status in ("SCHEDULED", "WAITING"):
            now = _now_utc()
            start = _aware_utc(appointment.start_time)
            end = _aware_utc(appointment.end_time)
            if now > end:
                session.status = "EXPIRED"
            elif now >= start - SESSION_WINDOW_BEFORE:
                session.status = "WAITING"
            else:
                session.status = "SCHEDULED"

    @staticmethod
    def _sync_appointment_status(
        session: TelemedicineSession, appointment: Appointment
    ) -> None:
        if appointment.status == AppointmentStatus.CANCELLED:
            session.status = "CANCELLED"
        elif appointment.status == AppointmentStatus.NO_SHOW and session.actual_start is None:
            session.status = "EXPIRED"
        elif appointment.status == AppointmentStatus.COMPLETED and session.actual_start is None:
            session.status = "EXPIRED"

    @staticmethod
    def _require_participant_role(user: User) -> None:
        if user.role not in (Role.PATIENT, Role.DOCTOR):
            raise Forbidden("Only patients and assigned doctors can access telemedicine")


def _supports_video(doctor: DoctorProfile) -> bool:
    modes = {part.strip().casefold() for part in doctor.consultation_modes.split(",")}
    return bool({"video", "both", "telemedicine"} & modes)


def _now_utc() -> datetime:
    return datetime.now(UTC)


def _as_naive_utc(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value
