"""MediNexus AI API v2 - Prescription Item Model.

Maps directly to existing 'prescription_items' PostgreSQL table.
"""

import uuid

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin
from app.models.pharmacy import Medicine


class PrescriptionItem(Base, IdMixin, TimestampMixin):
    """Individual prescribed medication line item matching 'prescription_items' table."""

    __tablename__ = "prescription_items"

    prescription_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("prescriptions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    medicine_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medicines.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    dosage: Mapped[str | None] = mapped_column(String(80), nullable=True)
    frequency: Mapped[str | None] = mapped_column(String(80), nullable=True)
    duration: Mapped[str | None] = mapped_column(String(80), nullable=True)
    route: Mapped[str | None] = mapped_column(String(40), nullable=True)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)

    medicine: Mapped[Medicine] = relationship(Medicine, lazy="selectin", foreign_keys=[medicine_id])
