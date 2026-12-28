"""MediNexus AI API v2 - Medical Imaging and Document AI Database Models.

Maps to existing PostgreSQL tables defined in Alembic migration `0008_medical_document_ai.py`:
- `medical_documents`
- `medical_image_studies`
- `medical_ai_jobs`
- `medical_ai_results`
- `medical_ai_reviews`
- `medical_ocr_results`
- `medical_ai_entities`
with zero schema alterations.
"""

from datetime import datetime
import uuid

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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin


class MedicalDocument(Base, IdMixin, TimestampMixin):
    """Encrypted private medical document or imaging scan metadata record."""

    __tablename__ = "medical_documents"

    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    medical_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("medical_records.id", ondelete="SET NULL"), nullable=True, index=True
    )
    document_type: Mapped[str] = mapped_column(String(60), default="document", nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_url: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    checksum: Mapped[str | None] = mapped_column(String(128), nullable=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    storage_key: Mapped[str | None] = mapped_column(String(100), nullable=True, unique=True)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", nullable=False)

    # Relationships
    image_study: Mapped["MedicalImageStudy | None"] = relationship(
        "MedicalImageStudy", back_populates="document", uselist=False, cascade="all, delete-orphan", lazy="selectin"
    )
    jobs: Mapped[list["MedicalAIJob"]] = relationship(
        "MedicalAIJob", back_populates="document", cascade="all, delete-orphan", lazy="selectin"
    )


class MedicalImageStudy(Base, IdMixin, TimestampMixin):
    """Clinical diagnostic medical image study (e.g. Chest X-Ray, CT scan, MRI)."""

    __tablename__ = "medical_image_studies"
    __table_args__ = (UniqueConstraint("document_id", name="uq_medical_image_document"),)

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_documents.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    modality: Mapped[str] = mapped_column(String(40), default="UNSPECIFIED", nullable=False)
    body_site: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="NOT_ANALYZED", nullable=False)
    image_metadata: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    # Relationships
    document: Mapped[MedicalDocument] = relationship(MedicalDocument, back_populates="image_study", lazy="selectin")


class MedicalAIJob(Base, IdMixin, TimestampMixin):
    """Asynchronous processing or image evaluation queue job entry."""

    __tablename__ = "medical_ai_jobs"
    __table_args__ = (
        UniqueConstraint("requester_id", "idempotency_key", name="uq_medical_ai_job_idempotency"),
        Index("ix_medical_ai_job_queue", "status", "created_at"),
        Index("ix_medical_ai_job_document", "document_id", "created_at"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_documents.id", ondelete="CASCADE"), nullable=False
    )
    requester_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="QUEUED", nullable=False, index=True)
    stage: Mapped[str] = mapped_column(String(40), default="QUEUED", nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    lock_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Relationships
    document: Mapped[MedicalDocument] = relationship(MedicalDocument, back_populates="jobs", lazy="selectin")
    result: Mapped["MedicalAIResult | None"] = relationship(
        "MedicalAIResult", back_populates="job", uselist=False, cascade="all, delete-orphan", lazy="selectin"
    )


class MedicalAIResult(Base, IdMixin, TimestampMixin):
    """Clinical decision support result, impression, or screening status."""

    __tablename__ = "medical_ai_results"
    __table_args__ = (
        UniqueConstraint("job_id", name="uq_medical_ai_result_job"),
        Index("ix_medical_ai_result_document", "document_id", "status"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_ai_jobs.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_documents.id", ondelete="CASCADE"), nullable=False
    )
    result_type: Mapped[str] = mapped_column(String(40), nullable=False)
    classification: Mapped[str] = mapped_column(String(60), nullable=False)
    summary_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="PENDING_REVIEW", nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    provenance: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    limitations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    # Relationships
    job: Mapped[MedicalAIJob] = relationship(MedicalAIJob, back_populates="result", lazy="selectin")
    review: Mapped["MedicalAIReview | None"] = relationship(
        "MedicalAIReview", back_populates="result", uselist=False, cascade="all, delete-orphan", lazy="selectin"
    )


class MedicalAIReview(Base, IdMixin, TimestampMixin):
    """Practitioner clinical verification and acceptance of imaging study/report."""

    __tablename__ = "medical_ai_reviews"
    __table_args__ = (UniqueConstraint("result_id", name="uq_medical_ai_review_result"),)

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_ai_results.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    reviewer_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    decision: Mapped[str] = mapped_column(String(30), nullable=False)
    notes_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    modifications_encrypted: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Relationships
    result: Mapped[MedicalAIResult] = relationship(MedicalAIResult, back_populates="review", lazy="selectin")


class MedicalOCRResult(Base, IdMixin, TimestampMixin):
    """Extracted text and document layout data."""

    __tablename__ = "medical_ocr_results"
    __table_args__ = (
        UniqueConstraint("job_id", name="uq_medical_ocr_job"),
        Index("ix_medical_ocr_document_created", "document_id", "created_at"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_ai_jobs.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    extracted_text_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    pages_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(30), default="eng", nullable=False)
    engine: Mapped[str] = mapped_column(String(60), default="tesseract", nullable=False)
    overall_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    warnings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)


class MedicalAIEntity(Base, IdMixin, TimestampMixin):
    """Structured clinical entities extracted from diagnostic documentation."""

    __tablename__ = "medical_ai_entities"
    __table_args__ = (
        Index("ix_medical_ai_entity_document", "document_id", "verification_status"),
        Index("ix_medical_ai_entity_job", "job_id"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_ai_jobs.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medical_documents.id", ondelete="CASCADE"), nullable=False
    )
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False)
    value_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    unit_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_excerpt_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED", nullable=False)
    verified_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
