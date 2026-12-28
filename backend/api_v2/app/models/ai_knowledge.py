"""MediNexus AI API v2 - AI Assistant Conversations & RAG Knowledge Store Models.

Maps directly to existing PostgreSQL tables created in Alembic migration `0007_ai_assistant_rag`:
- `ai_knowledge_documents`
- `ai_knowledge_chunks` (with pgvector `Vector(768)` on PostgreSQL, `JSON` variant on SQLite tests)
- `ai_conversations`
- `ai_messages`
with zero schema drift and zero database migrations.
"""

from datetime import date, datetime
import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin

AI_VECTOR_DIMENSIONS = 768
_embedding_type = JSON().with_variant(Vector(AI_VECTOR_DIMENSIONS), "postgresql")


class AIKnowledgeDocument(Base, IdMixin, TimestampMixin):
    """Curated, governance-verified clinical reference source matching `ai_knowledge_documents`."""

    __tablename__ = "ai_knowledge_documents"
    __table_args__ = (
        Index("ix_ai_knowledge_status_effective", "status", "effective_date", "expires_at"),
        Index("ix_ai_knowledge_content_hash", "content_hash"),
    )

    title: Mapped[str] = mapped_column(String(300), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    publisher: Mapped[str] = mapped_column(String(200), nullable=False)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    version: Mapped[str] = mapped_column(String(100), nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="en", nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    specialty: Mapped[str | None] = mapped_column(String(100), nullable=True)
    trust_level: Mapped[str] = mapped_column(String(30), default="PENDING_VERIFICATION", nullable=False)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", nullable=False)
    submitted_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ai_knowledge_documents.id", ondelete="SET NULL"), nullable=True
    )
    verified_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    chunks: Mapped[list["AIKnowledgeChunk"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
    )


class AIKnowledgeChunk(Base, IdMixin, TimestampMixin):
    """Chunked knowledge passage and local embedding vector matching `ai_knowledge_chunks`."""

    __tablename__ = "ai_knowledge_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index", name="uq_ai_knowledge_chunk_order"),
        Index("ix_ai_knowledge_chunk_document", "document_id"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_knowledge_documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(_embedding_type, nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(150), nullable=False)
    embedding_dimensions: Mapped[int] = mapped_column(Integer, nullable=False)

    document: Mapped["AIKnowledgeDocument"] = relationship(back_populates="chunks")


class AIConversation(Base, IdMixin, TimestampMixin):
    """Persistent AI assistant conversation thread matching `ai_conversations`."""

    __tablename__ = "ai_conversations"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    topic: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="active", nullable=False)
    mode: Mapped[str] = mapped_column(String(40), default="GENERAL", nullable=False)
    context_appointment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    messages: Mapped[list["AIMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )


class AIMessage(Base, IdMixin, TimestampMixin):
    """Individual user/assistant message turn matching `ai_messages`."""

    __tablename__ = "ai_messages"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sender: Mapped[str] = mapped_column(String(30), default="user", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    message_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    conversation: Mapped["AIConversation"] = relationship(back_populates="messages")
