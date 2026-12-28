"""MediNexus AI API v2 - Dedicated Patient Vitals Time-Series Database Models.

Stores individual timestamped clinical observations for physiological vitals,
supporting time-series history, partial observations, and nurse/clinician ingestion.
"""

from datetime import datetime, timezone
import enum
import uuid

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _now_utc() -> datetime:
    """Return naive UTC timestamp for PostgreSQL DateTime columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class VitalsSource(str, enum.Enum):
    """Origin of the physiological measurement."""

    MANUAL = "MANUAL"
    DEVICE = "DEVICE"
    IMPORT = "IMPORT"


class PatientVital(Base):
    """Dedicated patient vitals time-series observation model matching 'patient_vitals' table."""

    __tablename__ = "patient_vitals"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=_now_utc,
        index=True,
        nullable=False,
    )

    # Core physiological measurements (nullable to support partial observations)
    temperature: Mapped[float | None] = mapped_column(Float, nullable=True)
    heart_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    respiratory_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    systolic_bp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    diastolic_bp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    spo2: Mapped[float | None] = mapped_column(Float, nullable=True)
    weight: Mapped[float | None] = mapped_column(Float, nullable=True)
    height: Mapped[float | None] = mapped_column(Float, nullable=True)
    blood_glucose: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Measurement units
    temperature_unit: Mapped[str] = mapped_column(String(10), default="C", nullable=False)
    blood_pressure_unit: Mapped[str] = mapped_column(String(10), default="mmHg", nullable=False)
    weight_unit: Mapped[str] = mapped_column(String(10), default="kg", nullable=False)
    glucose_unit: Mapped[str] = mapped_column(String(10), default="mg/dL", nullable=False)

    # Ingestion provenance and clinical context
    source: Mapped[str] = mapped_column(String(20), default=VitalsSource.MANUAL.value, index=True, nullable=False)
    recorded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    encounter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        index=True,
        nullable=True,
    )
    inpatient_admission_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("inpatient_admissions.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now_utc, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=_now_utc,
        onupdate=_now_utc,
        nullable=False,
    )

    # Transparent aliases to support both standard naming and unit-suffixed property access
    @property
    def temperature_c(self) -> float | None:
        return self.temperature

    @temperature_c.setter
    def temperature_c(self, val: float | None) -> None:
        self.temperature = val

    @property
    def heart_rate_bpm(self) -> int | None:
        return self.heart_rate

    @heart_rate_bpm.setter
    def heart_rate_bpm(self, val: int | None) -> None:
        self.heart_rate = val

    @property
    def respiratory_rate_bpm(self) -> int | None:
        return self.respiratory_rate

    @respiratory_rate_bpm.setter
    def respiratory_rate_bpm(self, val: int | None) -> None:
        self.respiratory_rate = val

    @property
    def systolic_bp_mmhg(self) -> int | None:
        return self.systolic_bp

    @systolic_bp_mmhg.setter
    def systolic_bp_mmhg(self, val: int | None) -> None:
        self.systolic_bp = val

    @property
    def diastolic_bp_mmhg(self) -> int | None:
        return self.diastolic_bp

    @diastolic_bp_mmhg.setter
    def diastolic_bp_mmhg(self, val: int | None) -> None:
        self.diastolic_bp = val

    @property
    def spo2_percent(self) -> float | None:
        return self.spo2

    @spo2_percent.setter
    def spo2_percent(self, val: float | None) -> None:
        self.spo2 = val

    @property
    def weight_kg(self) -> float | None:
        return self.weight

    @weight_kg.setter
    def weight_kg(self, val: float | None) -> None:
        self.weight = val

    @property
    def height_cm(self) -> float | None:
        return self.height

    @height_cm.setter
    def height_cm(self, val: float | None) -> None:
        self.height = val

    @property
    def blood_glucose_mg_dl(self) -> float | None:
        return self.blood_glucose

    @blood_glucose_mg_dl.setter
    def blood_glucose_mg_dl(self, val: float | None) -> None:
        self.blood_glucose = val

    @property
    def admission_id(self) -> uuid.UUID | None:
        return self.inpatient_admission_id

    @admission_id.setter
    def admission_id(self, val: uuid.UUID | None) -> None:
        self.inpatient_admission_id = val


# Compatibility alias
PatientVitals = PatientVital
