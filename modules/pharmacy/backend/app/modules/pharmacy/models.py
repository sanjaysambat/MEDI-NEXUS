from __future__ import annotations

from datetime import date, datetime, time

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer,
                        String, Text, Time, UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .enums import MedicineStatus, PharmacyType, PrescriptionStatus
from .integration import (DOCUMENTS_TABLE, HOSPITALS_TABLE, MEDICAL_RECORDS_TABLE, USERS_TABLE,
                          Base)

_U = f"{USERS_TABLE}.id"


class Pharmacy(Base):
    __tablename__ = "pharmacies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    pharmacy_type: Mapped[str] = mapped_column(String(20), default=PharmacyType.RETAIL.value)
    address: Mapped[str] = mapped_column(String(400))
    city: Mapped[str | None] = mapped_column(String(120), index=True)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(200))
    # {"mon": ["09:00","21:00"], ...}; missing day = closed
    operating_hours: Mapped[dict | None] = mapped_column(JSON)
    services: Mapped[list | None] = mapped_column(JSON)
    hospital_id: Mapped[int | None] = mapped_column(ForeignKey(f"{HOSPITALS_TABLE}.id", ondelete="SET NULL"), index=True)
    owner_user_id: Mapped[int | None] = mapped_column(ForeignKey(_U, ondelete="SET NULL"), index=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    supports_delivery: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_pickup: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
    inventory = relationship("PharmacyInventory", back_populates="pharmacy", cascade="all, delete-orphan")


class Medicine(Base):
    __tablename__ = "medicines"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    generic_name: Mapped[str | None] = mapped_column(String(200), index=True)
    brand_name: Mapped[str | None] = mapped_column(String(200), index=True)
    dosage_form: Mapped[str | None] = mapped_column(String(60), index=True)
    strength: Mapped[str | None] = mapped_column(String(60), index=True)
    route: Mapped[str | None] = mapped_column(String(60))
    category: Mapped[str | None] = mapped_column(String(100), index=True)
    manufacturer: Mapped[str | None] = mapped_column(String(200), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default=MedicineStatus.AVAILABLE.value, index=True)
    meta: Mapped[dict | None] = mapped_column("metadata", JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class PharmacyInventory(Base):
    __tablename__ = "pharmacy_inventory"
    __table_args__ = (UniqueConstraint("pharmacy_id", "medicine_id", name="uq_inventory_pharmacy_medicine"),
                      Index("ix_inventory_medicine_status", "medicine_id", "availability_status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("pharmacies.id", ondelete="CASCADE"), index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id", ondelete="CASCADE"))
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    low_stock_threshold: Mapped[int] = mapped_column(Integer, default=10)
    availability_status: Mapped[str] = mapped_column(String(20), default=MedicineStatus.UNAVAILABLE.value)
    batch_reference: Mapped[str | None] = mapped_column(String(100))
    expiry_date: Mapped[date | None] = mapped_column(Date)
    meta: Mapped[dict | None] = mapped_column("metadata", JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
    pharmacy = relationship("Pharmacy", back_populates="inventory")
    medicine = relationship("Medicine")


class Prescription(Base):
    """If the project already has a prescription model, point this at it instead (see README)."""
    __tablename__ = "prescriptions"
    __table_args__ = (Index("ix_rx_patient_status", "patient_id", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey(_U), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey(_U), index=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    pharmacy_id: Mapped[int | None] = mapped_column(ForeignKey("pharmacies.id", ondelete="SET NULL"), index=True)
    dosage: Mapped[str] = mapped_column(String(120))
    frequency: Mapped[str] = mapped_column(String(120))
    times_per_day: Mapped[int | None] = mapped_column(Integer)
    duration_days: Mapped[int | None] = mapped_column(Integer)
    instructions: Mapped[str | None] = mapped_column(Text)
    issued_date: Mapped[date] = mapped_column(Date, default=date.today)
    start_date: Mapped[date] = mapped_column(Date, default=date.today)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default=PrescriptionStatus.ACTIVE.value, index=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    medical_record_id: Mapped[int | None] = mapped_column(ForeignKey(f"{MEDICAL_RECORDS_TABLE}.id", ondelete="SET NULL"))
    document_id: Mapped[int | None] = mapped_column(ForeignKey(f"{DOCUMENTS_TABLE}.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
    medicine = relationship("Medicine")


class MedicationReminder(Base):
    __tablename__ = "medication_reminders"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey(_U, ondelete="CASCADE"), index=True)
    prescription_id: Mapped[int] = mapped_column(ForeignKey("prescriptions.id", ondelete="CASCADE"), index=True)
    remind_time: Mapped[time] = mapped_column(Time)
    days_of_week: Mapped[list | None] = mapped_column(JSON)  # [0..6], Mon=0; None = every day
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
