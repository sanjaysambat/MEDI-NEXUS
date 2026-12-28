"""MediNexus AI API v2 - Telemedicine & Secure Real-Time Communication Models.

Maps directly to existing PostgreSQL tables created in Alembic migration 0006:
- `telemedicine_sessions`
- `telemedicine_clinical_notes`
- `telemedicine_conversations`
- `telemedicine_conversation_participants`
- `telemedicine_messages`
with zero schema drift and no database migrations.
"""

from datetime import datetime
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin
from app.models.appointment import Appointment
from app.models.doctor import DoctorProfile
from app.models.user import User


class TelemedicineSession(Base, IdMixin, TimestampMixin):
    """Appointment-linked video consultation session matching 'telemedicine_sessions' table."""

    __tablename__ = "telemedicine_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('SCHEDULED', 'WAITING', 'PATIENT_JOINED', "
            "'DOCTOR_JOINED', 'IN_PROGRESS', 'DISCONNECTED', "
            "'COMPLETED', 'CANCELLED', 'EXPIRED')",
            name="ck_telemedicine_session_status",
        ),
        UniqueConstraint("appointment_id", name="uq_telemedicine_sessions_appointment_id"),
        Index("ix_telemedicine_patient_schedule", "patient_user_id", "scheduled_start"),
        Index("ix_telemedicine_doctor_schedule", "doctor_id", "scheduled_start"),
        Index("ix_telemedicine_status_start", "status", "scheduled_start"),
    )

    appointment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("appointments.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    doctor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("doctor_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    provider: Mapped[str] = mapped_column(String(40), default="WEBRTC", nullable=False)
    provider_session_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="SCHEDULED", index=True, nullable=False)
    scheduled_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    actual_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    actual_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    patient_joined_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    doctor_joined_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Relationships
    appointment: Mapped[Appointment] = relationship(Appointment, lazy="selectin", foreign_keys=[appointment_id])
    patient_user: Mapped[User] = relationship(User, lazy="selectin", foreign_keys=[patient_user_id])
    doctor: Mapped[DoctorProfile] = relationship(DoctorProfile, lazy="selectin", foreign_keys=[doctor_id])
    clinical_note: Mapped["TelemedicineClinicalNote | None"] = relationship(
        "TelemedicineClinicalNote", back_populates="session", uselist=False, lazy="selectin"
    )
    conversation: Mapped["TelemedicineConversation | None"] = relationship(
        "TelemedicineConversation", back_populates="session", uselist=False, lazy="selectin"
    )


class TelemedicineClinicalNote(Base, IdMixin, TimestampMixin):
    """Clinician-authored consultation note matching 'telemedicine_clinical_notes' table."""

    __tablename__ = "telemedicine_clinical_notes"
    __table_args__ = (
        UniqueConstraint("session_id", name="uq_telemedicine_note_session"),
        Index("ix_telemedicine_note_patient_created", "patient_user_id", "created_at"),
        Index("ix_telemedicine_note_doctor_created", "doctor_id", "created_at"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("telemedicine_sessions.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    appointment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("appointments.id", ondelete="CASCADE"), index=True, nullable=False
    )
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    doctor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("doctor_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    chief_complaint: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    symptoms: Mapped[str | None] = mapped_column(Text, nullable=True)
    observations: Mapped[str | None] = mapped_column(Text, nullable=True)
    assessment: Mapped[str | None] = mapped_column(Text, nullable=True)
    plan: Mapped[str | None] = mapped_column(Text, nullable=True)
    follow_up: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    authored_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    # Relationships
    session: Mapped[TelemedicineSession] = relationship(TelemedicineSession, back_populates="clinical_note", lazy="selectin")
    author: Mapped[User] = relationship(User, lazy="selectin", foreign_keys=[authored_by_user_id])


class TelemedicineConversation(Base, IdMixin, TimestampMixin):
    """Secure consultation conversation thread matching 'telemedicine_conversations' table."""

    __tablename__ = "telemedicine_conversations"
    __table_args__ = (
        UniqueConstraint("appointment_id", name="uq_telemedicine_conversation_appointment"),
        Index("ix_telemedicine_conversation_patient", "patient_user_id", "updated_at"),
        Index("ix_telemedicine_conversation_doctor", "doctor_user_id", "updated_at"),
    )

    appointment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("appointments.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("telemedicine_sessions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    doctor_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )

    # Relationships
    session: Mapped[TelemedicineSession | None] = relationship(
        TelemedicineSession, back_populates="conversation", lazy="selectin"
    )
    participants: Mapped[list["TelemedicineConversationParticipant"]] = relationship(
        "TelemedicineConversationParticipant", back_populates="conversation", lazy="selectin", cascade="all, delete-orphan"
    )
    messages: Mapped[list["TelemedicineMessage"]] = relationship(
        "TelemedicineMessage",
        back_populates="conversation",
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="TelemedicineMessage.created_at.asc()",
    )


class TelemedicineConversationParticipant(Base, IdMixin, TimestampMixin):
    """Participant read receipt tracking matching 'telemedicine_conversation_participants' table."""

    __tablename__ = "telemedicine_conversation_participants"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id", "user_id", name="uq_telemedicine_conversation_participant"
        ),
        Index("ix_telemedicine_participant_user", "user_id", "conversation_id"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("telemedicine_conversations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Relationships
    conversation: Mapped[TelemedicineConversation] = relationship(
        TelemedicineConversation, back_populates="participants"
    )
    user: Mapped[User] = relationship(User, lazy="selectin", foreign_keys=[user_id])


class TelemedicineMessage(Base, IdMixin, TimestampMixin):
    """Encrypted consultation chat message matching 'telemedicine_messages' table."""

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
        Uuid, ForeignKey("telemedicine_conversations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sender_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    client_message_id: Mapped[str] = mapped_column(String(36), nullable=False)
    message_type: Mapped[str] = mapped_column(String(16), default="TEXT", nullable=False)
    body: Mapped[str] = mapped_column(String(4000), nullable=False)

    # Relationships
    conversation: Mapped[TelemedicineConversation] = relationship(
        TelemedicineConversation, back_populates="messages"
    )
    sender: Mapped[User] = relationship(User, lazy="selectin", foreign_keys=[sender_user_id])
