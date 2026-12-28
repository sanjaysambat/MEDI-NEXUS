import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin


class TelemedicineSession(Base, IdMixin, TimestampMixin):
    __tablename__ = "telemedicine_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('SCHEDULED', 'WAITING', 'PATIENT_JOINED', "
            "'DOCTOR_JOINED', 'IN_PROGRESS', 'DISCONNECTED', "
            "'COMPLETED', 'CANCELLED', 'EXPIRED')",
            name="ck_telemedicine_session_status",
        ),
        Index("ix_telemedicine_patient_schedule", "patient_user_id", "scheduled_start"),
        Index("ix_telemedicine_doctor_schedule", "doctor_id", "scheduled_start"),
        Index("ix_telemedicine_status_start", "status", "scheduled_start"),
    )

    appointment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("appointments.id", ondelete="CASCADE"), unique=True, index=True
    )
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    doctor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("doctor_profiles.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(40), default="UNCONFIGURED")
    provider_session_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="SCHEDULED", index=True)
    scheduled_start: Mapped[datetime] = mapped_column(DateTime)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime)
    actual_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    actual_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    patient_joined_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    doctor_joined_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class TelemedicineClinicalNote(Base, IdMixin, TimestampMixin):
    __tablename__ = "telemedicine_clinical_notes"
    __table_args__ = (
        UniqueConstraint("session_id", name="uq_telemedicine_note_session"),
        Index("ix_telemedicine_note_patient_created", "patient_user_id", "created_at"),
        Index("ix_telemedicine_note_doctor_created", "doctor_id", "created_at"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("telemedicine_sessions.id", ondelete="CASCADE"), index=True
    )
    appointment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("appointments.id", ondelete="CASCADE"), index=True
    )
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    doctor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("doctor_profiles.id", ondelete="CASCADE"), index=True
    )
    chief_complaint: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    symptoms: Mapped[str | None] = mapped_column(Text, nullable=True)
    observations: Mapped[str | None] = mapped_column(Text, nullable=True)
    assessment: Mapped[str | None] = mapped_column(Text, nullable=True)
    plan: Mapped[str | None] = mapped_column(Text, nullable=True)
    follow_up: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    authored_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )


class TelemedicineConversation(Base, IdMixin, TimestampMixin):
    __tablename__ = "telemedicine_conversations"
    __table_args__ = (
        UniqueConstraint("appointment_id", name="uq_telemedicine_conversation_appointment"),
        Index("ix_telemedicine_conversation_patient", "patient_user_id", "updated_at"),
        Index("ix_telemedicine_conversation_doctor", "doctor_user_id", "updated_at"),
    )

    appointment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("appointments.id", ondelete="CASCADE"), index=True
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("telemedicine_sessions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    doctor_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )


class TelemedicineConversationParticipant(Base, IdMixin, TimestampMixin):
    __tablename__ = "telemedicine_conversation_participants"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id", "user_id", name="uq_telemedicine_conversation_participant"
        ),
        Index("ix_telemedicine_participant_user", "user_id", "conversation_id"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("telemedicine_conversations.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class TelemedicineMessage(Base, IdMixin, TimestampMixin):
    __tablename__ = "telemedicine_messages"
    __table_args__ = (
        CheckConstraint("message_type = 'TEXT'", name="ck_telemedicine_message_type"),
        CheckConstraint("length(body) >= 1 AND length(body) <= 4000", name="ck_telemedicine_message_body"),
        UniqueConstraint(
            "conversation_id",
            "sender_user_id",
            "client_message_id",
            name="uq_telemedicine_message_idempotency",
        ),
        Index("ix_telemedicine_message_conversation_created", "conversation_id", "created_at"),
        Index("ix_telemedicine_message_sender", "sender_user_id", "created_at"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("telemedicine_conversations.id", ondelete="CASCADE"), index=True
    )
    sender_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    client_message_id: Mapped[str] = mapped_column(String(36))
    message_type: Mapped[str] = mapped_column(String(16), default="TEXT")
    body: Mapped[str] = mapped_column(String(4000))
