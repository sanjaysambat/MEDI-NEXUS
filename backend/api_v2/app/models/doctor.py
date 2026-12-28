"""MediNexus AI API v2 - Doctor Profile Database Model.

Maps directly to the existing 'doctor_profiles' PostgreSQL table with zero schema drift.
"""

import enum
import uuid

from sqlalchemy import Enum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin
from app.models.hospital import Hospital
from app.models.user import User


class VerificationStatus(str, enum.Enum):
    """Doctor credential verification status."""

    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class DoctorProfile(Base, IdMixin, TimestampMixin):
    """Doctor profile model matching 'doctor_profiles' table."""

    __tablename__ = "doctor_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    specialty: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    sub_specialty: Mapped[str | None] = mapped_column(String(100), nullable=True)
    qualification: Mapped[str | None] = mapped_column(String(200), nullable=True)
    registration_number: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    experience_years: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    languages: Mapped[str] = mapped_column(String(200), default="English", nullable=False)
    verification: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, native_enum=False, length=20),
        default=VerificationStatus.PENDING,
        nullable=False,
    )
    work_start_hour: Mapped[int] = mapped_column(Integer, default=9, nullable=False)
    work_end_hour: Mapped[int] = mapped_column(Integer, default=17, nullable=False)
    slot_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    consultation_fee: Mapped[float | None] = mapped_column(Float, nullable=True)
    consultation_modes: Mapped[str] = mapped_column(String(100), default="In-person", nullable=False)

    # Relationships
    user: Mapped[User] = relationship(User, lazy="selectin")
    hospital: Mapped[Hospital | None] = relationship(Hospital, lazy="selectin")
