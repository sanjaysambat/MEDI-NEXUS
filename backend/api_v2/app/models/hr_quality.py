"""MediNexus AI API v2 - Enterprise HR, Employee Self-Service & Clinical Quality Models."""

from datetime import datetime
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class HrStaffMember(Base, IdMixin, TimestampMixin):
    """Persisted HR workforce directory & credentialing record."""

    __tablename__ = "hr_staff_records"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    employee_code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    role_title: Mapped[str] = mapped_column(String(120), nullable=False)
    department: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    employment_status: Mapped[str] = mapped_column(
        String(32), default="ACTIVE", index=True, nullable=False
    )
    license_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    license_expiry: Mapped[str | None] = mapped_column(String(32), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), default="PENDING", index=True, nullable=False
    )


class EmployeeHrRequest(Base, IdMixin, TimestampMixin):
    """Self-owned employee HR request (strict user_id ownership)."""

    __tablename__ = "employee_hr_requests"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    request_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="OPEN", index=True, nullable=False)
    priority: Mapped[str] = mapped_column(String(24), default="NORMAL", nullable=False)
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ClinicalQualityAudit(Base, IdMixin, TimestampMixin):
    """Persisted clinical quality audit record."""

    __tablename__ = "clinical_quality_audits"

    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    department: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    auditor_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    auditor_name: Mapped[str] = mapped_column(String(200), nullable=False)
    audit_date: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="OPEN", index=True, nullable=False)
    findings_summary: Mapped[str] = mapped_column(Text, nullable=False)
    corrective_action_required: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )


class QualityCorrectiveAction(Base, IdMixin, TimestampMixin):
    """Persisted CAPA corrective & preventive action item."""

    __tablename__ = "quality_corrective_actions"

    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    audit_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("clinical_quality_audits.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    owner_name: Mapped[str] = mapped_column(String(160), nullable=False)
    due_date: Mapped[str] = mapped_column(String(32), nullable=False)
    priority: Mapped[str] = mapped_column(String(24), default="MEDIUM", index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="OPEN", index=True, nullable=False)
    closure_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )


class QualityIndicatorRecord(Base, IdMixin, TimestampMixin):
    """Persisted hospital quality benchmark indicator."""

    __tablename__ = "quality_indicators"

    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    current_value: Mapped[str | None] = mapped_column(String(120), nullable=True)
    benchmark_target: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="MONITORED", index=True, nullable=False)
    is_measured: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
