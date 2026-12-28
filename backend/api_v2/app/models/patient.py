"""MediNexus AI API v2 - Patient Profile Database Model.

Maps to the existing 'patient_profiles' PostgreSQL table with zero schema drift.
"""

from datetime import date
import uuid

from sqlalchemy import Date, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin
from app.models.user import User


class PatientProfile(Base, IdMixin, TimestampMixin):
    """Patient demographic and medical profile model matching 'patient_profiles' table."""

    __tablename__ = "patient_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(20), nullable=True)
    blood_group: Mapped[str | None] = mapped_column(String(5), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    country: Mapped[str | None] = mapped_column(String(120), nullable=True)
    emergency_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationship to user account
    user: Mapped[User] = relationship(User, lazy="selectin")
