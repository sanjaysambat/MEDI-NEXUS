import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin


class GovernmentScheme(Base, IdMixin, TimestampMixin):
    __tablename__ = "government_schemes"
    name: Mapped[str] = mapped_column(String(200), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    eligibility: Mapped[str | None] = mapped_column(Text, nullable=True)
    benefits: Mapped[str | None] = mapped_column(Text, nullable=True)
    official_reference_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    active_status: Mapped[bool] = mapped_column(Boolean, default=True)
    category: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    target_group: Mapped[str | None] = mapped_column(String(500), nullable=True)
    state_or_region: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED", index=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    eligibility_rules: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    required_documents: Mapped[list | None] = mapped_column(JSON, nullable=True)
    application_guidance: Mapped[str | None] = mapped_column(Text, nullable=True)
    scheme_status: Mapped[str] = mapped_column(String(30), default="ACTIVE", index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    scheme_metadata: Mapped[dict | None] = mapped_column("metadata_json", JSON, nullable=True)


class GovernmentSchemeRevision(Base, IdMixin, TimestampMixin):
    __tablename__ = "government_scheme_revisions"
    __table_args__ = (UniqueConstraint("scheme_id", "version", name="uq_government_scheme_revision"),)

    scheme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("government_schemes.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    snapshot: Mapped[dict] = mapped_column(JSON)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class GovernmentHealthResource(Base, IdMixin, TimestampMixin):
    __tablename__ = "government_health_resources"

    title: Mapped[str] = mapped_column(String(200), index=True)
    category: Mapped[str] = mapped_column(String(80), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    official_reference_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED", index=True)
    active_status: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
