"""Add encrypted medical-document metadata and AI processing workflows.

Revision ID: 0008
Revises: 0007
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _id_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    ]


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())

    if "medical_documents" not in tables:
        op.create_table(
            "medical_documents",
            sa.Column("patient_id", sa.Uuid(), nullable=True),
            sa.Column("medical_record_id", sa.Uuid(), nullable=True),
            sa.Column("document_type", sa.String(60), nullable=False, server_default="document"),
            sa.Column("file_name", sa.String(255), nullable=False),
            sa.Column("file_url", sa.String(500), nullable=False),
            sa.Column("mime_type", sa.String(120), nullable=True),
            sa.Column("file_size", sa.Integer(), nullable=True),
            sa.Column("checksum", sa.String(128), nullable=True),
            sa.Column("uploaded_by", sa.Uuid(), nullable=True),
            sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("owner_user_id", sa.Uuid(), nullable=True),
            sa.Column("storage_key", sa.String(100), nullable=True),
            sa.Column("status", sa.String(30), nullable=False, server_default="ACTIVE"),
            *_id_columns(),
            sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("storage_key", name="uq_medical_documents_storage_key"),
        )
    else:
        columns = {column["name"] for column in sa.inspect(bind).get_columns("medical_documents")}
        with op.batch_alter_table("medical_documents") as batch:
            if "owner_user_id" not in columns:
                batch.add_column(sa.Column("owner_user_id", sa.Uuid(), nullable=True))
                batch.create_foreign_key(
                    "fk_medical_documents_owner_user",
                    "users",
                    ["owner_user_id"],
                    ["id"],
                    ondelete="RESTRICT",
                )
            if "storage_key" not in columns:
                batch.add_column(sa.Column("storage_key", sa.String(100), nullable=True))
                batch.create_unique_constraint(
                    "uq_medical_documents_storage_key", ["storage_key"]
                )
            if "status" not in columns:
                batch.add_column(
                    sa.Column("status", sa.String(30), nullable=False, server_default="ACTIVE")
                )
            if "patient_id" in columns:
                patient_column = next(
                    col for col in sa.inspect(bind).get_columns("medical_documents")
                    if col["name"] == "patient_id"
                )
                if not patient_column["nullable"]:
                    batch.alter_column(
                        "patient_id",
                        existing_type=patient_column["type"],
                        nullable=True,
                    )

    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("medical_documents")}
    for name, column in (
        ("ix_medical_documents_owner_user_id", "owner_user_id"),
        ("ix_medical_documents_patient_id", "patient_id"),
        ("ix_medical_documents_medical_record_id", "medical_record_id"),
    ):
        if name not in indexes:
            op.create_index(name, "medical_documents", [column])

    if "medical_ai_jobs" not in tables:
        op.create_table(
            "medical_ai_jobs",
            sa.Column("document_id", sa.Uuid(), nullable=False),
            sa.Column("requester_id", sa.Uuid(), nullable=False),
            sa.Column("job_type", sa.String(40), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="QUEUED"),
            sa.Column("stage", sa.String(40), nullable=False, server_default="QUEUED"),
            sa.Column("idempotency_key", sa.String(100), nullable=False),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
            sa.Column("error_code", sa.String(60), nullable=True),
            sa.Column("lock_token", sa.String(36), nullable=True),
            sa.Column("lease_expires_at", sa.DateTime(), nullable=True),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
            *_id_columns(),
            sa.ForeignKeyConstraint(["document_id"], ["medical_documents.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["requester_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "requester_id", "idempotency_key", name="uq_medical_ai_job_idempotency"
            ),
        )
        op.create_index("ix_medical_ai_jobs_requester_id", "medical_ai_jobs", ["requester_id"])
        op.create_index("ix_medical_ai_jobs_status", "medical_ai_jobs", ["status"])
        op.create_index("ix_medical_ai_job_queue", "medical_ai_jobs", ["status", "created_at"])
        op.create_index(
            "ix_medical_ai_job_document", "medical_ai_jobs", ["document_id", "created_at"]
        )

    if "medical_ocr_results" not in tables:
        op.create_table(
            "medical_ocr_results",
            sa.Column("job_id", sa.Uuid(), nullable=False),
            sa.Column("document_id", sa.Uuid(), nullable=False),
            sa.Column("extracted_text_encrypted", sa.Text(), nullable=False),
            sa.Column("pages_encrypted", sa.Text(), nullable=False),
            sa.Column("language", sa.String(30), nullable=False),
            sa.Column("engine", sa.String(60), nullable=False),
            sa.Column("overall_confidence", sa.Float(), nullable=True),
            sa.Column("warnings", sa.JSON(), nullable=False),
            *_id_columns(),
            sa.ForeignKeyConstraint(["job_id"], ["medical_ai_jobs.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["document_id"], ["medical_documents.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("job_id", name="uq_medical_ocr_job"),
        )
        op.create_index("ix_medical_ocr_results_document_id", "medical_ocr_results", ["document_id"])
        op.create_index(
            "ix_medical_ocr_document_created", "medical_ocr_results", ["document_id", "created_at"]
        )

    if "medical_ai_entities" not in tables:
        op.create_table(
            "medical_ai_entities",
            sa.Column("job_id", sa.Uuid(), nullable=False),
            sa.Column("document_id", sa.Uuid(), nullable=False),
            sa.Column("entity_type", sa.String(60), nullable=False),
            sa.Column("value_encrypted", sa.Text(), nullable=False),
            sa.Column("unit_encrypted", sa.Text(), nullable=True),
            sa.Column("source_page", sa.Integer(), nullable=True),
            sa.Column("confidence", sa.Float(), nullable=True),
            sa.Column("source_excerpt_encrypted", sa.Text(), nullable=False),
            sa.Column("verification_status", sa.String(30), nullable=False, server_default="UNVERIFIED"),
            sa.Column("verified_by_user_id", sa.Uuid(), nullable=True),
            sa.Column("verified_at", sa.DateTime(), nullable=True),
            *_id_columns(),
            sa.ForeignKeyConstraint(["job_id"], ["medical_ai_jobs.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["document_id"], ["medical_documents.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["verified_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_medical_ai_entities_job_id", "medical_ai_entities", ["job_id"])
        op.create_index(
            "ix_medical_ai_entity_document",
            "medical_ai_entities",
            ["document_id", "verification_status"],
        )
        op.create_index("ix_medical_ai_entity_job", "medical_ai_entities", ["job_id"])

    if "medical_ai_results" not in tables:
        op.create_table(
            "medical_ai_results",
            sa.Column("job_id", sa.Uuid(), nullable=False),
            sa.Column("document_id", sa.Uuid(), nullable=False),
            sa.Column("result_type", sa.String(40), nullable=False),
            sa.Column("classification", sa.String(60), nullable=False),
            sa.Column("summary_encrypted", sa.Text(), nullable=True),
            sa.Column("status", sa.String(30), nullable=False, server_default="PENDING_REVIEW"),
            sa.Column("model_name", sa.String(150), nullable=True),
            sa.Column("provenance", sa.JSON(), nullable=False),
            sa.Column("limitations", sa.JSON(), nullable=False),
            *_id_columns(),
            sa.ForeignKeyConstraint(["job_id"], ["medical_ai_jobs.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["document_id"], ["medical_documents.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("job_id", name="uq_medical_ai_result_job"),
        )
        op.create_index(
            "ix_medical_ai_result_document",
            "medical_ai_results",
            ["document_id", "status"],
        )

    if "medical_ai_reviews" not in tables:
        op.create_table(
            "medical_ai_reviews",
            sa.Column("result_id", sa.Uuid(), nullable=False),
            sa.Column("reviewer_user_id", sa.Uuid(), nullable=False),
            sa.Column("decision", sa.String(30), nullable=False),
            sa.Column("notes_encrypted", sa.Text(), nullable=True),
            sa.Column("modifications_encrypted", sa.Text(), nullable=False),
            sa.Column("reviewed_at", sa.DateTime(), nullable=False),
            *_id_columns(),
            sa.ForeignKeyConstraint(["result_id"], ["medical_ai_results.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["reviewer_user_id"], ["users.id"], ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("result_id", name="uq_medical_ai_review_result"),
        )

    if "medical_image_studies" not in tables:
        op.create_table(
            "medical_image_studies",
            sa.Column("document_id", sa.Uuid(), nullable=False),
            sa.Column("modality", sa.String(40), nullable=False, server_default="UNSPECIFIED"),
            sa.Column("body_site", sa.String(100), nullable=True),
            sa.Column("status", sa.String(30), nullable=False, server_default="NOT_ANALYZED"),
            sa.Column("image_metadata", sa.JSON(), nullable=False),
            *_id_columns(),
            sa.ForeignKeyConstraint(["document_id"], ["medical_documents.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("document_id", name="uq_medical_image_document"),
        )


def downgrade() -> None:
    op.drop_table("medical_image_studies")
    op.drop_table("medical_ai_reviews")
    op.drop_table("medical_ai_results")
    op.drop_table("medical_ai_entities")
    op.drop_table("medical_ocr_results")
    op.drop_table("medical_ai_jobs")
    op.drop_table("medical_documents")
