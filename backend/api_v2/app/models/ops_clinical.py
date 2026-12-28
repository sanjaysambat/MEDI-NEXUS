"""MediNexus AI API v2 - Phase 20 Hospital Operations Models (OT, OPD Queue, Procurement)."""

from datetime import date, datetime
from decimal import Decimal
import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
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
# 1. Operation Theatre (OT) Management
# ---------------------------------------------------------------------------


class OperationTheatre(Base, IdMixin, TimestampMixin):
    """Hospital operating room / theatre suite with equipment inventory."""

    __tablename__ = "operation_theatres"
    __table_args__ = (
        UniqueConstraint("hospital_id", "theatre_code", name="uq_ot_hospital_code"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    theatre_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    theatre_type: Mapped[str] = mapped_column(String(40), default="GENERAL", nullable=False)
    equipment_inventory: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="AVAILABLE", nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)


class SurgerySchedule(Base, IdMixin, TimestampMixin):
    """Scheduled surgical procedure with pre-op/post-op workflow and conflict protection."""

    __tablename__ = "surgery_schedules"
    __table_args__ = (
        CheckConstraint("scheduled_end > scheduled_start", name="ck_surgery_time_window"),
        Index("ix_surgery_ot_window", "operation_theatre_id", "scheduled_start", "scheduled_end"),
        Index("ix_surgery_surgeon_window", "lead_surgeon_id", "scheduled_start", "scheduled_end"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    operation_theatre_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("operation_theatres.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    lead_surgeon_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("doctor_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    surgical_team_user_ids: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    procedure_name: Mapped[str] = mapped_column(String(240), nullable=False)
    procedure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    priority: Mapped[str] = mapped_column(String(24), default="ELECTIVE", nullable=False)
    scheduled_start: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    actual_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    actual_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="SCHEDULED", nullable=False, index=True)
    consent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("consents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    medical_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("medical_records.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    pre_op_checklist: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    post_op_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancellation_or_reschedule_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


# ---------------------------------------------------------------------------
# 2. OPD Queue Management
# ---------------------------------------------------------------------------


class OpdQueueEntry(Base, IdMixin, TimestampMixin):
    """Outpatient Department token queue item linked to a clinical appointment."""

    __tablename__ = "opd_queue_entries"
    __table_args__ = (
        UniqueConstraint("appointment_id", name="uq_opd_queue_appointment"),
        UniqueConstraint("doctor_id", "queue_date", "token_number", name="uq_opd_doc_date_token"),
        Index("ix_opd_doctor_date_status", "doctor_id", "queue_date", "status"),
        Index("ix_opd_hospital_date_status", "hospital_id", "queue_date", "status"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    doctor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("doctor_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    appointment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("appointments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    queue_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    token_number: Mapped[int] = mapped_column(Integer, nullable=False)
    token_display: Mapped[str] = mapped_column(String(32), nullable=False)
    priority_level: Mapped[str] = mapped_column(String(24), default="ROUTINE", nullable=False, index=True)
    priority_justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority_authorized_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(24), default="WAITING", nullable=False, index=True)
    estimated_wait_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    checked_in_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    called_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    consultation_started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


# ---------------------------------------------------------------------------
# 3. Central Procurement & Hospital Stores
# ---------------------------------------------------------------------------


class ProcurementVendor(Base, IdMixin, TimestampMixin):
    """Registered hospital medical, surgical, and pharmacy supply vendor."""

    __tablename__ = "procurement_vendors"

    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    vendor_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    tax_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="ACTIVE", nullable=False, index=True)


class PurchaseRequisition(Base, IdMixin, TimestampMixin):
    """Internal hospital requisition requiring approval before PO issuance."""

    __tablename__ = "purchase_requisitions"

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    requisition_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    department_name: Mapped[str] = mapped_column(String(120), nullable=False)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(24), default="SUBMITTED", nullable=False, index=True)
    items_json: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    estimated_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class PurchaseOrder(Base, IdMixin, TimestampMixin):
    """Approved vendor purchase order tracking partial/complete delivery."""

    __tablename__ = "purchase_orders"
    __table_args__ = (
        CheckConstraint("total_amount >= 0", name="ck_po_total_nonneg"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    requisition_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("purchase_requisitions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("procurement_vendors.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    po_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="ISSUED", nullable=False, index=True)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    issued_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    issued_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    line_items: Mapped[list["PurchaseOrderLineItem"]] = relationship(
        "PurchaseOrderLineItem",
        back_populates="purchase_order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class PurchaseOrderLineItem(Base, IdMixin, TimestampMixin):
    """Individual item SKU line on a PurchaseOrder."""

    __tablename__ = "purchase_order_items"
    __table_args__ = (
        CheckConstraint("ordered_qty > 0", name="ck_po_item_ordered_pos"),
        CheckConstraint("received_qty >= 0", name="ck_po_item_received_nonneg"),
        CheckConstraint("returned_qty >= 0", name="ck_po_item_returned_nonneg"),
    )

    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_name: Mapped[str] = mapped_column(String(200), nullable=False)
    item_type: Mapped[str] = mapped_column(String(24), default="CONSUMABLE", nullable=False)
    medicine_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("medicines.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    ordered_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    received_qty: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    returned_qty: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    purchase_order: Mapped[PurchaseOrder] = relationship(PurchaseOrder, back_populates="line_items")


class GoodsReceivedNote(Base, IdMixin, TimestampMixin):
    """GRN recording partial/complete receipts, discrepancies, and stock posting."""

    __tablename__ = "goods_received_notes"

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("purchase_orders.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    pharmacy_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("pharmacies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    grn_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    delivery_status: Mapped[str] = mapped_column(String(24), nullable=False)
    discrepancy_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_items: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    received_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    received_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class PurchaseReturn(Base, IdMixin, TimestampMixin):
    """Vendor purchase return & discrepancy credit workflow."""

    __tablename__ = "purchase_returns"

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("purchase_orders.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    grn_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("goods_received_notes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("procurement_vendors.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    return_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    returned_items: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    credit_expected_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="INITIATED", nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )


class HospitalStoreStock(Base, IdMixin, TimestampMixin):
    """Central hospital store stock ledger for non-pharmacy consumables & medical equipment."""

    __tablename__ = "hospital_store_stock"
    __table_args__ = (
        UniqueConstraint("hospital_id", "item_name", name="uq_hosp_store_item"),
        CheckConstraint("quantity_on_hand >= 0", name="ck_hosp_store_qty_nonneg"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_name: Mapped[str] = mapped_column(String(200), nullable=False)
    item_type: Mapped[str] = mapped_column(String(24), default="CONSUMABLE", nullable=False)
    quantity_on_hand: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
