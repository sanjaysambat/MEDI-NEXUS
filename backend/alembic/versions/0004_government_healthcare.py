"""Extend the legacy scheme catalog and add government resource/version data.

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(table_name: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table_name)}


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if "government_schemes" not in _tables():
        op.create_table(
            "government_schemes",
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("eligibility", sa.Text(), nullable=True),
            sa.Column("benefits", sa.Text(), nullable=True),
            sa.Column("official_reference_url", sa.String(500), nullable=True),
            sa.Column("active_status", sa.Boolean(), server_default=sa.true(), nullable=False),
            sa.Column("category", sa.String(80), nullable=True),
            sa.Column("target_group", sa.String(500), nullable=True),
            sa.Column("state_or_region", sa.String(160), nullable=True),
            sa.Column("verification_status", sa.String(30), server_default="UNVERIFIED", nullable=False),
            sa.Column("last_verified_at", sa.DateTime(), nullable=True),
            sa.Column("effective_date", sa.Date(), nullable=True),
            sa.Column("eligibility_rules", sa.JSON(), nullable=True),
            sa.Column("required_documents", sa.JSON(), nullable=True),
            sa.Column("application_guidance", sa.Text(), nullable=True),
            sa.Column("scheme_status", sa.String(30), server_default="ACTIVE", nullable=False),
            sa.Column("version", sa.Integer(), server_default="1", nullable=False),
            sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
            sa.Column("metadata_json", sa.JSON(), nullable=True),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
    else:
        existing = _columns("government_schemes")
        additions = (
            sa.Column("category", sa.String(80), nullable=True),
            sa.Column("target_group", sa.String(500), nullable=True),
            sa.Column("state_or_region", sa.String(160), nullable=True),
            sa.Column("verification_status", sa.String(30), server_default="UNVERIFIED", nullable=False),
            sa.Column("last_verified_at", sa.DateTime(), nullable=True),
            sa.Column("effective_date", sa.Date(), nullable=True),
            sa.Column("eligibility_rules", sa.JSON(), nullable=True),
            sa.Column("required_documents", sa.JSON(), nullable=True),
            sa.Column("application_guidance", sa.Text(), nullable=True),
            sa.Column("scheme_status", sa.String(30), server_default="ACTIVE", nullable=False),
            sa.Column("version", sa.Integer(), server_default="1", nullable=False),
            sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
            sa.Column("metadata_json", sa.JSON(), nullable=True),
        )
        for column in additions:
            if column.name not in existing:
                op.add_column("government_schemes", column)

    for name, columns in (
        ("ix_government_schemes_name", ["name"]),
        ("ix_government_schemes_category", ["category"]),
        ("ix_government_schemes_state_or_region", ["state_or_region"]),
        ("ix_government_schemes_verification_status", ["verification_status"]),
        ("ix_government_schemes_scheme_status", ["scheme_status"]),
    ):
        if name not in {
            index["name"] for index in sa.inspect(op.get_bind()).get_indexes("government_schemes")
        }:
            op.create_index(name, "government_schemes", columns)

    op.create_table(
        "government_scheme_revisions",
        sa.Column("scheme_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=True),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["scheme_id"], ["government_schemes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("scheme_id", "version", name="uq_government_scheme_revision"),
    )
    op.create_index(
        "ix_government_scheme_revisions_scheme_id",
        "government_scheme_revisions",
        ["scheme_id"],
    )
    op.create_table(
        "government_health_resources",
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("official_reference_url", sa.String(500), nullable=True),
        sa.Column("source_name", sa.String(200), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(), nullable=True),
        sa.Column("verification_status", sa.String(30), server_default="UNVERIFIED", nullable=False),
        sa.Column("active_status", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_government_health_resources_title", "government_health_resources", ["title"])
    op.create_index("ix_government_health_resources_category", "government_health_resources", ["category"])
    op.create_index(
        "ix_government_health_resources_verification_status",
        "government_health_resources",
        ["verification_status"],
    )


def downgrade() -> None:
    op.drop_table("government_health_resources")
    op.drop_table("government_scheme_revisions")
    op.drop_table("government_schemes")
