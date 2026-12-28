"""
MediNexus AI — Step 17
Analytics & Predictive Intelligence Models

These models store normalised analytics representations.
Original clinical records are NEVER modified by the analytics engine.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin, utcnow


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class TimelineEventType(str, enum.Enum):
    APPOINTMENT = "APPOINTMENT"
    LAB_RESULT = "LAB_RESULT"
    PRESCRIPTION = "PRESCRIPTION"
    TELEMEDICINE = "TELEMEDICINE"
    EMERGENCY = "EMERGENCY"
    IMAGING = "IMAGING"
    MEDICAL_RECORD = "MEDICAL_RECORD"
    ALERT = "ALERT"


class ModelStatus(str, enum.Enum):
    PROTOTYPE = "PROTOTYPE"      # NOT validated for clinical use — research only
    STAGING = "STAGING"          # Under validation
    PRODUCTION = "PRODUCTION"    # Validated and approved (requires governance review)
    RETIRED = "RETIRED"          # No longer in use


class RiskCategory(str, enum.Enum):
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"   # < minimum data points


class PredictionStatus(str, enum.Enum):
    GENERATED = "GENERATED"
    PENDING_REVIEW = "PENDING_REVIEW"
    REVIEWED = "REVIEWED"
    ACCEPTED = "ACCEPTED"
    DISMISSED = "DISMISSED"


class AlertCategory(str, enum.Enum):
    LAB_TREND = "LAB_TREND"
    ANOMALY = "ANOMALY"
    FOLLOW_UP = "FOLLOW_UP"
    APPOINTMENT = "APPOINTMENT"
    RISK_CHANGE = "RISK_CHANGE"
    DATA_QUALITY = "DATA_QUALITY"
    MODEL_WARNING = "MODEL_WARNING"


class AlertSeverity(str, enum.Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class AlertStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"
    SUPPRESSED = "SUPPRESSED"


# ---------------------------------------------------------------------------
# Health Timeline Event
# ---------------------------------------------------------------------------

class HealthTimelineEvent(Base, IdMixin, TimestampMixin):
    """
    Normalised, append-only chronological health event for a patient.

    Derived from existing records (appointments, lab results, prescriptions,
    telemedicine sessions, imaging studies, etc.).  The source records are
    NEVER modified; this is a read-derived analytics representation only.

    Provenance is maintained via source_table + source_id.
    """
    __tablename__ = "health_timeline_events"
    __table_args__ = (
        Index("ix_timeline_patient_date", "patient_id", "event_date"),
        Index("ix_timeline_patient_type", "patient_id", "event_type"),
        UniqueConstraint("patient_id", "source_table", "source_id", name="uq_timeline_source"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(
        Enum(TimelineEventType, native_enum=False, length=30), index=True
    )
    event_date: Mapped[datetime] = mapped_column(DateTime, index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Provenance
    source_table: Mapped[str] = mapped_column(String(80))      # e.g. "appointments"
    source_id: Mapped[str] = mapped_column(String(80))         # stringified UUID of source row
    doctor_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    extra_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)


# ---------------------------------------------------------------------------
# Patient Feature Snapshot  (Feature Store)
# ---------------------------------------------------------------------------

class PatientFeatureSnapshot(Base, IdMixin, TimestampMixin):
    """
    Pre-computed feature values for a patient at a point in time.

    Each row represents one feature for one patient with full provenance:
    which source records were used, which calculation method was applied,
    and when it was generated.

    The analytics engine reads these during risk scoring so that features
    are computed once and reused across multiple models.
    """
    __tablename__ = "patient_feature_snapshots"
    __table_args__ = (
        Index("ix_feature_patient_name", "patient_id", "feature_name"),
        Index("ix_feature_generated_at", "patient_id", "generated_at"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    feature_name: Mapped[str] = mapped_column(String(120), index=True)
    feature_version: Mapped[str] = mapped_column(String(20), default="1.0")
    value_numeric: Mapped[float | None] = mapped_column(Float, nullable=True)
    value_text: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Provenance
    source_records_json: Mapped[list | None] = mapped_column(JSON, nullable=True)   # list of {table, id}
    calculation_method: Mapped[str | None] = mapped_column(String(200), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


# ---------------------------------------------------------------------------
# Analytics Model Registry
# ---------------------------------------------------------------------------

class AnalyticsModelRegistry(Base, IdMixin, TimestampMixin):
    """
    Registry of all predictive / analytical models used in MediNexus.

    A model must be registered here before any PatientRiskScore can reference it.
    PROTOTYPE models must never be presented as clinically validated to patients.

    Every prediction includes the model_name, model_version, and feature_version
    to enable reproducibility and traceability of historical predictions.
    """
    __tablename__ = "analytics_model_registry"
    __table_args__ = (
        UniqueConstraint("model_name", "model_version", name="uq_model_registry_name_version"),
    )

    model_name: Mapped[str] = mapped_column(String(150), index=True)
    model_version: Mapped[str] = mapped_column(String(40))
    feature_version: Mapped[str] = mapped_column(String(20), default="1.0")
    framework: Mapped[str] = mapped_column(String(80), default="python-statistics")
    status: Mapped[str] = mapped_column(
        Enum(ModelStatus, native_enum=False, length=20),
        default=ModelStatus.PROTOTYPE,
        index=True,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    methodology: Mapped[str | None] = mapped_column(Text, nullable=True)   # documented approach
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)   # explicit limitations
    metrics_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # evaluation metrics
    intended_use: Mapped[str | None] = mapped_column(Text, nullable=True)
    deployment_approved_by: Mapped[str | None] = mapped_column(String(200), nullable=True)


# ---------------------------------------------------------------------------
# Patient Risk Score
# ---------------------------------------------------------------------------

class PatientRiskScore(Base, IdMixin, TimestampMixin):
    """
    Risk stratification result for one patient from one model at one point in time.

    Historical predictions are NEVER overwritten.  When a model is retrained or
    a patient's data changes, a new row is inserted and the old rows remain for
    auditability.  Each row references the model_registry_id + model_version +
    feature_version that generated it.

    IMPORTANT: risk_category is a statistical indicator, NOT a clinical diagnosis.
    The explanation_json contains the features that drove the score so clinicians
    can review and dismiss/accept the prediction.
    """
    __tablename__ = "patient_risk_scores"
    __table_args__ = (
        Index("ix_risk_patient_model", "patient_id", "model_name", "prediction_timestamp"),
        Index("ix_risk_status", "status", "prediction_timestamp"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    model_registry_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("analytics_model_registry.id", ondelete="SET NULL"), nullable=True
    )
    model_name: Mapped[str] = mapped_column(String(150))
    model_version: Mapped[str] = mapped_column(String(40))
    feature_version: Mapped[str] = mapped_column(String(20), default="1.0")

    risk_category: Mapped[str] = mapped_column(
        Enum(RiskCategory, native_enum=False, length=30), index=True
    )
    risk_score_numeric: Mapped[float | None] = mapped_column(Float, nullable=True)   # 0.0 – 1.0
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)           # 0.0 – 1.0
    data_quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)   # 0.0 – 1.0
    explanation_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    prediction_horizon_days: Mapped[int] = mapped_column(Integer, default=30)
    prediction_timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    status: Mapped[str] = mapped_column(
        Enum(PredictionStatus, native_enum=False, length=20),
        default=PredictionStatus.GENERATED,
        index=True,
    )
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


# ---------------------------------------------------------------------------
# Analytics Alert
# ---------------------------------------------------------------------------

class AnalyticsAlert(Base, IdMixin, TimestampMixin):
    """
    Intelligence alert generated by the analytics engine.

    Alert fatigue is controlled by:
      - dedup_key: prevents duplicate alerts for the same event
      - cooldown_until: prevents re-alerting for a period after acknowledgement
      - status: SUPPRESSED alerts are silenced by user or rule

    An alert means "unusual pattern requiring review" — NOT a diagnosis.
    """
    __tablename__ = "analytics_alerts"
    __table_args__ = (
        Index("ix_alert_patient_status", "patient_id", "status", "created_at"),
        Index("ix_alert_dedup", "dedup_key", "status"),
        Index("ix_alert_category_severity", "alert_category", "severity"),
    )

    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=True, index=True
    )
    doctor_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    alert_category: Mapped[str] = mapped_column(
        Enum(AlertCategory, native_enum=False, length=30), index=True
    )
    severity: Mapped[str] = mapped_column(
        Enum(AlertSeverity, native_enum=False, length=20),
        default=AlertSeverity.INFO,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(300))
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_model: Mapped[str | None] = mapped_column(String(150), nullable=True)
    extra_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    status: Mapped[str] = mapped_column(
        Enum(AlertStatus, native_enum=False, length=20),
        default=AlertStatus.ACTIVE,
        index=True,
    )
    dedup_key: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


# ---------------------------------------------------------------------------
# Data Quality Assessment
# ---------------------------------------------------------------------------

class DataQualityAssessment(Base, IdMixin, TimestampMixin):
    """
    Per-patient data quality score computed by the analytics engine.

    Scores are 0.0 – 1.0.  A low score means the analytics engine has
    less reliable data to work with and predictions should be treated
    with increased caution.  Issues are stored as a list of human-readable
    descriptions explaining what is missing or inconsistent.
    """
    __tablename__ = "data_quality_assessments"
    __table_args__ = (
        Index("ix_dqa_patient_assessed", "patient_id", "assessed_at"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    completeness_score: Mapped[float] = mapped_column(Float, default=0.0)   # 0-1
    consistency_score: Mapped[float] = mapped_column(Float, default=0.0)    # 0-1
    recency_score: Mapped[float] = mapped_column(Float, default=0.0)        # 0-1
    overall_score: Mapped[float] = mapped_column(Float, default=0.0)        # 0-1 (weighted avg)
    issues_json: Mapped[list | None] = mapped_column(JSON, nullable=True)   # list of str
    assessed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
