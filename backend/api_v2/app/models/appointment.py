"""MediNexus AI API v2 - Appointment Database Model.

Maps directly to the existing 'appointments' PostgreSQL table with zero schema drift.
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin
from app.models.doctor import DoctorProfile
from app.models.user import User


class AppointmentStatus(str, enum.Enum):
    """Lifecycle states for patient appointments."""

    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    CHECKED_IN = "CHECKED_IN"
    IN_PROGRESS = "IN_PROGRESS"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"
    NO_SHOW = "NO_SHOW"
    RESCHEDULED = "RESCHEDULED"


class AppointmentType(str, enum.Enum):
    """Categorization of appointment consultations."""

    CONSULTATION = "CONSULTATION"
    FOLLOW_UP = "FOLLOW_UP"
    TELEMEDICINE = "TELEMEDICINE"


ACTIVE_APPOINTMENT_STATUSES = (
    AppointmentStatus.PENDING,
    AppointmentStatus.CONFIRMED,
    AppointmentStatus.CHECKED_IN,
    AppointmentStatus.IN_PROGRESS,
    AppointmentStatus.RESCHEDULED,
)


class Appointment(Base, IdMixin, TimestampMixin):
    """Appointment booking matching 'appointments' table."""

    __tablename__ = "appointments"

    patient_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    doctor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("doctor_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[AppointmentStatus] = mapped_column(
        Enum(AppointmentStatus, native_enum=False, length=20),
        default=AppointmentStatus.PENDING,
        nullable=False,
    )
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    appointment_type: Mapped[str] = mapped_column(
        String(20),
        default=AppointmentType.CONSULTATION.value,
        nullable=False,
    )
    doctor_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    patient_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    patient: Mapped[User] = relationship(User, lazy="selectin", foreign_keys=[patient_user_id])
    doctor: Mapped[DoctorProfile] = relationship(DoctorProfile, lazy="selectin", foreign_keys=[doctor_id])

    __table_args__ = (
        Index("ix_appt_doctor_start", "doctor_id", "start_time"),
    )
