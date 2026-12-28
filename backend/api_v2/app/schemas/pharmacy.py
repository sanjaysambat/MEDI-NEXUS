"""MediNexus AI API v2 - Pharmacy Schemas.

Strict Pydantic v2 schemas for pharmacy registration, medicine catalogue, and stock inventory.
Supports both camelCase and snake_case client inputs.
"""

from datetime import date, datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PharmacyBase(BaseModel):
    """Shared attributes for pharmacy facilities."""

    name: str = Field(min_length=2, max_length=200, description="Official licensed pharmacy name")
    registration_number: str | None = Field(default=None, max_length=100, description="Pharmacy license number")
    address: str | None = Field(default=None, description="Physical address of pharmacy")
    city: str | None = Field(default=None, max_length=120, description="City location")
    state: str | None = Field(default=None, max_length=120, description="State / Province")
    phone: str | None = Field(default=None, max_length=32, description="Contact phone number")
    email: str | None = Field(default=None, max_length=255, description="Contact email address")


class PharmacyIn(PharmacyBase):
    """Payload for registering a pharmacy."""

    model_config = ConfigDict(extra="forbid")


class PharmacyOut(PharmacyBase):
    """Representation of a licensed pharmacy."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    verification_status: str = "PENDING"
    created_at: datetime | None = None


class MedicineBase(BaseModel):
    """Shared attributes for medicines."""

    name: str = Field(min_length=2, max_length=200, description="Official drug / medication name")
    generic_name: str | None = Field(default=None, max_length=200, description="Active chemical ingredient")
    brand_name: str | None = Field(default=None, max_length=200, description="Brand commercial name")
    manufacturer: str | None = Field(default=None, max_length=200, description="Pharmaceutical company")
    strength: str | None = Field(default=None, max_length=80, description="Dosage strength (e.g. 500mg)")
    dosage_form: str | None = Field(default=None, max_length=80, description="Tablet, Capsule, Syrup, Injection")
    description: str | None = Field(default=None, description="Clinical summary / usage notes")
    prescription_required: bool = Field(default=True, description="Whether doctor prescription is mandatory")


class MedicineIn(MedicineBase):
    """Payload for adding a medicine to formulary."""

    model_config = ConfigDict(extra="forbid")


class MedicineOut(MedicineBase):
    """Representation of a formulary medicine."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime | None = None


class PharmacyInventoryOut(BaseModel):
    """Stock level representation of a medicine at a pharmacy."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pharmacy_id: uuid.UUID
    medicine_id: uuid.UUID
    medicine_name: str | None = None
    medicine_generic_name: str | None = None
    stock_quantity: int = 0
    price: float | None = None
    batch_number: str | None = None
    expiry_date: date | None = None


class PharmacyInventoryAddIn(BaseModel):
    """Payload to add a medicine to pharmacy inventory or restock an existing SKU."""

    model_config = ConfigDict(extra="forbid")

    medicine_id: uuid.UUID
    quantity: int = Field(ge=1, le=1_000_000, description="Positive stock units to add/restock")
    price: float | None = Field(default=None, ge=0)
    batch_number: str | None = Field(default=None, max_length=120)
    expiry_date: date | None = None
    reason: str | None = Field(default="Stock replenishment", max_length=255)


class PharmacyInventoryAdjustIn(BaseModel):
    """Payload to adjust existing pharmacy inventory levels safely (preventing negative stock)."""

    model_config = ConfigDict(extra="forbid")

    quantity_delta: int | None = Field(default=None, description="Signed stock delta (+/-)")
    stock_quantity: int | None = Field(default=None, ge=0, description="Explicit non-negative target quantity")
    transaction_type: Literal[
        "RESTOCK",
        "ADJUSTMENT",
        "EXPIRY_REMOVAL",
        "DAMAGE_WRITE_OFF",
        "CORRECTION",
    ] = "ADJUSTMENT"
    price: float | None = Field(default=None, ge=0)
    batch_number: str | None = Field(default=None, max_length=120)
    expiry_date: date | None = None
    reason: str = Field(min_length=2, max_length=255)

    @model_validator(mode="after")
    def _validate_target_or_delta(self) -> "PharmacyInventoryAdjustIn":
        if self.quantity_delta is None and self.stock_quantity is None and self.price is None and self.batch_number is None and self.expiry_date is None:
            raise ValueError("Provide at least quantity_delta, stock_quantity, price, batch_number, or expiry_date")
        if self.quantity_delta is not None and self.stock_quantity is not None:
            raise ValueError("Specify either quantity_delta or stock_quantity, not both")
        if self.quantity_delta == 0:
            raise ValueError("quantity_delta must be non-zero")
        return self


class PharmacyInventoryTransactionOut(BaseModel):
    """Immutable audit ledger entry for pharmacy inventory mutations."""

    id: uuid.UUID
    pharmacy_id: uuid.UUID
    inventory_id: uuid.UUID | None = None
    medicine_id: uuid.UUID | None = None
    medicine_name: str | None = None
    transaction_type: str
    delta_quantity: int
    previous_quantity: int | None = None
    new_quantity: int | None = None
    batch_number: str | None = None
    expiry_date: str | None = None
    reason: str | None = None
    actor_user_id: uuid.UUID | None = None
    created_at: datetime


class PharmacyInventoryTransactionListResponse(BaseModel):
    """Paginated inventory transaction ledger."""

    items: list[PharmacyInventoryTransactionOut]
    total: int
