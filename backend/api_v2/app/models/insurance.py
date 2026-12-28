"""MediNexus AI API v2 - Insurance & Claims Database Models.

Maps directly to existing PostgreSQL tables:
- `insurance_providers`
- `insurance_policies`
- `insurance_claims`
- `insurance_pre_authorizations`
- `insurance_workflow_events`
with zero schema drift and no database migrations.
"""

from datetime import date, datetime, timezone
import uuid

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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.doctor import DoctorProfile
from app.models.hospital import Hospital
from app.models.patient import PatientProfile
from app.models.user import User


class InsuranceProvider(Base):
    """Accredited health insurance organization matching 'insurance_providers' table."""

    __tablename__ = "insurance_providers"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    code: Mapped[str | None] = mapped_column(String(80), nullable=True, unique=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    website: Mapped[str | None] = mapped_column(String(500), nullable=True)
    support_information: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="PENDING", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )

    owner: Mapped[User | None] = relationship(User, lazy="selectin", foreign_keys=[owner_user_id])


class InsurancePolicy(Base):
    """Patient coverage contract matching 'insurance_policies' table."""

    __tablename__ = "insurance_policies"
    __table_args__ = (
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="ck_insurance_policy_dates",
        ),
        Index("ix_insurance_policy_patient_dates", "patient_id", "start_date", "end_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    provider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("insurance_providers.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    policy_number_reference: Mapped[str] = mapped_column(String(80), nullable=False)
    policy_type: Mapped[str] = mapped_column(String(80), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", nullable=False)
    coverage_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    coverage_details: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )

    patient: Mapped[PatientProfile] = relationship(PatientProfile, lazy="selectin", foreign_keys=[patient_id])
    provider: Mapped[InsuranceProvider] = relationship(InsuranceProvider, lazy="selectin", foreign_keys=[provider_id])


class InsuranceClaim(Base):
    """Formal insurance reimbursement or cashless claim matching 'insurance_claims' table."""

    __tablename__ = "insurance_claims"
    __table_args__ = (
        CheckConstraint("amount IS NULL OR amount >= 0", name="ck_insurance_claim_amount"),
        Index("ix_insurance_claim_patient_status", "patient_id", "status"),
        Index("ix_insurance_claim_policy_service", "policy_id", "service_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("insurance_policies.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    claim_reference: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    claim_type: Mapped[str] = mapped_column(String(40), nullable=False)
    service_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="DRAFT", index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )

    patient: Mapped[PatientProfile] = relationship(PatientProfile, lazy="selectin", foreign_keys=[patient_id])
    policy: Mapped[InsurancePolicy] = relationship(InsurancePolicy, lazy="selectin", foreign_keys=[policy_id])
    hospital: Mapped[Hospital | None] = relationship(Hospital, lazy="selectin", foreign_keys=[hospital_id])


class InsurancePreAuthorization(Base):
    """Prior authorization request matching 'insurance_pre_authorizations' table."""

    __tablename__ = "insurance_pre_authorizations"
    __table_args__ = (
        CheckConstraint("amount IS NULL OR amount >= 0", name="ck_insurance_preauthorization_amount"),
        Index("ix_insurance_preauth_patient_status", "patient_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patient_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("insurance_policies.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    doctor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("doctor_profiles.id", ondelete="SET NULL"), nullable=True
    )
    request_reference: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    service_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="DRAFT", index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )

    patient: Mapped[PatientProfile] = relationship(PatientProfile, lazy="selectin", foreign_keys=[patient_id])
    policy: Mapped[InsurancePolicy] = relationship(InsurancePolicy, lazy="selectin", foreign_keys=[policy_id])
    hospital: Mapped[Hospital] = relationship(Hospital, lazy="selectin", foreign_keys=[hospital_id])
    doctor: Mapped[DoctorProfile | None] = relationship(DoctorProfile, lazy="selectin", foreign_keys=[doctor_id])


class InsuranceWorkflowEvent(Base):
    """Audit lifecycle event matching 'insurance_workflow_events' table."""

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

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("insurance_claims.id", ondelete="CASCADE"), nullable=True
    )
    preauthorization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("insurance_pre_authorizations.id", ondelete="CASCADE"), nullable=True
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    message: Mapped[str] = mapped_column(String(240), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False,
    )
