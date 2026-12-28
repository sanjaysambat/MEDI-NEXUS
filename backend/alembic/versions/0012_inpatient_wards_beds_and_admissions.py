"""Inpatient wards, beds, admissions, bed allocations, and transfers.

Revision ID: 0012_inpatient_wards_beds_and_admissions
Revises: 0011_reference_catalogs_and_provenance
Create Date: 2026-11-23 15:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0012_inpatient_wards_beds_and_admissions"
down_revision: Union[str, None] = "0011_reference_catalogs_and_provenance"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Wards Table
    op.create_table(
        "wards",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("ward_type", sa.String(length=40), server_default="GENERAL", nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=True),
        sa.Column("floor_location", sa.String(length=100), nullable=True),
        sa.Column("capacity", sa.Integer(), server_default="10", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospital_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["department_id"], ["hospital_departments.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("hospital_id", "name", name="uq_wards_hospital_name"),
    )
    op.create_index(op.f("ix_wards_hospital_id"), "wards", ["hospital_id"], unique=False)
    op.create_index(op.f("ix_wards_name"), "wards", ["name"], unique=False)
    op.create_index(op.f("ix_wards_ward_type"), "wards", ["ward_type"], unique=False)
    op.create_index(op.f("ix_wards_department_id"), "wards", ["department_id"], unique=False)
    op.create_index(op.f("ix_wards_is_active"), "wards", ["is_active"], unique=False)

    # 2. Inpatient Admissions Table
    op.create_table(
        "inpatient_admissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("admission_number", sa.String(length=60), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=False),
        sa.Column("admitting_doctor_id", sa.Uuid(), nullable=True),
        sa.Column("department_id", sa.Uuid(), nullable=True),
        sa.Column("admission_date", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("admission_reason", sa.Text(), nullable=False),
        sa.Column("clinical_indication", sa.Text(), nullable=True),
        sa.Column("admission_type", sa.String(length=30), server_default="EMERGENCY", nullable=False),
        sa.Column("priority", sa.String(length=20), server_default="ROUTINE", nullable=False),
        sa.Column("status", sa.String(length=30), server_default="ADMITTED", nullable=False),
        sa.Column("discharged_at", sa.DateTime(), nullable=True),
        sa.Column("discharge_reason", sa.Text(), nullable=True),
        sa.Column("discharge_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospital_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["admitting_doctor_id"], ["doctor_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["department_id"], ["hospital_departments.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("admission_number", name="uq_inpatient_admissions_number"),
    )
    op.create_index(op.f("ix_inpatient_admissions_admission_number"), "inpatient_admissions", ["admission_number"], unique=True)
    op.create_index(op.f("ix_inpatient_admissions_patient_id"), "inpatient_admissions", ["patient_id"], unique=False)
    op.create_index(op.f("ix_inpatient_admissions_hospital_id"), "inpatient_admissions", ["hospital_id"], unique=False)
    op.create_index(op.f("ix_inpatient_admissions_admitting_doctor_id"), "inpatient_admissions", ["admitting_doctor_id"], unique=False)
    op.create_index(op.f("ix_inpatient_admissions_department_id"), "inpatient_admissions", ["department_id"], unique=False)
    op.create_index(op.f("ix_inpatient_admissions_admission_date"), "inpatient_admissions", ["admission_date"], unique=False)
    op.create_index(op.f("ix_inpatient_admissions_status"), "inpatient_admissions", ["status"], unique=False)

    # 3. Beds Table
    op.create_table(
        "beds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ward_id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=False),
        sa.Column("bed_number", sa.String(length=40), nullable=False),
        sa.Column("bed_type", sa.String(length=40), server_default="STANDARD", nullable=False),
        sa.Column("status", sa.String(length=30), server_default="AVAILABLE", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("current_admission_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["ward_id"], ["wards.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospital_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["current_admission_id"], ["inpatient_admissions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ward_id", "bed_number", name="uq_beds_ward_bed_number"),
    )
    op.create_index(op.f("ix_beds_ward_id"), "beds", ["ward_id"], unique=False)
    op.create_index(op.f("ix_beds_hospital_id"), "beds", ["hospital_id"], unique=False)
    op.create_index(op.f("ix_beds_bed_number"), "beds", ["bed_number"], unique=False)
    op.create_index(op.f("ix_beds_bed_type"), "beds", ["bed_type"], unique=False)
    op.create_index(op.f("ix_beds_status"), "beds", ["status"], unique=False)
    op.create_index(op.f("ix_beds_is_active"), "beds", ["is_active"], unique=False)
    op.create_index(op.f("ix_beds_current_admission_id"), "beds", ["current_admission_id"], unique=False)

    # 4. Bed Allocations Table
    op.create_table(
        "bed_allocations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("admission_id", sa.Uuid(), nullable=False),
        sa.Column("bed_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("ward_id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=False),
        sa.Column("allocated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("released_at", sa.DateTime(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("allocation_reason", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["admission_id"], ["inpatient_admissions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["bed_id"], ["beds.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ward_id"], ["wards.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospital_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_bed_allocations_admission_id"), "bed_allocations", ["admission_id"], unique=False)
    op.create_index(op.f("ix_bed_allocations_bed_id"), "bed_allocations", ["bed_id"], unique=False)
    op.create_index(op.f("ix_bed_allocations_patient_id"), "bed_allocations", ["patient_id"], unique=False)
    op.create_index(op.f("ix_bed_allocations_ward_id"), "bed_allocations", ["ward_id"], unique=False)
    op.create_index(op.f("ix_bed_allocations_hospital_id"), "bed_allocations", ["hospital_id"], unique=False)
    op.create_index(op.f("ix_bed_allocations_is_active"), "bed_allocations", ["is_active"], unique=False)

    # 5. Inpatient Transfers Table
    op.create_table(
        "inpatient_transfers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("admission_id", sa.Uuid(), nullable=False),
        sa.Column("source_ward_id", sa.Uuid(), nullable=False),
        sa.Column("source_bed_id", sa.Uuid(), nullable=False),
        sa.Column("destination_ward_id", sa.Uuid(), nullable=False),
        sa.Column("destination_bed_id", sa.Uuid(), nullable=False),
        sa.Column("transfer_reason", sa.Text(), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("transferred_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("status", sa.String(length=30), server_default="COMPLETED", nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["admission_id"], ["inpatient_admissions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_ward_id"], ["wards.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_bed_id"], ["beds.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["destination_ward_id"], ["wards.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["destination_bed_id"], ["beds.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_inpatient_transfers_admission_id"), "inpatient_transfers", ["admission_id"], unique=False)


def downgrade() -> None:
    op.drop_table("inpatient_transfers")
    op.drop_table("bed_allocations")
    op.drop_table("beds")
    op.drop_table("inpatient_admissions")
    op.drop_table("wards")
