"""MediNexus AI API v2 - Emergency & Critical Care Coordination Models.

Maps directly to existing PostgreSQL tables created in Alembic migration 0005:
- `emergency_patient_info`
- `patient_emergency_contacts`
- `ambulance_services`
- `blood_banks`
- `blood_availability`
- `emergency_access_grants`
with zero schema drift and no database migrations.
"""

from datetime import datetime, timezone
import uuid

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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.hospital import Hospital
from app.models.patient import PatientProfile
from app.models.user import User


class EmergencyPatientInfo(Base):
    """Emergency clinical profile and allergy registry matching 'emergency_patient_info' table."""

    __tablename__ = "emergency_patient_info"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    allergies: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_medications: Mapped[str | None] = mapped_column(Text, nullable=True)
    major_conditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    emergency_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )

    patient: Mapped[PatientProfile] = relationship(PatientProfile, lazy="selectin", foreign_keys=[patient_id])


class EmergencyContact(Base):
    """Patient emergency contact matching 'patient_emergency_contacts' table."""

    __tablename__ = "patient_emergency_contacts"
    __table_args__ = (
        CheckConstraint("priority >= 1 AND priority <= 5", name="ck_emergency_contact_priority"),
        Index("ix_emergency_contact_patient_priority", "patient_id", "priority"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    relationship_name: Mapped[str | None] = mapped_column("relationship", String(80), nullable=True)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )

    patient: Mapped[PatientProfile] = relationship(PatientProfile, lazy="selectin", foreign_keys=[patient_id])


class AmbulanceService(Base):
    """Emergency ambulance resource directory matching 'ambulance_services' table."""

    __tablename__ = "ambulance_services"
    __table_args__ = (
        CheckConstraint("latitude IS NULL OR (latitude >= -90 AND latitude <= 90)", name="ck_ambulance_latitude"),
        CheckConstraint("longitude IS NULL OR (longitude >= -180 AND longitude <= 180)", name="ck_ambulance_longitude"),
        Index("ix_ambulance_service_search", "verification_status", "availability_status", "service_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    provider_name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    service_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    official_reference_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    coverage_area: Mapped[str | None] = mapped_column(String(300), nullable=True, index=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    availability_status: Mapped[str] = mapped_column(String(30), default="UNKNOWN", index=True, nullable=False)
    availability_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED", index=True, nullable=False)
    active_status: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )


class BloodBank(Base):
    """Accredited blood bank registry matching 'blood_banks' table."""

    __tablename__ = "blood_banks"
    __table_args__ = (
        CheckConstraint("latitude IS NULL OR (latitude >= -90 AND latitude <= 90)", name="ck_blood_bank_latitude"),
        CheckConstraint("longitude IS NULL OR (longitude >= -180 AND longitude <= 180)", name="ck_blood_bank_longitude"),
        Index("ix_blood_bank_verification_city", "verification_status", "city"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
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
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED", index=True, nullable=False)
    active_status: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )

    hospital: Mapped[Hospital | None] = relationship(Hospital, lazy="selectin", foreign_keys=[hospital_id])


class BloodAvailability(Base):
    """Component inventory tracking matching 'blood_availability' table."""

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

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    blood_bank_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("blood_banks.id", ondelete="CASCADE"), index=True, nullable=False
    )
    blood_group: Mapped[str] = mapped_column(String(3), nullable=False)
    component_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    availability_status: Mapped[str] = mapped_column(String(30), default="UNKNOWN", index=True, nullable=False)
    availability_updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED", index=True, nullable=False)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )

    blood_bank: Mapped[BloodBank] = relationship(BloodBank, lazy="selectin", foreign_keys=[blood_bank_id])


class EmergencyAccessGrant(Base):
    """Audited break-glass emergency access grant matching 'emergency_access_grants' table."""

    __tablename__ = "emergency_access_grants"
    __table_args__ = (
        CheckConstraint("length(reason) >= 10", name="ck_emergency_access_reason"),
        Index("ix_emergency_grant_patient_expires", "patient_id", "expires_at"),
        Index("ix_emergency_grant_actor_expires", "actor_user_id", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)
    scope: Mapped[str] = mapped_column(String(80), default="MINIMAL_EMERGENCY_PROFILE", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )

    patient: Mapped[PatientProfile] = relationship(PatientProfile, lazy="selectin", foreign_keys=[patient_id])
    actor: Mapped[User] = relationship(User, lazy="selectin", foreign_keys=[actor_user_id])
