"""Add Phase 19 core clinical HMS tables (eMAR, clinical coding, care plans, billing RCM, critical lab escalation).

Revision ID: 0020_phase19_core_clinical_hms
Revises: 0019_fk_indexes_and_pharmacy_nonneg_check
Create Date: 2026-12-20 19:15:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0020_phase19_core_clinical_hms"
down_revision: Union[str, None] = "0019_fk_indexes_and_pharmacy_nonneg_check"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. emar_administrations
    op.create_table(
        "emar_administrations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("prescription_id", sa.Uuid(), sa.ForeignKey("prescriptions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("prescription_item_id", sa.Uuid(), sa.ForeignKey("prescription_items.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("medicine_id", sa.Uuid(), sa.ForeignKey("medicines.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("admission_id", sa.Uuid(), sa.ForeignKey("inpatient_admissions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("medical_record_id", sa.Uuid(), sa.ForeignKey("medical_records.id", ondelete="SET NULL"), nullable=True),
        sa.Column("dose", sa.String(length=100), nullable=False),
        sa.Column("route", sa.String(length=50), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(), nullable=False),
        sa.Column("administered_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="SCHEDULED"),
        sa.Column("safety_check_status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("safety_warnings", sa.JSON(), nullable=True),
        sa.Column("allergy_override_reason", sa.Text(), nullable=True),
        sa.Column("clinical_notes", sa.Text(), nullable=True),
        sa.Column("hold_or_refusal_reason", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("scheduled_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("administered_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
        sa.UniqueConstraint("prescription_id", "medicine_id", "scheduled_for", name="uq_emar_rx_med_slot"),
    )
    op.create_index("ix_emar_administrations_patient_id", "emar_administrations", ["patient_id"])
    op.create_index("ix_emar_administrations_hospital_id", "emar_administrations", ["hospital_id"])
    op.create_index("ix_emar_administrations_prescription_id", "emar_administrations", ["prescription_id"])
    op.create_index("ix_emar_administrations_prescription_item_id", "emar_administrations", ["prescription_item_id"])
    op.create_index("ix_emar_administrations_medicine_id", "emar_administrations", ["medicine_id"])
    op.create_index("ix_emar_administrations_admission_id", "emar_administrations", ["admission_id"])
    op.create_index("ix_emar_administrations_medical_record_id", "emar_administrations", ["medical_record_id"])
    op.create_index("ix_emar_administrations_scheduled_for", "emar_administrations", ["scheduled_for"])
    op.create_index("ix_emar_administrations_status", "emar_administrations", ["status"])
    op.create_index("ix_emar_administrations_scheduled_by_user_id", "emar_administrations", ["scheduled_by_user_id"])
    op.create_index("ix_emar_administrations_administered_by_user_id", "emar_administrations", ["administered_by_user_id"])
    op.create_index("ix_emar_patient_status_sched", "emar_administrations", ["patient_id", "status", "scheduled_for"])
    op.create_index("ix_emar_hospital_sched", "emar_administrations", ["hospital_id", "scheduled_for"])

    # 2. terminology_code_systems, terminology_concepts, clinical_code_links
    op.create_table(
        "terminology_code_systems",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("system_key", sa.String(length=32), nullable=False),
        sa.Column("system_uri", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("publisher", sa.String(length=150), nullable=False),
        sa.Column("license_required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("dataset_status", sa.String(length=48), nullable=False, server_default="LICENSED_DATASET_REQUIRED"),
        sa.Column("license_notice", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("system_key"),
    )
    op.create_index("ix_terminology_code_systems_system_key", "terminology_code_systems", ["system_key"])

    op.create_table(
        "terminology_concepts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code_system_id", sa.Uuid(), sa.ForeignKey("terminology_code_systems.id", ondelete="CASCADE"), nullable=False),
        sa.Column("system_key", sa.String(length=32), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("display", sa.String(length=300), nullable=False),
        sa.Column("concept_domain", sa.String(length=40), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("source_reference", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("system_key", "code", "version", name="uq_terminology_system_code_version"),
    )
    op.create_index("ix_terminology_concepts_code_system_id", "terminology_concepts", ["code_system_id"])
    op.create_index("ix_terminology_concepts_system_key", "terminology_concepts", ["system_key"])
    op.create_index("ix_terminology_concepts_code", "terminology_concepts", ["code"])
    op.create_index("ix_terminology_concepts_concept_domain", "terminology_concepts", ["concept_domain"])
    op.create_index("ix_terminology_concept_lookup", "terminology_concepts", ["system_key", "code"])

    op.create_table(
        "clinical_code_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=True),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("system_key", sa.String(length=32), nullable=False),
        sa.Column("system_uri", sa.String(length=255), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("code_version", sa.String(length=64), nullable=False),
        sa.Column("display", sa.String(length=300), nullable=False),
        sa.Column("concept_id", sa.Uuid(), sa.ForeignKey("terminology_concepts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("verification_status", sa.String(length=40), nullable=False, server_default="FORMAT_VALIDATED_UNLICENSED"),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("entity_type", "entity_id", "system_key", "code", name="uq_clinical_code_entity_code"),
    )
    op.create_index("ix_clinical_code_links_patient_id", "clinical_code_links", ["patient_id"])
    op.create_index("ix_clinical_code_links_entity_type", "clinical_code_links", ["entity_type"])
    op.create_index("ix_clinical_code_links_entity_id", "clinical_code_links", ["entity_id"])
    op.create_index("ix_clinical_code_links_system_key", "clinical_code_links", ["system_key"])
    op.create_index("ix_clinical_code_links_code", "clinical_code_links", ["code"])
    op.create_index("ix_clinical_code_links_concept_id", "clinical_code_links", ["concept_id"])
    op.create_index("ix_clinical_code_links_created_by_user_id", "clinical_code_links", ["created_by_user_id"])
    op.create_index("ix_clinical_code_entity", "clinical_code_links", ["entity_type", "entity_id"])

    # 3. clinical_care_plans & care_plan_items
    op.create_table(
        "clinical_care_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("lead_doctor_id", sa.Uuid(), sa.ForeignKey("doctor_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("admission_id", sa.Uuid(), sa.ForeignKey("inpatient_admissions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("clinical_summary", sa.Text(), nullable=True),
        sa.Column("primary_diagnosis_code", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="ACTIVE"),
        sa.Column("priority", sa.String(length=20), nullable=False, server_default="ROUTINE"),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("review_date", sa.Date(), nullable=True),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.Column("outcome_summary", sa.Text(), nullable=True),
        sa.Column("care_team_user_ids", sa.JSON(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("closed_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_clinical_care_plans_patient_id", "clinical_care_plans", ["patient_id"])
    op.create_index("ix_clinical_care_plans_hospital_id", "clinical_care_plans", ["hospital_id"])
    op.create_index("ix_clinical_care_plans_lead_doctor_id", "clinical_care_plans", ["lead_doctor_id"])
    op.create_index("ix_clinical_care_plans_admission_id", "clinical_care_plans", ["admission_id"])
    op.create_index("ix_clinical_care_plans_status", "clinical_care_plans", ["status"])
    op.create_index("ix_clinical_care_plans_review_date", "clinical_care_plans", ["review_date"])
    op.create_index("ix_clinical_care_plans_created_by_user_id", "clinical_care_plans", ["created_by_user_id"])
    op.create_index("ix_clinical_care_plans_closed_by_user_id", "clinical_care_plans", ["closed_by_user_id"])
    op.create_index("ix_care_plan_patient_status", "clinical_care_plans", ["patient_id", "status"])
    op.create_index("ix_care_plan_hospital_status", "clinical_care_plans", ["hospital_id", "status"])

    op.create_table(
        "care_plan_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("care_plan_id", sa.Uuid(), sa.ForeignKey("clinical_care_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_type", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=250), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("responsible_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("responsible_role", sa.String(length=40), nullable=True),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="PLANNED"),
        sa.Column("outcome_notes", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("completed_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_care_plan_items_care_plan_id", "care_plan_items", ["care_plan_id"])
    op.create_index("ix_care_plan_items_responsible_user_id", "care_plan_items", ["responsible_user_id"])
    op.create_index("ix_care_plan_items_status", "care_plan_items", ["status"])
    op.create_index("ix_care_plan_items_completed_by_user_id", "care_plan_items", ["completed_by_user_id"])

    # 4. patient_invoices, invoice_line_items, billing_transactions
    op.create_table(
        "patient_invoices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("invoice_number", sa.String(length=40), nullable=False),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("appointment_id", sa.Uuid(), sa.ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("admission_id", sa.Uuid(), sa.ForeignKey("inpatient_admissions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("insurance_policy_id", sa.Uuid(), sa.ForeignKey("insurance_policies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("insurance_claim_id", sa.Uuid(), sa.ForeignKey("insurance_claims.id", ondelete="SET NULL"), nullable=True),
        sa.Column("preauthorization_id", sa.Uuid(), sa.ForeignKey("insurance_pre_authorizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="DRAFT"),
        sa.Column("subtotal_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("tax_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("adjustment_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("paid_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("balance_due", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("issued_at", sa.DateTime(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invoice_number"),
        sa.CheckConstraint("subtotal_amount >= 0", name="ck_invoice_subtotal_nonneg"),
        sa.CheckConstraint("tax_amount >= 0", name="ck_invoice_tax_nonneg"),
        sa.CheckConstraint("total_amount >= 0", name="ck_invoice_total_nonneg"),
        sa.CheckConstraint("paid_amount >= 0", name="ck_invoice_paid_nonneg"),
        sa.CheckConstraint("balance_due >= 0", name="ck_invoice_balance_nonneg"),
    )
    op.create_index("ix_patient_invoices_invoice_number", "patient_invoices", ["invoice_number"])
    op.create_index("ix_patient_invoices_patient_id", "patient_invoices", ["patient_id"])
    op.create_index("ix_patient_invoices_hospital_id", "patient_invoices", ["hospital_id"])
    op.create_index("ix_patient_invoices_appointment_id", "patient_invoices", ["appointment_id"])
    op.create_index("ix_patient_invoices_admission_id", "patient_invoices", ["admission_id"])
    op.create_index("ix_patient_invoices_insurance_policy_id", "patient_invoices", ["insurance_policy_id"])
    op.create_index("ix_patient_invoices_insurance_claim_id", "patient_invoices", ["insurance_claim_id"])
    op.create_index("ix_patient_invoices_preauthorization_id", "patient_invoices", ["preauthorization_id"])
    op.create_index("ix_patient_invoices_status", "patient_invoices", ["status"])
    op.create_index("ix_patient_invoices_created_by_user_id", "patient_invoices", ["created_by_user_id"])
    op.create_index("ix_invoice_patient_status", "patient_invoices", ["patient_id", "status"])
    op.create_index("ix_invoice_hospital_status", "patient_invoices", ["hospital_id", "status"])

    op.create_table(
        "invoice_line_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), sa.ForeignKey("patient_invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("charge_category", sa.String(length=32), nullable=False),
        sa.Column("source_entity_type", sa.String(length=40), nullable=True),
        sa.Column("source_entity_id", sa.Uuid(), nullable=True),
        sa.Column("billing_code", sa.String(length=64), nullable=True),
        sa.Column("description", sa.String(length=300), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=10, scale=2), nullable=False, server_default="1.00"),
        sa.Column("unit_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("quantity > 0", name="ck_invoice_line_qty_pos"),
        sa.CheckConstraint("unit_price >= 0", name="ck_invoice_line_unit_price_nonneg"),
        sa.CheckConstraint("line_total >= 0", name="ck_invoice_line_total_nonneg"),
        sa.UniqueConstraint("source_entity_type", "source_entity_id", "charge_category", name="uq_invoice_line_source_charge"),
    )
    op.create_index("ix_invoice_line_items_invoice_id", "invoice_line_items", ["invoice_id"])
    op.create_index("ix_invoice_line_items_charge_category", "invoice_line_items", ["charge_category"])
    op.create_index("ix_invoice_line_items_source_entity_id", "invoice_line_items", ["source_entity_id"])

    op.create_table(
        "billing_transactions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), sa.ForeignKey("patient_invoices.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("transaction_type", sa.String(length=24), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="INR"),
        sa.Column("payment_method", sa.String(length=32), nullable=True),
        sa.Column("reference_number", sa.String(length=100), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("authorized_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("previous_balance", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("new_balance", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
        sa.CheckConstraint("amount > 0", name="ck_billing_txn_amount_pos"),
    )
    op.create_index("ix_billing_transactions_invoice_id", "billing_transactions", ["invoice_id"])
    op.create_index("ix_billing_transactions_transaction_type", "billing_transactions", ["transaction_type"])
    op.create_index("ix_billing_transactions_authorized_by_user_id", "billing_transactions", ["authorized_by_user_id"])
    op.create_index("ix_billing_txn_invoice_created", "billing_transactions", ["invoice_id", "created_at"])

    # 5. lab_critical_thresholds & lab_critical_alerts
    op.create_table(
        "lab_critical_thresholds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("lab_test_id", sa.Uuid(), sa.ForeignKey("lab_tests.id", ondelete="CASCADE"), nullable=True),
        sa.Column("test_code", sa.String(length=64), nullable=True),
        sa.Column("parameter_name", sa.String(length=150), nullable=False),
        sa.Column("unit", sa.String(length=40), nullable=False),
        sa.Column("critical_low", sa.Float(), nullable=True),
        sa.Column("critical_high", sa.Float(), nullable=True),
        sa.Column("critical_qualitative_values", sa.JSON(), nullable=True),
        sa.Column("reference_standard", sa.String(length=200), nullable=False),
        sa.Column("escalation_sla_minutes", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("validated_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("validated_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_lab_critical_thresholds_lab_test_id", "lab_critical_thresholds", ["lab_test_id"])
    op.create_index("ix_lab_critical_thresholds_test_code", "lab_critical_thresholds", ["test_code"])
    op.create_index("ix_lab_critical_thresholds_parameter_name", "lab_critical_thresholds", ["parameter_name"])
    op.create_index("ix_lab_critical_thresholds_is_active", "lab_critical_thresholds", ["is_active"])
    op.create_index("ix_lab_critical_thresholds_validated_by_user_id", "lab_critical_thresholds", ["validated_by_user_id"])

    op.create_table(
        "lab_critical_alerts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("lab_order_id", sa.Uuid(), sa.ForeignKey("lab_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lab_result_id", sa.Uuid(), sa.ForeignKey("lab_results.id", ondelete="CASCADE"), nullable=False),
        sa.Column("threshold_id", sa.Uuid(), sa.ForeignKey("lab_critical_thresholds.id", ondelete="SET NULL"), nullable=True),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("responsible_doctor_id", sa.Uuid(), sa.ForeignKey("doctor_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("clinical_alert_id", sa.Uuid(), sa.ForeignKey("analytics_alerts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("parameter_name", sa.String(length=150), nullable=False),
        sa.Column("observed_value", sa.String(length=120), nullable=False),
        sa.Column("unit", sa.String(length=40), nullable=True),
        sa.Column("trigger_direction", sa.String(length=24), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="CRITICAL"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="OPEN"),
        sa.Column("escalation_level", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("notification_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("notification_delivery_status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("last_notification_error", sa.Text(), nullable=True),
        sa.Column("next_retry_at", sa.DateTime(), nullable=True),
        sa.Column("detected_at", sa.DateTime(), nullable=False),
        sa.Column("notified_at", sa.DateTime(), nullable=True),
        sa.Column("escalated_at", sa.DateTime(), nullable=True),
        sa.Column("acknowledged_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(), nullable=True),
        sa.Column("acknowledgement_notes", sa.Text(), nullable=True),
        sa.Column("resolved_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.Column("resolution_evidence", sa.Text(), nullable=True),
        sa.Column("escalation_history", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lab_result_id"),
    )
    op.create_index("ix_lab_critical_alerts_lab_order_id", "lab_critical_alerts", ["lab_order_id"])
    op.create_index("ix_lab_critical_alerts_lab_result_id", "lab_critical_alerts", ["lab_result_id"])
    op.create_index("ix_lab_critical_alerts_threshold_id", "lab_critical_alerts", ["threshold_id"])
    op.create_index("ix_lab_critical_alerts_patient_id", "lab_critical_alerts", ["patient_id"])
    op.create_index("ix_lab_critical_alerts_responsible_doctor_id", "lab_critical_alerts", ["responsible_doctor_id"])
    op.create_index("ix_lab_critical_alerts_hospital_id", "lab_critical_alerts", ["hospital_id"])
    op.create_index("ix_lab_critical_alerts_clinical_alert_id", "lab_critical_alerts", ["clinical_alert_id"])
    op.create_index("ix_lab_critical_alerts_status", "lab_critical_alerts", ["status"])
    op.create_index("ix_lab_critical_alerts_detected_at", "lab_critical_alerts", ["detected_at"])
    op.create_index("ix_lab_critical_alerts_acknowledged_by_user_id", "lab_critical_alerts", ["acknowledged_by_user_id"])
    op.create_index("ix_lab_critical_alerts_resolved_by_user_id", "lab_critical_alerts", ["resolved_by_user_id"])
    op.create_index("ix_lab_crit_status_detected", "lab_critical_alerts", ["status", "detected_at"])
    op.create_index("ix_lab_crit_doctor_status", "lab_critical_alerts", ["responsible_doctor_id", "status"])


def downgrade() -> None:
    op.drop_table("lab_critical_alerts")
    op.drop_table("lab_critical_thresholds")
    op.drop_table("billing_transactions")
    op.drop_table("invoice_line_items")
    op.drop_table("patient_invoices")
    op.drop_table("care_plan_items")
    op.drop_table("clinical_care_plans")
    op.drop_table("clinical_code_links")
    op.drop_table("terminology_concepts")
    op.drop_table("terminology_code_systems")
    op.drop_table("emar_administrations")
