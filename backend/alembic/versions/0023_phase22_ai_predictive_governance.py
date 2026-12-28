"""Phase 22: Predictive AI Infrastructure, Clinical Risk Evaluation, Drift, Forecasting & RAG Document ACLs."""

from alembic import op
import sqlalchemy as sa

revision = "0023_phase22_ai_predictive_governance"
down_revision = "0022_phase21_enterprise_integration"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_dataset_versions",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("dataset_name", sa.String(120), nullable=False),
        sa.Column("dataset_version", sa.String(60), nullable=False),
        sa.Column("dataset_type", sa.String(40), nullable=False),
        sa.Column("target_name", sa.String(80), nullable=False),
        sa.Column("prediction_horizon", sa.String(60), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("positive_count", sa.Integer(), nullable=True),
        sa.Column("sha256_hash", sa.String(64), nullable=False),
        sa.Column("feature_schema_json", sa.JSON(), nullable=False),
        sa.Column("split_config_json", sa.JSON(), nullable=False),
        sa.Column("leakage_checks_json", sa.JSON(), nullable=False),
        sa.Column("provenance_notes", sa.Text(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.UniqueConstraint("dataset_name", "dataset_version", name="uq_ai_dataset_name_version"),
    )
    op.create_index("ix_ai_dataset_versions_type", "ai_dataset_versions", ["dataset_type"])
    op.create_index("ix_ai_dataset_versions_created_by", "ai_dataset_versions", ["created_by_user_id"])

    op.create_table(
        "ai_model_evaluations",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("model_registry_id", sa.Uuid(), sa.ForeignKey("analytics_model_registry.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dataset_version_id", sa.Uuid(), sa.ForeignKey("ai_dataset_versions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("task_type", sa.String(40), nullable=False),
        sa.Column("artifact_key", sa.String(200), nullable=False),
        sa.Column("artifact_sha256", sa.String(64), nullable=False),
        sa.Column("decision_threshold", sa.Float(), nullable=True),
        sa.Column("class_imbalance_ratio", sa.Float(), nullable=True),
        sa.Column("auroc", sa.Float(), nullable=True),
        sa.Column("auprc", sa.Float(), nullable=True),
        sa.Column("sensitivity", sa.Float(), nullable=True),
        sa.Column("specificity", sa.Float(), nullable=True),
        sa.Column("brier_score", sa.Float(), nullable=True),
        sa.Column("ece_score", sa.Float(), nullable=True),
        sa.Column("mae", sa.Float(), nullable=True),
        sa.Column("rmse", sa.Float(), nullable=True),
        sa.Column("smape", sa.Float(), nullable=True),
        sa.Column("confidence_intervals_json", sa.JSON(), nullable=False),
        sa.Column("subgroup_metrics_json", sa.JSON(), nullable=False),
        sa.Column("calibration_bins_json", sa.JSON(), nullable=False),
        sa.Column("feature_importances_json", sa.JSON(), nullable=False),
        sa.Column("limitations_json", sa.JSON(), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ai_model_evals_registry_eval", "ai_model_evaluations", ["model_registry_id", "evaluated_at"])
    op.create_index("ix_ai_model_evals_registry", "ai_model_evaluations", ["model_registry_id"])
    op.create_index("ix_ai_model_evals_dataset", "ai_model_evaluations", ["dataset_version_id"])

    op.create_table(
        "ai_drift_reports",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("model_registry_id", sa.Uuid(), sa.ForeignKey("analytics_model_registry.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reference_dataset_id", sa.Uuid(), sa.ForeignKey("ai_dataset_versions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("psi_max", sa.Float(), nullable=False),
        sa.Column("mean_ks_stat", sa.Float(), nullable=False),
        sa.Column("feature_drift_json", sa.JSON(), nullable=False),
        sa.Column("drift_status", sa.String(30), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("checked_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ai_drift_model_checked", "ai_drift_reports", ["model_registry_id", "checked_at"])
    op.create_index("ix_ai_drift_ref_dataset", "ai_drift_reports", ["reference_dataset_id"])
    op.create_index("ix_ai_drift_checked_by", "ai_drift_reports", ["checked_by_user_id"])

    op.create_table(
        "ai_governance_approvals",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("model_registry_id", sa.Uuid(), sa.ForeignKey("analytics_model_registry.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("from_status", sa.String(30), nullable=False),
        sa.Column("to_status", sa.String(30), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("decided_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ai_gov_approvals_model_decided", "ai_governance_approvals", ["model_registry_id", "decided_at"])
    op.create_index("ix_ai_gov_approvals_actor", "ai_governance_approvals", ["actor_user_id"])

    op.create_table(
        "ai_forecast_records",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("forecast_type", sa.String(40), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("target_key", sa.String(160), nullable=False),
        sa.Column("model_registry_id", sa.Uuid(), sa.ForeignKey("analytics_model_registry.id", ondelete="SET NULL"), nullable=True),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.Column("history_days", sa.Integer(), nullable=False),
        sa.Column("forecast_series_json", sa.JSON(), nullable=False),
        sa.Column("actual_baseline_json", sa.JSON(), nullable=False),
        sa.Column("mae", sa.Float(), nullable=True),
        sa.Column("rmse", sa.Float(), nullable=True),
        sa.Column("smape", sa.Float(), nullable=True),
        sa.Column("stock_status", sa.String(30), nullable=True),
        sa.Column("advisory_only", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("auto_order_created", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("generated_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("generated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ai_forecasts_type_hospital", "ai_forecast_records", ["forecast_type", "hospital_id", "generated_at"])
    op.create_index("ix_ai_forecasts_hospital", "ai_forecast_records", ["hospital_id"])
    op.create_index("ix_ai_forecasts_model", "ai_forecast_records", ["model_registry_id"])
    op.create_index("ix_ai_forecasts_gen_by", "ai_forecast_records", ["generated_by_user_id"])

    op.create_table(
        "ai_knowledge_access_policies",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("ai_knowledge_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("allowed_roles_json", sa.JSON(), nullable=False),
        sa.Column("patient_scope_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sensitivity_tier", sa.String(30), nullable=False, server_default="STANDARD"),
        sa.UniqueConstraint("document_id", name="uq_ai_knowledge_acl_document"),
    )
    op.create_index("ix_ai_knowledge_acl_doc", "ai_knowledge_access_policies", ["document_id"])
    op.create_index("ix_ai_knowledge_acl_hosp", "ai_knowledge_access_policies", ["hospital_id"])
    op.create_index("ix_ai_knowledge_acl_pat", "ai_knowledge_access_policies", ["patient_scope_id"])


def downgrade() -> None:
    op.drop_table("ai_knowledge_access_policies")
    op.drop_table("ai_forecast_records")
    op.drop_table("ai_governance_approvals")
    op.drop_table("ai_drift_reports")
    op.drop_table("ai_model_evaluations")
    op.drop_table("ai_dataset_versions")
