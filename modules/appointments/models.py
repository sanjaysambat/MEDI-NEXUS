"""Step 7 models. Adapt Base/User/Hospital imports and naming to your project."""
import enum, uuid
from datetime import datetime, time
from sqlalchemy import (String, Text, Integer, Time, DateTime, ForeignKey, Enum,
                        Boolean, Numeric, text, Index)
from sqlalchemy.dialects.postgresql import UUID, ExcludeConstraint, TSTZRANGE
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base  # <- EXISTING declarative base

class AppointmentStatus(str, enum.Enum):
    PENDING = "PENDING"; CONFIRMED = "CONFIRMED"; RESCHEDULED = "RESCHEDULED"
    CHECKED_IN = "CHECKED_IN"; IN_PROGRESS = "IN_PROGRESS"; COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"; NO_SHOW = "NO_SHOW"

# statuses that occupy a slot
ACTIVE = ("PENDING", "CONFIRMED", "RESCHEDULED", "CHECKED_IN", "IN_PROGRESS")

class Doctor(Base):
    __tablename__ = "doctors"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), unique=True)
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("hospitals.id"))
    specialization: Mapped[str] = mapped_column(String(120), index=True)
    sub_specialization: Mapped[str | None] = mapped_column(String(120))
    qualifications: Mapped[str | None] = mapped_column(Text)
    experience_years: Mapped[int | None] = mapped_column(Integer)
    biography: Mapped[str | None] = mapped_column(Text)
    languages: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    consultation_modes: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)  # IN_PERSON/TELEMEDICINE
    fee: Mapped[float | None] = mapped_column(Numeric(10, 2))
    location: Mapped[str | None] = mapped_column(String(160), index=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    slot_minutes: Mapped[int] = mapped_column(Integer, default=30)
    buffer_minutes: Mapped[int] = mapped_column(Integer, default=0)

from sqlalchemy.dialects.postgresql import ARRAY  # noqa

class DoctorAvailability(Base):
    __tablename__ = "doctor_availability"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    doctor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("doctors.id", ondelete="CASCADE"), index=True)
    day_of_week: Mapped[int] = mapped_column(Integer)          # 0=Mon..6=Sun
    start_time: Mapped[time] = mapped_column(Time)             # doctor-local
    end_time: Mapped[time] = mapped_column(Time)
    break_start: Mapped[time | None] = mapped_column(Time)
    break_end: Mapped[time | None] = mapped_column(Time)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class DoctorTimeOff(Base):  # blocked dates, holidays, leave
    __tablename__ = "doctor_time_off"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    doctor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("doctors.id", ondelete="CASCADE"), index=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(String(200))

class Appointment(Base):
    __tablename__ = "appointments"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    doctor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("doctors.id"), index=True)
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("hospitals.id"))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)  # UTC
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    block_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # end_at + buffer
    appointment_type: Mapped[str] = mapped_column(String(30))  # CONSULTATION/FOLLOW_UP/TELEMEDICINE
    status: Mapped[AppointmentStatus] = mapped_column(Enum(AppointmentStatus), default=AppointmentStatus.PENDING, index=True)
    reason: Mapped[str | None] = mapped_column(Text)
    patient_notes: Mapped[str | None] = mapped_column(Text)
    doctor_notes: Mapped[str | None] = mapped_column(Text)   # NEVER serialize to patient
    medical_record_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("medical_records.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), onupdate=datetime.utcnow)

    __table_args__ = (
        # DB-level double-booking guard: no overlapping active appointments per doctor.
        ExcludeConstraint(
            ("doctor_id", "="),
            (text("tstzrange(start_at, block_end, '[)')"), "&&"),
            where=text("status IN ('PENDING','CONFIRMED','RESCHEDULED','CHECKED_IN','IN_PROGRESS')"),
            name="no_overlapping_doctor_appointments",
            using="gist",
        ),
        Index("ix_appt_doctor_start", "doctor_id", "start_at"),
    )

# Alembic migration must first run:  op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
