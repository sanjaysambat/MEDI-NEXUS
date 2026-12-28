import uuid
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.base import utcnow
from app.models.appointment import Appointment
from app.models.appointment import AppointmentStatus
from app.models.profiles import DoctorProfile, Hospital, Verification
from app.models.telemedicine import (
    TelemedicineClinicalNote,
    TelemedicineConversation,
    TelemedicineConversationParticipant,
    TelemedicineMessage,
    TelemedicineSession,
)
from app.models.user import Role, User


class TelemedicineRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def appointment(self, appointment_id: uuid.UUID) -> Appointment | None:
        return await self.db.get(Appointment, appointment_id)

    async def appointment_details(self, appointment_id: uuid.UUID):
        doctor_user = aliased(User)
        patient_user = aliased(User)
        query = (
            select(Appointment, DoctorProfile, doctor_user, patient_user, Hospital)
            .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
            .join(doctor_user, doctor_user.id == DoctorProfile.user_id)
            .join(patient_user, patient_user.id == Appointment.patient_user_id, isouter=True)
            .outerjoin(Hospital, Hospital.id == DoctorProfile.hospital_id)
            .where(Appointment.id == appointment_id)
        )
        return (await self.db.execute(query)).first()

    async def appointment_rows(self, user: User, page: int, limit: int):
        doctor_user = aliased(User)
        patient_user = aliased(User)
        query = (
            select(
                Appointment,
                DoctorProfile,
                doctor_user,
                patient_user,
                Hospital,
                TelemedicineSession,
            )
            .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
            .join(doctor_user, doctor_user.id == DoctorProfile.user_id)
            .join(patient_user, patient_user.id == Appointment.patient_user_id, isouter=True)
            .outerjoin(Hospital, Hospital.id == DoctorProfile.hospital_id)
            .outerjoin(
                TelemedicineSession,
                TelemedicineSession.appointment_id == Appointment.id,
            )
            .where(
                Appointment.appointment_type == "TELEMEDICINE",
                Appointment.status.notin_(
                    (AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW)
                ),
                Appointment.end_time >= utcnow(),
                DoctorProfile.verification == Verification.VERIFIED,
                or_(
                    DoctorProfile.consultation_modes.ilike("%video%"),
                    DoctorProfile.consultation_modes.ilike("%both%"),
                    DoctorProfile.consultation_modes.ilike("%telemedicine%"),
                ),
            )
        )
        if user.role == Role.PATIENT:
            query = query.where(Appointment.patient_user_id == user.id)
        else:
            query = query.where(doctor_user.id == user.id)
        total = (
            await self.db.execute(
                select(func.count()).select_from(query.order_by(None).subquery())
            )
        ).scalar_one()
        rows = await self.db.execute(
            query.order_by(Appointment.start_time.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        return list(rows.all()), total

    async def session(self, session_id: uuid.UUID) -> TelemedicineSession | None:
        return await self.db.get(TelemedicineSession, session_id)

    async def session_for_appointment(
        self, appointment_id: uuid.UUID
    ) -> TelemedicineSession | None:
        query = select(TelemedicineSession).where(
            TelemedicineSession.appointment_id == appointment_id
        )
        return (await self.db.execute(query)).scalar_one_or_none()

    async def lock_session(self, session_id: uuid.UUID) -> TelemedicineSession | None:
        query = (
            select(TelemedicineSession)
            .where(TelemedicineSession.id == session_id)
            .with_for_update()
        )
        return (await self.db.execute(query)).scalar_one_or_none()

    async def session_rows(self, user: User, page: int, limit: int):
        doctor_user = aliased(User)
        patient_user = aliased(User)
        query = (
            select(
                TelemedicineSession,
                Appointment,
                DoctorProfile,
                doctor_user,
                patient_user,
                Hospital,
            )
            .join(Appointment, Appointment.id == TelemedicineSession.appointment_id)
            .join(DoctorProfile, DoctorProfile.id == TelemedicineSession.doctor_id)
            .join(doctor_user, doctor_user.id == DoctorProfile.user_id)
            .join(
                patient_user,
                patient_user.id == TelemedicineSession.patient_user_id,
                isouter=True,
            )
            .outerjoin(Hospital, Hospital.id == DoctorProfile.hospital_id)
        )
        if user.role == Role.PATIENT:
            query = query.where(TelemedicineSession.patient_user_id == user.id)
        else:
            query = query.where(doctor_user.id == user.id)
        total = (
            await self.db.execute(
                select(func.count()).select_from(query.order_by(None).subquery())
            )
        ).scalar_one()
        rows = await self.db.execute(
            query.order_by(TelemedicineSession.scheduled_start.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        return list(rows.all()), total

    async def session_extras(
        self, session_ids: list[uuid.UUID], appointment_ids: list[uuid.UUID]
    ) -> tuple[dict[uuid.UUID, uuid.UUID], set[uuid.UUID]]:
        conversation_query = select(
            TelemedicineConversation.appointment_id,
            TelemedicineConversation.id,
        ).where(TelemedicineConversation.appointment_id.in_(appointment_ids))
        conversations = (
            await self.db.execute(conversation_query)
        ).all()
        note_query = select(TelemedicineClinicalNote.session_id).where(
            TelemedicineClinicalNote.session_id.in_(session_ids)
        )
        notes = (await self.db.execute(note_query)).scalars().all()
        return dict(conversations), set(notes)

    async def conversation(self, conversation_id: uuid.UUID):
        doctor_user = aliased(User)
        patient_user = aliased(User)
        query = (
            select(
                TelemedicineConversation,
                Appointment,
                DoctorProfile,
                doctor_user,
                patient_user,
            )
            .join(Appointment, Appointment.id == TelemedicineConversation.appointment_id)
            .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
            .join(doctor_user, doctor_user.id == DoctorProfile.user_id)
            .join(patient_user, patient_user.id == Appointment.patient_user_id, isouter=True)
            .where(TelemedicineConversation.id == conversation_id)
        )
        return (await self.db.execute(query)).first()

    async def conversation_for_appointment(
        self, appointment_id: uuid.UUID
    ) -> TelemedicineConversation | None:
        query = select(TelemedicineConversation).where(
            TelemedicineConversation.appointment_id == appointment_id
        )
        return (await self.db.execute(query)).scalar_one_or_none()

    async def participant(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> TelemedicineConversationParticipant | None:
        query = select(TelemedicineConversationParticipant).where(
            TelemedicineConversationParticipant.conversation_id == conversation_id,
            TelemedicineConversationParticipant.user_id == user_id,
        )
        return (await self.db.execute(query)).scalar_one_or_none()

    async def other_participant(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> TelemedicineConversationParticipant | None:
        query = select(TelemedicineConversationParticipant).where(
            TelemedicineConversationParticipant.conversation_id == conversation_id,
            TelemedicineConversationParticipant.user_id != user_id,
        )
        return (await self.db.execute(query)).scalar_one_or_none()

    async def conversations(self, user: User, page: int, limit: int):
        participant = TelemedicineConversationParticipant
        doctor_user = aliased(User)
        patient_user = aliased(User)
        unread_count = (
            select(func.count(TelemedicineMessage.id))
            .where(
                TelemedicineMessage.conversation_id == TelemedicineConversation.id,
                TelemedicineMessage.sender_user_id != user.id,
                or_(
                    participant.last_read_at.is_(None),
                    TelemedicineMessage.created_at > participant.last_read_at,
                ),
            )
            .correlate(TelemedicineConversation, participant)
            .scalar_subquery()
        )
        last_message = (
            select(TelemedicineMessage.body)
            .where(TelemedicineMessage.conversation_id == TelemedicineConversation.id)
            .order_by(
                TelemedicineMessage.created_at.desc(),
                TelemedicineMessage.id.desc(),
            )
            .limit(1)
            .correlate(TelemedicineConversation)
            .scalar_subquery()
        )
        query = (
            select(
                TelemedicineConversation,
                Appointment,
                DoctorProfile,
                doctor_user,
                patient_user,
                participant,
                unread_count,
                last_message,
            )
            .join(Appointment, Appointment.id == TelemedicineConversation.appointment_id)
            .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
            .join(doctor_user, doctor_user.id == DoctorProfile.user_id)
            .join(patient_user, patient_user.id == Appointment.patient_user_id, isouter=True)
            .join(
                participant,
                participant.conversation_id == TelemedicineConversation.id,
            )
            .where(
                participant.user_id == user.id,
                or_(
                    TelemedicineConversation.patient_user_id == user.id,
                    TelemedicineConversation.doctor_user_id == user.id,
                ),
            )
        )
        total = (
            await self.db.execute(
                select(func.count()).select_from(query.order_by(None).subquery())
            )
        ).scalar_one()
        rows = await self.db.execute(
            query.order_by(TelemedicineConversation.updated_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        return list(rows.all()), total

    async def recent_message_count(
        self, sender_user_id: uuid.UUID, after: datetime
    ) -> int:
        query = select(func.count(TelemedicineMessage.id)).where(
            TelemedicineMessage.sender_user_id == sender_user_id,
            TelemedicineMessage.created_at >= after,
        )
        return (await self.db.execute(query)).scalar_one()

    async def latest_message(self, conversation_id: uuid.UUID):
        query = (
            select(TelemedicineMessage)
            .where(TelemedicineMessage.conversation_id == conversation_id)
            .order_by(TelemedicineMessage.created_at.desc())
            .limit(1)
        )
        return (await self.db.execute(query)).scalar_one_or_none()

    async def messages(
        self,
        conversation_id: uuid.UUID,
        *,
        before: datetime | None,
        limit: int,
    ) -> list[TelemedicineMessage]:
        query = select(TelemedicineMessage).where(
            TelemedicineMessage.conversation_id == conversation_id
        )
        if before is not None:
            query = query.where(TelemedicineMessage.created_at < before)
        rows = await self.db.execute(
            query.order_by(TelemedicineMessage.created_at.desc())
            .limit(limit + 1)
        )
        return list(rows.scalars().all())

    async def message_by_idempotency_key(
        self, conversation_id: uuid.UUID, sender_id: uuid.UUID, key: str
    ) -> TelemedicineMessage | None:
        query = select(TelemedicineMessage).where(
            TelemedicineMessage.conversation_id == conversation_id,
            TelemedicineMessage.sender_user_id == sender_id,
            TelemedicineMessage.client_message_id == key,
        )
        return (await self.db.execute(query)).scalar_one_or_none()
