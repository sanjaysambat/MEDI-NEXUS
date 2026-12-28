import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin, utcnow


class MedicalProcedure(Base, IdMixin, TimestampMixin):
    __tablename__ = "medical_procedures"
    __table_args__ = (
        UniqueConstraint("code", "code_system", name="uq_medical_procedures_code_system"),
    )

    code: Mapped[str] = mapped_column(String(60), index=True)
    code_system: Mapped[str] = mapped_column(String(60), index=True)  # ICD10PCS, PMJAY_HBP, CPT
    name: Mapped[str] = mapped_column(String(200), index=True)
    patient_friendly_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    category: Mapped[str] = mapped_column(String(100), index=True)
    typical_duration: Mapped[str | None] = mapped_column(String(60), nullable=True)
    clinical_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    patient_preparation: Mapped[str | None] = mapped_column(Text, nullable=True)
    recovery_guidelines: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED")  # UNVERIFIED, VERIFIED


class ExternalRegistryProvenance(Base, IdMixin, TimestampMixin):
    __tablename__ = "external_registry_provenance"
    __table_args__ = (
        UniqueConstraint("entity_table", "entity_id", "registry_name", name="uq_entity_registry"),
        Index("ix_registry_lookup", "registry_name", "external_record_id"),
    )

    entity_table: Mapped[str] = mapped_column(String(60), index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    registry_name: Mapped[str] = mapped_column(String(80), index=True)
    external_record_id: Mapped[str] = mapped_column(String(120), index=True)
    source_url: Mapped[str] = mapped_column(String(1000))
    retrieval_timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    is_manual_override: Mapped[bool] = mapped_column(Boolean, default=False)
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
