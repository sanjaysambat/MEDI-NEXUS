"""Expand canonical roles table with clinical specialist and governance roles.

Revision ID: 0016_expand_role_catalog
Revises: 0015_paramedic_field_triage_handovers
Create Date: 2026-12-14 07:00:00.000000
"""

from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0016_expand_role_catalog"
down_revision: Union[str, None] = "0015_paramedic_field_triage_handovers"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


NEW_ROLES: list[tuple[str, str]] = [
    ("NURSE", "Clinical Nursing & Inpatient Care Role"),
    ("PARAMEDIC", "Pre-Hospital Emergency Response & SBAR Handover Role"),
    ("RADIOLOGIST", "Diagnostic Medical Imaging & Radiology Review Role"),
    ("HR_ADMIN", "Hospital Workforce & HR Administration Role"),
    ("QUALITY_ADMIN", "Clinical Quality Governance & Accreditation Role"),
]


def upgrade() -> None:
    bind = op.get_bind()
    for role_name, description in NEW_ROLES:
        exists = bind.execute(
            sa.text("SELECT id FROM roles WHERE name = :name"),
            {"name": role_name},
        ).fetchone()
        if exists is None:
            bind.execute(
                sa.text(
                    "INSERT INTO roles (id, name, description, created_at, updated_at) "
                    "VALUES (:id, :name, :description, NOW(), NOW())"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "name": role_name,
                    "description": description,
                },
            )


def downgrade() -> None:
    bind = op.get_bind()
    role_names = [r[0] for r in NEW_ROLES]
    in_use = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM users WHERE role = ANY(:names)"
        ),
        {"names": role_names},
    ).scalar()
    if in_use and int(in_use) > 0:
        raise RuntimeError(
            "Cannot downgrade 0016_expand_role_catalog while users reference expanded roles"
        )
    bind.execute(
        sa.text(
            "DELETE FROM user_roles WHERE role_id IN (SELECT id FROM roles WHERE name = ANY(:names))"
        ),
        {"names": role_names},
    )
    bind.execute(
        sa.text("DELETE FROM roles WHERE name = ANY(:names)"),
        {"names": role_names},
    )
