import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin


class MedicalDocument(Base, IdMixin, TimestampMixin):
    __tablename__ = "medical_documents"
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    medical_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("medical_records.id", ondelete="SET NULL"), nullable=True, index=True
    )
    document_type: Mapped[str] = mapped_column(String(60), default="document")
    file_name: Mapped[str] = mapped_column(String(255))
    file_url: Mapped[str] = mapped_column(String(500))
    mime_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    checksum: Mapped[str | None] = mapped_column(String(128), nullable=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    storage_key: Mapped[str | None] = mapped_column(String(100), nullable=True, unique=True)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE")


class MedicalAIJob(Base, IdMixin, TimestampMixin):
    __tablename__ = "medical_ai_jobs"
    __table_args__ = (
        UniqueConstraint("requester_id", "idempotency_key", name="uq_medical_ai_job_idempotency"),
        Index("ix_medical_ai_job_queue", "status", "created_at"),
        Index("ix_medical_ai_job_document", "document_id", "created_at"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_documents.id", ondelete="CASCADE")
    )
    requester_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    job_type: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(30), default="QUEUED", index=True)
    stage: Mapped[str] = mapped_column(String(40), default="QUEUED")
    idempotency_key: Mapped[str] = mapped_column(String(100))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    lock_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class MedicalOCRResult(Base, IdMixin, TimestampMixin):
    __tablename__ = "medical_ocr_results"
    __table_args__ = (
        UniqueConstraint("job_id", name="uq_medical_ocr_job"),
        Index("ix_medical_ocr_document_created", "document_id", "created_at"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_ai_jobs.id", ondelete="CASCADE")
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_documents.id", ondelete="CASCADE"), index=True
    )
    extracted_text_encrypted: Mapped[str] = mapped_column(Text)
    pages_encrypted: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(30))
    engine: Mapped[str] = mapped_column(String(60))
    overall_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    warnings: Mapped[list] = mapped_column(JSON, default=list)


class MedicalAIEntity(Base, IdMixin, TimestampMixin):
    __tablename__ = "medical_ai_entities"
    __table_args__ = (
        Index("ix_medical_ai_entity_document", "document_id", "verification_status"),
        Index("ix_medical_ai_entity_job", "job_id"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_ai_jobs.id", ondelete="CASCADE")
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_documents.id", ondelete="CASCADE")
    )
    entity_type: Mapped[str] = mapped_column(String(60))
    value_encrypted: Mapped[str] = mapped_column(Text)
    unit_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_excerpt_encrypted: Mapped[str] = mapped_column(Text)
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED")
    verified_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class MedicalAIResult(Base, IdMixin, TimestampMixin):
    __tablename__ = "medical_ai_results"
    __table_args__ = (
        UniqueConstraint("job_id", name="uq_medical_ai_result_job"),
        Index("ix_medical_ai_result_document", "document_id", "status"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_ai_jobs.id", ondelete="CASCADE")
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_documents.id", ondelete="CASCADE")
    )
    result_type: Mapped[str] = mapped_column(String(40))
    classification: Mapped[str] = mapped_column(String(60))
    summary_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="PENDING_REVIEW")
    model_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    provenance: Mapped[dict] = mapped_column(JSON, default=dict)
    limitations: Mapped[list] = mapped_column(JSON, default=list)


class MedicalAIReview(Base, IdMixin, TimestampMixin):
    __tablename__ = "medical_ai_reviews"
    __table_args__ = (UniqueConstraint("result_id", name="uq_medical_ai_review_result"),)

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_ai_results.id", ondelete="CASCADE")
    )
    reviewer_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    decision: Mapped[str] = mapped_column(String(30))
    notes_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    modifications_encrypted: Mapped[str] = mapped_column(Text)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime)


class MedicalImageStudy(Base, IdMixin, TimestampMixin):
    __tablename__ = "medical_image_studies"
    __table_args__ = (UniqueConstraint("document_id", name="uq_medical_image_document"),)

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_documents.id", ondelete="CASCADE")
    )
    modality: Mapped[str] = mapped_column(String(40), default="UNSPECIFIED")
    body_site: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="NOT_ANALYZED")
    image_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
