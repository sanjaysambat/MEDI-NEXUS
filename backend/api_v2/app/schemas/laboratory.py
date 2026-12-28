"""MediNexus AI API v2 - Laboratory and Lab Test Catalogue Schemas.

Strict Pydantic v2 schemas for laboratory directory search and test formulary.
"""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field


class LaboratoryBase(BaseModel):
    """Shared attributes for registered diagnostic laboratories."""

    name: str = Field(min_length=2, max_length=200, description="Official licensed diagnostic laboratory name")
    registration_number: str | None = Field(default=None, max_length=100, description="Laboratory accreditation license")
    address: str | None = Field(default=None, description="Physical street address")
    city: str | None = Field(default=None, max_length=120, description="City location")
    state: str | None = Field(default=None, max_length=120, description="State / Province")
    phone: str | None = Field(default=None, max_length=32, description="Contact telephone number")
    email: str | None = Field(default=None, max_length=255, description="Contact email address")


class LaboratoryIn(LaboratoryBase):
    """Payload for registering a diagnostic laboratory facility."""

    model_config = ConfigDict(extra="forbid")


class LabTestBase(BaseModel):
    """Shared attributes for diagnostic laboratory tests."""

    name: str = Field(min_length=2, max_length=200, description="Standard diagnostic test or panel name")
    code: str | None = Field(default=None, max_length=40, description="Diagnostic billing or standard test code")
    description: str | None = Field(default=None, description="Test indications, clinical preparation notes")
    price: float | None = Field(default=None, ge=0.0, description="Standard test fee")


class LabTestIn(LabTestBase):
    """Payload for creating a new test entry in a laboratory formulary."""

    model_config = ConfigDict(extra="forbid")


class LabTestOut(LabTestBase):
    """Output representation of a laboratory diagnostic test."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    laboratory_id: uuid.UUID | None = None
    created_at: datetime | None = None


class LaboratoryOut(LaboratoryBase):
    """Output representation of a diagnostic laboratory."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    verification_status: str = "PENDING"
    created_at: datetime | None = None


class LaboratoryDetailOut(LaboratoryOut):
    """Detailed laboratory profile including available diagnostic test catalogue."""

    tests: list[LabTestOut] = []
