"""Add emergency discovery resources and scoped emergency profile access.

Revision ID: 0005
Revises: 0004
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "emergency_patient_info",
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("allergies", sa.Text(), nullable=True),
        sa.Column("current_medications", sa.Text(), nullable=True),
        sa.Column("major_conditions", sa.Text(), nullable=True),
        sa.Column("emergency_notes", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("patient_id"),
    )
    op.create_index("ix_emergency_patient_info_patient_id", "emergency_patient_info", ["patient_id"])
    op.create_table(
        "patient_emergency_contacts",
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("relationship", sa.String(80), nullable=True),
        sa.Column("phone", sa.String(32), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("priority >= 1 AND priority <= 5", name="ck_emergency_contact_priority"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_patient_emergency_contacts_patient_id", "patient_emergency_contacts", ["patient_id"])
    op.create_index(
        "ix_emergency_contact_patient_priority",
        "patient_emergency_contacts",
        ["patient_id", "priority"],
    )

    op.create_table(
        "ambulance_services",
        sa.Column("provider_name", sa.String(200), nullable=False),
        sa.Column("service_type", sa.String(80), nullable=False),
        sa.Column("contact_phone", sa.String(32), nullable=True),
        sa.Column("official_reference_url", sa.String(500), nullable=True),
        sa.Column("coverage_area", sa.String(300), nullable=True),
        sa.Column("city", sa.String(120), nullable=True),
        sa.Column("state", sa.String(120), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("availability_status", sa.String(30), server_default="UNKNOWN", nullable=False),
        sa.Column("availability_updated_at", sa.DateTime(), nullable=True),
        sa.Column("verification_status", sa.String(30), server_default="UNVERIFIED", nullable=False),
        sa.Column("active_status", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("latitude IS NULL OR (latitude >= -90 AND latitude <= 90)", name="ck_ambulance_latitude"),
        sa.CheckConstraint("longitude IS NULL OR (longitude >= -180 AND longitude <= 180)", name="ck_ambulance_longitude"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ambulance_services_provider_name", "ambulance_services", ["provider_name"])
    op.create_index("ix_ambulance_services_service_type", "ambulance_services", ["service_type"])
    op.create_index("ix_ambulance_services_coverage_area", "ambulance_services", ["coverage_area"])
    op.create_index("ix_ambulance_services_city", "ambulance_services", ["city"])
    op.create_index("ix_ambulance_services_availability_status", "ambulance_services", ["availability_status"])
    op.create_index("ix_ambulance_services_verification_status", "ambulance_services", ["verification_status"])
    op.create_index(
        "ix_ambulance_service_search",
        "ambulance_services",
        ["verification_status", "availability_status", "service_type"],
    )

    op.create_table(
        "blood_banks",
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=True),
        sa.Column("address", sa.String(400), nullable=True),
        sa.Column("city", sa.String(120), nullable=True),
        sa.Column("state", sa.String(120), nullable=True),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("official_reference_url", sa.String(500), nullable=True),
        sa.Column("verification_status", sa.String(30), server_default="UNVERIFIED", nullable=False),
        sa.Column("active_status", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("latitude IS NULL OR (latitude >= -90 AND latitude <= 90)", name="ck_blood_bank_latitude"),
        sa.CheckConstraint("longitude IS NULL OR (longitude >= -180 AND longitude <= 180)", name="ck_blood_bank_longitude"),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospital_profiles.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_blood_banks_name", "blood_banks", ["name"])
    op.create_index("ix_blood_banks_hospital_id", "blood_banks", ["hospital_id"])
    op.create_index("ix_blood_banks_city", "blood_banks", ["city"])
    op.create_index("ix_blood_banks_verification_status", "blood_banks", ["verification_status"])
    op.create_index("ix_blood_bank_verification_city", "blood_banks", ["verification_status", "city"])

    op.create_table(
        "blood_availability",
        sa.Column("blood_bank_id", sa.Uuid(), nullable=False),
        sa.Column("blood_group", sa.String(3), nullable=False),
        sa.Column("component_type", sa.String(80), nullable=False),
        sa.Column("availability_status", sa.String(30), server_default="UNKNOWN", nullable=False),
        sa.Column("availability_updated_at", sa.DateTime(), nullable=False),
        sa.Column("verification_status", sa.String(30), server_default="UNVERIFIED", nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "blood_group IN ('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-')",
            name="ck_blood_availability_group",
        ),
        sa.ForeignKeyConstraint(["blood_bank_id"], ["blood_banks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "blood_bank_id",
            "blood_group",
            "component_type",
            name="uq_blood_availability_bank_group_component",
        ),
    )
    op.create_index("ix_blood_availability_blood_bank_id", "blood_availability", ["blood_bank_id"])
    op.create_index("ix_blood_availability_component_type", "blood_availability", ["component_type"])
    op.create_index("ix_blood_availability_availability_status", "blood_availability", ["availability_status"])
    op.create_index("ix_blood_availability_verification_status", "blood_availability", ["verification_status"])
    op.create_index("ix_blood_availability_updated_at", "blood_availability", ["availability_updated_at"])
    op.create_index(
        "ix_blood_availability_search",
        "blood_availability",
        ["blood_bank_id", "blood_group", "component_type", "availability_status"],
    )

    op.create_table(
        "emergency_access_grants",
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.String(1000), nullable=False),
        sa.Column("scope", sa.String(80), server_default="MINIMAL_EMERGENCY_PROFILE", nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("used_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("length(reason) >= 10", name="ck_emergency_access_reason"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_emergency_access_grants_patient_id", "emergency_access_grants", ["patient_id"])
    op.create_index("ix_emergency_access_grants_actor_user_id", "emergency_access_grants", ["actor_user_id"])
    op.create_index("ix_emergency_grant_patient_expires", "emergency_access_grants", ["patient_id", "expires_at"])
    op.create_index("ix_emergency_grant_actor_expires", "emergency_access_grants", ["actor_user_id", "expires_at"])


def downgrade() -> None:
    op.drop_table("emergency_access_grants")
    op.drop_table("blood_availability")
    op.drop_table("blood_banks")
    op.drop_table("ambulance_services")
    op.drop_table("patient_emergency_contacts")
    op.drop_table("emergency_patient_info")
