"""step 10: pharmacy + medication management (additive only)

Revision ID: step10_pharmacy
Revises: <SET TO YOUR CURRENT HEAD>
"""
from alembic import op

from app.modules.pharmacy import models as m

revision = "step10_pharmacy"
down_revision = None  # TODO: set to your current alembic head before running
branch_labels = None
depends_on = None

_TABLES = [m.Pharmacy.__table__, m.Medicine.__table__, m.PharmacyInventory.__table__,
           m.Prescription.__table__, m.MedicationReminder.__table__]


def upgrade():
    # Creates only the five new tables; existing tables/data are never touched.
    m.Base.metadata.create_all(bind=op.get_bind(), tables=_TABLES, checkfirst=True)


def downgrade():
    m.Base.metadata.drop_all(bind=op.get_bind(), tables=list(reversed(_TABLES)), checkfirst=True)
