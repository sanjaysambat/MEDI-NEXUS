"""MediNexus AI API v2 - Diagnostic / Lab Order Model.

Maps directly to existing PostgreSQL `lab_orders` table.
"""

from datetime import datetime, timezone
import enum
import uuid

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class LabOrderStatus(str, enum.Enum):
    """Lifecycle states of a diagnostic lab order."""

    ORDERED = "ordered"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class LabOrder(Base):
    """Diagnostic laboratory order placed by a clinician or authorized patient."""

    __tablename__ = "lab_orders"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    doctor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("doctor_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    laboratory_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("laboratories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(30), default=LabOrderStatus.ORDERED.value, nullable=False)
    order_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )


# Clean domain aliases
DiagnosticOrder = LabOrder
DiagnosticOrderStatus = LabOrderStatus
