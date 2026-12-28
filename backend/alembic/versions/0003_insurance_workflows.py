"""Add platform-managed insurance workflows.

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "insurance_providers",
        sa.Column("owner_user_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("website", sa.String(length=500), nullable=True),
        sa.Column("support_information", sa.Text(), nullable=True),
        sa.Column("verification_status", sa.String(length=30), server_default="PENDING", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
        sa.UniqueConstraint("owner_user_id"),
    )
    op.create_index("ix_insurance_providers_name", "insurance_providers", ["name"])

    op.create_table(
        "insurance_policies",
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("policy_number_reference", sa.String(length=80), nullable=False),
        sa.Column("policy_type", sa.String(length=80), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=30), server_default="ACTIVE", nullable=False),
        sa.Column("coverage_summary", sa.Text(), nullable=True),
        sa.Column("coverage_details", sa.JSON(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="ck_insurance_policy_dates",
        ),
        sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["provider_id"], ["insurance_providers.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_insurance_policies_patient_id", "insurance_policies", ["patient_id"])
    op.create_index("ix_insurance_policies_provider_id", "insurance_policies", ["provider_id"])
    op.create_index(
        "ix_insurance_policy_patient_dates",
        "insurance_policies",
        ["patient_id", "start_date", "end_date"],
    )

    op.create_table(
        "insurance_claims",
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("policy_id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=True),
        sa.Column("claim_reference", sa.String(length=24), nullable=False),
        sa.Column("claim_type", sa.String(length=40), nullable=False),
        sa.Column("service_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("status", sa.String(length=40), server_default="DRAFT", nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("amount IS NULL OR amount >= 0", name="ck_insurance_claim_amount"),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospital_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["policy_id"], ["insurance_policies.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("claim_reference"),
    )
    op.create_index("ix_insurance_claims_patient_id", "insurance_claims", ["patient_id"])
    op.create_index("ix_insurance_claims_policy_id", "insurance_claims", ["policy_id"])
    op.create_index("ix_insurance_claims_hospital_id", "insurance_claims", ["hospital_id"])
    op.create_index("ix_insurance_claims_claim_reference", "insurance_claims", ["claim_reference"])
    op.create_index("ix_insurance_claims_status", "insurance_claims", ["status"])
    op.create_index(
        "ix_insurance_claim_patient_status",
        "insurance_claims",
        ["patient_id", "status"],
    )
    op.create_index(
        "ix_insurance_claim_policy_service",
        "insurance_claims",
        ["policy_id", "service_date"],
    )

    op.create_table(
        "insurance_pre_authorizations",
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("policy_id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=False),
        sa.Column("doctor_id", sa.Uuid(), nullable=True),
        sa.Column("request_reference", sa.String(length=24), nullable=False),
        sa.Column("service_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("status", sa.String(length=40), server_default="DRAFT", nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "amount IS NULL OR amount >= 0",
            name="ck_insurance_preauthorization_amount",
        ),
        sa.ForeignKeyConstraint(["doctor_id"], ["doctor_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospital_profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["policy_id"], ["insurance_policies.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("request_reference"),
    )
    op.create_index(
        "ix_insurance_pre_authorizations_patient_id",
        "insurance_pre_authorizations",
        ["patient_id"],
    )
    op.create_index(
        "ix_insurance_pre_authorizations_policy_id",
        "insurance_pre_authorizations",
        ["policy_id"],
    )
    op.create_index(
        "ix_insurance_pre_authorizations_hospital_id",
        "insurance_pre_authorizations",
        ["hospital_id"],
    )
    op.create_index(
        "ix_insurance_pre_authorizations_request_reference",
        "insurance_pre_authorizations",
        ["request_reference"],
    )
    op.create_index(
        "ix_insurance_pre_authorizations_status",
        "insurance_pre_authorizations",
        ["status"],
    )
    op.create_index(
        "ix_insurance_preauth_patient_status",
        "insurance_pre_authorizations",
        ["patient_id", "status"],
    )

    op.create_table(
        "insurance_workflow_events",
        sa.Column("claim_id", sa.Uuid(), nullable=True),
        sa.Column("preauthorization_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("message", sa.String(length=240), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "(claim_id IS NOT NULL AND preauthorization_id IS NULL) OR "
            "(claim_id IS NULL AND preauthorization_id IS NOT NULL)",
            name="ck_insurance_event_one_workflow",
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["claim_id"], ["insurance_claims.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["preauthorization_id"],
            ["insurance_pre_authorizations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_insurance_event_claim_created",
        "insurance_workflow_events",
        ["claim_id", "created_at"],
    )
    op.create_index(
        "ix_insurance_event_preauth_created",
        "insurance_workflow_events",
        ["preauthorization_id", "created_at"],
    )
    op.create_index(
        "ix_insurance_workflow_events_created_at",
        "insurance_workflow_events",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_table("insurance_workflow_events")
    op.drop_table("insurance_pre_authorizations")
    op.drop_table("insurance_claims")
    op.drop_table("insurance_policies")
    op.drop_table("insurance_providers")
