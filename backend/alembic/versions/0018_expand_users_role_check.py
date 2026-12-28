"""Expand users.role CHECK constraint to include all 12 canonical platform roles.

Revision ID: 0018_expand_users_role_check
Revises: 0017_enterprise_hr_employee_quality_crud
Create Date: 2026-12-18 09:50:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0018_expand_users_role_check"
down_revision: Union[str, None] = "0017_enterprise_hr_employee_quality_crud"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


CANONICAL_12_ROLES: tuple[str, ...] = (
    "PATIENT",
    "DOCTOR",
    "HOSPITAL_ADMIN",
    "LAB_ADMIN",
    "PHARMACY_ADMIN",
    "INSURANCE_AGENT",
    "SYSTEM_ADMIN",
    "NURSE",
    "PARAMEDIC",
    "RADIOLOGIST",
    "HR_ADMIN",
    "QUALITY_ADMIN",
)

LEGACY_7_ROLES: tuple[str, ...] = (
    "PATIENT",
    "DOCTOR",
    "HOSPITAL_ADMIN",
    "LAB_ADMIN",
    "PHARMACY_ADMIN",
    "INSURANCE_AGENT",
    "SYSTEM_ADMIN",
)


def _drop_existing_role_checks(bind: sa.engine.Connection) -> None:
    if bind.dialect.name != "postgresql":
        return
    rows = bind.execute(
        sa.text(
            "SELECT conname, pg_get_constraintdef(oid) AS cdef "
            "FROM pg_constraint "
            "WHERE conrelid = 'users'::regclass AND contype = 'c'"
        )
    ).fetchall()
    for conname, cdef in rows:
        if "role" in (cdef or "").lower():
            op.execute(sa.text(f'ALTER TABLE users DROP CONSTRAINT IF EXISTS "{conname}"'))


def upgrade() -> None:
    bind = op.get_bind()
    _drop_existing_role_checks(bind)
    quoted = ", ".join(f"'{r}'" for r in CANONICAL_12_ROLES)
    op.execute(
        sa.text(f"ALTER TABLE users ADD CONSTRAINT ck_users_role_valid CHECK (role IN ({quoted}))")
    )


def downgrade() -> None:
    bind = op.get_bind()
    expanded = [r for r in CANONICAL_12_ROLES if r not in LEGACY_7_ROLES]
    in_use = bind.execute(
        sa.text("SELECT COUNT(*) FROM users WHERE role = ANY(:names)"),
        {"names": expanded},
    ).scalar()
    if in_use and int(in_use) > 0:
        raise RuntimeError(
            "Cannot downgrade 0018_expand_users_role_check while users reference expanded roles"
        )
    _drop_existing_role_checks(bind)
    quoted = ", ".join(f"'{r}'" for r in LEGACY_7_ROLES)
    op.execute(
        sa.text(f"ALTER TABLE users ADD CONSTRAINT role CHECK (role IN ({quoted}))")
    )
