"""MediNexus AI API v2 - Central Procurement & Inventory Integration Schemas."""

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
import uuid

from pydantic import BaseModel, ConfigDict, Field


class ProcurementItemType(str, Enum):
    MEDICINE = "MEDICINE"
    CONSUMABLE = "CONSUMABLE"
    EQUIPMENT = "EQUIPMENT"


class VendorCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_id: uuid.UUID | None = None
    vendor_code: str = Field(..., min_length=2, max_length=40)
    name: str = Field(..., min_length=2, max_length=200)
    contact_email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    tax_id: str | None = Field(default=None, max_length=64)


class VendorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    vendor_code: str
    name: str
    contact_email: str | None = None
    phone: str | None = None
    tax_id: str | None = None
    status: str
    created_at: datetime


class RequisitionLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_name: str = Field(..., min_length=2, max_length=200)
    item_type: ProcurementItemType = ProcurementItemType.CONSUMABLE
    medicine_id: uuid.UUID | None = None
    quantity: int = Field(..., ge=1, le=1_000_000)
    estimated_unit_cost: Decimal = Field(..., ge=Decimal("0.00"))


class RequisitionCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_id: uuid.UUID | None = None
    department_name: str = Field(..., min_length=2, max_length=120)
    items: list[RequisitionLineIn] = Field(..., min_length=1)


class RequisitionRejectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=5, max_length=1000)


class PurchaseRequisitionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID
    requisition_number: str
    department_name: str
    requested_by_user_id: uuid.UUID
    status: str
    items_json: list[dict]
    estimated_total: Decimal
    approved_by_user_id: uuid.UUID | None = None
    approved_at: datetime | None = None
    rejection_reason: str | None = None
    version: int
    created_at: datetime


class PurchaseOrderLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_name: str = Field(..., min_length=2, max_length=200)
    item_type: ProcurementItemType = ProcurementItemType.CONSUMABLE
    medicine_id: uuid.UUID | None = None
    ordered_qty: int = Field(..., ge=1, le=1_000_000)
    unit_price: Decimal = Field(..., ge=Decimal("0.00"))


class PurchaseOrderCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_id: uuid.UUID | None = None
    requisition_id: uuid.UUID | None = None
    vendor_id: uuid.UUID
    currency: str = Field(default="INR", min_length=3, max_length=8)
    items: list[PurchaseOrderLineIn] = Field(..., min_length=1)


class PurchaseOrderLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    purchase_order_id: uuid.UUID
    item_name: str
    item_type: str
    medicine_id: uuid.UUID | None = None
    ordered_qty: int
    received_qty: int
    returned_qty: int
    unit_price: Decimal


class PurchaseOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID
    requisition_id: uuid.UUID | None = None
    vendor_id: uuid.UUID
    po_number: str
    currency: str
    status: str
    total_amount: Decimal
    issued_at: datetime
    version: int
    line_items: list[PurchaseOrderLineOut] = []


class GrnLineReceiveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    po_item_id: uuid.UUID
    received_qty: int = Field(..., ge=0, le=1_000_000)
    damaged_or_short_qty: int = Field(default=0, ge=0, le=1_000_000)
    batch_number: str | None = Field(default=None, max_length=120)
    expiry_date: date | None = None


class GrnCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pharmacy_id: uuid.UUID | None = None
    discrepancy_notes: str | None = Field(default=None, max_length=2000)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)
    items: list[GrnLineReceiveIn] = Field(..., min_length=1)


class GoodsReceivedNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID
    purchase_order_id: uuid.UUID
    pharmacy_id: uuid.UUID | None = None
    grn_number: str
    delivery_status: str
    discrepancy_notes: str | None = None
    received_items: list[dict]
    received_at: datetime


class PurchaseReturnLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    po_item_id: uuid.UUID
    return_qty: int = Field(..., ge=1, le=1_000_000)


class PurchaseReturnCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_order_id: uuid.UUID
    grn_id: uuid.UUID | None = None
    reason: str = Field(..., min_length=5, max_length=2000)
    items: list[PurchaseReturnLineIn] = Field(..., min_length=1)


class PurchaseReturnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID
    purchase_order_id: uuid.UUID
    grn_id: uuid.UUID | None = None
    vendor_id: uuid.UUID
    return_number: str
    reason: str
    returned_items: list[dict]
    credit_expected_amount: Decimal
    status: str
    created_at: datetime


class HospitalStoreStockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID
    item_name: str
    item_type: str
    quantity_on_hand: int
    last_unit_cost: Decimal
    updated_at: datetime
