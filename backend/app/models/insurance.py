import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin, utcnow


class InsuranceProvider(Base, IdMixin, TimestampMixin):
    __tablename__ = "insurance_providers"

    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    name: Mapped[str] = mapped_column(String(200), index=True)
    code: Mapped[str | None] = mapped_column(String(80), nullable=True, unique=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    website: Mapped[str | None] = mapped_column(String(500), nullable=True)
    support_information: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="PENDING")


class InsurancePolicy(Base, IdMixin, TimestampMixin):
    __tablename__ = "insurance_policies"
    __table_args__ = (
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="ck_insurance_policy_dates",
        ),
        Index("ix_insurance_policy_patient_dates", "patient_id", "start_date", "end_date"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    provider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("insurance_providers.id", ondelete="RESTRICT"), index=True
    )
    policy_number_reference: Mapped[str] = mapped_column(String(80))
    policy_type: Mapped[str] = mapped_column(String(80))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE")
    coverage_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    coverage_details: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)


class InsuranceClaim(Base, IdMixin, TimestampMixin):
    __tablename__ = "insurance_claims"
    __table_args__ = (
        CheckConstraint("amount IS NULL OR amount >= 0", name="ck_insurance_claim_amount"),
        Index("ix_insurance_claim_patient_status", "patient_id", "status"),
        Index("ix_insurance_claim_policy_service", "policy_id", "service_date"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("insurance_policies.id", ondelete="RESTRICT"), index=True
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    claim_reference: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    claim_type: Mapped[str] = mapped_column(String(40))
    service_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="DRAFT", index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class InsurancePreAuthorization(Base, IdMixin, TimestampMixin):
    __tablename__ = "insurance_pre_authorizations"
    __table_args__ = (
        CheckConstraint(
            "amount IS NULL OR amount >= 0",
            name="ck_insurance_preauthorization_amount",
        ),
        Index("ix_insurance_preauth_patient_status", "patient_id", "status"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("insurance_policies.id", ondelete="RESTRICT"), index=True
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="RESTRICT"), index=True
    )
    doctor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("doctor_profiles.id", ondelete="SET NULL"), nullable=True
    )
    request_reference: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    service_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="DRAFT", index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class InsuranceWorkflowEvent(Base, IdMixin, TimestampMixin):
    __tablename__ = "insurance_workflow_events"
    __table_args__ = (
        CheckConstraint(
            "(claim_id IS NOT NULL AND preauthorization_id IS NULL) OR "
            "(claim_id IS NULL AND preauthorization_id IS NOT NULL)",
            name="ck_insurance_event_one_workflow",
        ),
        Index("ix_insurance_event_claim_created", "claim_id", "created_at"),
        Index("ix_insurance_event_preauth_created", "preauthorization_id", "created_at"),
    )

    claim_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("insurance_claims.id", ondelete="CASCADE"), nullable=True
    )
    preauthorization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("insurance_pre_authorizations.id", ondelete="CASCADE"), nullable=True
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(String(240))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
