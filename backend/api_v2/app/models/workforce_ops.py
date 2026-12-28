"""MediNexus AI API v2 - Phase 20 Workforce, Payroll, Insurance Denials & Disease Surveillance Models."""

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
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin, utcnow


# ---------------------------------------------------------------------------
# 4. HR Workforce Management (Linked to existing hr_staff_records)
# ---------------------------------------------------------------------------


class HrShiftRoster(Base, IdMixin, TimestampMixin):
    """Scheduled employee shift assignment integrated with HrStaffMember."""

    __tablename__ = "hr_shift_rosters"
    __table_args__ = (
        UniqueConstraint("staff_id", "shift_date", "shift_type", name="uq_hr_roster_staff_shift"),
    )

    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hr_staff_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    shift_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    shift_type: Mapped[str] = mapped_column(String(24), nullable=False)
    start_time: Mapped[str] = mapped_column(String(10), nullable=False)
    end_time: Mapped[str] = mapped_column(String(10), nullable=False)
    scheduled_hours: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("8.00"), nullable=False)
    unit_or_ward: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="SCHEDULED", nullable=False, index=True)


class HrAttendanceLog(Base, IdMixin, TimestampMixin):
    """Daily employee attendance record supporting clock-in/clock-out & worked hours."""

    __tablename__ = "hr_attendance_logs"
    __table_args__ = (
        UniqueConstraint("staff_id", "attendance_date", name="uq_hr_attendance_staff_date"),
        CheckConstraint("worked_hours >= 0", name="ck_hr_worked_hours_nonneg"),
    )

    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hr_staff_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    clock_in_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    clock_out_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    worked_hours: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("8.00"), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="PRESENT", nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )


class HrLeaveRequest(Base, IdMixin, TimestampMixin):
    """Employee leave application & authorized supervisor approval."""

    __tablename__ = "hr_leave_requests"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_hr_leave_dates"),
        CheckConstraint("total_days > 0", name="ck_hr_leave_days_pos"),
    )

    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hr_staff_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    leave_type: Mapped[str] = mapped_column(String(24), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False, index=True)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class HrOvertimeRecord(Base, IdMixin, TimestampMixin):
    """Employee overtime entry requiring explicit HR/Hospital authorization for payroll inclusion."""

    __tablename__ = "hr_overtime_records"
    __table_args__ = (
        CheckConstraint("hours > 0 AND hours <= 24", name="ck_hr_overtime_hours_bounds"),
    )

    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hr_staff_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    work_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    hours: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False, index=True)
    authorized_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    authorized_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class HrJobPosting(Base, IdMixin, TimestampMixin):
    """Hospital workforce recruitment requisition / open position."""

    __tablename__ = "hr_job_postings"

    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    department: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    role_title: Mapped[str] = mapped_column(String(120), nullable=False)
    openings_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="OPEN", nullable=False, index=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )


class HrApplicant(Base, IdMixin, TimestampMixin):
    """Recruitment candidate pipeline linked cleanly to HrStaffMember on HIRED transition."""

    __tablename__ = "hr_applicants"

    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    posting_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hr_job_postings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    qualification: Mapped[str | None] = mapped_column(String(200), nullable=True)
    stage: Mapped[str] = mapped_column(String(24), default="APPLIED", nullable=False, index=True)
    hired_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hr_staff_records.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


# ---------------------------------------------------------------------------
# 5. Payroll Management
# ---------------------------------------------------------------------------


class HrSalaryStructure(Base, IdMixin, TimestampMixin):
    """Configured compensation template for an HR staff record (zero invented tax rules)."""

    __tablename__ = "hr_salary_structures"
    __table_args__ = (
        CheckConstraint("base_monthly_salary >= 0", name="ck_salary_base_nonneg"),
        CheckConstraint("overtime_hourly_rate >= 0", name="ck_salary_ot_nonneg"),
        CheckConstraint("working_days_basis > 0 AND working_days_basis <= 31", name="ck_salary_days_basis"),
    )

    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hr_staff_records.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    base_monthly_salary: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    allowances: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    deductions: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    overtime_hourly_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    working_days_basis: Mapped[int] = mapped_column(Integer, default=26, nullable=False)
    tax_jurisdiction_note: Mapped[str] = mapped_column(
        String(500),
        default=(
            "Jurisdiction-specific statutory payroll withholdings (income tax/TDS, social security/PF/ESI, "
            "labour-law overtime multipliers) are not auto-computed; configure verified employer deductions explicitly."
        ),
        nullable=False,
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class HrPayrollRun(Base, IdMixin, TimestampMixin):
    """Facility payroll period batch with duplicate-period prevention and approval workflow."""

    __tablename__ = "hr_payroll_runs"
    __table_args__ = (
        UniqueConstraint("hospital_id", "period_year", "period_month", name="uq_payroll_hospital_period"),
        CheckConstraint("period_month >= 1 AND period_month <= 12", name="ck_payroll_month_range"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    period_year: Mapped[int] = mapped_column(Integer, nullable=False)
    period_month: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT", nullable=False, index=True)
    total_gross: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total_deductions: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total_net: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class HrPayslip(Base, IdMixin, TimestampMixin):
    """Attendance-linked Decimal payslip with strict duplicate prevention per staff/period."""

    __tablename__ = "hr_payslips"
    __table_args__ = (
        UniqueConstraint("payroll_run_id", "staff_id", name="uq_payslip_run_staff"),
        UniqueConstraint("staff_id", "period_year", "period_month", name="uq_payslip_staff_period"),
        CheckConstraint("net_pay >= 0", name="ck_payslip_net_nonneg"),
    )

    payroll_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hr_payroll_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hr_staff_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    period_year: Mapped[int] = mapped_column(Integer, nullable=False)
    period_month: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    attended_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    approved_leave_days: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    authorized_overtime_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    base_prorated_pay: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    allowances_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    overtime_pay: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    gross_pay: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    deductions_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    net_pay: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    jurisdiction_compliance_notice: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT", nullable=False, index=True)


# ---------------------------------------------------------------------------
# 6. Insurance Denial Management
# ---------------------------------------------------------------------------


class InsuranceDenial(Base, IdMixin, TimestampMixin):
    """Classified insurance claim denial, appeal/resubmission tracking, and evidence links."""

    __tablename__ = "insurance_denials"
    __table_args__ = (
        CheckConstraint("denied_amount >= 0", name="ck_denial_amount_nonneg"),
        Index("ix_denial_provider_status", "provider_id", "status"),
        Index("ix_denial_hospital_status", "hospital_id", "status"),
    )

    claim_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("insurance_claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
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
    provider_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("insurance_providers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    denial_category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    denial_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    denial_reason: Mapped[str] = mapped_column(Text, nullable=False)
    denied_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="OPEN", nullable=False, index=True)
    follow_up_deadline: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    responsible_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    appeal_justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    supporting_document_ids: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    resubmission_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


# ---------------------------------------------------------------------------
# 7. Disease Surveillance (Aggregate & De-Identified Population Health)
# ---------------------------------------------------------------------------


class SurveillanceCaseDefinition(Base, IdMixin, TimestampMixin):
    """Configurable epidemiological surveillance case definition."""

    __tablename__ = "surveillance_case_definitions"

    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    clinical_criteria: Mapped[str] = mapped_column(Text, nullable=False)
    icd10_or_loinc_codes: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    severity_tier: Mapped[str] = mapped_column(String(24), default="ROUTINE", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )


class DiseaseSurveillanceAggregate(Base, IdMixin, TimestampMixin):
    """Strictly de-identified facility-period aggregate surveillance report (zero PII)."""

    __tablename__ = "disease_surveillance_aggregates"
    __table_args__ = (
        UniqueConstraint(
            "hospital_id",
            "case_definition_id",
            "reporting_period_start",
            "reporting_period_end",
            name="uq_surveillance_hosp_def_period",
        ),
        CheckConstraint("reporting_period_end >= reporting_period_start", name="ck_surv_period_order"),
        CheckConstraint("confirmed_case_count >= 0", name="ck_surv_confirmed_nonneg"),
        CheckConstraint("suspected_case_count >= 0", name="ck_surv_suspected_nonneg"),
        CheckConstraint("hospitalized_count >= 0", name="ck_surv_hosp_nonneg"),
    )

    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("hospital_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_definition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("surveillance_case_definitions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    reporting_period_start: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    reporting_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    confirmed_case_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    suspected_case_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    hospitalized_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    age_group_breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    deidentification_status: Mapped[str] = mapped_column(
        String(40), default="DEIDENTIFIED_AGGREGATE_ONLY", nullable=False
    )
    export_notice: Mapped[str] = mapped_column(
        String(500),
        default=(
            "Contains strictly aggregate, de-identified case counts. "
            "External public-health/IDSP gateway submission is not integrated."
        ),
        nullable=False,
    )
    submitted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
