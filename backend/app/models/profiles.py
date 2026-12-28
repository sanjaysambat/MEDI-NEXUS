import enum
import uuid
from datetime import date

from sqlalchemy import Boolean, Date, Enum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin


class HospitalType(str, enum.Enum):
    GOVERNMENT = "GOVERNMENT"
    PRIVATE = "PRIVATE"


class Verification(str, enum.Enum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class Hospital(Base, IdMixin, TimestampMixin):
    __tablename__ = "hospital_profiles"
    name: Mapped[str] = mapped_column(String(200), index=True)
    type: Mapped[HospitalType] = mapped_column(Enum(HospitalType, native_enum=False, length=20))
    address: Mapped[str | None] = mapped_column(String(400))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    emergency: Mapped[bool] = mapped_column(Boolean, default=False)
    departments: Mapped[str] = mapped_column(String(1000), default="")
    phone: Mapped[str | None] = mapped_column(String(32))
    admin_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    operating_hours: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verification: Mapped[Verification] = mapped_column(Enum(Verification, native_enum=False, length=20), default=Verification.PENDING)
    facilities_info: Mapped[str | None] = mapped_column(Text, nullable=True)
    insurance_partners: Mapped[str | None] = mapped_column(Text, nullable=True)
    ambulance_available: Mapped[bool] = mapped_column(Boolean, default=False)


class PatientProfile(Base, IdMixin, TimestampMixin):
    __tablename__ = "patient_profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(String(20))
    blood_group: Mapped[str | None] = mapped_column(String(5))
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    country: Mapped[str | None] = mapped_column(String(120), nullable=True)
    emergency_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class DoctorProfile(Base, IdMixin, TimestampMixin):
    __tablename__ = "doctor_profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("hospital_profiles.id"), index=True)
    specialty: Mapped[str] = mapped_column(String(100), index=True)
    qualification: Mapped[str | None] = mapped_column(String(200))
    registration_number: Mapped[str | None] = mapped_column(String(64), unique=True)
    experience_years: Mapped[int] = mapped_column(Integer, default=0)
    languages: Mapped[str] = mapped_column(String(200), default="")
    verification: Mapped[Verification] = mapped_column(Enum(Verification, native_enum=False, length=20), default=Verification.PENDING)
    work_start_hour: Mapped[int] = mapped_column(Integer, default=9)  # weekdays; replaced by doctor_schedules later
    work_end_hour: Mapped[int] = mapped_column(Integer, default=17)
    slot_minutes: Mapped[int] = mapped_column(Integer, default=30)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    consultation_fee: Mapped[float | None] = mapped_column(Float, nullable=True)
    consultation_modes: Mapped[str] = mapped_column(String(100), default="In-person")  # comma-sep: In-person,Video,Both
    sub_specialty: Mapped[str | None] = mapped_column(String(100), nullable=True)
