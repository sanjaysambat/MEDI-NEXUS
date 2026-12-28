"""MediNexus AI API v2 - Clinical Intelligence Alert Database Model.

Maps directly to existing 'analytics_alerts' PostgreSQL table with zero schema drift.
"""

from datetime import datetime, timezone
import uuid

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ClinicalAlert(Base):
    """Clinical safety and decision support alert matching 'analytics_alerts' table."""

    __tablename__ = "analytics_alerts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=True, index=True
    )
    doctor_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    alert_category: Mapped[str] = mapped_column(String(30), default="CLINICAL_SAFETY", nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), default="INFO", nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_model: Mapped[str | None] = mapped_column(String(150), default="clinical_rules_engine_v2", nullable=True)
    extra_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False, index=True)
    dedup_key: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )


# Alias
AnalyticsAlert = ClinicalAlert
