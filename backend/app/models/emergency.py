import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin, utcnow


class EmergencyPatientInfo(Base, IdMixin, TimestampMixin):
    __tablename__ = "emergency_patient_info"
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), unique=True, index=True
    )
    allergies: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_medications: Mapped[str | None] = mapped_column(Text, nullable=True)
    major_conditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    emergency_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class EmergencyContact(Base, IdMixin, TimestampMixin):
    __tablename__ = "patient_emergency_contacts"
    __table_args__ = (
        CheckConstraint("priority >= 1 AND priority <= 5", name="ck_emergency_contact_priority"),
        Index("ix_emergency_contact_patient_priority", "patient_id", "priority"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    relationship: Mapped[str | None] = mapped_column(String(80), nullable=True)
    phone: Mapped[str] = mapped_column(String(32))
    priority: Mapped[int] = mapped_column(Integer, default=1)


class AmbulanceService(Base, IdMixin, TimestampMixin):
    __tablename__ = "ambulance_services"
    __table_args__ = (
        CheckConstraint("latitude IS NULL OR (latitude >= -90 AND latitude <= 90)", name="ck_ambulance_latitude"),
        CheckConstraint("longitude IS NULL OR (longitude >= -180 AND longitude <= 180)", name="ck_ambulance_longitude"),
        Index("ix_ambulance_service_search", "verification_status", "availability_status", "service_type"),
    )

    provider_name: Mapped[str] = mapped_column(String(200), index=True)
    service_type: Mapped[str] = mapped_column(String(80), index=True)
    contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    official_reference_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    coverage_area: Mapped[str | None] = mapped_column(String(300), nullable=True, index=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    availability_status: Mapped[str] = mapped_column(String(30), default="UNKNOWN", index=True)
    availability_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED", index=True)
    active_status: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)


class BloodBank(Base, IdMixin, TimestampMixin):
    __tablename__ = "blood_banks"
    __table_args__ = (
        CheckConstraint("latitude IS NULL OR (latitude >= -90 AND latitude <= 90)", name="ck_blood_bank_latitude"),
        CheckConstraint("longitude IS NULL OR (longitude >= -180 AND longitude <= 180)", name="ck_blood_bank_longitude"),
        Index("ix_blood_bank_verification_city", "verification_status", "city"),
    )

    name: Mapped[str] = mapped_column(String(200), index=True)
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    address: Mapped[str | None] = mapped_column(String(400), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    official_reference_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED", index=True)
    active_status: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)


class BloodAvailability(Base, IdMixin, TimestampMixin):
    __tablename__ = "blood_availability"
    __table_args__ = (
        UniqueConstraint(
            "blood_bank_id",
            "blood_group",
            "component_type",
            name="uq_blood_availability_bank_group_component",
        ),
        CheckConstraint(
            "blood_group IN ('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-')",
            name="ck_blood_availability_group",
        ),
        Index("ix_blood_availability_search", "blood_bank_id", "blood_group", "component_type", "availability_status"),
        Index("ix_blood_availability_updated_at", "availability_updated_at"),
    )

    blood_bank_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("blood_banks.id", ondelete="CASCADE"), index=True
    )
    blood_group: Mapped[str] = mapped_column(String(3))
    component_type: Mapped[str] = mapped_column(String(80), index=True)
    availability_status: Mapped[str] = mapped_column(String(30), default="UNKNOWN", index=True)
    availability_updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED", index=True)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)


class EmergencyAccessGrant(Base, IdMixin, TimestampMixin):
    __tablename__ = "emergency_access_grants"
    __table_args__ = (
        CheckConstraint("length(reason) >= 10", name="ck_emergency_access_reason"),
        Index("ix_emergency_grant_patient_expires", "patient_id", "expires_at"),
        Index("ix_emergency_grant_actor_expires", "actor_user_id", "expires_at"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    reason: Mapped[str] = mapped_column(String(1000))
    scope: Mapped[str] = mapped_column(String(80), default="MINIMAL_EMERGENCY_PROFILE")
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
