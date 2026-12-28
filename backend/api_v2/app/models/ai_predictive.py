"""MediNexus AI API v2 - Phase 22 Predictive AI, Evaluation, Drift & Governance Models.

Introduces governed ML lifecycle tables mapped to Alembic migration `0023_phase22_ai_predictive_governance`:
- `ai_dataset_versions`: Versioned synthetic/de-identified cohort registry with SHA-256 integrity.
- `ai_model_evaluations`: Reproducible evaluation metrics (AUROC, AUPRC, Brier, ECE, CIs, subgroup bias).
- `ai_drift_reports`: Feature distribution & Population Stability Index (PSI) drift checks.
- `ai_governance_approvals`: Human promotion, rollback, and retirement decision ledger.
- `ai_forecast_records`: Bed occupancy & pharmacy demand forecasts explicitly flagged as predictions.
- `ai_knowledge_access_policies`: Document-level RBAC & facility access control for RAG chunks.
"""

from datetime import datetime
import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class AiDatasetVersion(Base, IdMixin, TimestampMixin):
    """Versioned dataset metadata & feature schema provenance for ML training/eval."""

    __tablename__ = "ai_dataset_versions"
    __table_args__ = (
        UniqueConstraint("dataset_name", "dataset_version", name="uq_ai_dataset_name_version"),
        Index("ix_ai_dataset_versions_type", "dataset_type"),
    )

    dataset_name: Mapped[str] = mapped_column(String(120), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(60), nullable=False)
    dataset_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_name: Mapped[str] = mapped_column(String(80), nullable=False)
    prediction_horizon: Mapped[str] = mapped_column(String(60), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    positive_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    feature_schema_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    split_config_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    leakage_checks_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    provenance_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )


class AiModelEvaluation(Base, IdMixin, TimestampMixin):
    """Reproducible evaluation report, calibration, confidence intervals, and subgroup bias check."""

    __tablename__ = "ai_model_evaluations"
    __table_args__ = (
        Index("ix_ai_model_evals_registry_eval", "model_registry_id", "evaluated_at"),
    )

    model_registry_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analytics_model_registry.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_dataset_versions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    task_type: Mapped[str] = mapped_column(String(40), nullable=False)
    artifact_key: Mapped[str] = mapped_column(String(200), nullable=False)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    decision_threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    class_imbalance_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    auroc: Mapped[float | None] = mapped_column(Float, nullable=True)
    auprc: Mapped[float | None] = mapped_column(Float, nullable=True)
    sensitivity: Mapped[float | None] = mapped_column(Float, nullable=True)
    specificity: Mapped[float | None] = mapped_column(Float, nullable=True)
    brier_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    ece_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    rmse: Mapped[float | None] = mapped_column(Float, nullable=True)
    smape: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_intervals_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    subgroup_metrics_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    calibration_bins_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    feature_importances_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    limitations_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class AiDriftReport(Base, IdMixin, TimestampMixin):
    """Feature drift & Population Stability Index (PSI) assessment."""

    __tablename__ = "ai_drift_reports"
    __table_args__ = (
        Index("ix_ai_drift_model_checked", "model_registry_id", "checked_at"),
    )

    model_registry_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analytics_model_registry.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reference_dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ai_dataset_versions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    psi_max: Mapped[float] = mapped_column(Float, nullable=False)
    mean_ks_stat: Mapped[float] = mapped_column(Float, nullable=False)
    feature_drift_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    drift_status: Mapped[str] = mapped_column(String(30), nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    checked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    checked_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class AiGovernanceApproval(Base, IdMixin, TimestampMixin):
    """Human sign-off, promotion, rollback, and retirement decision ledger."""

    __tablename__ = "ai_governance_approvals"
    __table_args__ = (
        Index("ix_ai_gov_approvals_model_decided", "model_registry_id", "decided_at"),
    )

    model_registry_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analytics_model_registry.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    from_status: Mapped[str] = mapped_column(String(30), nullable=False)
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class AiForecastRecord(Base, IdMixin, TimestampMixin):
    """Bed occupancy and pharmacy demand forecasts clearly flagged as advisory predictions."""

    __tablename__ = "ai_forecast_records"
    __table_args__ = (
        Index("ix_ai_forecasts_type_hospital", "forecast_type", "hospital_id", "generated_at"),
    )

    forecast_type: Mapped[str] = mapped_column(String(40), nullable=False)
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    target_key: Mapped[str] = mapped_column(String(160), nullable=False)
    model_registry_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("analytics_model_registry.id", ondelete="SET NULL"), nullable=True, index=True
    )
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    history_days: Mapped[int] = mapped_column(Integer, nullable=False)
    forecast_series_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    actual_baseline_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    rmse: Mapped[float | None] = mapped_column(Float, nullable=True)
    smape: Mapped[float | None] = mapped_column(Float, nullable=True)
    stock_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    advisory_only: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_order_created: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    generated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    generated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class AiKnowledgeAccessPolicy(Base, IdMixin, TimestampMixin):
    """Document-level RBAC and facility scoping policy for AI RAG knowledge chunks."""

    __tablename__ = "ai_knowledge_access_policies"
    __table_args__ = (
        UniqueConstraint("document_id", name="uq_ai_knowledge_acl_document"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    allowed_roles_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    patient_scope_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    sensitivity_tier: Mapped[str] = mapped_column(String(30), default="STANDARD", nullable=False)
