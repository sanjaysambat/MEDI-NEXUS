"""Add local AI assistant conversations and trusted RAG knowledge.

Revision ID: 0007
Revises: 0006
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    if is_postgres:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    existing_tables = set(sa.inspect(bind).get_table_names())
    if "ai_conversations" not in existing_tables:
        op.create_table(
            "ai_conversations",
            sa.Column("user_id", sa.Uuid(), nullable=True),
            sa.Column("topic", sa.String(200), nullable=True),
            sa.Column("status", sa.String(30), nullable=False, server_default="active"),
            sa.Column("mode", sa.String(40), nullable=False, server_default="GENERAL"),
            sa.Column("context_appointment_id", sa.Uuid(), nullable=True),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(
                ["context_appointment_id"], ["appointments.id"], ondelete="SET NULL"
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "ix_ai_conversations_user_id", "ai_conversations", ["user_id"]
        )
        op.create_index(
            "ix_ai_conversations_context_appointment_id",
            "ai_conversations",
            ["context_appointment_id"],
        )
    else:
        conversation_columns = {
            column["name"] for column in sa.inspect(bind).get_columns("ai_conversations")
        }
        missing_mode = "mode" not in conversation_columns
        missing_appointment = "context_appointment_id" not in conversation_columns
        if missing_mode or missing_appointment:
            with op.batch_alter_table("ai_conversations") as batch:
                if missing_mode:
                    batch.add_column(
                        sa.Column(
                            "mode", sa.String(40), nullable=False, server_default="GENERAL"
                        )
                    )
                if missing_appointment:
                    batch.add_column(
                        sa.Column("context_appointment_id", sa.Uuid(), nullable=True)
                    )
                    batch.create_foreign_key(
                        "fk_ai_conversations_context_appointment",
                        "appointments",
                        ["context_appointment_id"],
                        ["id"],
                        ondelete="SET NULL",
                    )
        existing_indexes = {
            index["name"] for index in sa.inspect(bind).get_indexes("ai_conversations")
        }
        if "ix_ai_conversations_context_appointment_id" not in existing_indexes:
            op.create_index(
                "ix_ai_conversations_context_appointment_id",
                "ai_conversations",
                ["context_appointment_id"],
            )

    if "ai_messages" not in existing_tables:
        op.create_table(
            "ai_messages",
            sa.Column("conversation_id", sa.Uuid(), nullable=False),
            sa.Column("sender", sa.String(30), nullable=False, server_default="user"),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("message_metadata", sa.JSON(), nullable=True),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["conversation_id"], ["ai_conversations.id"], ondelete="CASCADE"
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_ai_messages_conversation_id", "ai_messages", ["conversation_id"])
    op.create_table(
        "ai_knowledge_documents",
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("source_url", sa.String(1000), nullable=False),
        sa.Column("source_type", sa.String(40), nullable=False),
        sa.Column("publisher", sa.String(200), nullable=False),
        sa.Column("publication_date", sa.Date(), nullable=True),
        sa.Column("version", sa.String(100), nullable=False),
        sa.Column("language", sa.String(20), nullable=False),
        sa.Column("category", sa.String(100), nullable=False),
        sa.Column("specialty", sa.String(100), nullable=True),
        sa.Column("trust_level", sa.String(30), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=True),
        sa.Column("expires_at", sa.Date(), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("submitted_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("supersedes_id", sa.Uuid(), nullable=True),
        sa.Column("verified_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("verified_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["supersedes_id"], ["ai_knowledge_documents.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["verified_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ai_knowledge_status_effective",
        "ai_knowledge_documents",
        ["status", "effective_date", "expires_at"],
    )
    op.create_index(
        "ix_ai_knowledge_content_hash",
        "ai_knowledge_documents",
        ["content_hash"],
    )

    op.create_table(
        "ai_knowledge_chunks",
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "embedding",
            Vector(768) if is_postgres else sa.JSON(),
            nullable=False,
        ),
        sa.Column("embedding_model", sa.String(150), nullable=False),
        sa.Column("embedding_dimensions", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"], ["ai_knowledge_documents.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "document_id", "chunk_index", name="uq_ai_knowledge_chunk_order"
        ),
    )
    op.create_index(
        "ix_ai_knowledge_chunks_document_id",
        "ai_knowledge_chunks",
        ["document_id"],
    )
    if is_postgres:
        op.execute(
            "CREATE INDEX ix_ai_knowledge_embedding_hnsw "
            "ON ai_knowledge_chunks USING hnsw "
            "(embedding vector_cosine_ops)"
        )


def downgrade() -> None:
    op.drop_table("ai_knowledge_chunks")
    op.drop_table("ai_knowledge_documents")
    op.drop_table("ai_messages")
    op.drop_table("ai_conversations")
