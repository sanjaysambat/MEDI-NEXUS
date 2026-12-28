"""MediNexus AI API v2 - Prescription Database Model.

Maps directly to existing 'prescriptions' PostgreSQL table.
"""

from datetime import datetime
import enum
import uuid

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin
from app.models.appointment import Appointment
from app.models.doctor import DoctorProfile
from app.models.patient import PatientProfile
from app.models.prescription_item import PrescriptionItem


class PrescriptionStatus(str, enum.Enum):
    """Prescription lifecycle status."""

    ACTIVE = "active"
    DISPENSED = "dispensed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class Prescription(Base, IdMixin, TimestampMixin):
    """Digital medical prescription matching 'prescriptions' table."""

    __tablename__ = "prescriptions"

    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    doctor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("doctor_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    appointment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("appointments.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(30), default=PrescriptionStatus.ACTIVE.value, nullable=False)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    patient: Mapped[PatientProfile] = relationship(PatientProfile, lazy="selectin", foreign_keys=[patient_id])
    doctor: Mapped[DoctorProfile] = relationship(DoctorProfile, lazy="selectin", foreign_keys=[doctor_id])
    appointment: Mapped[Appointment | None] = relationship(Appointment, lazy="selectin", foreign_keys=[appointment_id])
    items: Mapped[list[PrescriptionItem]] = relationship(
        PrescriptionItem,
        lazy="selectin",
        cascade="all, delete-orphan",
        foreign_keys="PrescriptionItem.prescription_id",
    )
