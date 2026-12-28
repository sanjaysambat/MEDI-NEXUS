"""Alembic migration: Step 17 — Analytics & Predictive Intelligence tables."""
from alembic import op
import sqlalchemy as sa

revision = "0009_step17_analytics"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── health_timeline_events ─────────────────────────────────────────────
    op.create_table(
        "health_timeline_events",
        sa.Column("id", sa.Uuid(), nullable=False, primary_key=True),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(30), nullable=False),
        sa.Column("event_date", sa.DateTime(), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source_table", sa.String(80), nullable=False),
        sa.Column("source_id", sa.String(80), nullable=False),
        sa.Column("doctor_id", sa.Uuid(), nullable=True),
        sa.Column("extra_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("patient_id", "source_table", "source_id", name="uq_timeline_source"),
    )
    op.create_index("ix_timeline_patient_date", "health_timeline_events", ["patient_id", "event_date"])
    op.create_index("ix_timeline_patient_type", "health_timeline_events", ["patient_id", "event_type"])

    # ── patient_feature_snapshots ──────────────────────────────────────────
    op.create_table(
        "patient_feature_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False, primary_key=True),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("feature_name", sa.String(120), nullable=False),
        sa.Column("feature_version", sa.String(20), nullable=False, server_default="1.0"),
        sa.Column("value_numeric", sa.Float(), nullable=True),
        sa.Column("value_text", sa.String(500), nullable=True),
        sa.Column("source_records_json", sa.JSON(), nullable=True),
        sa.Column("calculation_method", sa.String(200), nullable=True),
        sa.Column("generated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_feature_patient_name", "patient_feature_snapshots", ["patient_id", "feature_name"])
    op.create_index("ix_feature_generated_at", "patient_feature_snapshots", ["patient_id", "generated_at"])

    # ── analytics_model_registry ───────────────────────────────────────────
    op.create_table(
        "analytics_model_registry",
        sa.Column("id", sa.Uuid(), nullable=False, primary_key=True),
        sa.Column("model_name", sa.String(150), nullable=False),
        sa.Column("model_version", sa.String(40), nullable=False),
        sa.Column("feature_version", sa.String(20), nullable=False, server_default="1.0"),
        sa.Column("framework", sa.String(80), nullable=False, server_default="python-statistics"),
        sa.Column("status", sa.String(20), nullable=False, server_default="PROTOTYPE"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("methodology", sa.Text(), nullable=True),
        sa.Column("limitations", sa.Text(), nullable=True),
        sa.Column("metrics_json", sa.JSON(), nullable=True),
        sa.Column("intended_use", sa.Text(), nullable=True),
        sa.Column("deployment_approved_by", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("model_name", "model_version", name="uq_model_registry_name_version"),
    )
    op.create_index("ix_model_registry_name", "analytics_model_registry", ["model_name"])
    op.create_index("ix_model_registry_status", "analytics_model_registry", ["status"])

    # ── patient_risk_scores ────────────────────────────────────────────────
    op.create_table(
        "patient_risk_scores",
        sa.Column("id", sa.Uuid(), nullable=False, primary_key=True),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("model_registry_id", sa.Uuid(), sa.ForeignKey("analytics_model_registry.id", ondelete="SET NULL"), nullable=True),
        sa.Column("model_name", sa.String(150), nullable=False),
        sa.Column("model_version", sa.String(40), nullable=False),
        sa.Column("feature_version", sa.String(20), nullable=False, server_default="1.0"),
        sa.Column("risk_category", sa.String(30), nullable=False),
        sa.Column("risk_score_numeric", sa.Float(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("data_quality_score", sa.Float(), nullable=True),
        sa.Column("explanation_json", sa.JSON(), nullable=True),
        sa.Column("prediction_horizon_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("prediction_timestamp", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("status", sa.String(20), nullable=False, server_default="GENERATED"),
        sa.Column("reviewer_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_risk_patient_model", "patient_risk_scores", ["patient_id", "model_name", "prediction_timestamp"])
    op.create_index("ix_risk_status", "patient_risk_scores", ["status", "prediction_timestamp"])

    # ── analytics_alerts ───────────────────────────────────────────────────
    op.create_table(
        "analytics_alerts",
        sa.Column("id", sa.Uuid(), nullable=False, primary_key=True),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=True),
        sa.Column("doctor_id", sa.Uuid(), nullable=True),
        sa.Column("alert_category", sa.String(30), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False, server_default="INFO"),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("source_model", sa.String(150), nullable=True),
        sa.Column("extra_json", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("dedup_key", sa.String(200), nullable=True),
        sa.Column("cooldown_until", sa.DateTime(), nullable=True),
        sa.Column("acknowledged_by", sa.Uuid(), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_alert_patient_status", "analytics_alerts", ["patient_id", "status", "created_at"])
    op.create_index("ix_alert_dedup", "analytics_alerts", ["dedup_key", "status"])
    op.create_index("ix_alert_category_severity", "analytics_alerts", ["alert_category", "severity"])

    # ── data_quality_assessments ───────────────────────────────────────────
    op.create_table(
        "data_quality_assessments",
        sa.Column("id", sa.Uuid(), nullable=False, primary_key=True),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("completeness_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("consistency_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("recency_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("overall_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("issues_json", sa.JSON(), nullable=True),
        sa.Column("assessed_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_dqa_patient_assessed", "data_quality_assessments", ["patient_id", "assessed_at"])

    # ── Seed: PROTOTYPE model registry entries ─────────────────────────────
    from datetime import datetime as _datetime
    import uuid as _uuid
    now_dt = _datetime(2026, 10, 11, 5, 0, 0)
    op.execute(
        sa.text(
            """
            INSERT INTO analytics_model_registry
                (id, model_name, model_version, feature_version, framework, status,
                 description, methodology, limitations, intended_use, created_at, updated_at)
            VALUES
                (:id1, 'appointment_noshow_risk_v1', '1.0', '1.0', 'python-statistics', 'PROTOTYPE',
                 'Appointment no-show risk indicator',
                 'Historical no-show rate: COUNT(NO_SHOW) / COUNT(total) for appointments with patient_user_id.',
                 'Requires minimum 3 appointments. Does not account for clinical urgency or patient circumstances. Not clinically validated.',
                 'Decision support only. Flag patients who may benefit from appointment reminders. Not a diagnosis.',
                 :now, :now),
                (:id2, 'followup_risk_v1', '1.0', '1.0', 'python-statistics', 'PROTOTYPE',
                 'Follow-up gap risk indicator',
                 'Days since last completed appointment. Thresholds: LOW <60d, MODERATE 60-120d, HIGH >=120d.',
                 'Does not account for clinical condition, treatment plan, or intentional care gaps. Not clinically validated.',
                 'Decision support only. Identify patients who may benefit from follow-up outreach. Not a diagnosis.',
                 :now, :now),
                (:id3, 'lab_anomaly_signal_v1', '1.0', '1.0', 'python-statistics', 'PROTOTYPE',
                 'Laboratory result anomaly signal',
                 'Z-score comparison of each lab value against the patient''s own historical values (personal baseline). Flags when |z| > 2.5.',
                 'Requires minimum 5 historical values per test. Does not compare to population norms. Does not diagnose disease. Not clinically validated.',
                 'Decision support only. Flag unusual lab patterns for clinical review. Not a diagnosis.',
                 :now, :now)
            """
        ).bindparams(
            sa.bindparam("id1", value=_uuid.uuid4(), type_=sa.Uuid()),
            sa.bindparam("id2", value=_uuid.uuid4(), type_=sa.Uuid()),
            sa.bindparam("id3", value=_uuid.uuid4(), type_=sa.Uuid()),
            sa.bindparam("now", value=now_dt, type_=sa.DateTime()),
        )
    )


def downgrade() -> None:
    op.drop_table("data_quality_assessments")
    op.drop_table("analytics_alerts")
    op.drop_table("patient_risk_scores")
    op.drop_table("analytics_model_registry")
    op.drop_table("patient_feature_snapshots")
    op.drop_table("health_timeline_events")
