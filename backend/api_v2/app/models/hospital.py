"""MediNexus AI API v2 - Hospital Profile Database Model.

Maps to existing 'hospital_profiles', 'hospital_departments', and 'hospital_services'
PostgreSQL tables from Alembic migrations 0001 and 0002 with zero schema drift.
"""

import enum
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import Boolean, Enum, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin

if TYPE_CHECKING:
    from app.models.doctor import DoctorProfile
    from app.models.user import User


class HospitalType(str, enum.Enum):
    """Categorization of healthcare facilities."""

    GOVERNMENT = "GOVERNMENT"
    PRIVATE = "PRIVATE"


class Hospital(Base, IdMixin, TimestampMixin):
    """Hospital facility profile matching 'hospital_profiles' table."""

    __tablename__ = "hospital_profiles"

    name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    type: Mapped[HospitalType] = mapped_column(
        Enum(HospitalType, native_enum=False, length=20),
        default=HospitalType.PRIVATE,
        nullable=False,
    )
    address: Mapped[str | None] = mapped_column(String(400), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    emergency: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    departments: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    admin_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)

    # Columns added in migration 0002_step7_8_doctors_hospitals.py
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    operating_hours: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verification: Mapped[str] = mapped_column(String(20), default="PENDING", nullable=False)
    facilities_info: Mapped[str | None] = mapped_column(Text, nullable=True)
    insurance_partners: Mapped[str | None] = mapped_column(Text, nullable=True)
    ambulance_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Relationships
    departments_rel: Mapped[list["HospitalDepartment"]] = relationship(
        "HospitalDepartment", back_populates="hospital", cascade="all, delete-orphan", lazy="selectin"
    )
    services_rel: Mapped[list["HospitalService"]] = relationship(
        "HospitalService", back_populates="hospital", cascade="all, delete-orphan", lazy="selectin"
    )


class HospitalDepartment(Base, IdMixin, TimestampMixin):
    """Clinical department inside a hospital matching 'hospital_departments' table."""

    __tablename__ = "hospital_departments"

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    head_doctor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("doctor_profiles.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships
    hospital: Mapped[Hospital] = relationship(Hospital, back_populates="departments_rel", lazy="selectin")


class HospitalService(Base, IdMixin, TimestampMixin):
    """Clinical or diagnostic service offered by a hospital matching 'hospital_services' table."""

    __tablename__ = "hospital_services"

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    service_type: Mapped[str] = mapped_column(String(60), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships
    hospital: Mapped[Hospital] = relationship(Hospital, back_populates="services_rel", lazy="selectin")
