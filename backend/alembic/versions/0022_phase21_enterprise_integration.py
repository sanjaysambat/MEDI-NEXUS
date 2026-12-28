"""Phase 21: Enterprise Integration, Background Jobs, HL7 v2, DICOMweb, Telemedicine WS Events & FK Performance Indexes."""

from alembic import op
import sqlalchemy as sa

revision = "0022_phase21_enterprise_integration"
down_revision = "0021_phase20_hospital_ops_workforce"
branch_labels = None
depends_on = None

# Missing FK indexes identified by Phase 21 SQLAlchemy metadata audit
FK_PERF_INDEXES: list[tuple[str, str, str]] = [
    ("ix_ai_knowledge_docs_submitted_by", "ai_knowledge_documents", "submitted_by_user_id"),
    ("ix_ai_knowledge_docs_supersedes", "ai_knowledge_documents", "supersedes_id"),
    ("ix_ai_knowledge_docs_verified_by", "ai_knowledge_documents", "verified_by_user_id"),
    ("ix_emerg_field_updated_by", "emergency_field_assessments", "updated_by_user_id"),
    ("ix_emerg_field_triage_by", "emergency_field_assessments", "latest_triage_by_user_id"),
    ("ix_emerg_field_ambulance", "emergency_field_assessments", "ambulance_service_id"),
    ("ix_emerg_field_submitted_by", "emergency_field_assessments", "submitted_by_user_id"),
    ("ix_emerg_handover_events_actor", "emergency_handover_events", "actor_user_id"),
    ("ix_emerg_handovers_rejected_by", "emergency_hospital_handovers", "rejected_by_user_id"),
    ("ix_emerg_handovers_submitted_by", "emergency_hospital_handovers", "submitted_by_user_id"),
    ("ix_emerg_handovers_ack_by", "emergency_hospital_handovers", "acknowledged_by_user_id"),
    ("ix_emerg_triage_vital_obs", "emergency_triage_assessments", "vital_observation_id"),
    ("ix_gov_scheme_revs_updated_by", "government_scheme_revisions", "updated_by_user_id"),
    ("ix_hospital_depts_head_doctor", "hospital_departments", "head_doctor_id"),
    ("ix_hospital_profiles_admin_user", "hospital_profiles", "admin_user_id"),
    ("ix_inpatient_transfers_dest_bed", "inpatient_transfers", "destination_bed_id"),
    ("ix_inpatient_transfers_src_ward", "inpatient_transfers", "source_ward_id"),
    ("ix_inpatient_transfers_src_bed", "inpatient_transfers", "source_bed_id"),
    ("ix_inpatient_transfers_req_by", "inpatient_transfers", "requested_by_user_id"),
    ("ix_inpatient_transfers_dest_ward", "inpatient_transfers", "destination_ward_id"),
    ("ix_insurance_preauth_doctor", "insurance_pre_authorizations", "doctor_id"),
    ("ix_insurance_wf_events_actor", "insurance_workflow_events", "actor_user_id"),
    ("ix_medical_ai_entities_verified_by", "medical_ai_entities", "verified_by_user_id"),
    ("ix_medical_ai_reviews_reviewer", "medical_ai_reviews", "reviewer_user_id"),
    ("ix_medical_documents_uploaded_by", "medical_documents", "uploaded_by"),
    ("ix_medical_reports_reviewed_by", "medical_reports", "reviewed_by"),
    ("ix_patient_risk_scores_reviewer", "patient_risk_scores", "reviewer_id"),
    ("ix_patient_risk_scores_registry", "patient_risk_scores", "model_registry_id"),
    ("ix_prescriptions_appointment_id", "prescriptions", "appointment_id"),
    ("ix_tm_clinical_notes_author", "telemedicine_clinical_notes", "authored_by_user_id"),
]


def upgrade() -> None:
    op.create_table(
        "background_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("job_type", sa.String(80), nullable=False),
        sa.Column("queue_name", sa.String(48), nullable=False, server_default="default"),
        sa.Column("idempotency_key", sa.String(160), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("next_run_at", sa.DateTime(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("result_json", sa.JSON(), nullable=True),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.UniqueConstraint("idempotency_key", name="uq_bg_jobs_idempotency"),
        sa.CheckConstraint("status IN ('PENDING', 'RUNNING', 'RETRY_WAIT', 'COMPLETED', 'DEAD_LETTER')", name="ck_bg_job_status"),
        sa.CheckConstraint("attempts >= 0", name="ck_bg_job_attempts_nonneg"),
        sa.CheckConstraint("max_attempts >= 1", name="ck_bg_job_max_attempts_pos"),
    )
    op.create_index("ix_bg_jobs_job_type", "background_jobs", ["job_type"])
    op.create_index("ix_bg_jobs_queue_status_next", "background_jobs", ["queue_name", "status", "next_run_at"])
    op.create_index("ix_bg_jobs_hospital_id", "background_jobs", ["hospital_id"])

    op.create_table(
        "notification_delivery_logs",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("notification_id", sa.Uuid(), sa.ForeignKey("notifications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel", sa.String(24), nullable=False),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("provider_message_id", sa.String(120), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_summary", sa.String(300), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("status IN ('DELIVERED', 'RETRYING', 'FAILED', 'DEFERRED')", name="ck_notif_delivery_status"),
    )
    op.create_index("ix_notif_delivery_notif_channel", "notification_delivery_logs", ["notification_id", "channel"])

    op.create_table(
        "telemedicine_ws_events",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("session_id", sa.Uuid(), sa.ForeignKey("telemedicine_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message_id", sa.Uuid(), sa.ForeignKey("telemedicine_messages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("sender_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipient_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("client_event_id", sa.String(64), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("delivery_status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("delivered_at", sa.DateTime(), nullable=True),
        sa.Column("acked_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("session_id", "sequence_no", name="uq_tm_ws_event_seq"),
        sa.UniqueConstraint("session_id", "sender_user_id", "client_event_id", name="uq_tm_ws_event_dedup"),
        sa.CheckConstraint("delivery_status IN ('PENDING', 'DELIVERED', 'ACKED', 'FAILED')", name="ck_tm_ws_delivery_status"),
    )
    op.create_index("ix_tm_ws_session_seq", "telemedicine_ws_events", ["session_id", "sequence_no"])

    op.create_table(
        "hl7_message_receipts",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("message_control_id", sa.String(80), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("message_type", sa.String(24), nullable=False),
        sa.Column("trigger_event", sa.String(24), nullable=False),
        sa.Column("sending_application", sa.String(80), nullable=True),
        sa.Column("sending_facility", sa.String(80), nullable=True),
        sa.Column("validation_status", sa.String(24), nullable=False),
        sa.Column("ack_code", sa.String(4), nullable=False),
        sa.Column("ack_payload", sa.Text(), nullable=False),
        sa.Column("parsed_summary_json", sa.JSON(), nullable=True),
        sa.Column("errors_json", sa.JSON(), nullable=True),
        sa.Column("ingested_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.UniqueConstraint("hospital_id", "message_control_id", name="uq_hl7_hospital_control_id"),
        sa.UniqueConstraint("hospital_id", "payload_sha256", name="uq_hl7_hospital_payload_hash"),
        sa.CheckConstraint("ack_code IN ('AA', 'AE', 'AR')", name="ck_hl7_ack_code"),
    )
    op.create_index("ix_hl7_receipts_hosp_type", "hl7_message_receipts", ["hospital_id", "message_type"])

    op.create_table(
        "dicom_study_links",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("medical_documents.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("study_instance_uid", sa.String(128), nullable=False),
        sa.Column("series_instance_uid", sa.String(128), nullable=True),
        sa.Column("sop_instance_uid", sa.String(128), nullable=True),
        sa.Column("modality", sa.String(32), nullable=False, server_default="OT"),
        sa.Column("pacs_endpoint_label", sa.String(120), nullable=True),
        sa.Column("sync_status", sa.String(32), nullable=False, server_default="LOCAL_VAULT_ONLY"),
        sa.Column("study_metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.UniqueConstraint("study_instance_uid", "sop_instance_uid", name="uq_dicom_study_sop"),
        sa.CheckConstraint("sync_status IN ('LOCAL_VAULT_ONLY', 'QUEUED', 'SYNCED', 'PACS_UNCONFIGURED', 'FAILED')", name="ck_dicom_sync_status"),
    )
    op.create_index("ix_dicom_study_uid", "dicom_study_links", ["study_instance_uid"])

    op.create_table(
        "external_integration_telemetry",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("integration_key", sa.String(48), unique=True, nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="UNCONFIGURED"),
        sa.Column("total_requests", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_requests", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("avg_latency_ms", sa.Float(), nullable=True),
        sa.Column("last_latency_ms", sa.Float(), nullable=True),
        sa.Column("last_error_summary", sa.String(300), nullable=True),
        sa.Column("config_requirements", sa.Text(), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint("status IN ('UNCONFIGURED', 'SANDBOX_READY', 'HEALTHY', 'DEGRADED', 'UNAVAILABLE')", name="ck_ext_telemetry_status"),
    )

    for ix_name, table_name, col_name in FK_PERF_INDEXES:
        op.create_index(ix_name, table_name, [col_name], if_not_exists=True)


def downgrade() -> None:
    for ix_name, table_name, _ in reversed(FK_PERF_INDEXES):
        op.drop_index(ix_name, table_name=table_name, if_exists=True)

    op.drop_table("external_integration_telemetry")
    op.drop_index("ix_dicom_study_uid", table_name="dicom_study_links")
    op.drop_table("dicom_study_links")
    op.drop_index("ix_hl7_receipts_hosp_type", table_name="hl7_message_receipts")
    op.drop_table("hl7_message_receipts")
    op.drop_index("ix_tm_ws_session_seq", table_name="telemedicine_ws_events")
    op.drop_table("telemedicine_ws_events")
    op.drop_index("ix_notif_delivery_notif_channel", table_name="notification_delivery_logs")
    op.drop_table("notification_delivery_logs")
    op.drop_index("ix_bg_jobs_hospital_id", table_name="background_jobs")
    op.drop_index("ix_bg_jobs_queue_status_next", table_name="background_jobs")
    op.drop_index("ix_bg_jobs_job_type", table_name="background_jobs")
    op.drop_table("background_jobs")
