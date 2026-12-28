"""Enterprise HR directory, employee self-service requests, and clinical quality CAPA tables.

Revision ID: 0017_enterprise_hr_employee_quality_crud
Revises: 0016_expand_role_catalog
Create Date: 2026-12-14 07:05:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0017_enterprise_hr_employee_quality_crud"
down_revision: Union[str, None] = "0016_expand_role_catalog"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. HR Staff Directory & Credentialing Records
    op.create_table(
        "hr_staff_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("hospital_id", sa.Uuid(), nullable=True),
        sa.Column("employee_code", sa.String(length=40), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("role_title", sa.String(length=120), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=False),
        sa.Column("employment_status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column("license_number", sa.String(length=100), nullable=True),
        sa.Column("license_expiry", sa.String(length=32), nullable=True),
        sa.Column("verification_status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospital_profiles.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("employee_code", name="uq_hr_staff_records_employee_code"),
    )
    op.create_index(op.f("ix_hr_staff_records_user_id"), "hr_staff_records", ["user_id"], unique=False)
    op.create_index(op.f("ix_hr_staff_records_hospital_id"), "hr_staff_records", ["hospital_id"], unique=False)
    op.create_index(op.f("ix_hr_staff_records_email"), "hr_staff_records", ["email"], unique=False)
    op.create_index(op.f("ix_hr_staff_records_department"), "hr_staff_records", ["department"], unique=False)
    op.create_index(op.f("ix_hr_staff_records_employment_status"), "hr_staff_records", ["employment_status"], unique=False)
    op.create_index(op.f("ix_hr_staff_records_verification_status"), "hr_staff_records", ["verification_status"], unique=False)

    # 2. Employee Self-Service HR Requests (strict user_id ownership)
    op.create_table(
        "employee_hr_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("request_type", sa.String(length=64), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="OPEN"),
        sa.Column("priority", sa.String(length=24), nullable=False, server_default="NORMAL"),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_employee_hr_requests_user_id"), "employee_hr_requests", ["user_id"], unique=False)
    op.create_index(op.f("ix_employee_hr_requests_request_type"), "employee_hr_requests", ["request_type"], unique=False)
    op.create_index(op.f("ix_employee_hr_requests_status"), "employee_hr_requests", ["status"], unique=False)

    # 3. Clinical Quality Audits
    op.create_table(
        "clinical_quality_audits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=False),
        sa.Column("auditor_user_id", sa.Uuid(), nullable=False),
        sa.Column("auditor_name", sa.String(length=200), nullable=False),
        sa.Column("audit_date", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="OPEN"),
        sa.Column("findings_summary", sa.Text(), nullable=False),
        sa.Column("corrective_action_required", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospital_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["auditor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_clinical_quality_audits_hospital_id"), "clinical_quality_audits", ["hospital_id"], unique=False)
    op.create_index(op.f("ix_clinical_quality_audits_category"), "clinical_quality_audits", ["category"], unique=False)
    op.create_index(op.f("ix_clinical_quality_audits_department"), "clinical_quality_audits", ["department"], unique=False)
    op.create_index(op.f("ix_clinical_quality_audits_auditor_user_id"), "clinical_quality_audits", ["auditor_user_id"], unique=False)
    op.create_index(op.f("ix_clinical_quality_audits_status"), "clinical_quality_audits", ["status"], unique=False)

    # 4. Quality Corrective & Preventive Actions (CAPA)
    op.create_table(
        "quality_corrective_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("audit_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("owner_name", sa.String(length=160), nullable=False),
        sa.Column("due_date", sa.String(length=32), nullable=False),
        sa.Column("priority", sa.String(length=24), nullable=False, server_default="MEDIUM"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="OPEN"),
        sa.Column("closure_notes", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["audit_id"], ["clinical_quality_audits.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_quality_corrective_actions_audit_id"), "quality_corrective_actions", ["audit_id"], unique=False)
    op.create_index(op.f("ix_quality_corrective_actions_priority"), "quality_corrective_actions", ["priority"], unique=False)
    op.create_index(op.f("ix_quality_corrective_actions_status"), "quality_corrective_actions", ["status"], unique=False)
    op.create_index(op.f("ix_quality_corrective_actions_created_by_user_id"), "quality_corrective_actions", ["created_by_user_id"], unique=False)

    # 5. Clinical Quality Indicators
    op.create_table(
        "quality_indicators",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("current_value", sa.String(length=120), nullable=True),
        sa.Column("benchmark_target", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="MONITORED"),
        sa.Column("is_measured", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_quality_indicators_category"), "quality_indicators", ["category"], unique=False)
    op.create_index(op.f("ix_quality_indicators_status"), "quality_indicators", ["status"], unique=False)
    op.create_index(op.f("ix_quality_indicators_created_by_user_id"), "quality_indicators", ["created_by_user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_quality_indicators_created_by_user_id"), table_name="quality_indicators")
    op.drop_index(op.f("ix_quality_indicators_status"), table_name="quality_indicators")
    op.drop_index(op.f("ix_quality_indicators_category"), table_name="quality_indicators")
    op.drop_table("quality_indicators")

    op.drop_index(op.f("ix_quality_corrective_actions_created_by_user_id"), table_name="quality_corrective_actions")
    op.drop_index(op.f("ix_quality_corrective_actions_status"), table_name="quality_corrective_actions")
    op.drop_index(op.f("ix_quality_corrective_actions_priority"), table_name="quality_corrective_actions")
    op.drop_index(op.f("ix_quality_corrective_actions_audit_id"), table_name="quality_corrective_actions")
    op.drop_table("quality_corrective_actions")

    op.drop_index(op.f("ix_clinical_quality_audits_status"), table_name="clinical_quality_audits")
    op.drop_index(op.f("ix_clinical_quality_audits_auditor_user_id"), table_name="clinical_quality_audits")
    op.drop_index(op.f("ix_clinical_quality_audits_department"), table_name="clinical_quality_audits")
    op.drop_index(op.f("ix_clinical_quality_audits_category"), table_name="clinical_quality_audits")
    op.drop_index(op.f("ix_clinical_quality_audits_hospital_id"), table_name="clinical_quality_audits")
    op.drop_table("clinical_quality_audits")

    op.drop_index(op.f("ix_employee_hr_requests_status"), table_name="employee_hr_requests")
    op.drop_index(op.f("ix_employee_hr_requests_request_type"), table_name="employee_hr_requests")
    op.drop_index(op.f("ix_employee_hr_requests_user_id"), table_name="employee_hr_requests")
    op.drop_table("employee_hr_requests")

    op.drop_index(op.f("ix_hr_staff_records_verification_status"), table_name="hr_staff_records")
    op.drop_index(op.f("ix_hr_staff_records_employment_status"), table_name="hr_staff_records")
    op.drop_index(op.f("ix_hr_staff_records_department"), table_name="hr_staff_records")
    op.drop_index(op.f("ix_hr_staff_records_email"), table_name="hr_staff_records")
    op.drop_index(op.f("ix_hr_staff_records_hospital_id"), table_name="hr_staff_records")
    op.drop_index(op.f("ix_hr_staff_records_user_id"), table_name="hr_staff_records")
    op.drop_table("hr_staff_records")
