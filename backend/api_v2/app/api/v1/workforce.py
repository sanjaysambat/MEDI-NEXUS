"""MediNexus AI API v2 - Phase 20 HR Workforce & Payroll Router."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_active_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.workforce import (
    ApplicantCreateIn,
    ApplicantOut,
    ApplicantStageIn,
    AttendanceClockOutIn,
    AttendanceCreateIn,
    AttendanceLogOut,
    JobPostingCreateIn,
    JobPostingOut,
    LeaveDecisionIn,
    LeaveRequestCreateIn,
    LeaveRequestOut,
    OvertimeCreateIn,
    OvertimeDecisionIn,
    OvertimeRecordOut,
    PayrollGenerateIn,
    PayrollRunOut,
    PayslipOut,
    SalaryStructureOut,
    SalaryStructureUpsertIn,
    ShiftRosterCreateIn,
    ShiftRosterOut,
)
from app.services.workforce import WorkforcePayrollService

router = APIRouter()

HR_ADMIN_ROLES = (Role.HR_ADMIN, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)


@router.get("/rosters", response_model=list[ShiftRosterOut], summary="List Shift Rosters")
async def list_rosters(
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    staff_id: uuid.UUID | None = Query(default=None),
    self_only: bool = Query(default=False),
) -> list[ShiftRosterOut]:
    return await WorkforcePayrollService(db).list_rosters(current_user, staff_id=staff_id, self_only=self_only)


@router.post("/rosters", response_model=ShiftRosterOut, status_code=status.HTTP_201_CREATED, summary="Assign Shift Roster")
async def create_roster(
    payload: ShiftRosterCreateIn,
    current_user: Annotated[User, Depends(require_roles(*HR_ADMIN_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ShiftRosterOut:
    return await WorkforcePayrollService(db).create_roster(current_user, payload)


@router.get("/attendance", response_model=list[AttendanceLogOut], summary="List Attendance Logs")
async def list_attendance(
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    staff_id: uuid.UUID | None = Query(default=None),
    self_only: bool = Query(default=False),
) -> list[AttendanceLogOut]:
    return await WorkforcePayrollService(db).list_attendance(current_user, staff_id=staff_id, self_only=self_only)


@router.post("/attendance", response_model=AttendanceLogOut, status_code=status.HTTP_201_CREATED, summary="Record Attendance / Clock In")
async def record_attendance(
    payload: AttendanceCreateIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AttendanceLogOut:
    return await WorkforcePayrollService(db).record_attendance(current_user, payload)


@router.post("/attendance/{log_id}/clock-out", response_model=AttendanceLogOut, summary="Clock Out Attendance")
async def clock_out_attendance(
    log_id: uuid.UUID,
    payload: AttendanceClockOutIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AttendanceLogOut:
    return await WorkforcePayrollService(db).clock_out_attendance(current_user, log_id, payload)


@router.get("/leaves", response_model=list[LeaveRequestOut], summary="List Leave Requests")
async def list_leaves(
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    self_only: bool = Query(default=False),
) -> list[LeaveRequestOut]:
    return await WorkforcePayrollService(db).list_leaves(current_user, self_only=self_only)


@router.post("/leaves", response_model=LeaveRequestOut, status_code=status.HTTP_201_CREATED, summary="Apply for Leave")
async def apply_leave(
    payload: LeaveRequestCreateIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LeaveRequestOut:
    return await WorkforcePayrollService(db).apply_leave(current_user, payload)


@router.post("/leaves/{leave_id}/decide", response_model=LeaveRequestOut, summary="Approve, Reject, or Cancel Leave Request")
async def decide_leave(
    leave_id: uuid.UUID,
    payload: LeaveDecisionIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LeaveRequestOut:
    return await WorkforcePayrollService(db).decide_leave(current_user, leave_id, payload)


@router.get("/overtime", response_model=list[OvertimeRecordOut], summary="List Overtime Records")
async def list_overtime(
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    self_only: bool = Query(default=False),
) -> list[OvertimeRecordOut]:
    return await WorkforcePayrollService(db).list_overtime(current_user, self_only=self_only)


@router.post("/overtime", response_model=OvertimeRecordOut, status_code=status.HTTP_201_CREATED, summary="Submit Overtime Record")
async def record_overtime(
    payload: OvertimeCreateIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OvertimeRecordOut:
    return await WorkforcePayrollService(db).record_overtime(current_user, payload)


@router.post("/overtime/{overtime_id}/authorize", response_model=OvertimeRecordOut, summary="Authorize or Reject Overtime")
async def authorize_overtime(
    overtime_id: uuid.UUID,
    payload: OvertimeDecisionIn,
    current_user: Annotated[User, Depends(require_roles(*HR_ADMIN_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OvertimeRecordOut:
    return await WorkforcePayrollService(db).decide_overtime(current_user, overtime_id, payload)


@router.get("/recruitment/postings", response_model=list[JobPostingOut], summary="List Recruitment Job Postings")
async def list_job_postings(
    current_user: Annotated[User, Depends(require_roles(*HR_ADMIN_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[JobPostingOut]:
    return await WorkforcePayrollService(db).list_job_postings(current_user)


@router.post("/recruitment/postings", response_model=JobPostingOut, status_code=status.HTTP_201_CREATED, summary="Create Job Posting")
async def create_job_posting(
    payload: JobPostingCreateIn,
    current_user: Annotated[User, Depends(require_roles(*HR_ADMIN_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> JobPostingOut:
    return await WorkforcePayrollService(db).create_job_posting(current_user, payload)


@router.get("/recruitment/applicants", response_model=list[ApplicantOut], summary="List Recruitment Applicants")
async def list_applicants(
    current_user: Annotated[User, Depends(require_roles(*HR_ADMIN_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
    posting_id: uuid.UUID | None = Query(default=None),
) -> list[ApplicantOut]:
    return await WorkforcePayrollService(db).list_applicants(current_user, posting_id=posting_id)


@router.post("/recruitment/applicants", response_model=ApplicantOut, status_code=status.HTTP_201_CREATED, summary="Register Recruitment Applicant")
async def create_applicant(
    payload: ApplicantCreateIn,
    current_user: Annotated[User, Depends(require_roles(*HR_ADMIN_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ApplicantOut:
    return await WorkforcePayrollService(db).create_applicant(current_user, payload)


@router.post("/recruitment/applicants/{applicant_id}/stage", response_model=ApplicantOut, summary="Advance Applicant Stage / Onboard Hired Staff")
async def advance_applicant_stage(
    applicant_id: uuid.UUID,
    payload: ApplicantStageIn,
    current_user: Annotated[User, Depends(require_roles(*HR_ADMIN_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ApplicantOut:
    return await WorkforcePayrollService(db).advance_applicant_stage(current_user, applicant_id, payload)


@router.get("/payroll/salary-structures", response_model=list[SalaryStructureOut], summary="List Salary Structures")
async def list_salary_structures(
    current_user: Annotated[User, Depends(require_roles(*HR_ADMIN_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SalaryStructureOut]:
    return await WorkforcePayrollService(db).list_salary_structures(current_user)


@router.post("/payroll/salary-structures", response_model=SalaryStructureOut, status_code=status.HTTP_201_CREATED, summary="Configure Staff Salary Structure")
async def upsert_salary_structure(
    payload: SalaryStructureUpsertIn,
    current_user: Annotated[User, Depends(require_roles(*HR_ADMIN_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SalaryStructureOut:
    return await WorkforcePayrollService(db).upsert_salary_structure(current_user, payload)


@router.get("/payroll/runs", response_model=list[PayrollRunOut], summary="List Payroll Runs")
async def list_payroll_runs(
    current_user: Annotated[User, Depends(require_roles(*HR_ADMIN_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[PayrollRunOut]:
    return await WorkforcePayrollService(db).list_payroll_runs(current_user)


@router.post("/payroll/runs", response_model=PayrollRunOut, status_code=status.HTTP_201_CREATED, summary="Generate Attendance-Linked Payroll Run")
async def generate_payroll_run(
    payload: PayrollGenerateIn,
    current_user: Annotated[User, Depends(require_roles(*HR_ADMIN_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PayrollRunOut:
    return await WorkforcePayrollService(db).generate_payroll_run(current_user, payload)


@router.post("/payroll/runs/{run_id}/approve", response_model=PayrollRunOut, summary="Approve Payroll Run & Issue Payslips")
async def approve_payroll_run(
    run_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(*HR_ADMIN_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PayrollRunOut:
    return await WorkforcePayrollService(db).approve_payroll_run(current_user, run_id)


@router.get("/payroll/payslips", response_model=list[PayslipOut], summary="List Payslips")
async def list_payslips(
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    run_id: uuid.UUID | None = Query(default=None),
    self_only: bool = Query(default=False),
) -> list[PayslipOut]:
    return await WorkforcePayrollService(db).list_payslips(current_user, run_id=run_id, self_only=self_only)


@router.get("/payroll/payslips/{payslip_id}", response_model=PayslipOut, summary="Get Payslip Details")
async def get_payslip(
    payslip_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PayslipOut:
    return await WorkforcePayrollService(db).get_payslip(current_user, payslip_id)
