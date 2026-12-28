"""Phase 23: Clinical Quality Facility Scoping (`hospital_id` on CAPA/Indicators) & Missing FK Indexes."""

from alembic import op
import sqlalchemy as sa

revision = "0024_phase23_quality_scoping_and_fk_indexes"
down_revision = "0023_phase22_ai_predictive_governance"
branch_labels = None
depends_on = None

# Missing FK indexes identified in Phase 23 Stage 1 SQLAlchemy vs Alembic audit
PHASE23_FK_INDEXES: list[tuple[str, str, str]] = [
    ("ix_bg_jobs_created_by", "background_jobs", "created_by_user_id"),
    ("ix_dicom_links_patient", "dicom_study_links", "patient_id"),
    ("ix_dicom_links_hospital", "dicom_study_links", "hospital_id"),
    ("ix_dicom_links_created_by", "dicom_study_links", "created_by_user_id"),
    ("ix_hl7_receipts_patient", "hl7_message_receipts", "patient_id"),
    ("ix_hl7_receipts_ingested_by", "hl7_message_receipts", "ingested_by_user_id"),
    ("ix_tm_ws_events_message", "telemedicine_ws_events", "message_id"),
    ("ix_tm_ws_events_sender", "telemedicine_ws_events", "sender_user_id"),
    ("ix_tm_ws_events_recipient", "telemedicine_ws_events", "recipient_user_id"),
    ("ix_surgery_sched_consent", "surgery_schedules", "consent_id"),
    ("ix_surgery_sched_med_rec", "surgery_schedules", "medical_record_id"),
    ("ix_surgery_sched_created_by", "surgery_schedules", "created_by_user_id"),
    ("ix_opd_queue_prio_auth_by", "opd_queue_entries", "priority_authorized_by_user_id"),
    ("ix_opd_queue_created_by", "opd_queue_entries", "created_by_user_id"),
    ("ix_po_requisition", "purchase_orders", "requisition_id"),
    ("ix_po_issued_by", "purchase_orders", "issued_by_user_id"),
    ("ix_po_items_medicine", "purchase_order_items", "medicine_id"),
    ("ix_req_requested_by", "purchase_requisitions", "requested_by_user_id"),
    ("ix_req_approved_by", "purchase_requisitions", "approved_by_user_id"),
    ("ix_grn_pharmacy", "goods_received_notes", "pharmacy_id"),
    ("ix_grn_received_by", "goods_received_notes", "received_by_user_id"),
    ("ix_pr_grn", "purchase_returns", "grn_id"),
    ("ix_pr_vendor", "purchase_returns", "vendor_id"),
    ("ix_pr_created_by", "purchase_returns", "created_by_user_id"),
    ("ix_ins_denials_patient", "insurance_denials", "patient_id"),
    ("ix_ins_denials_resp_user", "insurance_denials", "responsible_user_id"),
    ("ix_ins_denials_created_by", "insurance_denials", "created_by_user_id"),
    ("ix_hr_att_recorded_by", "hr_attendance_logs", "recorded_by_user_id"),
    ("ix_hr_leave_reviewed_by", "hr_leave_requests", "reviewed_by_user_id"),
    ("ix_hr_ot_authorized_by", "hr_overtime_records", "authorized_by_user_id"),
    ("ix_hr_job_created_by", "hr_job_postings", "created_by_user_id"),
    ("ix_hr_app_hired_staff", "hr_applicants", "hired_staff_id"),
    ("ix_hr_payroll_created_by", "hr_payroll_runs", "created_by_user_id"),
    ("ix_hr_payroll_approved_by", "hr_payroll_runs", "approved_by_user_id"),
    ("ix_surv_def_created_by", "surveillance_case_definitions", "created_by_user_id"),
    ("ix_surv_agg_submitted_by", "disease_surveillance_aggregates", "submitted_by_user_id"),
]


def upgrade() -> None:
    op.add_column(
        "quality_corrective_actions",
        sa.Column(
            "hospital_id",
            sa.Uuid(),
            sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_quality_capa_hospital", "quality_corrective_actions", ["hospital_id"], if_not_exists=True)

    op.add_column(
        "quality_indicators",
        sa.Column(
            "hospital_id",
            sa.Uuid(),
            sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_quality_indicators_hospital", "quality_indicators", ["hospital_id"], if_not_exists=True)

    for idx_name, table_name, col_name in PHASE23_FK_INDEXES:
        op.create_index(idx_name, table_name, [col_name], if_not_exists=True)


def downgrade() -> None:
    for idx_name, table_name, _col in reversed(PHASE23_FK_INDEXES):
        op.drop_index(idx_name, table_name=table_name, if_exists=True)

    op.drop_index("ix_quality_indicators_hospital", table_name="quality_indicators", if_exists=True)
    op.drop_column("quality_indicators", "hospital_id")

    op.drop_index("ix_quality_capa_hospital", table_name="quality_corrective_actions", if_exists=True)
    op.drop_column("quality_corrective_actions", "hospital_id")
