"""Add appointment-linked telemedicine sessions and private conversations.

Revision ID: 0006
Revises: 0005
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "telemedicine_sessions",
        sa.Column("appointment_id", sa.Uuid(), nullable=False),
        sa.Column("patient_user_id", sa.Uuid(), nullable=False),
        sa.Column("doctor_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("provider_session_id", sa.String(255), nullable=True),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("scheduled_start", sa.DateTime(), nullable=False),
        sa.Column("scheduled_end", sa.DateTime(), nullable=False),
        sa.Column("actual_start", sa.DateTime(), nullable=True),
        sa.Column("actual_end", sa.DateTime(), nullable=True),
        sa.Column("patient_joined_at", sa.DateTime(), nullable=True),
        sa.Column("doctor_joined_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('SCHEDULED', 'WAITING', 'PATIENT_JOINED', "
            "'DOCTOR_JOINED', 'IN_PROGRESS', 'DISCONNECTED', "
            "'COMPLETED', 'CANCELLED', 'EXPIRED')",
            name="ck_telemedicine_session_status",
        ),
        sa.ForeignKeyConstraint(
            ["appointment_id"], ["appointments.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["patient_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["doctor_id"], ["doctor_profiles.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("appointment_id", name="uq_telemedicine_sessions_appointment_id"),
    )
    op.create_index(
        "ix_telemedicine_sessions_appointment_id",
        "telemedicine_sessions",
        ["appointment_id"],
    )
    op.create_index(
        "ix_telemedicine_sessions_patient_user_id",
        "telemedicine_sessions",
        ["patient_user_id"],
    )
    op.create_index(
        "ix_telemedicine_sessions_doctor_id", "telemedicine_sessions", ["doctor_id"]
    )
    op.create_index(
        "ix_telemedicine_sessions_status", "telemedicine_sessions", ["status"]
    )
    op.create_index(
        "ix_telemedicine_patient_schedule",
        "telemedicine_sessions",
        ["patient_user_id", "scheduled_start"],
    )
    op.create_index(
        "ix_telemedicine_doctor_schedule",
        "telemedicine_sessions",
        ["doctor_id", "scheduled_start"],
    )
    op.create_index(
        "ix_telemedicine_status_start",
        "telemedicine_sessions",
        ["status", "scheduled_start"],
    )

    op.create_table(
        "telemedicine_clinical_notes",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("appointment_id", sa.Uuid(), nullable=False),
        sa.Column("patient_user_id", sa.Uuid(), nullable=False),
        sa.Column("doctor_id", sa.Uuid(), nullable=False),
        sa.Column("chief_complaint", sa.String(2000), nullable=True),
        sa.Column("symptoms", sa.Text(), nullable=True),
        sa.Column("observations", sa.Text(), nullable=True),
        sa.Column("assessment", sa.Text(), nullable=True),
        sa.Column("plan", sa.Text(), nullable=True),
        sa.Column("follow_up", sa.String(2000), nullable=True),
        sa.Column("authored_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["session_id"], ["telemedicine_sessions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["appointment_id"], ["appointments.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["patient_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["doctor_id"], ["doctor_profiles.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["authored_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", name="uq_telemedicine_note_session"),
    )
    op.create_index(
        "ix_telemedicine_clinical_notes_session_id",
        "telemedicine_clinical_notes",
        ["session_id"],
    )
    op.create_index(
        "ix_telemedicine_clinical_notes_appointment_id",
        "telemedicine_clinical_notes",
        ["appointment_id"],
    )
    op.create_index(
        "ix_telemedicine_clinical_notes_patient_user_id",
        "telemedicine_clinical_notes",
        ["patient_user_id"],
    )
    op.create_index(
        "ix_telemedicine_clinical_notes_doctor_id",
        "telemedicine_clinical_notes",
        ["doctor_id"],
    )
    op.create_index(
        "ix_telemedicine_note_patient_created",
        "telemedicine_clinical_notes",
        ["patient_user_id", "created_at"],
    )
    op.create_index(
        "ix_telemedicine_note_doctor_created",
        "telemedicine_clinical_notes",
        ["doctor_id", "created_at"],
    )

    op.create_table(
        "telemedicine_conversations",
        sa.Column("appointment_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=True),
        sa.Column("patient_user_id", sa.Uuid(), nullable=False),
        sa.Column("doctor_user_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["appointment_id"], ["appointments.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["telemedicine_sessions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["patient_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["doctor_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "appointment_id", name="uq_telemedicine_conversation_appointment"
        ),
    )
    op.create_index(
        "ix_telemedicine_conversations_appointment_id",
        "telemedicine_conversations",
        ["appointment_id"],
    )
    op.create_index(
        "ix_telemedicine_conversations_session_id",
        "telemedicine_conversations",
        ["session_id"],
    )
    op.create_index(
        "ix_telemedicine_conversations_patient_user_id",
        "telemedicine_conversations",
        ["patient_user_id"],
    )
    op.create_index(
        "ix_telemedicine_conversations_doctor_user_id",
        "telemedicine_conversations",
        ["doctor_user_id"],
    )
    op.create_index(
        "ix_telemedicine_conversation_patient",
        "telemedicine_conversations",
        ["patient_user_id", "updated_at"],
    )
    op.create_index(
        "ix_telemedicine_conversation_doctor",
        "telemedicine_conversations",
        ["doctor_user_id", "updated_at"],
    )

    op.create_table(
        "telemedicine_conversation_participants",
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("last_read_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["telemedicine_conversations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "conversation_id",
            "user_id",
            name="uq_telemedicine_conversation_participant",
        ),
    )
    op.create_index(
        "ix_telemedicine_conversation_participants_conversation_id",
        "telemedicine_conversation_participants",
        ["conversation_id"],
    )
    op.create_index(
        "ix_telemedicine_conversation_participants_user_id",
        "telemedicine_conversation_participants",
        ["user_id"],
    )
    op.create_index(
        "ix_telemedicine_participant_user",
        "telemedicine_conversation_participants",
        ["user_id", "conversation_id"],
    )

    op.create_table(
        "telemedicine_messages",
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("sender_user_id", sa.Uuid(), nullable=False),
        sa.Column("client_message_id", sa.String(36), nullable=False),
        sa.Column("message_type", sa.String(16), nullable=False),
        sa.Column("body", sa.String(4000), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "message_type = 'TEXT'", name="ck_telemedicine_message_type"
        ),
        sa.CheckConstraint(
            "length(body) >= 1 AND length(body) <= 4000",
            name="ck_telemedicine_message_body",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["telemedicine_conversations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["sender_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "conversation_id",
            "sender_user_id",
            "client_message_id",
            name="uq_telemedicine_message_idempotency",
        ),
    )
    op.create_index(
        "ix_telemedicine_messages_conversation_id",
        "telemedicine_messages",
        ["conversation_id"],
    )
    op.create_index(
        "ix_telemedicine_messages_sender_user_id",
        "telemedicine_messages",
        ["sender_user_id"],
    )
    op.create_index(
        "ix_telemedicine_message_conversation_created",
        "telemedicine_messages",
        ["conversation_id", "created_at"],
    )
    op.create_index(
        "ix_telemedicine_message_sender",
        "telemedicine_messages",
        ["sender_user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("telemedicine_messages")
    op.drop_table("telemedicine_conversation_participants")
    op.drop_table("telemedicine_conversations")
    op.drop_table("telemedicine_clinical_notes")
    op.drop_table("telemedicine_sessions")
