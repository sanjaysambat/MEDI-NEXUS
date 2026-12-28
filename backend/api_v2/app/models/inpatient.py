"""MediNexus AI API v2 - Inpatient Care, Wards, Beds & Admissions Database Models.

Implements persistent relational entities for hospital wards, beds, inpatient admissions,
bed allocations, and transfer history with transactional integrity.
"""

from datetime import datetime, timezone
import enum
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin

if TYPE_CHECKING:
    from app.models.doctor import DoctorProfile
    from app.models.hospital import Hospital, HospitalDepartment
    from app.models.patient import PatientProfile
    from app.models.user import User


class WardType(str, enum.Enum):
    """Clinical ward categorization."""

    GENERAL = "GENERAL"
    ICU = "ICU"
    HDU = "HDU"
    MATERNITY = "MATERNITY"
    PEDIATRIC = "PEDIATRIC"
    SURGICAL = "SURGICAL"
    ISOLATION = "ISOLATION"
    EMERGENCY = "EMERGENCY"
    OTHER = "OTHER"


class BedType(str, enum.Enum):
    """Hospital bed classification."""

    STANDARD = "STANDARD"
    ICU = "ICU"
    BARIATRIC = "BARIATRIC"
    PEDIATRIC = "PEDIATRIC"
    ISOLATION = "ISOLATION"
    CRADLE = "CRADLE"
    OTHER = "OTHER"


class BedStatus(str, enum.Enum):
    """Operational availability status of a hospital bed."""

    AVAILABLE = "AVAILABLE"
    RESERVED = "RESERVED"
    OCCUPIED = "OCCUPIED"
    CLEANING = "CLEANING"
    MAINTENANCE = "MAINTENANCE"
    OUT_OF_SERVICE = "OUT_OF_SERVICE"


class AdmissionType(str, enum.Enum):
    """Inpatient admission intake pathway."""

    EMERGENCY = "EMERGENCY"
    ELECTIVE = "ELECTIVE"
    TRANSFER = "TRANSFER"
    OBSERVATION = "OBSERVATION"
    OTHER = "OTHER"


class AdmissionPriority(str, enum.Enum):
    """Clinical urgency triage of the admission."""

    ROUTINE = "ROUTINE"
    URGENT = "URGENT"
    STAT = "STAT"


class AdmissionStatus(str, enum.Enum):
    """Lifecycle status of the inpatient admission."""

    ADMITTED = "ADMITTED"
    TRANSFERRED = "TRANSFERRED"
    DISCHARGED = "DISCHARGED"
    CANCELLED = "CANCELLED"


class Ward(Base, IdMixin, TimestampMixin):
    """Hospital ward facility unit."""

    __tablename__ = "wards"

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    ward_type: Mapped[WardType] = mapped_column(
        Enum(WardType, native_enum=False, length=40),
        default=WardType.GENERAL,
        nullable=False,
        index=True,
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    floor_location: Mapped[str | None] = mapped_column(String(100), nullable=True)
    capacity: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    # Relationships
    hospital: Mapped["Hospital"] = relationship("Hospital", lazy="selectin")
    beds: Mapped[list["Bed"]] = relationship("Bed", back_populates="ward", cascade="all, delete-orphan", lazy="selectin")

    __table_args__ = (
        UniqueConstraint("hospital_id", "name", name="uq_wards_hospital_name"),
    )


class Bed(Base, IdMixin, TimestampMixin):
    """Individual hospital bed belonging to a ward."""

    __tablename__ = "beds"

    ward_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("wards.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    bed_number: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    bed_type: Mapped[BedType] = mapped_column(
        Enum(BedType, native_enum=False, length=40),
        default=BedType.STANDARD,
        nullable=False,
        index=True,
    )
    status: Mapped[BedStatus] = mapped_column(
        Enum(BedStatus, native_enum=False, length=30),
        default=BedStatus.AVAILABLE,
        nullable=False,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    current_admission_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("inpatient_admissions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Relationships
    ward: Mapped[Ward] = relationship(Ward, back_populates="beds", lazy="selectin")
    current_admission: Mapped["InpatientAdmission | None"] = relationship(
        "InpatientAdmission",
        foreign_keys=[current_admission_id],
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint("ward_id", "bed_number", name="uq_beds_ward_bed_number"),
    )


class InpatientAdmission(Base, IdMixin, TimestampMixin):
    """Clinical inpatient admission encounter record."""

    __tablename__ = "inpatient_admissions"

    admission_number: Mapped[str] = mapped_column(String(60), unique=True, index=True, nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    admitting_doctor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("doctor_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    admission_date: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False, index=True)
    admission_reason: Mapped[str] = mapped_column(Text, nullable=False)
    clinical_indication: Mapped[str | None] = mapped_column(Text, nullable=True)
    admission_type: Mapped[AdmissionType] = mapped_column(
        Enum(AdmissionType, native_enum=False, length=30),
        default=AdmissionType.EMERGENCY,
        nullable=False,
        index=True,
    )
    priority: Mapped[AdmissionPriority] = mapped_column(
        Enum(AdmissionPriority, native_enum=False, length=20),
        default=AdmissionPriority.ROUTINE,
        nullable=False,
        index=True,
    )
    status: Mapped[AdmissionStatus] = mapped_column(
        Enum(AdmissionStatus, native_enum=False, length=30),
        default=AdmissionStatus.ADMITTED,
        nullable=False,
        index=True,
    )
    discharged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    discharge_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    discharge_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    patient: Mapped["PatientProfile"] = relationship("PatientProfile", lazy="selectin")
    hospital: Mapped["Hospital"] = relationship("Hospital", lazy="selectin")
    admitting_doctor: Mapped["DoctorProfile | None"] = relationship("DoctorProfile", lazy="selectin")
    allocations: Mapped[list["BedAllocation"]] = relationship("BedAllocation", back_populates="admission", lazy="selectin")


class BedAllocation(Base, IdMixin, TimestampMixin):
    """Historical and active assignment of a patient admission to a bed."""

    __tablename__ = "bed_allocations"

    admission_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("inpatient_admissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    bed_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("beds.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ward_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("wards.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    allocated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)
    released_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    allocation_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Relationships
    admission: Mapped[InpatientAdmission] = relationship(InpatientAdmission, back_populates="allocations", lazy="selectin")
    bed: Mapped[Bed] = relationship(Bed, lazy="selectin")
    ward: Mapped[Ward] = relationship(Ward, lazy="selectin")


class InpatientTransfer(Base, IdMixin, TimestampMixin):
    """Audit log of patient transfers between wards/beds."""

    __tablename__ = "inpatient_transfers"

    admission_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("inpatient_admissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_ward_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("wards.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_bed_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("beds.id", ondelete="RESTRICT"),
        nullable=False,
    )
    destination_ward_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("wards.id", ondelete="RESTRICT"),
        nullable=False,
    )
    destination_bed_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("beds.id", ondelete="RESTRICT"),
        nullable=False,
    )
    transfer_reason: Mapped[str] = mapped_column(Text, nullable=False)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    transferred_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="COMPLETED", nullable=False)

    # Relationships
    admission: Mapped[InpatientAdmission] = relationship(InpatientAdmission, lazy="selectin")
    source_ward: Mapped[Ward] = relationship(Ward, foreign_keys=[source_ward_id], lazy="selectin")
    source_bed: Mapped[Bed] = relationship(Bed, foreign_keys=[source_bed_id], lazy="selectin")
    destination_ward: Mapped[Ward] = relationship(Ward, foreign_keys=[destination_ward_id], lazy="selectin")
    destination_bed: Mapped[Bed] = relationship(Bed, foreign_keys=[destination_bed_id], lazy="selectin")
