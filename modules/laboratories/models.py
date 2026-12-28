"""Step 9 models. Reuses users/patients, doctors, hospitals, Step 6 documents & medical_records. Adapt imports."""
import enum, uuid
from datetime import datetime, date
from sqlalchemy import (String, Text, Float, Boolean, Integer, Date, DateTime, Numeric, ForeignKey,
                        UniqueConstraint, Index, text)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base  # EXISTING

class OrderStatus(str, enum.Enum):
    REQUESTED="REQUESTED"; CONFIRMED="CONFIRMED"; SAMPLE_PENDING="SAMPLE_PENDING"
    SAMPLE_COLLECTED="SAMPLE_COLLECTED"; PROCESSING="PROCESSING"; RESULT_READY="RESULT_READY"
    REVIEWED="REVIEWED"; CANCELLED="CANCELLED"

class ResultSource(str, enum.Enum):
    LAB_CONFIRMED="LAB_CONFIRMED"; AI_EXTRACTED="AI_EXTRACTED"   # AI values need human verification

class ResultFlag(str, enum.Enum):
    NORMAL="NORMAL"; LOW="LOW"; HIGH="HIGH"; CRITICAL="CRITICAL"

def _id(): return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
def _ts(): return mapped_column(DateTime(timezone=True), server_default=text("now()"))
def _fk(t, **k): return mapped_column(ForeignKey(t, **k))

class Laboratory(Base):
    __tablename__ = "laboratories"
    id: Mapped[uuid.UUID] = _id()
    hospital_id: Mapped[uuid.UUID | None] = _fk("hospitals.id")           # optional association
    name: Mapped[str] = mapped_column(String(200), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str | None] = mapped_column(String(100), index=True)
    district: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(200))
    home_collection: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    accreditation: Mapped[str | None] = mapped_column(String(200))        # shown only if stored
    verification_status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    created_at: Mapped[datetime] = _ts()
    __table_args__ = (Index("ix_lab_lat_lon", "latitude", "longitude"),)

class LabStaff(Base):
    __tablename__ = "lab_staff"
    id: Mapped[uuid.UUID] = _id()
    user_id: Mapped[uuid.UUID] = _fk("users.id", ondelete="CASCADE")
    laboratory_id: Mapped[uuid.UUID] = _fk("laboratories.id", ondelete="CASCADE")
    __table_args__ = (UniqueConstraint("user_id", "laboratory_id"),)

class DiagnosticTest(Base):     # database-driven catalog; NO hard-coded reference ranges
    __tablename__ = "diagnostic_tests"
    id: Mapped[uuid.UUID] = _id()
    laboratory_id: Mapped[uuid.UUID] = _fk("laboratories.id", ondelete="CASCADE")
    category: Mapped[str] = mapped_column(String(60), index=True)          # HEMATOLOGY/BIOCHEMISTRY/IMAGING/...
    name: Mapped[str] = mapped_column(String(160), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    specimen_type: Mapped[str | None] = mapped_column(String(60))
    preparation_instructions: Mapped[str | None] = mapped_column(Text)
    turnaround_hours: Mapped[int | None] = mapped_column(Integer)
    availability_status: Mapped[str] = mapped_column(String(20), default="AVAILABLE")
    price: Mapped[float | None] = mapped_column(Numeric(10, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    extra: Mapped[dict | None] = mapped_column(JSONB)
    __table_args__ = (Index("ix_test_lab_cat", "laboratory_id", "category"),)

class LabOrder(Base):
    __tablename__ = "lab_orders"
    id: Mapped[uuid.UUID] = _id()
    patient_id: Mapped[uuid.UUID] = _fk("users.id")
    laboratory_id: Mapped[uuid.UUID] = _fk("laboratories.id")
    ordered_by_doctor_id: Mapped[uuid.UUID | None] = _fk("doctors.id")     # only via real consultation
    appointment_id: Mapped[uuid.UUID | None] = _fk("appointments.id")
    collection_method: Mapped[str] = mapped_column(String(20))              # LAB_VISIT / HOME
    collection_date: Mapped[date] = mapped_column(Date)
    status: Mapped[OrderStatus] = mapped_column(default=OrderStatus.REQUESTED, index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), onupdate=datetime.utcnow)
    __table_args__ = (Index("ix_order_patient_created", "patient_id", "created_at"),)

class LabOrderItem(Base):
    __tablename__ = "lab_order_items"
    id: Mapped[uuid.UUID] = _id()
    order_id: Mapped[uuid.UUID] = _fk("lab_orders.id", ondelete="CASCADE")
    test_id: Mapped[uuid.UUID] = _fk("diagnostic_tests.id")
    __table_args__ = (UniqueConstraint("order_id", "test_id"),)

class Sample(Base):
    __tablename__ = "lab_samples"
    id: Mapped[uuid.UUID] = _id()
    order_id: Mapped[uuid.UUID] = _fk("lab_orders.id", ondelete="CASCADE")
    specimen_type: Mapped[str | None] = mapped_column(String(60))
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processing_status: Mapped[str | None] = mapped_column(String(30))

class LabResult(Base):
    __tablename__ = "lab_results"
    id: Mapped[uuid.UUID] = _id()
    order_id: Mapped[uuid.UUID] = _fk("lab_orders.id")
    patient_id: Mapped[uuid.UUID] = _fk("users.id", ondelete="RESTRICT")
    laboratory_id: Mapped[uuid.UUID] = _fk("laboratories.id")
    test_id: Mapped[uuid.UUID] = _fk("diagnostic_tests.id")
    result_status: Mapped[str] = mapped_column(String(20), default="DRAFT")   # DRAFT / PUBLISHED
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resulted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by_doctor_id: Mapped[uuid.UUID | None] = _fk("doctors.id")
    clinical_note: Mapped[str | None] = mapped_column(Text)
    report_document_id: Mapped[uuid.UUID | None] = _fk("documents.id")        # Step 6 vault
    medical_record_id: Mapped[uuid.UUID | None] = _fk("medical_records.id")   # set once -> no duplicates
    __table_args__ = (UniqueConstraint("order_id", "test_id"), Index("ix_result_patient", "patient_id", "resulted_at"))

class ResultParameter(Base):
    """All values/units/ranges/flags come from the lab. Nothing is inferred or defaulted."""
    __tablename__ = "lab_result_parameters"
    id: Mapped[uuid.UUID] = _id()
    result_id: Mapped[uuid.UUID] = _fk("lab_results.id", ondelete="CASCADE")
    name: Mapped[str] = mapped_column(String(120))
    value: Mapped[str] = mapped_column(String(80))
    unit: Mapped[str | None] = mapped_column(String(30))
    reference_range: Mapped[str | None] = mapped_column(String(120))
    flag: Mapped[ResultFlag | None] = mapped_column()                     # NULL = lab gave no flag
    source: Mapped[ResultSource] = mapped_column(default=ResultSource.LAB_CONFIRMED)
    verified_by_user_id: Mapped[uuid.UUID | None] = _fk("users.id")       # required before AI values are trusted
