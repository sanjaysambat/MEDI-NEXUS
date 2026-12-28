"""MediNexus AI API v2 - Phase 21 Persistent Telemedicine WebSocket Messaging & Replay Service."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.telemedicine import (
    TelemedicineConversation,
    TelemedicineConversationParticipant,
    TelemedicineMessage,
    TelemedicineSession,
)
from app.models.enterprise_integration import TelemedicineWsEvent
from app.models.user import User
from app.schemas.enterprise_integration import TelemedicineWsEventOut


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TelemedicineRealtimeService:
    """Provides persistent chat delivery, duplicate event prevention, and reconnect replay."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _ensure_conversation(self, session: TelemedicineSession) -> TelemedicineConversation:
        conv = await self.db.scalar(
            select(TelemedicineConversation).where(
                TelemedicineConversation.appointment_id == session.appointment_id
            )
        )
        if conv is not None:
            return conv

        doc_user_id = session.doctor.user_id if session.doctor else session.patient_user_id
        conv = TelemedicineConversation(
            id=uuid.uuid4(),
            appointment_id=session.appointment_id,
            session_id=session.id,
            patient_user_id=session.patient_user_id,
            doctor_user_id=doc_user_id,
        )
        self.db.add(conv)
        await self.db.flush()

        for uid in {session.patient_user_id, doc_user_id}:
            self.db.add(
                TelemedicineConversationParticipant(
                    id=uuid.uuid4(),
                    conversation_id=conv.id,
                    user_id=uid,
                )
            )
        await self.db.flush()
        return conv

    async def persist_chat_event(
        self,
        *,
        session: TelemedicineSession,
        sender: User,
        sender_role: str,
        body: str,
        client_event_id: str | None = None,
    ) -> tuple[TelemedicineWsEvent, bool]:
        """Persist TelemedicineMessage + ordered TelemedicineWsEvent with duplicate suppression.

        Returns (event_row, is_duplicate).
        """
        clean_body = (body or "").strip()
        if not clean_body or len(clean_body) > 4000:
            raise ValueError("Message body must be 1..4000 characters")

        dedup_id = (client_event_id or str(uuid.uuid4()))[:36]

        existing = await self.db.scalar(
            select(TelemedicineWsEvent).where(
                TelemedicineWsEvent.session_id == session.id,
                TelemedicineWsEvent.sender_user_id == sender.id,
                TelemedicineWsEvent.client_event_id == dedup_id,
            )
        )
        if existing is not None:
            return existing, True

        conv = await self._ensure_conversation(session)
        doc_user_id = session.doctor.user_id if session.doctor else None
        recipient_id = (
            doc_user_id
            if sender.id == session.patient_user_id
            else session.patient_user_id
        )

        msg_row = TelemedicineMessage(
            id=uuid.uuid4(),
            conversation_id=conv.id,
            sender_user_id=sender.id,
            client_message_id=dedup_id,
            message_type="TEXT",
            body=clean_body,
        )
        self.db.add(msg_row)
        try:
            await self.db.flush()
        except IntegrityError:
            await self.db.rollback()
            existing = await self.db.scalar(
                select(TelemedicineWsEvent).where(
                    TelemedicineWsEvent.session_id == session.id,
                    TelemedicineWsEvent.sender_user_id == sender.id,
                    TelemedicineWsEvent.client_event_id == dedup_id,
                )
            )
            if existing is not None:
                return existing, True
            raise

        max_seq = int(
            (
                await self.db.execute(
                    select(func.coalesce(func.max(TelemedicineWsEvent.sequence_no), 0)).where(
                        TelemedicineWsEvent.session_id == session.id
                    )
                )
            ).scalar_one()
            or 0
        )

        ev = TelemedicineWsEvent(
            id=uuid.uuid4(),
            session_id=session.id,
            message_id=msg_row.id,
            sequence_no=max_seq + 1,
            event_type="chat-message",
            sender_user_id=sender.id,
            recipient_user_id=recipient_id,
            client_event_id=dedup_id,
            payload_json={
                "message_id": str(msg_row.id),
                "sender_role": sender_role,
                "body": clean_body,
            },
            delivery_status="PENDING",
        )
        self.db.add(ev)
        await self.db.commit()
        await self.db.refresh(ev)
        return ev, False

    async def mark_delivered(self, event_id: uuid.UUID, delivered: bool) -> None:
        ev = await self.db.get(TelemedicineWsEvent, event_id)
        if not ev:
            return
        if delivered and ev.delivery_status == "PENDING":
            ev.delivery_status = "DELIVERED"
            ev.delivered_at = _utcnow()
        elif not delivered and ev.delivery_status == "PENDING":
            ev.delivery_status = "PENDING"
        await self.db.commit()

    async def ack_event(self, session_id: uuid.UUID, sequence_no: int) -> TelemedicineWsEvent | None:
        ev = await self.db.scalar(
            select(TelemedicineWsEvent).where(
                TelemedicineWsEvent.session_id == session_id,
                TelemedicineWsEvent.sequence_no == sequence_no,
            )
        )
        if not ev:
            return None
        ev.delivery_status = "ACKED"
        ev.acked_at = _utcnow()
        if ev.delivered_at is None:
            ev.delivered_at = ev.acked_at
        await self.db.commit()
        await self.db.refresh(ev)
        return ev

    async def replay_since(
        self, session_id: uuid.UUID, since_sequence: int = 0, *, limit: int = 100
    ) -> list[TelemedicineWsEventOut]:
        rows = (
            await self.db.execute(
                select(TelemedicineWsEvent)
                .where(
                    TelemedicineWsEvent.session_id == session_id,
                    TelemedicineWsEvent.sequence_no > since_sequence,
                )
                .order_by(TelemedicineWsEvent.sequence_no.asc())
                .limit(limit)
            )
        ).scalars().all()
        return [TelemedicineWsEventOut.model_validate(r) for r in rows]
