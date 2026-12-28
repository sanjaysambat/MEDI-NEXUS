"""MediNexus AI API v2 - Phase 19 Core Clinical HMS Database Models.

Covers:
1. Electronic Medication Administration Record (eMAR)
2. Structured Clinical Coding (ICD-10, SNOMED CT, LOINC)
3. Multidisciplinary Clinical Care Plans
4. Billing & Revenue Cycle Management (RCM)
5. Laboratory Critical Value Thresholds & Escalation Workflows
"""

from datetime import date, datetime
from decimal import Decimal
import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin, utcnow


# ---------------------------------------------------------------------------
# 1. Electronic Medication Administration Record (eMAR)
# ---------------------------------------------------------------------------


class EmarAdministration(Base, IdMixin, TimestampMixin):
    """Scheduled or recorded medication administration event linked to a prescription."""

    __tablename__ = "emar_administrations"
    __table_args__ = (
        UniqueConstraint(
            "prescription_id",
            "medicine_id",
            "scheduled_for",
            name="uq_emar_rx_med_slot",
        ),
        Index("ix_emar_patient_status_sched", "patient_id", "status", "scheduled_for"),
        Index("ix_emar_hospital_sched", "hospital_id", "scheduled_for"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    prescription_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("prescriptions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    prescription_item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("prescription_items.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    medicine_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("medicines.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    admission_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("inpatient_admissions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    medical_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("medical_records.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    dose: Mapped[str] = mapped_column(String(100), nullable=False)
    route: Mapped[str] = mapped_column(String(50), nullable=False)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    administered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), default="SCHEDULED", nullable=False, index=True
    )
    safety_check_status: Mapped[str] = mapped_column(
        String(32), default="PENDING", nullable=False
    )
    safety_warnings: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    allergy_override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    clinical_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    hold_or_refusal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(
        String(128), unique=True, nullable=True
    )
    scheduled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    administered_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


# ---------------------------------------------------------------------------
# 2. Structured Clinical Coding (ICD-10, SNOMED CT, LOINC)
# ---------------------------------------------------------------------------


class TerminologyCodeSystem(Base, IdMixin, TimestampMixin):
    """Registered terminology code system reference and licensing metadata."""

    __tablename__ = "terminology_code_systems"

    system_key: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, index=True
    )
    system_uri: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    publisher: Mapped[str] = mapped_column(String(150), nullable=False)
    license_required: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    dataset_status: Mapped[str] = mapped_column(
        String(48), default="LICENSED_DATASET_REQUIRED", nullable=False
    )
    license_notice: Mapped[str] = mapped_column(Text, nullable=False)


class TerminologyConcept(Base, IdMixin, TimestampMixin):
    """Imported/validated terminology concept entry (never fabricated or hardcoded)."""

    __tablename__ = "terminology_concepts"
    __table_args__ = (
        UniqueConstraint(
            "system_key",
            "code",
            "version",
            name="uq_terminology_system_code_version",
        ),
        Index("ix_terminology_concept_lookup", "system_key", "code"),
    )

    code_system_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("terminology_code_systems.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    system_key: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    display: Mapped[str] = mapped_column(String(300), nullable=False)
    concept_domain: Mapped[str] = mapped_column(
        String(40), nullable=False, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    source_reference: Mapped[str] = mapped_column(String(255), nullable=False)


class ClinicalCodeLink(Base, IdMixin, TimestampMixin):
    """Version-aware linkage between a clinical record entity and a structured code."""

    __tablename__ = "clinical_code_links"
    __table_args__ = (
        UniqueConstraint(
            "entity_type",
            "entity_id",
            "system_key",
            "code",
            name="uq_clinical_code_entity_code",
        ),
        Index("ix_clinical_code_entity", "entity_type", "entity_id"),
    )

    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    system_key: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    system_uri: Mapped[str] = mapped_column(String(255), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    code_version: Mapped[str] = mapped_column(String(64), nullable=False)
    display: Mapped[str] = mapped_column(String(300), nullable=False)
    concept_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("terminology_concepts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    verification_status: Mapped[str] = mapped_column(
        String(40), default="FORMAT_VALIDATED_UNLICENSED", nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )


# ---------------------------------------------------------------------------
# 3. Multidisciplinary Clinical Care Plans
# ---------------------------------------------------------------------------


class ClinicalCarePlan(Base, IdMixin, TimestampMixin):
    """Structured longitudinal multidisciplinary patient care plan."""

    __tablename__ = "clinical_care_plans"
    __table_args__ = (
        Index("ix_care_plan_patient_status", "patient_id", "status"),
        Index("ix_care_plan_hospital_status", "hospital_id", "status"),
    )

    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    lead_doctor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("doctor_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    admission_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("inpatient_admissions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    clinical_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    primary_diagnosis_code: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(24), default="ACTIVE", nullable=False, index=True
    )
    priority: Mapped[str] = mapped_column(
        String(20), default="ROUTINE", nullable=False
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    review_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    outcome_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    care_team_user_ids: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    closed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    items: Mapped[list["CarePlanItem"]] = relationship(
        "CarePlanItem",
        back_populates="care_plan",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class CarePlanItem(Base, IdMixin, TimestampMixin):
    """Individual clinical goal or multidisciplinary intervention within a Care Plan."""

    __tablename__ = "care_plan_items"

    care_plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("clinical_care_plans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_type: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    responsible_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    responsible_role: Mapped[str | None] = mapped_column(String(40), nullable=True)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), default="PLANNED", nullable=False, index=True
    )
    outcome_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    care_plan: Mapped[ClinicalCarePlan] = relationship(
        ClinicalCarePlan, back_populates="items"
    )


# ---------------------------------------------------------------------------
# 4. Billing & Revenue Cycle Management (RCM)
# ---------------------------------------------------------------------------


class PatientInvoice(Base, IdMixin, TimestampMixin):
    """Patient encounter / hospital billing invoice with Decimal precision."""

    __tablename__ = "patient_invoices"
    __table_args__ = (
        CheckConstraint("subtotal_amount >= 0", name="ck_invoice_subtotal_nonneg"),
        CheckConstraint("tax_amount >= 0", name="ck_invoice_tax_nonneg"),
        CheckConstraint("total_amount >= 0", name="ck_invoice_total_nonneg"),
        CheckConstraint("paid_amount >= 0", name="ck_invoice_paid_nonneg"),
        CheckConstraint("balance_due >= 0", name="ck_invoice_balance_nonneg"),
        Index("ix_invoice_patient_status", "patient_id", "status"),
        Index("ix_invoice_hospital_status", "hospital_id", "status"),
    )

    invoice_number: Mapped[str] = mapped_column(
        String(40), unique=True, nullable=False, index=True
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    appointment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("appointments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    admission_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("inpatient_admissions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    insurance_policy_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("insurance_policies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    insurance_claim_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("insurance_claims.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    preauthorization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("insurance_pre_authorizations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), default="DRAFT", nullable=False, index=True
    )
    subtotal_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    adjustment_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    paid_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    balance_due: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    line_items: Mapped[list["InvoiceLineItem"]] = relationship(
        "InvoiceLineItem",
        back_populates="invoice",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    transactions: Mapped[list["BillingTransaction"]] = relationship(
        "BillingTransaction",
        back_populates="invoice",
        lazy="selectin",
    )


class InvoiceLineItem(Base, IdMixin, TimestampMixin):
    """Itemized clinical/service charge belonging to a PatientInvoice."""

    __tablename__ = "invoice_line_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_invoice_line_qty_pos"),
        CheckConstraint("unit_price >= 0", name="ck_invoice_line_unit_price_nonneg"),
        CheckConstraint("line_total >= 0", name="ck_invoice_line_total_nonneg"),
        UniqueConstraint(
            "source_entity_type",
            "source_entity_id",
            "charge_category",
            name="uq_invoice_line_source_charge",
        ),
    )

    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patient_invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    charge_category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    source_entity_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source_entity_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, nullable=True, index=True
    )
    billing_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("1.00"), nullable=False
    )
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    invoice: Mapped[PatientInvoice] = relationship(
        PatientInvoice, back_populates="line_items"
    )


class BillingTransaction(Base, IdMixin):
    """Append-only immutable financial ledger entry for invoice payments, refunds, and credits."""

    __tablename__ = "billing_transactions"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_billing_txn_amount_pos"),
        Index("ix_billing_txn_invoice_created", "invoice_id", "created_at"),
    )

    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patient_invoices.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    transaction_type: Mapped[str] = mapped_column(
        String(24), nullable=False, index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    payment_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reference_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(
        String(128), unique=True, nullable=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    authorized_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    previous_balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    new_balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False
    )

    invoice: Mapped[PatientInvoice] = relationship(
        PatientInvoice, back_populates="transactions"
    )


# ---------------------------------------------------------------------------
# 5. Laboratory Critical Value Thresholds & Escalation Workflows
# ---------------------------------------------------------------------------


class LabCriticalThreshold(Base, IdMixin, TimestampMixin):
    """Clinically validated critical panic threshold definition for lab parameters."""

    __tablename__ = "lab_critical_thresholds"

    lab_test_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("lab_tests.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    test_code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    parameter_name: Mapped[str] = mapped_column(
        String(150), nullable=False, index=True
    )
    unit: Mapped[str] = mapped_column(String(40), nullable=False)
    critical_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    critical_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    critical_qualitative_values: Mapped[list[str] | None] = mapped_column(
        JSON, nullable=True
    )
    reference_standard: Mapped[str] = mapped_column(String(200), nullable=False)
    escalation_sla_minutes: Mapped[int] = mapped_column(
        Integer, default=15, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, index=True
    )
    validated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    validated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class LabCriticalAlert(Base, IdMixin, TimestampMixin):
    """Auditable critical laboratory result escalation and acknowledgement record."""

    __tablename__ = "lab_critical_alerts"
    __table_args__ = (
        Index("ix_lab_crit_status_detected", "status", "detected_at"),
        Index("ix_lab_crit_doctor_status", "responsible_doctor_id", "status"),
    )

    lab_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("lab_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    lab_result_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("lab_results.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    threshold_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("lab_critical_thresholds.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    responsible_doctor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("doctor_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    clinical_alert_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("analytics_alerts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    parameter_name: Mapped[str] = mapped_column(String(150), nullable=False)
    observed_value: Mapped[str] = mapped_column(String(120), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    trigger_direction: Mapped[str] = mapped_column(String(24), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="CRITICAL", nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), default="OPEN", nullable=False, index=True
    )
    escalation_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    notification_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notification_delivery_status: Mapped[str] = mapped_column(
        String(32), default="PENDING", nullable=False
    )
    last_notification_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, nullable=False, index=True
    )
    notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    acknowledged_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    acknowledgement_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolution_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    escalation_history: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
