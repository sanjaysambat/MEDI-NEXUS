"""Step 8 models. Extends Step 7 (doctors.hospital_id already exists). Adapt Base/imports to your project."""
import enum, uuid
from datetime import datetime, time
from sqlalchemy import (String, Text, Float, Boolean, Integer, Time, DateTime, ForeignKey,
                        UniqueConstraint, CheckConstraint, Index, text)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base  # EXISTING

class VerificationStatus(str, enum.Enum):
    PENDING = "PENDING"; VERIFIED = "VERIFIED"; SUSPENDED = "SUSPENDED"; REJECTED = "REJECTED"

def _id(): return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
def _ts(): return mapped_column(DateTime(timezone=True), server_default=text("now()"))

class Hospital(Base):  # if a hospitals table exists from Step 7, EXTEND it with an Alembic add-column migration instead
    __tablename__ = "hospitals"
    id: Mapped[uuid.UUID] = _id()
    name: Mapped[str] = mapped_column(String(200), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    hospital_type: Mapped[str | None] = mapped_column(String(50), index=True)  # GOVERNMENT/PRIVATE/CLINIC...
    address: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str | None] = mapped_column(String(100), index=True)
    district: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20), index=True)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(200))
    logo_url: Mapped[str | None] = mapped_column(String(500))
    emergency_available: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    emergency_phone: Mapped[str | None] = mapped_column(String(30))
    emergency_24x7: Mapped[bool] = mapped_column(Boolean, default=False)
    insurance_supported: Mapped[bool] = mapped_column(Boolean, default=False)
    verification_status: Mapped[VerificationStatus] = mapped_column(default=VerificationStatus.PENDING, index=True)
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), onupdate=datetime.utcnow)
    __table_args__ = (
        CheckConstraint("latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180", name="ck_hospital_coords"),
        Index("ix_hospital_lat_lon", "latitude", "longitude"),   # bounding-box prefilter
    )

class HospitalAdmin(Base):  # reuse your role system; this only links a user to ONE hospital scope
    __tablename__ = "hospital_admins"
    id: Mapped[uuid.UUID] = _id()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    hospital_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    __table_args__ = (UniqueConstraint("user_id", "hospital_id"),)

class HospitalDepartment(Base):
    __tablename__ = "hospital_departments"
    id: Mapped[uuid.UUID] = _id()
    hospital_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)   # free-form: admins configure
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    __table_args__ = (UniqueConstraint("hospital_id", "name"),)

class HospitalService(Base):
    __tablename__ = "hospital_services"
    id: Mapped[uuid.UUID] = _id()
    hospital_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    service_type: Mapped[str] = mapped_column(String(40), index=True)  # CONSULTATION/DIAGNOSTICS/SURGERY/PHARMACY...
    name: Mapped[str] = mapped_column(String(160), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")

class HospitalFacility(Base):  # only configured facilities are ever shown
    __tablename__ = "hospital_facilities"
    id: Mapped[uuid.UUID] = _id()
    hospital_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    facility_type: Mapped[str] = mapped_column(String(40))   # ICU/NICU/OT/BLOOD_BANK/AMBULANCE/PARKING/...
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    details: Mapped[str | None] = mapped_column(String(300))
    __table_args__ = (UniqueConstraint("hospital_id", "facility_type"),)

class HospitalHours(Base):
    __tablename__ = "hospital_hours"
    id: Mapped[uuid.UUID] = _id()
    hospital_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    day_of_week: Mapped[int] = mapped_column(Integer)
    opens: Mapped[time | None] = mapped_column(Time)
    closes: Mapped[time | None] = mapped_column(Time)

class DoctorAffiliation(Base):
    """Doctor <-> hospital (+department). Reuses Step 7 Doctor; no duplicate profiles."""
    __tablename__ = "doctor_affiliations"
    id: Mapped[uuid.UUID] = _id()
    doctor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("doctors.id", ondelete="CASCADE"), index=True)
    hospital_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("hospital_departments.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    __table_args__ = (UniqueConstraint("doctor_id", "hospital_id", "department_id"),)

class HospitalReview(Base):
    __tablename__ = "hospital_reviews"
    id: Mapped[uuid.UUID] = _id()
    hospital_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    rating: Mapped[int] = mapped_column(Integer)
    text: Mapped[str | None] = mapped_column(Text)
    moderation_status: Mapped[str] = mapped_column(String(20), default="PENDING")
    created_at: Mapped[datetime] = _ts()
    __table_args__ = (UniqueConstraint("hospital_id", "user_id"),   # one review per user per hospital
                      CheckConstraint("rating BETWEEN 1 AND 5"))
