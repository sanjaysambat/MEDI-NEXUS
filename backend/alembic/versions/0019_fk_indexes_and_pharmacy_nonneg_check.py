"""Add missing FK B-tree indexes (39 columns) and pharmacy_inventory non-negative stock CHECK constraint.

Revision ID: 0019_fk_indexes_and_pharmacy_nonneg_check
Revises: 0018_expand_users_role_check
Create Date: 2026-12-19 08:25:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0019_fk_indexes_and_pharmacy_nonneg_check"
down_revision: Union[str, None] = "0018_expand_users_role_check"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Exact 39 foreign-key columns lacking a leading index discovered in Phase 10 audit
FK_INDEX_TARGETS: tuple[tuple[str, str, str], ...] = (
    ("ix_ai_knowledge_docs_submitted_by", "ai_knowledge_documents", "submitted_by_user_id"),
    ("ix_ai_knowledge_docs_supersedes", "ai_knowledge_documents", "supersedes_id"),
    ("ix_ai_knowledge_docs_verified_by", "ai_knowledge_documents", "verified_by_user_id"),
    ("ix_emerg_field_assess_ambulance", "emergency_field_assessments", "ambulance_service_id"),
    ("ix_emerg_field_assess_latest_triage_by", "emergency_field_assessments", "latest_triage_by_user_id"),
    ("ix_emerg_field_assess_submitted_by", "emergency_field_assessments", "submitted_by_user_id"),
    ("ix_emerg_field_assess_updated_by", "emergency_field_assessments", "updated_by_user_id"),
    ("ix_emerg_handover_events_actor", "emergency_handover_events", "actor_user_id"),
    ("ix_emerg_hosp_handovers_ack_by", "emergency_hospital_handovers", "acknowledged_by_user_id"),
    ("ix_emerg_hosp_handovers_rejected_by", "emergency_hospital_handovers", "rejected_by_user_id"),
    ("ix_emerg_hosp_handovers_submitted_by", "emergency_hospital_handovers", "submitted_by_user_id"),
    ("ix_emerg_triage_vital_obs", "emergency_triage_assessments", "vital_observation_id"),
    ("ix_gov_scheme_revisions_updated_by", "government_scheme_revisions", "updated_by_user_id"),
    ("ix_hospital_depts_head_doctor", "hospital_departments", "head_doctor_id"),
    ("ix_hospital_profiles_admin_user", "hospital_profiles", "admin_user_id"),
    ("ix_inpatient_transfers_dest_bed", "inpatient_transfers", "destination_bed_id"),
    ("ix_inpatient_transfers_dest_ward", "inpatient_transfers", "destination_ward_id"),
    ("ix_inpatient_transfers_requested_by", "inpatient_transfers", "requested_by_user_id"),
    ("ix_inpatient_transfers_src_bed", "inpatient_transfers", "source_bed_id"),
    ("ix_inpatient_transfers_src_ward", "inpatient_transfers", "source_ward_id"),
    ("ix_insurance_preauth_doctor", "insurance_pre_authorizations", "doctor_id"),
    ("ix_insurance_workflow_actor", "insurance_workflow_events", "actor_user_id"),
    ("ix_lab_orders_doctor_id", "lab_orders", "doctor_id"),
    ("ix_lab_orders_laboratory_id", "lab_orders", "laboratory_id"),
    ("ix_med_ai_entities_verified_by", "medical_ai_entities", "verified_by_user_id"),
    ("ix_med_ai_reviews_reviewer", "medical_ai_reviews", "reviewer_user_id"),
    ("ix_medical_documents_uploaded_by", "medical_documents", "uploaded_by"),
    ("ix_medical_records_doctor_id", "medical_records", "doctor_id"),
    ("ix_medical_records_hospital_id", "medical_records", "hospital_id"),
    ("ix_medical_reports_doctor_id", "medical_reports", "doctor_id"),
    ("ix_medical_reports_document_id", "medical_reports", "document_id"),
    ("ix_medical_reports_reviewed_by", "medical_reports", "reviewed_by"),
    ("ix_patient_risk_scores_model_reg", "patient_risk_scores", "model_registry_id"),
    ("ix_patient_risk_scores_reviewer", "patient_risk_scores", "reviewer_id"),
    ("ix_prescriptions_appointment_id", "prescriptions", "appointment_id"),
    ("ix_telemed_notes_authored_by", "telemedicine_clinical_notes", "authored_by_user_id"),
    ("ix_xray_records_clinician_reviewed_by", "xray_records", "clinician_reviewed_by"),
    ("ix_xray_records_document_id", "xray_records", "document_id"),
    ("ix_xray_records_medical_record_id", "xray_records", "medical_record_id"),
)


def upgrade() -> None:
    bind = op.get_bind()
    neg_count = bind.execute(
        sa.text("SELECT COUNT(*) FROM pharmacy_inventory WHERE stock_quantity < 0")
    ).scalar()
    if neg_count and int(neg_count) > 0:
        raise RuntimeError(
            f"Cannot add ck_pharmacy_inventory_non_negative: {neg_count} negative stock rows exist"
        )

    if bind.dialect.name == "postgresql":
        op.execute(
            sa.text(
                "ALTER TABLE pharmacy_inventory "
                "DROP CONSTRAINT IF EXISTS ck_pharmacy_inventory_non_negative"
            )
        )
        op.execute(
            sa.text(
                "ALTER TABLE pharmacy_inventory "
                "ADD CONSTRAINT ck_pharmacy_inventory_non_negative CHECK (stock_quantity >= 0)"
            )
        )
        for idx_name, table_name, col_name in FK_INDEX_TARGETS:
            op.execute(
                sa.text(f'CREATE INDEX IF NOT EXISTS "{idx_name}" ON "{table_name}" ("{col_name}")')
            )
    else:
        with op.batch_alter_table("pharmacy_inventory") as batch_op:
            batch_op.create_check_constraint("ck_pharmacy_inventory_non_negative", "stock_quantity >= 0")
        for idx_name, table_name, col_name in FK_INDEX_TARGETS:
            op.create_index(idx_name, table_name, [col_name], if_not_exists=True)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for idx_name, _table_name, _col_name in reversed(FK_INDEX_TARGETS):
            op.execute(sa.text(f'DROP INDEX IF EXISTS "{idx_name}"'))
        op.execute(
            sa.text(
                "ALTER TABLE pharmacy_inventory "
                "DROP CONSTRAINT IF EXISTS ck_pharmacy_inventory_non_negative"
            )
        )
    else:
        for idx_name, table_name, _col_name in reversed(FK_INDEX_TARGETS):
            op.drop_index(idx_name, table_name=table_name, if_exists=True)
        with op.batch_alter_table("pharmacy_inventory") as batch_op:
            batch_op.drop_constraint("ck_pharmacy_inventory_non_negative", type_="check")
