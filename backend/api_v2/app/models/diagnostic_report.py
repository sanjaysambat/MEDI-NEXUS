"""MediNexus AI API v2 - Diagnostic Results and Reports Models.

Maps directly to existing PostgreSQL `lab_results`, `medical_reports`, and `medical_records` tables.
"""

from datetime import datetime, timezone
import enum
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class LabResultStatus(str, enum.Enum):
    """Lifecycle states of individual laboratory test results."""

    PENDING = "pending"
    PRELIMINARY = "preliminary"
    COMPLETED = "completed"
    VERIFIED = "verified"


class LabResult(Base):
    """Specific diagnostic test outcome item linked to a laboratory order."""

    __tablename__ = "lab_results"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    lab_order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lab_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lab_test_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lab_tests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    result_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    reference_range: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default=LabResultStatus.PENDING.value, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )


class MedicalReport(Base):
    """Formal clinical diagnostic report document."""

    __tablename__ = "medical_reports"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doctor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("doctor_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    report_type: Mapped[str] = mapped_column(String(60), default="diagnostic_report", nullable=False)
    report_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )


from app.models.medical_record import MedicalRecord

# Clean domain aliases
DiagnosticResult = LabResult
DiagnosticReport = MedicalReport
