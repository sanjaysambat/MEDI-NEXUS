"""MediNexus AI API v2 - Phase 20 HR Workforce & Payroll Schemas."""

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ShiftType(str, Enum):
    MORNING = "MORNING"
    EVENING = "EVENING"
    NIGHT = "NIGHT"
    ON_CALL = "ON_CALL"


class ShiftStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class AttendanceStatus(str, Enum):
    PRESENT = "PRESENT"
    HALF_DAY = "HALF_DAY"
    REMOTE = "REMOTE"
    LATE = "LATE"
    ABSENT = "ABSENT"


class LeaveType(str, Enum):
    ANNUAL = "ANNUAL"
    SICK = "SICK"
    CASUAL = "CASUAL"
    MATERNITY = "MATERNITY"
    UNPAID = "UNPAID"


class LeaveStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class OvertimeStatus(str, Enum):
    PENDING = "PENDING"
    AUTHORIZED = "AUTHORIZED"
    REJECTED = "REJECTED"


class JobPostingStatus(str, Enum):
    OPEN = "OPEN"
    ON_HOLD = "ON_HOLD"
    CLOSED = "CLOSED"


class ApplicantStage(str, Enum):
    APPLIED = "APPLIED"
    SCREENING = "SCREENING"
    INTERVIEW = "INTERVIEW"
    OFFERED = "OFFERED"
    HIRED = "HIRED"
    REJECTED = "REJECTED"


class PayrollRunStatus(str, Enum):
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"


class ShiftRosterCreateIn(BaseModel):
    hospital_id: uuid.UUID | None = None
    staff_id: uuid.UUID
    shift_date: date
    shift_type: ShiftType
    start_time: str = Field(..., min_length=4, max_length=10, examples=["08:00"])
    end_time: str = Field(..., min_length=4, max_length=10, examples=["16:00"])
    scheduled_hours: Decimal = Field(default=Decimal("8.00"), gt=Decimal("0"), le=Decimal("24"))
    unit_or_ward: str | None = Field(default=None, max_length=120)


class ShiftRosterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    staff_id: uuid.UUID
    shift_date: date
    shift_type: str
    start_time: str
    end_time: str
    scheduled_hours: Decimal
    unit_or_ward: str | None = None
    status: str
    created_at: datetime
    updated_at: datetime


class AttendanceCreateIn(BaseModel):
    hospital_id: uuid.UUID | None = None
    staff_id: uuid.UUID | None = None
    attendance_date: date
    clock_in_at: datetime | None = None
    clock_out_at: datetime | None = None
    worked_hours: Decimal = Field(default=Decimal("8.00"), ge=Decimal("0"), le=Decimal("24"))
    status: AttendanceStatus = AttendanceStatus.PRESENT
    notes: str | None = Field(default=None, max_length=1000)


class AttendanceClockOutIn(BaseModel):
    clock_out_at: datetime | None = None
    worked_hours: Decimal = Field(..., ge=Decimal("0"), le=Decimal("24"))
    notes: str | None = Field(default=None, max_length=1000)


class AttendanceLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    staff_id: uuid.UUID
    attendance_date: date
    clock_in_at: datetime
    clock_out_at: datetime | None = None
    worked_hours: Decimal
    status: str
    notes: str | None = None
    recorded_by_user_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class LeaveRequestCreateIn(BaseModel):
    staff_id: uuid.UUID | None = None
    leave_type: LeaveType
    start_date: date
    end_date: date
    total_days: Decimal = Field(..., gt=Decimal("0"), le=Decimal("365"))
    reason: str = Field(..., min_length=3, max_length=2000)

    @field_validator("end_date")
    @classmethod
    def _validate_date_order(cls, end_d: date, info) -> date:
        start_d = info.data.get("start_date")
        if start_d and end_d < start_d:
            raise ValueError("end_date must be on or after start_date")
        return end_d


class LeaveDecisionIn(BaseModel):
    decision: LeaveStatus
    reviewer_notes: str | None = Field(default=None, max_length=1000)

    @field_validator("decision")
    @classmethod
    def _validate_decision(cls, v: LeaveStatus) -> LeaveStatus:
        if v not in (LeaveStatus.APPROVED, LeaveStatus.REJECTED, LeaveStatus.CANCELLED):
            raise ValueError("Decision must be APPROVED, REJECTED, or CANCELLED")
        return v


class LeaveRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    staff_id: uuid.UUID
    leave_type: str
    start_date: date
    end_date: date
    total_days: Decimal
    reason: str
    status: str
    reviewed_by_user_id: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    reviewer_notes: str | None = None
    created_at: datetime
    updated_at: datetime


class OvertimeCreateIn(BaseModel):
    staff_id: uuid.UUID | None = None
    work_date: date
    hours: Decimal = Field(..., gt=Decimal("0"), le=Decimal("24"))
    reason: str = Field(..., min_length=3, max_length=2000)


class OvertimeDecisionIn(BaseModel):
    decision: OvertimeStatus

    @field_validator("decision")
    @classmethod
    def _validate_decision(cls, v: OvertimeStatus) -> OvertimeStatus:
        if v not in (OvertimeStatus.AUTHORIZED, OvertimeStatus.REJECTED):
            raise ValueError("Overtime decision must be AUTHORIZED or REJECTED")
        return v


class OvertimeRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    staff_id: uuid.UUID
    work_date: date
    hours: Decimal
    reason: str
    status: str
    authorized_by_user_id: uuid.UUID | None = None
    authorized_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class JobPostingCreateIn(BaseModel):
    hospital_id: uuid.UUID | None = None
    title: str = Field(..., min_length=2, max_length=200)
    department: str = Field(..., min_length=2, max_length=120)
    role_title: str = Field(..., min_length=2, max_length=120)
    openings_count: int = Field(default=1, ge=1, le=500)


class JobPostingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    title: str
    department: str
    role_title: str
    openings_count: int
    status: str
    created_by_user_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class ApplicantCreateIn(BaseModel):
    posting_id: uuid.UUID
    full_name: str = Field(..., min_length=2, max_length=200)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=32)
    qualification: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)


class ApplicantStageIn(BaseModel):
    stage: ApplicantStage
    notes: str | None = Field(default=None, max_length=2000)
    employee_code: str | None = Field(default=None, max_length=64)


class ApplicantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    posting_id: uuid.UUID
    full_name: str
    email: str
    phone: str | None = None
    qualification: str | None = None
    stage: str
    hired_staff_id: uuid.UUID | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class SalaryStructureUpsertIn(BaseModel):
    staff_id: uuid.UUID
    currency: str = Field(default="INR", min_length=3, max_length=8)
    base_monthly_salary: Decimal = Field(..., ge=Decimal("0"))
    allowances: dict[str, Decimal] | None = None
    deductions: dict[str, Decimal] | None = None
    overtime_hourly_rate: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    working_days_basis: int = Field(default=26, ge=1, le=31)
    tax_jurisdiction_note: str | None = Field(default=None, max_length=500)
    effective_from: date
    is_active: bool = True

    @field_validator("allowances", "deductions")
    @classmethod
    def _validate_component_amounts(cls, v: dict[str, Decimal] | None) -> dict[str, Decimal] | None:
        if v is None:
            return None
        for key, amount in v.items():
            if amount < Decimal("0"):
                raise ValueError(f"Component '{key}' cannot have a negative amount")
        return v


class SalaryStructureOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID | None = None
    staff_id: uuid.UUID
    currency: str
    base_monthly_salary: Decimal
    allowances: dict | None = None
    deductions: dict | None = None
    overtime_hourly_rate: Decimal
    working_days_basis: int
    tax_jurisdiction_note: str
    effective_from: date
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PayrollGenerateIn(BaseModel):
    hospital_id: uuid.UUID | None = None
    period_year: int = Field(..., ge=2020, le=2100)
    period_month: int = Field(..., ge=1, le=12)


class PayrollRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hospital_id: uuid.UUID
    period_year: int
    period_month: int
    currency: str
    status: str
    total_gross: Decimal
    total_deductions: Decimal
    total_net: Decimal
    created_by_user_id: uuid.UUID | None = None
    approved_by_user_id: uuid.UUID | None = None
    approved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PayslipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    payroll_run_id: uuid.UUID
    hospital_id: uuid.UUID
    staff_id: uuid.UUID
    period_year: int
    period_month: int
    currency: str
    attended_days: Decimal
    approved_leave_days: Decimal
    authorized_overtime_hours: Decimal
    base_prorated_pay: Decimal
    allowances_total: Decimal
    overtime_pay: Decimal
    gross_pay: Decimal
    deductions_total: Decimal
    net_pay: Decimal
    line_breakdown: dict | None = None
    jurisdiction_compliance_notice: str
    status: str
    created_at: datetime
    updated_at: datetime
