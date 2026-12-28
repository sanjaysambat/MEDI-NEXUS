"""Paramedic field triage, emergency assessments, and hospital SBAR handovers.

Revision ID: 0015_paramedic_field_triage_handovers
Revises: 0014_hospital_calendar_exceptions
Create Date: 2026-12-04 09:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0015_paramedic_field_triage_handovers"
down_revision: Union[str, None] = "0014_hospital_calendar_exceptions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "emergency_field_assessments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("incident_reference", sa.String(length=64), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=True),
        sa.Column("unidentified_patient_label", sa.String(length=120), nullable=True),
        sa.Column("break_glass_grant_id", sa.Uuid(), nullable=True),
        sa.Column("destination_hospital_id", sa.Uuid(), nullable=True),
        sa.Column("ambulance_service_id", sa.Uuid(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("submitted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="DRAFT", nullable=False),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("incident_location", sa.String(length=300), nullable=True),
        sa.Column("presenting_complaint", sa.String(length=500), nullable=True),
        sa.Column("airway_status", sa.String(length=40), server_default="PATENT", nullable=False),
        sa.Column("breathing_status", sa.String(length=40), server_default="NORMAL", nullable=False),
        sa.Column("circulation_status", sa.String(length=40), server_default="NORMAL_PULSE", nullable=False),
        sa.Column("consciousness_avpu", sa.String(length=40), server_default="ALERT", nullable=False),
        sa.Column("bleeding_trauma", sa.String(length=40), server_default="NONE", nullable=False),
        sa.Column("gcs_score", sa.Integer(), nullable=True),
        sa.Column("pain_score", sa.Integer(), nullable=True),
        sa.Column("esi_level", sa.Integer(), server_default="3", nullable=False),
        sa.Column("triage_rationale", sa.Text(), nullable=True),
        sa.Column("allergies_summary", sa.Text(), nullable=True),
        sa.Column("relevant_history_summary", sa.Text(), nullable=True),
        sa.Column("interventions_summary", sa.Text(), nullable=True),
        sa.Column("clinical_notes", sa.Text(), nullable=True),
        sa.Column("latest_triage_at", sa.DateTime(), nullable=True),
        sa.Column("latest_triage_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("medical_record_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("esi_level >= 1 AND esi_level <= 5", name="ck_emergency_assessment_esi_range"),
        sa.CheckConstraint("status IN ('DRAFT', 'SUBMITTED')", name="ck_emergency_assessment_status"),
        sa.ForeignKeyConstraint(["ambulance_service_id"], ["ambulance_services.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["break_glass_grant_id"], ["emergency_access_grants.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["destination_hospital_id"], ["hospital_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["latest_triage_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["medical_record_id"], ["medical_records.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["submitted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("incident_reference"),
    )
    op.create_index("ix_emergency_assessments_hospital_status", "emergency_field_assessments", ["destination_hospital_id", "status"])
    op.create_index("ix_emergency_assessments_patient_created", "emergency_field_assessments", ["patient_id", "created_at"])
    op.create_index(op.f("ix_emergency_field_assessments_break_glass_grant_id"), "emergency_field_assessments", ["break_glass_grant_id"])
    op.create_index(op.f("ix_emergency_field_assessments_created_by_user_id"), "emergency_field_assessments", ["created_by_user_id"])
    op.create_index(op.f("ix_emergency_field_assessments_destination_hospital_id"), "emergency_field_assessments", ["destination_hospital_id"])
    op.create_index(op.f("ix_emergency_field_assessments_esi_level"), "emergency_field_assessments", ["esi_level"])
    op.create_index(op.f("ix_emergency_field_assessments_incident_reference"), "emergency_field_assessments", ["incident_reference"], unique=True)
    op.create_index(op.f("ix_emergency_field_assessments_medical_record_id"), "emergency_field_assessments", ["medical_record_id"])
    op.create_index(op.f("ix_emergency_field_assessments_patient_id"), "emergency_field_assessments", ["patient_id"])
    op.create_index(op.f("ix_emergency_field_assessments_status"), "emergency_field_assessments", ["status"])

    op.create_table(
        "emergency_triage_assessments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("field_assessment_id", sa.Uuid(), nullable=False),
        sa.Column("revision_number", sa.Integer(), server_default="1", nullable=False),
        sa.Column("esi_level", sa.Integer(), nullable=False),
        sa.Column("airway_status", sa.String(length=40), nullable=False),
        sa.Column("breathing_status", sa.String(length=40), nullable=False),
        sa.Column("circulation_status", sa.String(length=40), nullable=False),
        sa.Column("consciousness_avpu", sa.String(length=40), nullable=False),
        sa.Column("bleeding_trauma", sa.String(length=40), nullable=False),
        sa.Column("gcs_score", sa.Integer(), nullable=True),
        sa.Column("pain_score", sa.Integer(), nullable=True),
        sa.Column("triage_rationale", sa.Text(), nullable=False),
        sa.Column("is_reassessment", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("vital_observation_id", sa.Uuid(), nullable=True),
        sa.Column("assessed_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("assessed_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("esi_level >= 1 AND esi_level <= 5", name="ck_emergency_triage_esi_range"),
        sa.ForeignKeyConstraint(["assessed_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["field_assessment_id"], ["emergency_field_assessments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["vital_observation_id"], ["patient_vitals.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("field_assessment_id", "revision_number", name="uq_field_assessment_triage_revision"),
    )
    op.create_index("ix_emergency_triage_assessment_time", "emergency_triage_assessments", ["field_assessment_id", "assessed_at"])
    op.create_index(op.f("ix_emergency_triage_assessments_assessed_by_user_id"), "emergency_triage_assessments", ["assessed_by_user_id"])
    op.create_index(op.f("ix_emergency_triage_assessments_field_assessment_id"), "emergency_triage_assessments", ["field_assessment_id"])

    op.create_table(
        "emergency_hospital_handovers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("handover_reference", sa.String(length=64), nullable=False),
        sa.Column("field_assessment_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=True),
        sa.Column("receiving_hospital_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="DRAFT", nullable=False),
        sa.Column("esi_level_at_handover", sa.Integer(), server_default="3", nullable=False),
        sa.Column("situation", sa.Text(), nullable=False),
        sa.Column("background", sa.Text(), nullable=False),
        sa.Column("assessment", sa.Text(), nullable=False),
        sa.Column("recommendation", sa.Text(), nullable=False),
        sa.Column("receiving_clinician_name", sa.String(length=150), nullable=True),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("submitted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(), nullable=True),
        sa.Column("acknowledged_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("acknowledgement_notes", sa.Text(), nullable=True),
        sa.Column("rejected_at", sa.DateTime(), nullable=True),
        sa.Column("rejected_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("medical_record_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("esi_level_at_handover >= 1 AND esi_level_at_handover <= 5", name="ck_handover_esi_range"),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'ACKNOWLEDGED', 'REJECTED')",
            name="ck_emergency_handover_status",
        ),
        sa.ForeignKeyConstraint(["acknowledged_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["field_assessment_id"], ["emergency_field_assessments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["medical_record_id"], ["medical_records.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["patient_id"], ["patient_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["receiving_hospital_id"], ["hospital_profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["rejected_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["submitted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("handover_reference"),
    )
    op.create_index("ix_emergency_handovers_hospital_status", "emergency_hospital_handovers", ["receiving_hospital_id", "status"])
    op.create_index("ix_emergency_handovers_patient_status", "emergency_hospital_handovers", ["patient_id", "status"])
    op.create_index(op.f("ix_emergency_hospital_handovers_created_by_user_id"), "emergency_hospital_handovers", ["created_by_user_id"])
    op.create_index(op.f("ix_emergency_hospital_handovers_field_assessment_id"), "emergency_hospital_handovers", ["field_assessment_id"])
    op.create_index(op.f("ix_emergency_hospital_handovers_handover_reference"), "emergency_hospital_handovers", ["handover_reference"], unique=True)
    op.create_index(op.f("ix_emergency_hospital_handovers_medical_record_id"), "emergency_hospital_handovers", ["medical_record_id"])
    op.create_index(op.f("ix_emergency_hospital_handovers_patient_id"), "emergency_hospital_handovers", ["patient_id"])
    op.create_index(op.f("ix_emergency_hospital_handovers_receiving_hospital_id"), "emergency_hospital_handovers", ["receiving_hospital_id"])
    op.create_index(op.f("ix_emergency_hospital_handovers_status"), "emergency_hospital_handovers", ["status"])

    op.create_table(
        "emergency_handover_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("handover_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=30), nullable=False),
        sa.Column("from_status", sa.String(length=20), nullable=True),
        sa.Column("to_status", sa.String(length=20), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["handover_id"], ["emergency_hospital_handovers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_emergency_handover_events_event_type"), "emergency_handover_events", ["event_type"])
    op.create_index(op.f("ix_emergency_handover_events_handover_id"), "emergency_handover_events", ["handover_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_emergency_handover_events_handover_id"), table_name="emergency_handover_events")
    op.drop_index(op.f("ix_emergency_handover_events_event_type"), table_name="emergency_handover_events")
    op.drop_table("emergency_handover_events")

    op.drop_index(op.f("ix_emergency_hospital_handovers_status"), table_name="emergency_hospital_handovers")
    op.drop_index(op.f("ix_emergency_hospital_handovers_receiving_hospital_id"), table_name="emergency_hospital_handovers")
    op.drop_index(op.f("ix_emergency_hospital_handovers_patient_id"), table_name="emergency_hospital_handovers")
    op.drop_index(op.f("ix_emergency_hospital_handovers_medical_record_id"), table_name="emergency_hospital_handovers")
    op.drop_index(op.f("ix_emergency_hospital_handovers_handover_reference"), table_name="emergency_hospital_handovers")
    op.drop_index(op.f("ix_emergency_hospital_handovers_field_assessment_id"), table_name="emergency_hospital_handovers")
    op.drop_index(op.f("ix_emergency_hospital_handovers_created_by_user_id"), table_name="emergency_hospital_handovers")
    op.drop_index("ix_emergency_handovers_patient_status", table_name="emergency_hospital_handovers")
    op.drop_index("ix_emergency_handovers_hospital_status", table_name="emergency_hospital_handovers")
    op.drop_table("emergency_hospital_handovers")

    op.drop_index(op.f("ix_emergency_triage_assessments_field_assessment_id"), table_name="emergency_triage_assessments")
    op.drop_index(op.f("ix_emergency_triage_assessments_assessed_by_user_id"), table_name="emergency_triage_assessments")
    op.drop_index("ix_emergency_triage_assessment_time", table_name="emergency_triage_assessments")
    op.drop_table("emergency_triage_assessments")

    op.drop_index(op.f("ix_emergency_field_assessments_status"), table_name="emergency_field_assessments")
    op.drop_index(op.f("ix_emergency_field_assessments_patient_id"), table_name="emergency_field_assessments")
    op.drop_index(op.f("ix_emergency_field_assessments_medical_record_id"), table_name="emergency_field_assessments")
    op.drop_index(op.f("ix_emergency_field_assessments_incident_reference"), table_name="emergency_field_assessments")
    op.drop_index(op.f("ix_emergency_field_assessments_esi_level"), table_name="emergency_field_assessments")
    op.drop_index(op.f("ix_emergency_field_assessments_destination_hospital_id"), table_name="emergency_field_assessments")
    op.drop_index(op.f("ix_emergency_field_assessments_created_by_user_id"), table_name="emergency_field_assessments")
    op.drop_index(op.f("ix_emergency_field_assessments_break_glass_grant_id"), table_name="emergency_field_assessments")
    op.drop_index("ix_emergency_assessments_patient_created", table_name="emergency_field_assessments")
    op.drop_index("ix_emergency_assessments_hospital_status", table_name="emergency_field_assessments")
    op.drop_table("emergency_field_assessments")
