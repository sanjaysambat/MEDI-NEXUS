"""Reference catalogs, medical procedures, and provenance tracking.

Revision ID: 0011_reference_catalogs_and_provenance
Revises: 0010_clinical_and_ehr_consolidation
Create Date: 2026-10-18 12:45:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0011_reference_catalogs_and_provenance"
down_revision: Union[str, None] = "0010_clinical_and_ehr_consolidation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Standalone Medical Procedures Reference Catalog
    op.create_table(
        "medical_procedures",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=60), nullable=False),
        sa.Column("code_system", sa.String(length=60), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("patient_friendly_name", sa.String(length=200), nullable=True),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("typical_duration", sa.String(length=60), nullable=True),
        sa.Column("clinical_description", sa.Text(), nullable=True),
        sa.Column("patient_preparation", sa.Text(), nullable=True),
        sa.Column("recovery_guidelines", sa.Text(), nullable=True),
        sa.Column("source_url", sa.String(length=1000), nullable=True),
        sa.Column("verification_status", sa.String(length=30), server_default="UNVERIFIED", nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", "code_system", name="uq_medical_procedures_code_system"),
    )
    op.create_index(op.f("ix_medical_procedures_code"), "medical_procedures", ["code"], unique=False)
    op.create_index(op.f("ix_medical_procedures_code_system"), "medical_procedures", ["code_system"], unique=False)
    op.create_index(op.f("ix_medical_procedures_name"), "medical_procedures", ["name"], unique=False)
    op.create_index(op.f("ix_medical_procedures_category"), "medical_procedures", ["category"], unique=False)

    # 2. Add procedure_id link to hospital_services (nullable, ondelete="SET NULL")
    with op.batch_alter_table("hospital_services") as batch:
        batch.add_column(sa.Column("procedure_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_hospital_services_procedure_id",
            "medical_procedures",
            ["procedure_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index(op.f("ix_hospital_services_procedure_id"), ["procedure_id"], unique=False)

    # 3. Centralized External Registry Provenance Tracking Table
    op.create_table(
        "external_registry_provenance",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_table", sa.String(length=60), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("registry_name", sa.String(length=80), nullable=False),
        sa.Column("external_record_id", sa.String(length=120), nullable=False),
        sa.Column("source_url", sa.String(length=1000), nullable=False),
        sa.Column("retrieval_timestamp", sa.DateTime(), nullable=False),
        sa.Column("is_manual_override", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("entity_table", "entity_id", "registry_name", name="uq_entity_registry"),
    )
    op.create_index(op.f("ix_external_registry_provenance_entity_table"), "external_registry_provenance", ["entity_table"], unique=False)
    op.create_index(op.f("ix_external_registry_provenance_entity_id"), "external_registry_provenance", ["entity_id"], unique=False)
    op.create_index(op.f("ix_external_registry_provenance_registry_name"), "external_registry_provenance", ["registry_name"], unique=False)
    op.create_index(op.f("ix_external_registry_provenance_batch_id"), "external_registry_provenance", ["batch_id"], unique=False)
    op.create_index("ix_registry_lookup", "external_registry_provenance", ["registry_name", "external_record_id"], unique=False)


def downgrade() -> None:
    # 3. Drop External Registry Provenance
    op.drop_index("ix_registry_lookup", table_name="external_registry_provenance")
    op.drop_index(op.f("ix_external_registry_provenance_batch_id"), table_name="external_registry_provenance")
    op.drop_index(op.f("ix_external_registry_provenance_registry_name"), table_name="external_registry_provenance")
    op.drop_index(op.f("ix_external_registry_provenance_entity_id"), table_name="external_registry_provenance")
    op.drop_index(op.f("ix_external_registry_provenance_entity_table"), table_name="external_registry_provenance")
    op.drop_table("external_registry_provenance")

    # 2. Revert hospital_services link
    with op.batch_alter_table("hospital_services") as batch:
        batch.drop_index(op.f("ix_hospital_services_procedure_id"))
        batch.drop_constraint("fk_hospital_services_procedure_id", type_="foreignkey")
        batch.drop_column("procedure_id")

    # 1. Drop Medical Procedures
    op.drop_index(op.f("ix_medical_procedures_category"), table_name="medical_procedures")
    op.drop_index(op.f("ix_medical_procedures_name"), table_name="medical_procedures")
    op.drop_index(op.f("ix_medical_procedures_code_system"), table_name="medical_procedures")
    op.drop_index(op.f("ix_medical_procedures_code"), table_name="medical_procedures")
    op.drop_table("medical_procedures")
