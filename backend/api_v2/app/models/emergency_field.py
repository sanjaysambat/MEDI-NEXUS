"""MediNexus AI API v2 - Paramedic Field Triage, Emergency Assessment & Hospital Handover Models.

Implements persistent relational models for:
- EmergencyFieldAssessment: Pre-hospital patient assessment, ABCDE/AVPU primary survey,
  ESI classification, clinical interventions, break-glass context, and submission lifecycle.
- EmergencyTriageRecord: Immutable versioned triage & reassessment snapshots preserving full history.
- EmergencyHospitalHandover: SBAR pre-hospital handover workflow with hospital acknowledgement/rejection.
- EmergencyHandoverEvent: Immutable audit timeline of every SBAR handover status transition.
"""

from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin


def _now_utc() -> datetime:
    """Return naive UTC timestamp matching PostgreSQL DateTime columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class EmergencyFieldAssessment(Base, IdMixin, TimestampMixin):
    """Persistent pre-hospital field emergency assessment & triage record."""

    __tablename__ = "emergency_field_assessments"
    __table_args__ = (
        CheckConstraint("esi_level >= 1 AND esi_level <= 5", name="ck_emergency_assessment_esi_range"),
        CheckConstraint("status IN ('DRAFT', 'SUBMITTED')", name="ck_emergency_assessment_status"),
        Index("ix_emergency_assessments_patient_created", "patient_id", "created_at"),
        Index("ix_emergency_assessments_hospital_status", "destination_hospital_id", "status"),
    )

    incident_reference: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("patient_profiles.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    unidentified_patient_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    break_glass_grant_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("emergency_access_grants.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    destination_hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    ambulance_service_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("ambulance_services.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    submitted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(String(20), default="DRAFT", index=True, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    incident_location: Mapped[str | None] = mapped_column(String(300), nullable=True)
    presenting_complaint: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Primary Survey (ABCDE & AVPU) + ESI Triage
    airway_status: Mapped[str] = mapped_column(String(40), default="PATENT", nullable=False)
    breathing_status: Mapped[str] = mapped_column(String(40), default="NORMAL", nullable=False)
    circulation_status: Mapped[str] = mapped_column(String(40), default="NORMAL_PULSE", nullable=False)
    consciousness_avpu: Mapped[str] = mapped_column(String(40), default="ALERT", nullable=False)
    bleeding_trauma: Mapped[str] = mapped_column(String(40), default="NONE", nullable=False)
    gcs_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pain_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    esi_level: Mapped[int] = mapped_column(Integer, default=3, index=True, nullable=False)
    triage_rationale: Mapped[str | None] = mapped_column(Text, nullable=True)

    allergies_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    relevant_history_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    interventions_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    clinical_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    latest_triage_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    latest_triage_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Linked finalized clinical record in EHR (created ONLY after submission)
    medical_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("medical_records.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )

    triage_records: Mapped[list["EmergencyTriageRecord"]] = relationship(
        "EmergencyTriageRecord",
        back_populates="field_assessment",
        cascade="all, delete-orphan",
        order_by="EmergencyTriageRecord.revision_number.asc()",
        lazy="selectin",
    )
    handovers: Mapped[list["EmergencyHospitalHandover"]] = relationship(
        "EmergencyHospitalHandover",
        back_populates="field_assessment",
        cascade="all, delete-orphan",
        order_by="EmergencyHospitalHandover.created_at.desc()",
        lazy="selectin",
    )


class EmergencyTriageRecord(Base, IdMixin, TimestampMixin):
    """Immutable triage classification and reassessment history entry."""

    __tablename__ = "emergency_triage_assessments"
    __table_args__ = (
        CheckConstraint("esi_level >= 1 AND esi_level <= 5", name="ck_emergency_triage_esi_range"),
        UniqueConstraint("field_assessment_id", "revision_number", name="uq_field_assessment_triage_revision"),
        Index("ix_emergency_triage_assessment_time", "field_assessment_id", "assessed_at"),
    )

    field_assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("emergency_field_assessments.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    revision_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    esi_level: Mapped[int] = mapped_column(Integer, nullable=False)
    airway_status: Mapped[str] = mapped_column(String(40), nullable=False)
    breathing_status: Mapped[str] = mapped_column(String(40), nullable=False)
    circulation_status: Mapped[str] = mapped_column(String(40), nullable=False)
    consciousness_avpu: Mapped[str] = mapped_column(String(40), nullable=False)
    bleeding_trauma: Mapped[str] = mapped_column(String(40), nullable=False)
    gcs_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pain_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    triage_rationale: Mapped[str] = mapped_column(Text, nullable=False)
    is_reassessment: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    vital_observation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("patient_vitals.id", ondelete="SET NULL"),
        nullable=True,
    )
    assessed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    assessed_at: Mapped[datetime] = mapped_column(DateTime, default=_now_utc, nullable=False)

    field_assessment: Mapped[EmergencyFieldAssessment] = relationship(
        "EmergencyFieldAssessment",
        back_populates="triage_records",
    )


class EmergencyHospitalHandover(Base, IdMixin, TimestampMixin):
    """Persistent SBAR hospital handover record and internal ED acknowledgement state."""

    __tablename__ = "emergency_hospital_handovers"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'ACKNOWLEDGED', 'REJECTED')",
            name="ck_emergency_handover_status",
        ),
        CheckConstraint("esi_level_at_handover >= 1 AND esi_level_at_handover <= 5", name="ck_handover_esi_range"),
        Index("ix_emergency_handovers_hospital_status", "receiving_hospital_id", "status"),
        Index("ix_emergency_handovers_patient_status", "patient_id", "status"),
    )

    handover_reference: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    field_assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("emergency_field_assessments.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("patient_profiles.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    receiving_hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(20), default="DRAFT", index=True, nullable=False)
    esi_level_at_handover: Mapped[int] = mapped_column(Integer, default=3, nullable=False)

    # SBAR Structured Clinical Payload
    situation: Mapped[str] = mapped_column(Text, nullable=False)
    background: Mapped[str] = mapped_column(Text, nullable=False)
    assessment: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    receiving_clinician_name: Mapped[str | None] = mapped_column(String(150), nullable=True)

    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    submitted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    acknowledged_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    acknowledgement_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    rejected_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    rejected_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    medical_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("medical_records.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )

    field_assessment: Mapped[EmergencyFieldAssessment] = relationship(
        "EmergencyFieldAssessment",
        back_populates="handovers",
    )
    events: Mapped[list["EmergencyHandoverEvent"]] = relationship(
        "EmergencyHandoverEvent",
        back_populates="handover",
        cascade="all, delete-orphan",
        order_by="EmergencyHandoverEvent.occurred_at.asc()",
        lazy="selectin",
    )


class EmergencyHandoverEvent(Base, IdMixin, TimestampMixin):
    """Immutable audit timeline event for SBAR hospital handover status transitions."""

    __tablename__ = "emergency_handover_events"

    handover_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("emergency_hospital_handovers.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=_now_utc, nullable=False)

    handover: Mapped[EmergencyHospitalHandover] = relationship(
        "EmergencyHospitalHandover",
        back_populates="events",
    )
