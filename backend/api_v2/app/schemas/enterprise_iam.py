"""MediNexus AI API v2 - Enterprise IAM, HR, Employee Self-Service & Quality Schemas."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from pydantic.alias_generators import to_camel

from app.core.security import validate_password_strength
from app.models.user import Role


class CamelModel(BaseModel):
    """Base schema serializing camelCase JSON while accepting snake_case/camelCase input."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class StrictCamelInput(CamelModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )


class PaginationEnvelopeMeta(CamelModel):
    page: int
    limit: int
    total: int


# ---------------------------------------------------------------------------
# HR Admin Schemas
# ---------------------------------------------------------------------------


class HrStaffCreate(StrictCamelInput):
    employee_code: str = Field(min_length=2, max_length=40)
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=32)
    role_title: str = Field(min_length=2, max_length=120)
    department: str = Field(min_length=2, max_length=120)
    employment_status: Literal["ACTIVE", "ON_LEAVE", "INACTIVE"] = "ACTIVE"
    license_number: str | None = Field(default=None, max_length=100)
    license_expiry: str | None = Field(default=None, max_length=32)
    verification_status: Literal["VERIFIED", "PENDING", "EXPIRED"] = "PENDING"
    user_id: uuid.UUID | None = None
    hospital_id: uuid.UUID | None = None


class HrStaffUpdate(StrictCamelInput):
    user_id: uuid.UUID | None = None
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    role_title: str | None = Field(default=None, min_length=2, max_length=120)
    department: str | None = Field(default=None, min_length=2, max_length=120)
    employment_status: Literal["ACTIVE", "ON_LEAVE", "INACTIVE"] | None = None
    license_number: str | None = Field(default=None, max_length=100)
    license_expiry: str | None = Field(default=None, max_length=32)
    verification_status: Literal["VERIFIED", "PENDING", "EXPIRED"] | None = None


class HrStaffOut(CamelModel):
    id: uuid.UUID
    user_id: uuid.UUID | None = None
    hospital_id: uuid.UUID | None = None
    employee_code: str
    full_name: str
    email: str
    phone: str | None = None
    role_title: str
    department: str
    employment_status: str
    license_number: str | None = None
    license_expiry: str | None = None
    verification_status: str
    created_at: datetime
    updated_at: datetime


class HrStaffListResponse(CamelModel):
    success: bool = True
    items: list[HrStaffOut]
    meta: PaginationEnvelopeMeta


# ---------------------------------------------------------------------------
# Employee Self-Service Schemas (ID-less user-scoped)
# ---------------------------------------------------------------------------


class EmployeeSelfProfileOut(CamelModel):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None = None
    role: str
    is_active: bool
    email_verified: bool
    department: str | None = None
    role_title: str | None = None
    employee_code: str | None = None


class EmployeeSelfProfileUpdate(StrictCamelInput):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=32)


class EmployeeHrRequestCreate(StrictCamelInput):
    request_type: Literal["PROFILE_CORRECTION", "CREDENTIAL_UPDATE", "SHIFT_INQUIRY", "HR_SUPPORT", "LEAVE_INQUIRY"]
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=2000)
    priority: Literal["LOW", "NORMAL", "HIGH"] = "NORMAL"


class EmployeeHrRequestUpdate(StrictCamelInput):
    subject: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=5, max_length=2000)
    priority: Literal["LOW", "NORMAL", "HIGH"] | None = None
    status: Literal["OPEN", "CANCELLED"] | None = None


class EmployeeHrRequestOut(CamelModel):
    id: uuid.UUID
    user_id: uuid.UUID
    request_type: str
    subject: str
    description: str
    status: str
    priority: str
    reviewer_notes: str | None = None
    created_at: datetime
    updated_at: datetime


class EmployeeHrRequestListResponse(CamelModel):
    success: bool = True
    items: list[EmployeeHrRequestOut]
    meta: PaginationEnvelopeMeta


# ---------------------------------------------------------------------------
# Clinical Quality & CAPA Schemas
# ---------------------------------------------------------------------------


class QualityAuditCreate(StrictCamelInput):
    title: str = Field(min_length=3, max_length=200)
    category: str = Field(min_length=2, max_length=80)
    department: str = Field(min_length=2, max_length=120)
    auditor_name: str | None = Field(default=None, min_length=2, max_length=200)
    audit_date: str = Field(min_length=4, max_length=32)
    status: Literal["OPEN", "IN_PROGRESS", "PENDING_REVIEW", "COMPLETED"] = "OPEN"
    findings_summary: str = Field(min_length=5, max_length=4000)
    corrective_action_required: bool = False
    hospital_id: uuid.UUID | None = None


class QualityAuditUpdate(StrictCamelInput):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    department: str | None = Field(default=None, min_length=2, max_length=120)
    audit_date: str | None = Field(default=None, min_length=4, max_length=32)
    status: Literal["OPEN", "IN_PROGRESS", "PENDING_REVIEW", "COMPLETED"] | None = None
    findings_summary: str | None = Field(default=None, min_length=5, max_length=4000)
    corrective_action_required: bool | None = None


class QualityAuditOut(CamelModel):
    id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    title: str
    category: str
    department: str
    auditor_user_id: uuid.UUID
    auditor_name: str
    audit_date: str
    status: str
    findings_summary: str
    corrective_action_required: bool
    created_at: datetime
    updated_at: datetime


class QualityAuditListResponse(CamelModel):
    success: bool = True
    items: list[QualityAuditOut]
    meta: PaginationEnvelopeMeta


class QualityCapaCreate(StrictCamelInput):
    hospital_id: uuid.UUID | None = None
    audit_id: uuid.UUID | None = None
    title: str = Field(min_length=3, max_length=200)
    owner_name: str = Field(min_length=2, max_length=160)
    due_date: str = Field(min_length=4, max_length=32)
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
    status: Literal["OPEN", "IN_PROGRESS", "VERIFIED_CLOSED"] = "OPEN"
    closure_notes: str | None = Field(default=None, max_length=2000)


class QualityCapaUpdate(StrictCamelInput):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    owner_name: str | None = Field(default=None, min_length=2, max_length=160)
    due_date: str | None = Field(default=None, min_length=4, max_length=32)
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = None
    status: Literal["OPEN", "IN_PROGRESS", "VERIFIED_CLOSED"] | None = None
    closure_notes: str | None = Field(default=None, max_length=2000)


class QualityCapaOut(CamelModel):
    id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    audit_id: uuid.UUID | None = None
    title: str
    owner_name: str
    due_date: str
    priority: str
    status: str
    closure_notes: str | None = None
    created_by_user_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class QualityCapaListResponse(CamelModel):
    success: bool = True
    items: list[QualityCapaOut]
    meta: PaginationEnvelopeMeta


class QualityIndicatorCreate(StrictCamelInput):
    hospital_id: uuid.UUID | None = None
    name: str = Field(min_length=3, max_length=200)
    category: str = Field(min_length=2, max_length=80)
    current_value: str | None = Field(default=None, max_length=120)
    benchmark_target: str = Field(min_length=1, max_length=120)
    status: Literal["MONITORED", "MEETING_TARGET", "REQUIRES_REVIEW"] = "MONITORED"
    is_measured: bool = True
    notes: str | None = Field(default=None, max_length=2000)


class QualityIndicatorUpdate(StrictCamelInput):
    name: str | None = Field(default=None, min_length=3, max_length=200)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    current_value: str | None = Field(default=None, max_length=120)
    benchmark_target: str | None = Field(default=None, min_length=1, max_length=120)
    status: Literal["MONITORED", "MEETING_TARGET", "REQUIRES_REVIEW"] | None = None
    is_measured: bool | None = None
    notes: str | None = Field(default=None, max_length=2000)


class QualityIndicatorOut(CamelModel):
    id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    name: str
    category: str
    current_value: str | None = None
    benchmark_target: str
    status: str
    is_measured: bool
    notes: str | None = None
    created_by_user_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class QualityIndicatorListResponse(CamelModel):
    success: bool = True
    items: list[QualityIndicatorOut]
    meta: PaginationEnvelopeMeta


# ---------------------------------------------------------------------------
# Super Admin User & Role IAM Schemas
# ---------------------------------------------------------------------------


class AdminUserCreate(StrictCamelInput):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=32)
    role: Role
    is_active: bool = True
    email_verified: bool = True
    hospital_id: uuid.UUID | None = None
    insurance_provider_id: uuid.UUID | None = None
    pharmacy_id: uuid.UUID | None = None
    department: str | None = Field(default=None, max_length=120)
    role_title: str | None = Field(default=None, max_length=120)
    license_number: str | None = Field(default=None, max_length=100)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        return validate_password_strength(v)


class AdminUserUpdate(StrictCamelInput):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=32)
    role: Role | None = None
    is_active: bool | None = None
    email_verified: bool | None = None
    reset_lockout: bool = False
    hospital_id: uuid.UUID | None = None
    insurance_provider_id: uuid.UUID | None = None
    pharmacy_id: uuid.UUID | None = None


class FacilityAssignmentRequest(StrictCamelInput):
    hospital_id: uuid.UUID | None = None
    insurance_provider_id: uuid.UUID | None = None
    pharmacy_id: uuid.UUID | None = None
    department: str | None = Field(default=None, max_length=120)
    role_title: str | None = Field(default=None, max_length=120)
    license_number: str | None = Field(default=None, max_length=100)


class AdminUserOut(CamelModel):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None = None
    role: str
    is_active: bool
    email_verified: bool
    failed_logins: int
    locked_until: datetime | None = None
    hospital_id: uuid.UUID | None = None
    insurance_provider_id: uuid.UUID | None = None
    pharmacy_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class AdminUserListResponse(CamelModel):
    success: bool = True
    items: list[AdminUserOut]
    meta: PaginationEnvelopeMeta
