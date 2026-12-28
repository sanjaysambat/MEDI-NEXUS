"""MediNexus AI API v2 - Doctor Schedule and Exception Models.

Maps directly to existing 'doctor_schedules' and 'doctor_schedule_exceptions' PostgreSQL tables.
"""

from datetime import date
import uuid

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin
from app.models.doctor import DoctorProfile


class DoctorScheduleSlot(Base, IdMixin, TimestampMixin):
    """Recurring weekly schedule slot for a practitioner matching 'doctor_schedules' table."""

    __tablename__ = "doctor_schedules"

    doctor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("doctor_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    day_of_week: Mapped[int] = mapped_column(Integer, index=True, nullable=False)  # 0=Monday, 6=Sunday
    start_time: Mapped[str] = mapped_column(String(16), nullable=False)  # "09:00"
    end_time: Mapped[str] = mapped_column(String(16), nullable=False)  # "17:00"
    slot_duration: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    doctor: Mapped[DoctorProfile] = relationship(DoctorProfile, lazy="selectin", foreign_keys=[doctor_id])


class DoctorScheduleException(Base, IdMixin, TimestampMixin):
    """Single-day practitioner absence or custom hours matching 'doctor_schedule_exceptions' table."""

    __tablename__ = "doctor_schedule_exceptions"

    doctor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("doctor_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    exception_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    exception_type: Mapped[str] = mapped_column(String(30), default="leave", nullable=False)
    start_time: Mapped[str | None] = mapped_column(String(16), nullable=True)
    end_time: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    doctor: Mapped[DoctorProfile] = relationship(DoctorProfile, lazy="selectin", foreign_keys=[doctor_id])


DoctorSchedule = DoctorScheduleSlot
