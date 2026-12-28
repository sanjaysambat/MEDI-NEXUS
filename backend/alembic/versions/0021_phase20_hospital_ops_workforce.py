"""Add Phase 20 hospital operations, workforce, payroll, insurance denials, and disease surveillance tables.

Revision ID: 0021_phase20_hospital_ops_workforce
Revises: 0020_phase19_core_clinical_hms
Create Date: 2026-12-20 20:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0021_phase20_hospital_ops_workforce"
down_revision: Union[str, None] = "0020_phase19_core_clinical_hms"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Operation Theatre Management
    op.create_table(
        "operation_theatres",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("theatre_code", sa.String(length=40), nullable=False),
        sa.Column("theatre_type", sa.String(length=40), nullable=False, server_default="GENERAL"),
        sa.Column("equipment_inventory", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="AVAILABLE"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("hospital_id", "theatre_code", name="uq_ot_hospital_code"),
    )
    op.create_index("ix_operation_theatres_hospital_id", "operation_theatres", ["hospital_id"])
    op.create_index("ix_operation_theatres_theatre_code", "operation_theatres", ["theatre_code"])
    op.create_index("ix_operation_theatres_status", "operation_theatres", ["status"])

    op.create_table(
        "surgery_schedules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("operation_theatre_id", sa.Uuid(), sa.ForeignKey("operation_theatres.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lead_surgeon_id", sa.Uuid(), sa.ForeignKey("doctor_profiles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("surgical_team_user_ids", sa.JSON(), nullable=True),
        sa.Column("procedure_name", sa.String(length=240), nullable=False),
        sa.Column("procedure_code", sa.String(length=64), nullable=True),
        sa.Column("priority", sa.String(length=24), nullable=False, server_default="ELECTIVE"),
        sa.Column("scheduled_start", sa.DateTime(), nullable=False),
        sa.Column("scheduled_end", sa.DateTime(), nullable=False),
        sa.Column("actual_start", sa.DateTime(), nullable=True),
        sa.Column("actual_end", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="SCHEDULED"),
        sa.Column("consent_id", sa.Uuid(), sa.ForeignKey("consents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("medical_record_id", sa.Uuid(), sa.ForeignKey("medical_records.id", ondelete="SET NULL"), nullable=True),
        sa.Column("pre_op_checklist", sa.JSON(), nullable=True),
        sa.Column("post_op_notes", sa.Text(), nullable=True),
        sa.Column("cancellation_or_reschedule_reason", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("scheduled_end > scheduled_start", name="ck_surgery_time_window"),
    )
    op.create_index("ix_surgery_schedules_hospital_id", "surgery_schedules", ["hospital_id"])
    op.create_index("ix_surgery_schedules_operation_theatre_id", "surgery_schedules", ["operation_theatre_id"])
    op.create_index("ix_surgery_schedules_patient_id", "surgery_schedules", ["patient_id"])
    op.create_index("ix_surgery_schedules_lead_surgeon_id", "surgery_schedules", ["lead_surgeon_id"])
    op.create_index("ix_surgery_schedules_status", "surgery_schedules", ["status"])
    op.create_index("ix_surgery_ot_window", "surgery_schedules", ["operation_theatre_id", "scheduled_start", "scheduled_end"])
    op.create_index("ix_surgery_surgeon_window", "surgery_schedules", ["lead_surgeon_id", "scheduled_start", "scheduled_end"])

    # 2. OPD Queue Management
    op.create_table(
        "opd_queue_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("department_id", sa.Uuid(), sa.ForeignKey("hospital_departments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("doctor_id", sa.Uuid(), sa.ForeignKey("doctor_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("appointment_id", sa.Uuid(), sa.ForeignKey("appointments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("queue_date", sa.Date(), nullable=False),
        sa.Column("token_number", sa.Integer(), nullable=False),
        sa.Column("token_display", sa.String(length=32), nullable=False),
        sa.Column("priority_level", sa.String(length=24), nullable=False, server_default="ROUTINE"),
        sa.Column("priority_justification", sa.Text(), nullable=True),
        sa.Column("priority_authorized_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="WAITING"),
        sa.Column("estimated_wait_minutes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("checked_in_at", sa.DateTime(), nullable=False),
        sa.Column("called_at", sa.DateTime(), nullable=True),
        sa.Column("consultation_started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("appointment_id", name="uq_opd_queue_appointment"),
        sa.UniqueConstraint("doctor_id", "queue_date", "token_number", name="uq_opd_doc_date_token"),
    )
    op.create_index("ix_opd_queue_entries_hospital_id", "opd_queue_entries", ["hospital_id"])
    op.create_index("ix_opd_queue_entries_department_id", "opd_queue_entries", ["department_id"])
    op.create_index("ix_opd_queue_entries_doctor_id", "opd_queue_entries", ["doctor_id"])
    op.create_index("ix_opd_queue_entries_patient_id", "opd_queue_entries", ["patient_id"])
    op.create_index("ix_opd_queue_entries_queue_date", "opd_queue_entries", ["queue_date"])
    op.create_index("ix_opd_queue_entries_status", "opd_queue_entries", ["status"])
    op.create_index("ix_opd_doctor_date_status", "opd_queue_entries", ["doctor_id", "queue_date", "status"])
    op.create_index("ix_opd_hospital_date_status", "opd_queue_entries", ["hospital_id", "queue_date", "status"])

    # 3. Central Procurement & Hospital Store Stock
    op.create_table(
        "procurement_vendors",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("vendor_code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("contact_email", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("tax_id", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="ACTIVE"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("vendor_code"),
    )
    op.create_index("ix_procurement_vendors_hospital_id", "procurement_vendors", ["hospital_id"])
    op.create_index("ix_procurement_vendors_vendor_code", "procurement_vendors", ["vendor_code"])

    op.create_table(
        "purchase_requisitions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requisition_number", sa.String(length=40), nullable=False),
        sa.Column("department_name", sa.String(length=120), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="SUBMITTED"),
        sa.Column("items_json", sa.JSON(), nullable=False),
        sa.Column("estimated_total", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("approved_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("requisition_number"),
    )
    op.create_index("ix_purchase_requisitions_hospital_id", "purchase_requisitions", ["hospital_id"])
    op.create_index("ix_purchase_requisitions_status", "purchase_requisitions", ["status"])

    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requisition_id", sa.Uuid(), sa.ForeignKey("purchase_requisitions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("vendor_id", sa.Uuid(), sa.ForeignKey("procurement_vendors.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("po_number", sa.String(length=40), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="ISSUED"),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("issued_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("issued_at", sa.DateTime(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("po_number"),
        sa.CheckConstraint("total_amount >= 0", name="ck_po_total_nonneg"),
    )
    op.create_index("ix_purchase_orders_hospital_id", "purchase_orders", ["hospital_id"])
    op.create_index("ix_purchase_orders_vendor_id", "purchase_orders", ["vendor_id"])
    op.create_index("ix_purchase_orders_status", "purchase_orders", ["status"])

    op.create_table(
        "purchase_order_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(), sa.ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_name", sa.String(length=200), nullable=False),
        sa.Column("item_type", sa.String(length=24), nullable=False, server_default="CONSUMABLE"),
        sa.Column("medicine_id", sa.Uuid(), sa.ForeignKey("medicines.id", ondelete="SET NULL"), nullable=True),
        sa.Column("ordered_qty", sa.Integer(), nullable=False),
        sa.Column("received_qty", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("returned_qty", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unit_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("ordered_qty > 0", name="ck_po_item_ordered_pos"),
        sa.CheckConstraint("received_qty >= 0", name="ck_po_item_received_nonneg"),
        sa.CheckConstraint("returned_qty >= 0", name="ck_po_item_returned_nonneg"),
    )
    op.create_index("ix_purchase_order_items_purchase_order_id", "purchase_order_items", ["purchase_order_id"])

    op.create_table(
        "goods_received_notes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(), sa.ForeignKey("purchase_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("pharmacy_id", sa.Uuid(), sa.ForeignKey("pharmacies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("grn_number", sa.String(length=40), nullable=False),
        sa.Column("delivery_status", sa.String(length=24), nullable=False),
        sa.Column("discrepancy_notes", sa.Text(), nullable=True),
        sa.Column("received_items", sa.JSON(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("received_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("received_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("grn_number"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index("ix_goods_received_notes_hospital_id", "goods_received_notes", ["hospital_id"])
    op.create_index("ix_goods_received_notes_purchase_order_id", "goods_received_notes", ["purchase_order_id"])

    op.create_table(
        "purchase_returns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(), sa.ForeignKey("purchase_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("grn_id", sa.Uuid(), sa.ForeignKey("goods_received_notes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("vendor_id", sa.Uuid(), sa.ForeignKey("procurement_vendors.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("return_number", sa.String(length=40), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("returned_items", sa.JSON(), nullable=False),
        sa.Column("credit_expected_amount", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="INITIATED"),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("return_number"),
    )
    op.create_index("ix_purchase_returns_hospital_id", "purchase_returns", ["hospital_id"])
    op.create_index("ix_purchase_returns_purchase_order_id", "purchase_returns", ["purchase_order_id"])

    op.create_table(
        "hospital_store_stock",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_name", sa.String(length=200), nullable=False),
        sa.Column("item_type", sa.String(length=24), nullable=False, server_default="CONSUMABLE"),
        sa.Column("quantity_on_hand", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_unit_cost", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("hospital_id", "item_name", name="uq_hosp_store_item"),
        sa.CheckConstraint("quantity_on_hand >= 0", name="ck_hosp_store_qty_nonneg"),
    )
    op.create_index("ix_hospital_store_stock_hospital_id", "hospital_store_stock", ["hospital_id"])

    # 4. HR Workforce Management
    op.create_table(
        "hr_shift_rosters",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("staff_id", sa.Uuid(), sa.ForeignKey("hr_staff_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("shift_date", sa.Date(), nullable=False),
        sa.Column("shift_type", sa.String(length=24), nullable=False),
        sa.Column("start_time", sa.String(length=10), nullable=False),
        sa.Column("end_time", sa.String(length=10), nullable=False),
        sa.Column("scheduled_hours", sa.Numeric(precision=5, scale=2), nullable=False, server_default="8.00"),
        sa.Column("unit_or_ward", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="SCHEDULED"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("staff_id", "shift_date", "shift_type", name="uq_hr_roster_staff_shift"),
    )
    op.create_index("ix_hr_shift_rosters_hospital_id", "hr_shift_rosters", ["hospital_id"])
    op.create_index("ix_hr_shift_rosters_staff_id", "hr_shift_rosters", ["staff_id"])
    op.create_index("ix_hr_shift_rosters_shift_date", "hr_shift_rosters", ["shift_date"])

    op.create_table(
        "hr_attendance_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("staff_id", sa.Uuid(), sa.ForeignKey("hr_staff_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("attendance_date", sa.Date(), nullable=False),
        sa.Column("clock_in_at", sa.DateTime(), nullable=False),
        sa.Column("clock_out_at", sa.DateTime(), nullable=True),
        sa.Column("worked_hours", sa.Numeric(precision=5, scale=2), nullable=False, server_default="8.00"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="PRESENT"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("recorded_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("staff_id", "attendance_date", name="uq_hr_attendance_staff_date"),
        sa.CheckConstraint("worked_hours >= 0", name="ck_hr_worked_hours_nonneg"),
    )
    op.create_index("ix_hr_attendance_logs_hospital_id", "hr_attendance_logs", ["hospital_id"])
    op.create_index("ix_hr_attendance_logs_staff_id", "hr_attendance_logs", ["staff_id"])
    op.create_index("ix_hr_attendance_logs_attendance_date", "hr_attendance_logs", ["attendance_date"])

    op.create_table(
        "hr_leave_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("staff_id", sa.Uuid(), sa.ForeignKey("hr_staff_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("leave_type", sa.String(length=24), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("total_days", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="PENDING"),
        sa.Column("reviewed_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("end_date >= start_date", name="ck_hr_leave_dates"),
        sa.CheckConstraint("total_days > 0", name="ck_hr_leave_days_pos"),
    )
    op.create_index("ix_hr_leave_requests_hospital_id", "hr_leave_requests", ["hospital_id"])
    op.create_index("ix_hr_leave_requests_staff_id", "hr_leave_requests", ["staff_id"])
    op.create_index("ix_hr_leave_requests_status", "hr_leave_requests", ["status"])

    op.create_table(
        "hr_overtime_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("staff_id", sa.Uuid(), sa.ForeignKey("hr_staff_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("work_date", sa.Date(), nullable=False),
        sa.Column("hours", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="PENDING"),
        sa.Column("authorized_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("authorized_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("hours > 0 AND hours <= 24", name="ck_hr_overtime_hours_bounds"),
    )
    op.create_index("ix_hr_overtime_records_hospital_id", "hr_overtime_records", ["hospital_id"])
    op.create_index("ix_hr_overtime_records_staff_id", "hr_overtime_records", ["staff_id"])
    op.create_index("ix_hr_overtime_records_status", "hr_overtime_records", ["status"])

    op.create_table(
        "hr_job_postings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=False),
        sa.Column("role_title", sa.String(length=120), nullable=False),
        sa.Column("openings_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="OPEN"),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_hr_job_postings_hospital_id", "hr_job_postings", ["hospital_id"])
    op.create_index("ix_hr_job_postings_status", "hr_job_postings", ["status"])

    op.create_table(
        "hr_applicants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("posting_id", sa.Uuid(), sa.ForeignKey("hr_job_postings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("qualification", sa.String(length=200), nullable=True),
        sa.Column("stage", sa.String(length=24), nullable=False, server_default="APPLIED"),
        sa.Column("hired_staff_id", sa.Uuid(), sa.ForeignKey("hr_staff_records.id", ondelete="SET NULL"), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_hr_applicants_hospital_id", "hr_applicants", ["hospital_id"])
    op.create_index("ix_hr_applicants_posting_id", "hr_applicants", ["posting_id"])
    op.create_index("ix_hr_applicants_stage", "hr_applicants", ["stage"])

    # 5. Payroll Management
    op.create_table(
        "hr_salary_structures",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("staff_id", sa.Uuid(), sa.ForeignKey("hr_staff_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="INR"),
        sa.Column("base_monthly_salary", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("allowances", sa.JSON(), nullable=True),
        sa.Column("deductions", sa.JSON(), nullable=True),
        sa.Column("overtime_hourly_rate", sa.Numeric(precision=10, scale=2), nullable=False, server_default="0.00"),
        sa.Column("working_days_basis", sa.Integer(), nullable=False, server_default="26"),
        sa.Column("tax_jurisdiction_note", sa.String(length=500), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("staff_id"),
        sa.CheckConstraint("base_monthly_salary >= 0", name="ck_salary_base_nonneg"),
        sa.CheckConstraint("overtime_hourly_rate >= 0", name="ck_salary_ot_nonneg"),
        sa.CheckConstraint("working_days_basis > 0 AND working_days_basis <= 31", name="ck_salary_days_basis"),
    )
    op.create_index("ix_hr_salary_structures_hospital_id", "hr_salary_structures", ["hospital_id"])
    op.create_index("ix_hr_salary_structures_staff_id", "hr_salary_structures", ["staff_id"])

    op.create_table(
        "hr_payroll_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("period_year", sa.Integer(), nullable=False),
        sa.Column("period_month", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="DRAFT"),
        sa.Column("total_gross", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("total_deductions", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("total_net", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("hospital_id", "period_year", "period_month", name="uq_payroll_hospital_period"),
        sa.CheckConstraint("period_month >= 1 AND period_month <= 12", name="ck_payroll_month_range"),
    )
    op.create_index("ix_hr_payroll_runs_hospital_id", "hr_payroll_runs", ["hospital_id"])
    op.create_index("ix_hr_payroll_runs_status", "hr_payroll_runs", ["status"])

    op.create_table(
        "hr_payslips",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("payroll_run_id", sa.Uuid(), sa.ForeignKey("hr_payroll_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("staff_id", sa.Uuid(), sa.ForeignKey("hr_staff_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("period_year", sa.Integer(), nullable=False),
        sa.Column("period_month", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="INR"),
        sa.Column("attended_days", sa.Numeric(precision=5, scale=2), nullable=False, server_default="0.00"),
        sa.Column("approved_leave_days", sa.Numeric(precision=5, scale=2), nullable=False, server_default="0.00"),
        sa.Column("authorized_overtime_hours", sa.Numeric(precision=6, scale=2), nullable=False, server_default="0.00"),
        sa.Column("base_prorated_pay", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("allowances_total", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("overtime_pay", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("gross_pay", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("deductions_total", sa.Numeric(precision=12, scale=2), nullable=False, server_default="0.00"),
        sa.Column("net_pay", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("line_breakdown", sa.JSON(), nullable=True),
        sa.Column("jurisdiction_compliance_notice", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="DRAFT"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("payroll_run_id", "staff_id", name="uq_payslip_run_staff"),
        sa.UniqueConstraint("staff_id", "period_year", "period_month", name="uq_payslip_staff_period"),
        sa.CheckConstraint("net_pay >= 0", name="ck_payslip_net_nonneg"),
    )
    op.create_index("ix_hr_payslips_payroll_run_id", "hr_payslips", ["payroll_run_id"])
    op.create_index("ix_hr_payslips_hospital_id", "hr_payslips", ["hospital_id"])
    op.create_index("ix_hr_payslips_staff_id", "hr_payslips", ["staff_id"])

    # 6. Insurance Denial Management
    op.create_table(
        "insurance_denials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), sa.ForeignKey("insurance_claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("patient_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider_id", sa.Uuid(), sa.ForeignKey("insurance_providers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("denial_category", sa.String(length=48), nullable=False),
        sa.Column("denial_code", sa.String(length=40), nullable=True),
        sa.Column("denial_reason", sa.Text(), nullable=False),
        sa.Column("denied_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="OPEN"),
        sa.Column("follow_up_deadline", sa.Date(), nullable=True),
        sa.Column("responsible_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("appeal_justification", sa.Text(), nullable=True),
        sa.Column("supporting_document_ids", sa.JSON(), nullable=True),
        sa.Column("resubmission_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("denied_amount >= 0", name="ck_denial_amount_nonneg"),
    )
    op.create_index("ix_insurance_denials_claim_id", "insurance_denials", ["claim_id"])
    op.create_index("ix_insurance_denials_provider_id", "insurance_denials", ["provider_id"])
    op.create_index("ix_insurance_denials_status", "insurance_denials", ["status"])
    op.create_index("ix_denial_provider_status", "insurance_denials", ["provider_id", "status"])
    op.create_index("ix_denial_hospital_status", "insurance_denials", ["hospital_id", "status"])

    # 7. Disease Surveillance (Aggregate & De-Identified)
    op.create_table(
        "surveillance_case_definitions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=48), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("clinical_criteria", sa.Text(), nullable=False),
        sa.Column("icd10_or_loinc_codes", sa.JSON(), nullable=True),
        sa.Column("severity_tier", sa.String(length=24), nullable=False, server_default="ROUTINE"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_surveillance_case_definitions_code", "surveillance_case_definitions", ["code"])

    op.create_table(
        "disease_surveillance_aggregates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), sa.ForeignKey("hospital_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("case_definition_id", sa.Uuid(), sa.ForeignKey("surveillance_case_definitions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reporting_period_start", sa.Date(), nullable=False),
        sa.Column("reporting_period_end", sa.Date(), nullable=False),
        sa.Column("confirmed_case_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("suspected_case_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("hospitalized_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("age_group_breakdown", sa.JSON(), nullable=True),
        sa.Column("deidentification_status", sa.String(length=40), nullable=False, server_default="DEIDENTIFIED_AGGREGATE_ONLY"),
        sa.Column("export_notice", sa.String(length=500), nullable=False),
        sa.Column("submitted_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "hospital_id",
            "case_definition_id",
            "reporting_period_start",
            "reporting_period_end",
            name="uq_surveillance_hosp_def_period",
        ),
        sa.CheckConstraint("reporting_period_end >= reporting_period_start", name="ck_surv_period_order"),
        sa.CheckConstraint("confirmed_case_count >= 0", name="ck_surv_confirmed_nonneg"),
        sa.CheckConstraint("suspected_case_count >= 0", name="ck_surv_suspected_nonneg"),
        sa.CheckConstraint("hospitalized_count >= 0", name="ck_surv_hosp_nonneg"),
    )
    op.create_index("ix_disease_surveillance_aggregates_hospital_id", "disease_surveillance_aggregates", ["hospital_id"])
    op.create_index("ix_disease_surveillance_aggregates_case_definition_id", "disease_surveillance_aggregates", ["case_definition_id"])


def downgrade() -> None:
    op.drop_table("disease_surveillance_aggregates")
    op.drop_table("surveillance_case_definitions")
    op.drop_table("insurance_denials")
    op.drop_table("hr_payslips")
    op.drop_table("hr_payroll_runs")
    op.drop_table("hr_salary_structures")
    op.drop_table("hr_applicants")
    op.drop_table("hr_job_postings")
    op.drop_table("hr_overtime_records")
    op.drop_table("hr_leave_requests")
    op.drop_table("hr_attendance_logs")
    op.drop_table("hr_shift_rosters")
    op.drop_table("hospital_store_stock")
    op.drop_table("purchase_returns")
    op.drop_table("goods_received_notes")
    op.drop_table("purchase_order_items")
    op.drop_table("purchase_orders")
    op.drop_table("purchase_requisitions")
    op.drop_table("procurement_vendors")
    op.drop_table("opd_queue_entries")
    op.drop_table("surgery_schedules")
    op.drop_table("operation_theatres")
