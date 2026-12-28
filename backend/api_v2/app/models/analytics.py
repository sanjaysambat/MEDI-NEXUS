"""MediNexus AI API v2 - Analytics & Operational Intelligence Database Models.

Maps directly to existing PostgreSQL tables created in Alembic migration 0009:
- `health_timeline_events`
- `patient_feature_snapshots`
- `analytics_model_registry`
- `patient_risk_scores`
- `data_quality_assessments`
with zero schema drift and no database migrations.
"""

from datetime import datetime, timezone
import enum
from typing import Any
import uuid

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class TimelineEventType(str, enum.Enum):
    """Event types for longitudinal health timeline."""

    APPOINTMENT = "APPOINTMENT"
    LAB_RESULT = "LAB_RESULT"
    PRESCRIPTION = "PRESCRIPTION"
    TELEMEDICINE = "TELEMEDICINE"
    EMERGENCY = "EMERGENCY"
    IMAGING = "IMAGING"
    MEDICAL_RECORD = "MEDICAL_RECORD"
    ALERT = "ALERT"


class ModelStatus(str, enum.Enum):
    """Predictive model lifecycle status."""

    PROTOTYPE = "PROTOTYPE"
    STAGING = "STAGING"
    PRODUCTION = "PRODUCTION"
    RETIRED = "RETIRED"


class RiskCategory(str, enum.Enum):
    """Statistical risk categories."""

    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class PredictionStatus(str, enum.Enum):
    """Review lifecycle for clinical decision support predictions."""

    GENERATED = "GENERATED"
    PENDING_REVIEW = "PENDING_REVIEW"
    REVIEWED = "REVIEWED"
    ACCEPTED = "ACCEPTED"
    DISMISSED = "DISMISSED"


class HealthTimelineEvent(Base):
    """Read-derived chronological health event matching 'health_timeline_events' table."""

    __tablename__ = "health_timeline_events"
    __table_args__ = (
        Index("ix_timeline_patient_date", "patient_id", "event_date"),
        Index("ix_timeline_patient_type", "patient_id", "event_type"),
        UniqueConstraint("patient_id", "source_table", "source_id", name="uq_timeline_source"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    event_date: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_table: Mapped[str] = mapped_column(String(80), nullable=False)
    source_id: Mapped[str] = mapped_column(String(80), nullable=False)
    doctor_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    extra_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )


class PatientFeatureSnapshot(Base):
    """Computed feature values matching 'patient_feature_snapshots' table."""

    __tablename__ = "patient_feature_snapshots"
    __table_args__ = (
        Index("ix_feature_patient_name", "patient_id", "feature_name"),
        Index("ix_feature_generated_at", "patient_id", "generated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    feature_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    feature_version: Mapped[str] = mapped_column(String(20), default="1.0", nullable=False)
    value_numeric: Mapped[float | None] = mapped_column(Float, nullable=True)
    value_text: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_records_json: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    calculation_method: Mapped[str | None] = mapped_column(String(200), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False, index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )


class AnalyticsModelRegistry(Base):
    """Predictive model catalogue matching 'analytics_model_registry' table."""

    __tablename__ = "analytics_model_registry"
    __table_args__ = (
        UniqueConstraint("model_name", "model_version", name="uq_model_registry_name_version"),
        Index("ix_model_registry_name", "model_name"),
        Index("ix_model_registry_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    model_name: Mapped[str] = mapped_column(String(150), nullable=False)
    model_version: Mapped[str] = mapped_column(String(40), nullable=False)
    feature_version: Mapped[str] = mapped_column(String(20), default="1.0", nullable=False)
    framework: Mapped[str] = mapped_column(String(80), default="python-statistics", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="PROTOTYPE", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    methodology: Mapped[str | None] = mapped_column(Text, nullable=True)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    metrics_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    intended_use: Mapped[str | None] = mapped_column(Text, nullable=True)
    deployment_approved_by: Mapped[str | None] = mapped_column(String(200), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )


class PatientRiskScore(Base):
    """Statistical risk score matching 'patient_risk_scores' table."""

    __tablename__ = "patient_risk_scores"
    __table_args__ = (
        Index("ix_risk_patient_model", "patient_id", "model_name", "prediction_timestamp"),
        Index("ix_risk_status", "status", "prediction_timestamp"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_registry_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("analytics_model_registry.id", ondelete="SET NULL"), nullable=True
    )
    model_name: Mapped[str] = mapped_column(String(150), nullable=False)
    model_version: Mapped[str] = mapped_column(String(40), nullable=False)
    feature_version: Mapped[str] = mapped_column(String(20), default="1.0", nullable=False)
    risk_category: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    risk_score_numeric: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    explanation_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    prediction_horizon_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    prediction_timestamp: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="GENERATED", nullable=False, index=True)
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )


class DataQualityAssessment(Base):
    """Patient data quality metrics matching 'data_quality_assessments' table."""

    __tablename__ = "data_quality_assessments"
    __table_args__ = (
        Index("ix_dqa_patient_assessed", "patient_id", "assessed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    completeness_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    consistency_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    recency_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    overall_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    issues_json: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    assessed_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False, index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )
