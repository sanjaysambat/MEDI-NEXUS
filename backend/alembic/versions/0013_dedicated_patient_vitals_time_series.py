"""Dedicated patient vitals time-series observations and nursing ingestion.

Revision ID: 0013_dedicated_patient_vitals_time_series
Revises: 0012_inpatient_wards_beds_and_admissions
Create Date: 2026-11-23 16:55:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0013_dedicated_patient_vitals_time_series"
down_revision: Union[str, None] = "0012_inpatient_wards_beds_and_admissions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Patient Vitals Table
    op.create_table(
        "patient_vitals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("recorded_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("hospital_id", sa.Uuid(), nullable=True),
        sa.Column("inpatient_admission_id", sa.Uuid(), nullable=True),
        sa.Column("encounter_id", sa.Uuid(), nullable=True),
        sa.Column("source", sa.String(length=20), server_default="MANUAL", nullable=False),
        sa.Column("temperature", sa.Float(), nullable=True),
        sa.Column("heart_rate", sa.Integer(), nullable=True),
        sa.Column("respiratory_rate", sa.Integer(), nullable=True),
        sa.Column("systolic_bp", sa.Integer(), nullable=True),
        sa.Column("diastolic_bp", sa.Integer(), nullable=True),
        sa.Column("spo2", sa.Float(), nullable=True),
        sa.Column("weight", sa.Float(), nullable=True),
        sa.Column("height", sa.Float(), nullable=True),
        sa.Column("blood_glucose", sa.Float(), nullable=True),
        sa.Column("temperature_unit", sa.String(length=10), server_default="C", nullable=False),
        sa.Column("blood_pressure_unit", sa.String(length=10), server_default="mmHg", nullable=False),
        sa.Column("weight_unit", sa.String(length=10), server_default="kg", nullable=False),
        sa.Column("glucose_unit", sa.String(length=10), server_default="mg/dL", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recorded_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospital_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["inpatient_admission_id"], ["inpatient_admissions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_patient_vitals_patient_id"), "patient_vitals", ["patient_id"], unique=False)
    op.create_index(op.f("ix_patient_vitals_recorded_at"), "patient_vitals", ["recorded_at"], unique=False)
    op.create_index(op.f("ix_patient_vitals_recorded_by_user_id"), "patient_vitals", ["recorded_by_user_id"], unique=False)
    op.create_index(op.f("ix_patient_vitals_hospital_id"), "patient_vitals", ["hospital_id"], unique=False)
    op.create_index(op.f("ix_patient_vitals_inpatient_admission_id"), "patient_vitals", ["inpatient_admission_id"], unique=False)
    op.create_index(op.f("ix_patient_vitals_encounter_id"), "patient_vitals", ["encounter_id"], unique=False)
    op.create_index(op.f("ix_patient_vitals_source"), "patient_vitals", ["source"], unique=False)
    op.create_index(
        "ix_patient_vitals_patient_recorded_at",
        "patient_vitals",
        ["patient_id", "recorded_at"],
        unique=False,
    )
    op.create_index(
        "ix_patient_vitals_admission_recorded_at",
        "patient_vitals",
        ["inpatient_admission_id", "recorded_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_patient_vitals_admission_recorded_at", table_name="patient_vitals")
    op.drop_index("ix_patient_vitals_patient_recorded_at", table_name="patient_vitals")
    op.drop_index(op.f("ix_patient_vitals_source"), table_name="patient_vitals")
    op.drop_index(op.f("ix_patient_vitals_encounter_id"), table_name="patient_vitals")
    op.drop_index(op.f("ix_patient_vitals_inpatient_admission_id"), table_name="patient_vitals")
    op.drop_index(op.f("ix_patient_vitals_hospital_id"), table_name="patient_vitals")
    op.drop_index(op.f("ix_patient_vitals_recorded_by_user_id"), table_name="patient_vitals")
    op.drop_index(op.f("ix_patient_vitals_recorded_at"), table_name="patient_vitals")
    op.drop_index(op.f("ix_patient_vitals_patient_id"), table_name="patient_vitals")
    op.drop_table("patient_vitals")
