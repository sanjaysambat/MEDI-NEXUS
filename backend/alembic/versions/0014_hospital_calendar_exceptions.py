"""Hospital calendar exceptions and facility closures.

Revision ID: 0014_hospital_calendar_exceptions
Revises: 0013_dedicated_patient_vitals_time_series
Create Date: 2026-11-23 17:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0014_hospital_calendar_exceptions"
down_revision: Union[str, None] = "0013_dedicated_patient_vitals_time_series"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "hospital_calendar_exceptions",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=False),
        sa.Column("exception_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column("exception_type", sa.String(length=50), server_default="CLOSURE", nullable=False),
        sa.Column("is_closed", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospital_profiles.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("hospital_id", "exception_date", name="uq_hospital_calendar_exception_date"),
    )
    op.create_index(
        "ix_hospital_calendar_exceptions_hospital_id",
        "hospital_calendar_exceptions",
        ["hospital_id"],
        unique=False,
    )
    op.create_index(
        "ix_hospital_calendar_exceptions_exception_date",
        "hospital_calendar_exceptions",
        ["exception_date"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_hospital_calendar_exceptions_exception_date", table_name="hospital_calendar_exceptions")
    op.drop_index("ix_hospital_calendar_exceptions_hospital_id", table_name="hospital_calendar_exceptions")
    op.drop_table("hospital_calendar_exceptions")
