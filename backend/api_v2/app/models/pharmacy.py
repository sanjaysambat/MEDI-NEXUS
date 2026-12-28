"""MediNexus AI API v2 - Pharmacy and Medicine Models.

Maps to existing 'pharmacies', 'medicines', and 'pharmacy_inventory' PostgreSQL tables.
"""

from datetime import date
import uuid

from sqlalchemy import Boolean, Date, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin


class Medicine(Base, IdMixin, TimestampMixin):
    """Pharmaceutical formulary catalogue item matching 'medicines' table."""

    __tablename__ = "medicines"

    name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    generic_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    brand_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    manufacturer: Mapped[str | None] = mapped_column(String(200), nullable=True)
    strength: Mapped[str | None] = mapped_column(String(80), nullable=True)
    dosage_form: Mapped[str | None] = mapped_column(String(80), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    prescription_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Pharmacy(Base, IdMixin, TimestampMixin):
    """Licensed pharmacy facility matching 'pharmacies' table."""

    __tablename__ = "pharmacies"

    name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    registration_number: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="PENDING", nullable=False)


class PharmacyInventory(Base, IdMixin, TimestampMixin):
    """Stock inventory level for a medicine at a specific pharmacy matching 'pharmacy_inventory' table."""

    __tablename__ = "pharmacy_inventory"

    pharmacy_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pharmacies.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    medicine_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medicines.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    stock_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    batch_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    pharmacy: Mapped[Pharmacy] = relationship(Pharmacy, lazy="selectin", foreign_keys=[pharmacy_id])
    medicine: Mapped[Medicine] = relationship(Medicine, lazy="selectin", foreign_keys=[medicine_id])

    __table_args__ = (
        UniqueConstraint("pharmacy_id", "medicine_id", name="uq_pharmacy_medicine_inventory"),
    )
