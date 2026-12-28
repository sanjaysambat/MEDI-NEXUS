"""MediNexus AI API v2 - Billing & Revenue Cycle Management (RCM) Schemas."""

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
import uuid

from pydantic import BaseModel, ConfigDict, Field


class ChargeCategory(str, Enum):
    CONSULTATION = "CONSULTATION"
    PROCEDURE = "PROCEDURE"
    LABORATORY = "LABORATORY"
    PHARMACY = "PHARMACY"
    INPATIENT = "INPATIENT"
    OTHER = "OTHER"


class SourceEntityType(str, Enum):
    APPOINTMENT = "appointment"
    LAB_ORDER = "lab_order"
    PRESCRIPTION = "prescription"
    INPATIENT_ADMISSION = "inpatient_admission"
    HOSPITAL_SERVICE = "hospital_service"
    MANUAL = "manual"


class InvoiceStatus(str, Enum):
    DRAFT = "DRAFT"
    ISSUED = "ISSUED"
    PARTIALLY_PAID = "PARTIALLY_PAID"
    PAID = "PAID"
    VOIDED = "VOIDED"
    REFUNDED = "REFUNDED"


class BillingTransactionType(str, Enum):
    PAYMENT = "PAYMENT"
    CREDIT_NOTE = "CREDIT_NOTE"
    REFUND = "REFUND"
    ADJUSTMENT = "ADJUSTMENT"


class PaymentMethod(str, Enum):
    CASH = "CASH"
    CARD = "CARD"
    UPI = "UPI"
    BANK_TRANSFER = "BANK_TRANSFER"
    INSURANCE = "INSURANCE"
    OTHER = "OTHER"


class InvoiceChargeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    charge_category: ChargeCategory
    source_entity_type: SourceEntityType | None = None
    source_entity_id: uuid.UUID | None = None
    billing_code: str | None = Field(default=None, max_length=64)
    description: str = Field(..., min_length=2, max_length=300)
    quantity: Decimal = Field(default=Decimal("1.00"), gt=Decimal("0.00"))
    unit_price: Decimal = Field(..., ge=Decimal("0.00"))


class InvoiceCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    appointment_id: uuid.UUID | None = None
    admission_id: uuid.UUID | None = None
    insurance_policy_id: uuid.UUID | None = None
    insurance_claim_id: uuid.UUID | None = None
    preauthorization_id: uuid.UUID | None = None
    currency: str = Field(default="INR", min_length=3, max_length=8)
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    due_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)
    issue_immediately: bool = False
    charges: list[InvoiceChargeIn] = Field(default_factory=list)


class BillingPaymentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Decimal = Field(..., gt=Decimal("0.00"))
    payment_method: PaymentMethod = PaymentMethod.CARD
    reference_number: str | None = Field(default=None, max_length=100)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)
    notes: str | None = Field(default=None, max_length=1000)
    expected_version: int | None = Field(default=None, ge=1)


class BillingAdjustmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transaction_type: BillingTransactionType
    amount: Decimal = Field(..., gt=Decimal("0.00"))
    reason: str = Field(..., min_length=5, max_length=1000)
    reference_number: str | None = Field(default=None, max_length=100)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)
    expected_version: int | None = Field(default=None, ge=1)


class InvoiceLineItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    invoice_id: uuid.UUID
    charge_category: str
    source_entity_type: str | None = None
    source_entity_id: uuid.UUID | None = None
    billing_code: str | None = None
    description: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal
    created_at: datetime


class BillingTransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    invoice_id: uuid.UUID
    transaction_type: str
    amount: Decimal
    currency: str
    payment_method: str | None = None
    reference_number: str | None = None
    idempotency_key: str | None = None
    reason: str | None = None
    authorized_by_user_id: uuid.UUID
    previous_balance: Decimal
    new_balance: Decimal
    created_at: datetime


class PatientInvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    invoice_number: str
    patient_id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    appointment_id: uuid.UUID | None = None
    admission_id: uuid.UUID | None = None
    insurance_policy_id: uuid.UUID | None = None
    insurance_claim_id: uuid.UUID | None = None
    preauthorization_id: uuid.UUID | None = None
    currency: str
    status: str
    subtotal_amount: Decimal
    tax_amount: Decimal
    adjustment_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    balance_due: Decimal
    due_date: date | None = None
    issued_at: datetime | None = None
    notes: str | None = None
    created_by_user_id: uuid.UUID | None = None
    version: int
    line_items: list[InvoiceLineItemOut] = []
    transactions: list[BillingTransactionOut] = []
    created_at: datetime
    updated_at: datetime
