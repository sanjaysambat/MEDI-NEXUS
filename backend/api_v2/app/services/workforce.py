"""MediNexus AI API v2 - Phase 20 HR Workforce & Payroll Service."""

from calendar import monthrange
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import secrets
import uuid

from fastapi import HTTPException, status
from sqlalchemy import and_, desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.hospital import Hospital
from app.models.hr_quality import HrStaffMember
from app.models.user import Role, User
from app.models.workforce_ops import (
    HrApplicant,
    HrAttendanceLog,
    HrJobPosting,
    HrLeaveRequest,
    HrOvertimeRecord,
    HrPayrollRun,
    HrPayslip,
    HrSalaryStructure,
    HrShiftRoster,
)
from app.schemas.workforce import (
    ApplicantCreateIn,
    ApplicantOut,
    ApplicantStage,
    ApplicantStageIn,
    AttendanceClockOutIn,
    AttendanceCreateIn,
    AttendanceLogOut,
    JobPostingCreateIn,
    JobPostingOut,
    LeaveDecisionIn,
    LeaveRequestCreateIn,
    LeaveRequestOut,
    LeaveStatus,
    OvertimeCreateIn,
    OvertimeDecisionIn,
    OvertimeRecordOut,
    OvertimeStatus,
    PayrollGenerateIn,
    PayrollRunOut,
    PayrollRunStatus,
    PayslipOut,
    SalaryStructureOut,
    SalaryStructureUpsertIn,
    ShiftRosterCreateIn,
    ShiftRosterOut,
)
from app.services.enterprise_iam import resolve_actor_hospital_scope

HR_MANAGERS = (Role.HR_ADMIN, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)
TWO_DECIMALS = Decimal("0.01")
DEFAULT_JURISDICTION_NOTICE = (
    "Jurisdiction-specific statutory payroll withholdings (income tax/TDS, social security/PF/ESI, "
    "labour-law overtime multipliers) are not auto-computed; configure verified employer deductions explicitly."
)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _to_naive(dt: datetime | None) -> datetime:
    if dt is None:
        return _now_utc()
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _q2(value: Decimal) -> Decimal:
    return value.quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP)


class WorkforcePayrollService:
    """Service covering HR rosters, attendance, leaves, overtime, recruitment, and Decimal payroll."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _log_audit(
        self,
        actor: User,
        action: str,
        entity_type: str,
        entity_id: str,
        details: dict | None = None,
    ) -> None:
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                log_metadata=details or {},
            )
        )

    async def _require_hr_scope(
        self,
        actor: User,
        requested_hospital_id: uuid.UUID | None = None,
        *,
        require_hospital_id_for_global: bool = False,
    ) -> tuple[bool, uuid.UUID | None]:
        if actor.effective_role not in HR_MANAGERS:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="HR or Hospital administrator privileges required",
            )
        is_global, scoped_hid = await resolve_actor_hospital_scope(self.db, actor)
        if not is_global:
            if scoped_hid is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Administrator account is not bound to a hospital facility",
                )
            if requested_hospital_id is not None and requested_hospital_id != scoped_hid:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital workforce access forbidden",
                )
            return False, scoped_hid
        if require_hospital_id_for_global and requested_hospital_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="hospital_id is required for SYSTEM_ADMIN",
            )
        return True, requested_hospital_id

    async def _get_staff_scoped(self, actor: User, staff_id: uuid.UUID) -> HrStaffMember:
        staff = await self.db.get(HrStaffMember, staff_id)
        if not staff:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="HR staff record not found")
        is_global, scoped_hid = await self._require_hr_scope(actor, staff.hospital_id)
        if not is_global and staff.hospital_id != scoped_hid:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-hospital staff access forbidden",
            )
        return staff

    async def _resolve_employee_self_staff(
        self, actor: User, explicit_staff_id: uuid.UUID | None = None
    ) -> HrStaffMember:
        if actor.effective_role in HR_MANAGERS and explicit_staff_id is not None:
            return await self._get_staff_scoped(actor, explicit_staff_id)

        staff = await self.db.scalar(
            select(HrStaffMember).where(HrStaffMember.user_id == actor.id).limit(1)
        )
        if not staff:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Authenticated user is not linked to an active HR staff record",
            )
        if explicit_staff_id is not None and explicit_staff_id != staff.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot submit or view workforce records for another employee",
            )
        return staff

    # ------------------------------------------------------------------
    # Shift Rosters
    # ------------------------------------------------------------------

    async def list_rosters(
        self,
        actor: User,
        *,
        staff_id: uuid.UUID | None = None,
        self_only: bool = False,
    ) -> list[ShiftRosterOut]:
        stmt = select(HrShiftRoster).order_by(desc(HrShiftRoster.shift_date), desc(HrShiftRoster.created_at))
        if self_only or actor.effective_role not in HR_MANAGERS:
            my_staff = await self._resolve_employee_self_staff(actor)
            stmt = stmt.where(HrShiftRoster.staff_id == my_staff.id)
        else:
            is_global, scoped_hid = await self._require_hr_scope(actor)
            if not is_global:
                stmt = stmt.where(HrShiftRoster.hospital_id == scoped_hid)
            if staff_id is not None:
                stmt = stmt.where(HrShiftRoster.staff_id == staff_id)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [ShiftRosterOut.model_validate(r) for r in rows]

    async def create_roster(self, actor: User, payload: ShiftRosterCreateIn) -> ShiftRosterOut:
        staff = await self._get_staff_scoped(actor, payload.staff_id)
        hospital_id = payload.hospital_id or staff.hospital_id
        if staff.hospital_id and hospital_id and staff.hospital_id != hospital_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Staff member does not belong to requested hospital",
            )
        roster = HrShiftRoster(
            hospital_id=hospital_id,
            staff_id=staff.id,
            shift_date=payload.shift_date,
            shift_type=payload.shift_type.value,
            start_time=payload.start_time.strip(),
            end_time=payload.end_time.strip(),
            scheduled_hours=payload.scheduled_hours,
            unit_or_ward=payload.unit_or_ward,
            status="SCHEDULED",
        )
        self.db.add(roster)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Shift roster already assigned for this staff member, date, and shift type",
            ) from exc

        await self._log_audit(
            actor,
            "HR_SHIFT_ROSTER_CREATED",
            "hr_shift_rosters",
            str(roster.id),
            {"staff_id": str(staff.id), "shift_date": str(payload.shift_date), "shift_type": payload.shift_type.value},
        )
        await self.db.commit()
        await self.db.refresh(roster)
        return ShiftRosterOut.model_validate(roster)

    # ------------------------------------------------------------------
    # Attendance Logs
    # ------------------------------------------------------------------

    async def list_attendance(
        self,
        actor: User,
        *,
        staff_id: uuid.UUID | None = None,
        self_only: bool = False,
    ) -> list[AttendanceLogOut]:
        stmt = select(HrAttendanceLog).order_by(desc(HrAttendanceLog.attendance_date), desc(HrAttendanceLog.created_at))
        if self_only or actor.effective_role not in HR_MANAGERS:
            my_staff = await self._resolve_employee_self_staff(actor)
            stmt = stmt.where(HrAttendanceLog.staff_id == my_staff.id)
        else:
            is_global, scoped_hid = await self._require_hr_scope(actor)
            if not is_global:
                stmt = stmt.where(HrAttendanceLog.hospital_id == scoped_hid)
            if staff_id is not None:
                stmt = stmt.where(HrAttendanceLog.staff_id == staff_id)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [AttendanceLogOut.model_validate(r) for r in rows]

    async def record_attendance(self, actor: User, payload: AttendanceCreateIn) -> AttendanceLogOut:
        staff = await self._resolve_employee_self_staff(actor, payload.staff_id)
        hospital_id = payload.hospital_id or staff.hospital_id
        log = HrAttendanceLog(
            hospital_id=hospital_id,
            staff_id=staff.id,
            attendance_date=payload.attendance_date,
            clock_in_at=_to_naive(payload.clock_in_at),
            clock_out_at=_to_naive(payload.clock_out_at) if payload.clock_out_at else None,
            worked_hours=payload.worked_hours,
            status=payload.status.value,
            notes=payload.notes,
            recorded_by_user_id=actor.id,
        )
        self.db.add(log)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Attendance record already exists for this staff member and date",
            ) from exc

        await self._log_audit(
            actor,
            "HR_ATTENDANCE_RECORDED",
            "hr_attendance_logs",
            str(log.id),
            {"staff_id": str(staff.id), "attendance_date": str(payload.attendance_date), "status": log.status},
        )
        await self.db.commit()
        await self.db.refresh(log)
        return AttendanceLogOut.model_validate(log)

    async def clock_out_attendance(
        self, actor: User, log_id: uuid.UUID, payload: AttendanceClockOutIn
    ) -> AttendanceLogOut:
        log = await self.db.get(HrAttendanceLog, log_id)
        if not log:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attendance record not found")
        if actor.effective_role in HR_MANAGERS:
            is_global, scoped_hid = await self._require_hr_scope(actor, log.hospital_id)
            if not is_global and log.hospital_id != scoped_hid:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital attendance access forbidden")
        else:
            my_staff = await self._resolve_employee_self_staff(actor)
            if log.staff_id != my_staff.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot clock out another employee")

        log.clock_out_at = _to_naive(payload.clock_out_at)
        log.worked_hours = payload.worked_hours
        if payload.notes is not None:
            log.notes = payload.notes

        await self._log_audit(
            actor,
            "HR_ATTENDANCE_CLOCKED_OUT",
            "hr_attendance_logs",
            str(log.id),
            {"worked_hours": str(payload.worked_hours)},
        )
        await self.db.commit()
        await self.db.refresh(log)
        return AttendanceLogOut.model_validate(log)

    # ------------------------------------------------------------------
    # Leave Requests
    # ------------------------------------------------------------------

    async def list_leaves(
        self, actor: User, *, self_only: bool = False
    ) -> list[LeaveRequestOut]:
        stmt = select(HrLeaveRequest).order_by(desc(HrLeaveRequest.created_at))
        if self_only or actor.effective_role not in HR_MANAGERS:
            my_staff = await self._resolve_employee_self_staff(actor)
            stmt = stmt.where(HrLeaveRequest.staff_id == my_staff.id)
        else:
            is_global, scoped_hid = await self._require_hr_scope(actor)
            if not is_global:
                stmt = stmt.where(HrLeaveRequest.hospital_id == scoped_hid)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [LeaveRequestOut.model_validate(r) for r in rows]

    async def apply_leave(self, actor: User, payload: LeaveRequestCreateIn) -> LeaveRequestOut:
        staff = await self._resolve_employee_self_staff(actor, payload.staff_id)
        leave = HrLeaveRequest(
            hospital_id=staff.hospital_id,
            staff_id=staff.id,
            leave_type=payload.leave_type.value,
            start_date=payload.start_date,
            end_date=payload.end_date,
            total_days=payload.total_days,
            reason=payload.reason.strip(),
            status=LeaveStatus.PENDING.value,
        )
        self.db.add(leave)
        await self.db.flush()
        await self._log_audit(
            actor,
            "HR_LEAVE_APPLIED",
            "hr_leave_requests",
            str(leave.id),
            {"staff_id": str(staff.id), "leave_type": leave.leave_type, "total_days": str(leave.total_days)},
        )
        await self.db.commit()
        await self.db.refresh(leave)
        return LeaveRequestOut.model_validate(leave)

    async def decide_leave(
        self, actor: User, leave_id: uuid.UUID, payload: LeaveDecisionIn
    ) -> LeaveRequestOut:
        leave = await self.db.get(HrLeaveRequest, leave_id)
        if not leave:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Leave request not found")

        if payload.decision == LeaveStatus.CANCELLED:
            my_staff = await self._resolve_employee_self_staff(actor) if actor.effective_role not in HR_MANAGERS else None
            if actor.effective_role not in HR_MANAGERS and (not my_staff or leave.staff_id != my_staff.id):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot cancel another employee's leave")
        else:
            is_global, scoped_hid = await self._require_hr_scope(actor, leave.hospital_id)
            if not is_global and leave.hospital_id != scoped_hid:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital leave decision forbidden")

        if leave.status != LeaveStatus.PENDING.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Leave request is already {leave.status}",
            )

        leave.status = payload.decision.value
        leave.reviewed_by_user_id = actor.id
        leave.reviewed_at = _now_utc()
        leave.reviewer_notes = payload.reviewer_notes
        await self._log_audit(
            actor,
            f"HR_LEAVE_{leave.status}",
            "hr_leave_requests",
            str(leave.id),
            {"reviewer_notes": payload.reviewer_notes or ""},
        )
        await self.db.commit()
        await self.db.refresh(leave)
        return LeaveRequestOut.model_validate(leave)

    # ------------------------------------------------------------------
    # Overtime Records
    # ------------------------------------------------------------------

    async def list_overtime(
        self, actor: User, *, self_only: bool = False
    ) -> list[OvertimeRecordOut]:
        stmt = select(HrOvertimeRecord).order_by(desc(HrOvertimeRecord.work_date), desc(HrOvertimeRecord.created_at))
        if self_only or actor.effective_role not in HR_MANAGERS:
            my_staff = await self._resolve_employee_self_staff(actor)
            stmt = stmt.where(HrOvertimeRecord.staff_id == my_staff.id)
        else:
            is_global, scoped_hid = await self._require_hr_scope(actor)
            if not is_global:
                stmt = stmt.where(HrOvertimeRecord.hospital_id == scoped_hid)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [OvertimeRecordOut.model_validate(r) for r in rows]

    async def record_overtime(self, actor: User, payload: OvertimeCreateIn) -> OvertimeRecordOut:
        staff = await self._resolve_employee_self_staff(actor, payload.staff_id)
        ot_rec = HrOvertimeRecord(
            hospital_id=staff.hospital_id,
            staff_id=staff.id,
            work_date=payload.work_date,
            hours=payload.hours,
            reason=payload.reason.strip(),
            status=OvertimeStatus.PENDING.value,
        )
        self.db.add(ot_rec)
        await self.db.flush()
        await self._log_audit(
            actor,
            "HR_OVERTIME_SUBMITTED",
            "hr_overtime_records",
            str(ot_rec.id),
            {"staff_id": str(staff.id), "hours": str(payload.hours)},
        )
        await self.db.commit()
        await self.db.refresh(ot_rec)
        return OvertimeRecordOut.model_validate(ot_rec)

    async def decide_overtime(
        self, actor: User, overtime_id: uuid.UUID, payload: OvertimeDecisionIn
    ) -> OvertimeRecordOut:
        ot_rec = await self.db.get(HrOvertimeRecord, overtime_id)
        if not ot_rec:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Overtime record not found")
        is_global, scoped_hid = await self._require_hr_scope(actor, ot_rec.hospital_id)
        if not is_global and ot_rec.hospital_id != scoped_hid:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital overtime authorization forbidden")
        if ot_rec.status != OvertimeStatus.PENDING.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Overtime record already {ot_rec.status}",
            )
        ot_rec.status = payload.decision.value
        ot_rec.authorized_by_user_id = actor.id
        ot_rec.authorized_at = _now_utc()
        await self._log_audit(
            actor,
            f"HR_OVERTIME_{ot_rec.status}",
            "hr_overtime_records",
            str(ot_rec.id),
            {"hours": str(ot_rec.hours)},
        )
        await self.db.commit()
        await self.db.refresh(ot_rec)
        return OvertimeRecordOut.model_validate(ot_rec)

    # ------------------------------------------------------------------
    # Recruitment & Staff Lifecycle Integration
    # ------------------------------------------------------------------

    async def list_job_postings(self, actor: User) -> list[JobPostingOut]:
        is_global, scoped_hid = await self._require_hr_scope(actor)
        stmt = select(HrJobPosting).order_by(desc(HrJobPosting.created_at))
        if not is_global:
            stmt = stmt.where(HrJobPosting.hospital_id == scoped_hid)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [JobPostingOut.model_validate(r) for r in rows]

    async def create_job_posting(self, actor: User, payload: JobPostingCreateIn) -> JobPostingOut:
        _, scoped_hid = await self._require_hr_scope(
            actor, payload.hospital_id, require_hospital_id_for_global=True
        )
        posting = HrJobPosting(
            hospital_id=scoped_hid,
            title=payload.title.strip(),
            department=payload.department.strip(),
            role_title=payload.role_title.strip(),
            openings_count=payload.openings_count,
            status="OPEN",
            created_by_user_id=actor.id,
        )
        self.db.add(posting)
        await self.db.flush()
        await self._log_audit(actor, "HR_JOB_POSTING_CREATED", "hr_job_postings", str(posting.id), {"title": posting.title})
        await self.db.commit()
        await self.db.refresh(posting)
        return JobPostingOut.model_validate(posting)

    async def list_applicants(
        self, actor: User, *, posting_id: uuid.UUID | None = None
    ) -> list[ApplicantOut]:
        is_global, scoped_hid = await self._require_hr_scope(actor)
        stmt = select(HrApplicant).order_by(desc(HrApplicant.created_at))
        if not is_global:
            stmt = stmt.where(HrApplicant.hospital_id == scoped_hid)
        if posting_id is not None:
            stmt = stmt.where(HrApplicant.posting_id == posting_id)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [ApplicantOut.model_validate(r) for r in rows]

    async def create_applicant(self, actor: User, payload: ApplicantCreateIn) -> ApplicantOut:
        posting = await self.db.get(HrJobPosting, payload.posting_id)
        if not posting:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job posting not found")
        is_global, scoped_hid = await self._require_hr_scope(actor, posting.hospital_id)
        if not is_global and posting.hospital_id != scoped_hid:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital job posting forbidden")

        applicant = HrApplicant(
            hospital_id=posting.hospital_id,
            posting_id=posting.id,
            full_name=payload.full_name.strip(),
            email=str(payload.email).lower(),
            phone=payload.phone,
            qualification=payload.qualification,
            stage=ApplicantStage.APPLIED.value,
            notes=payload.notes,
        )
        self.db.add(applicant)
        await self.db.flush()
        await self._log_audit(actor, "HR_APPLICANT_ADDED", "hr_applicants", str(applicant.id), {"posting_id": str(posting.id)})
        await self.db.commit()
        await self.db.refresh(applicant)
        return ApplicantOut.model_validate(applicant)

    async def advance_applicant_stage(
        self, actor: User, applicant_id: uuid.UUID, payload: ApplicantStageIn
    ) -> ApplicantOut:
        applicant = await self.db.get(HrApplicant, applicant_id)
        if not applicant:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Applicant not found")
        is_global, scoped_hid = await self._require_hr_scope(actor, applicant.hospital_id)
        if not is_global and applicant.hospital_id != scoped_hid:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital applicant access forbidden")

        posting = await self.db.get(HrJobPosting, applicant.posting_id)
        applicant.stage = payload.stage.value
        if payload.notes is not None:
            applicant.notes = payload.notes

        # Clean employee lifecycle onboarding into hr_staff_records when HIRED
        if payload.stage == ApplicantStage.HIRED and applicant.hired_staff_id is None:
            emp_code = payload.employee_code or f"EMP-{secrets.token_hex(4).upper()}"
            normalized_email = applicant.email.strip().lower()
            matched_user = await self.db.scalar(
                select(User).where(
                    User.email == normalized_email,
                    User.is_active.is_(True),
                    User.role != Role.PATIENT,
                ).limit(1)
            )
            new_staff = HrStaffMember(
                user_id=matched_user.id if matched_user else None,
                hospital_id=applicant.hospital_id,
                employee_code=emp_code,
                full_name=applicant.full_name,
                email=normalized_email,
                phone=applicant.phone,
                role_title=posting.role_title if posting else "Hospital Staff",
                department=posting.department if posting else "General",
                employment_status="ACTIVE",
                verification_status="PENDING",
            )
            self.db.add(new_staff)
            await self.db.flush()
            applicant.hired_staff_id = new_staff.id

        await self._log_audit(
            actor,
            f"HR_APPLICANT_STAGE_{applicant.stage}",
            "hr_applicants",
            str(applicant.id),
            {"hired_staff_id": str(applicant.hired_staff_id) if applicant.hired_staff_id else None},
        )
        await self.db.commit()
        await self.db.refresh(applicant)
        return ApplicantOut.model_validate(applicant)

    # ------------------------------------------------------------------
    # Payroll Management (Decimal Precision + Attendance/Leave/OT Link)
    # ------------------------------------------------------------------

    async def list_salary_structures(self, actor: User) -> list[SalaryStructureOut]:
        is_global, scoped_hid = await self._require_hr_scope(actor)
        stmt = select(HrSalaryStructure).order_by(desc(HrSalaryStructure.updated_at))
        if not is_global:
            stmt = stmt.where(HrSalaryStructure.hospital_id == scoped_hid)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [SalaryStructureOut.model_validate(r) for r in rows]

    async def upsert_salary_structure(
        self, actor: User, payload: SalaryStructureUpsertIn
    ) -> SalaryStructureOut:
        staff = await self._get_staff_scoped(actor, payload.staff_id)
        existing = await self.db.scalar(
            select(HrSalaryStructure).where(HrSalaryStructure.staff_id == staff.id)
        )
        allowances_json = {k: str(_q2(v)) for k, v in (payload.allowances or {}).items()}
        deductions_json = {k: str(_q2(v)) for k, v in (payload.deductions or {}).items()}
        note = (payload.tax_jurisdiction_note or DEFAULT_JURISDICTION_NOTICE).strip()

        if existing:
            existing.hospital_id = staff.hospital_id
            existing.currency = payload.currency.upper()
            existing.base_monthly_salary = _q2(payload.base_monthly_salary)
            existing.allowances = allowances_json
            existing.deductions = deductions_json
            existing.overtime_hourly_rate = _q2(payload.overtime_hourly_rate)
            existing.working_days_basis = payload.working_days_basis
            existing.tax_jurisdiction_note = note
            existing.effective_from = payload.effective_from
            existing.is_active = payload.is_active
            rec = existing
        else:
            rec = HrSalaryStructure(
                hospital_id=staff.hospital_id,
                staff_id=staff.id,
                currency=payload.currency.upper(),
                base_monthly_salary=_q2(payload.base_monthly_salary),
                allowances=allowances_json,
                deductions=deductions_json,
                overtime_hourly_rate=_q2(payload.overtime_hourly_rate),
                working_days_basis=payload.working_days_basis,
                tax_jurisdiction_note=note,
                effective_from=payload.effective_from,
                is_active=payload.is_active,
            )
            self.db.add(rec)

        await self.db.flush()
        await self._log_audit(
            actor,
            "HR_SALARY_STRUCTURE_SAVED",
            "hr_salary_structures",
            str(rec.id),
            {"staff_id": str(staff.id), "currency": rec.currency},
        )
        await self.db.commit()
        await self.db.refresh(rec)
        return SalaryStructureOut.model_validate(rec)

    async def list_payroll_runs(self, actor: User) -> list[PayrollRunOut]:
        is_global, scoped_hid = await self._require_hr_scope(actor)
        stmt = select(HrPayrollRun).order_by(desc(HrPayrollRun.period_year), desc(HrPayrollRun.period_month))
        if not is_global:
            stmt = stmt.where(HrPayrollRun.hospital_id == scoped_hid)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [PayrollRunOut.model_validate(r) for r in rows]

    async def generate_payroll_run(self, actor: User, payload: PayrollGenerateIn) -> PayrollRunOut:
        _, scoped_hid = await self._require_hr_scope(
            actor, payload.hospital_id, require_hospital_id_for_global=True
        )
        assert scoped_hid is not None

        hospital = await self.db.get(Hospital, scoped_hid)
        if not hospital:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")

        # Duplicate payroll batch prevention
        dup_stmt = select(HrPayrollRun).where(
            HrPayrollRun.hospital_id == scoped_hid,
            HrPayrollRun.period_year == payload.period_year,
            HrPayrollRun.period_month == payload.period_month,
        )
        if (await self.db.scalar(dup_stmt)) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Payroll run already exists for {payload.period_year}-{payload.period_month:02d}",
            )

        last_day = monthrange(payload.period_year, payload.period_month)[1]
        period_start = date(payload.period_year, payload.period_month, 1)
        period_end = date(payload.period_year, payload.period_month, last_day)

        structures = (
            await self.db.execute(
                select(HrSalaryStructure).where(
                    HrSalaryStructure.hospital_id == scoped_hid,
                    HrSalaryStructure.is_active.is_(True),
                    HrSalaryStructure.effective_from <= period_end,
                )
            )
        ).scalars().all()
        if not structures:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="No active salary structures configured for this facility and payroll period",
            )

        run = HrPayrollRun(
            hospital_id=scoped_hid,
            period_year=payload.period_year,
            period_month=payload.period_month,
            currency=structures[0].currency,
            status=PayrollRunStatus.DRAFT.value,
            created_by_user_id=actor.id,
        )
        self.db.add(run)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Concurrent duplicate payroll run blocked",
            ) from exc

        total_gross = Decimal("0.00")
        total_deductions = Decimal("0.00")
        total_net = Decimal("0.00")

        for s in structures:
            att_rows = (
                await self.db.execute(
                    select(HrAttendanceLog).where(
                        HrAttendanceLog.staff_id == s.staff_id,
                        HrAttendanceLog.attendance_date >= period_start,
                        HrAttendanceLog.attendance_date <= period_end,
                    )
                )
            ).scalars().all()
            attended_days = Decimal("0.00")
            for a in att_rows:
                if a.status in ("PRESENT", "REMOTE", "LATE"):
                    attended_days += Decimal("1.00")
                elif a.status == "HALF_DAY":
                    attended_days += Decimal("0.50")

            leave_rows = (
                await self.db.execute(
                    select(HrLeaveRequest).where(
                        HrLeaveRequest.staff_id == s.staff_id,
                        HrLeaveRequest.status == LeaveStatus.APPROVED.value,
                        HrLeaveRequest.leave_type != "UNPAID",
                        HrLeaveRequest.start_date <= period_end,
                        HrLeaveRequest.end_date >= period_start,
                    )
                )
            ).scalars().all()
            approved_leave_days = Decimal("0.00")
            for lv in leave_rows:
                overlap_start = max(lv.start_date, period_start)
                overlap_end = min(lv.end_date, period_end)
                span_days = Decimal((overlap_end - overlap_start).days + 1)
                approved_leave_days += min(Decimal(lv.total_days), span_days)

            ot_rows = (
                await self.db.execute(
                    select(HrOvertimeRecord).where(
                        HrOvertimeRecord.staff_id == s.staff_id,
                        HrOvertimeRecord.status == OvertimeStatus.AUTHORIZED.value,
                        HrOvertimeRecord.work_date >= period_start,
                        HrOvertimeRecord.work_date <= period_end,
                    )
                )
            ).scalars().all()
            authorized_ot_hours = sum((Decimal(o.hours) for o in ot_rows), Decimal("0.00"))

            basis = Decimal(s.working_days_basis)
            payable_days = min(basis, attended_days + approved_leave_days)
            base_prorated_pay = _q2((Decimal(s.base_monthly_salary) / basis) * payable_days)

            allowance_map = {k: _q2(Decimal(str(v))) for k, v in (s.allowances or {}).items()}
            allowances_total = (
                _q2(sum(allowance_map.values(), Decimal("0.00")))
                if payable_days > Decimal("0.00")
                else Decimal("0.00")
            )
            overtime_pay = _q2(authorized_ot_hours * Decimal(s.overtime_hourly_rate))
            gross_pay = _q2(base_prorated_pay + allowances_total + overtime_pay)

            deduction_map = {k: _q2(Decimal(str(v))) for k, v in (s.deductions or {}).items()}
            raw_deductions = _q2(sum(deduction_map.values(), Decimal("0.00")))
            deductions_total = min(gross_pay, raw_deductions)
            net_pay = _q2(gross_pay - deductions_total)

            payslip = HrPayslip(
                payroll_run_id=run.id,
                hospital_id=scoped_hid,
                staff_id=s.staff_id,
                period_year=payload.period_year,
                period_month=payload.period_month,
                currency=s.currency,
                attended_days=_q2(attended_days),
                approved_leave_days=_q2(approved_leave_days),
                authorized_overtime_hours=_q2(authorized_ot_hours),
                base_prorated_pay=base_prorated_pay,
                allowances_total=allowances_total,
                overtime_pay=overtime_pay,
                gross_pay=gross_pay,
                deductions_total=deductions_total,
                net_pay=net_pay,
                line_breakdown={
                    "working_days_basis": s.working_days_basis,
                    "payable_days": str(payable_days),
                    "allowances": {k: str(v) for k, v in allowance_map.items()},
                    "deductions": {k: str(v) for k, v in deduction_map.items()},
                },
                jurisdiction_compliance_notice=s.tax_jurisdiction_note,
                status=PayrollRunStatus.DRAFT.value,
            )
            self.db.add(payslip)
            total_gross += gross_pay
            total_deductions += deductions_total
            total_net += net_pay

        run.total_gross = _q2(total_gross)
        run.total_deductions = _q2(total_deductions)
        run.total_net = _q2(total_net)

        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Duplicate payslip detected for period",
            ) from exc

        await self._log_audit(
            actor,
            "HR_PAYROLL_GENERATED",
            "hr_payroll_runs",
            str(run.id),
            {"period": f"{payload.period_year}-{payload.period_month:02d}", "total_net": str(run.total_net)},
        )
        await self.db.commit()
        await self.db.refresh(run)
        return PayrollRunOut.model_validate(run)

    async def approve_payroll_run(self, actor: User, run_id: uuid.UUID) -> PayrollRunOut:
        run = await self.db.get(HrPayrollRun, run_id)
        if not run:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payroll run not found")
        is_global, scoped_hid = await self._require_hr_scope(actor, run.hospital_id)
        if not is_global and run.hospital_id != scoped_hid:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital payroll approval forbidden")
        if run.status == PayrollRunStatus.APPROVED.value:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Payroll run is already approved")

        run.status = PayrollRunStatus.APPROVED.value
        run.approved_by_user_id = actor.id
        run.approved_at = _now_utc()

        slips = (
            await self.db.execute(select(HrPayslip).where(HrPayslip.payroll_run_id == run.id))
        ).scalars().all()
        for slip in slips:
            slip.status = "ISSUED"

        await self._log_audit(
            actor,
            "HR_PAYROLL_APPROVED",
            "hr_payroll_runs",
            str(run.id),
            {"payslip_count": len(slips), "total_net": str(run.total_net)},
        )
        await self.db.commit()
        await self.db.refresh(run)
        return PayrollRunOut.model_validate(run)

    async def list_payslips(
        self,
        actor: User,
        *,
        run_id: uuid.UUID | None = None,
        self_only: bool = False,
    ) -> list[PayslipOut]:
        stmt = select(HrPayslip).order_by(desc(HrPayslip.period_year), desc(HrPayslip.period_month))
        if self_only or actor.effective_role not in HR_MANAGERS:
            my_staff = await self._resolve_employee_self_staff(actor)
            stmt = stmt.where(HrPayslip.staff_id == my_staff.id)
        else:
            is_global, scoped_hid = await self._require_hr_scope(actor)
            if not is_global:
                stmt = stmt.where(HrPayslip.hospital_id == scoped_hid)
            if run_id is not None:
                stmt = stmt.where(HrPayslip.payroll_run_id == run_id)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [PayslipOut.model_validate(r) for r in rows]

    async def get_payslip(self, actor: User, payslip_id: uuid.UUID) -> PayslipOut:
        slip = await self.db.get(HrPayslip, payslip_id)
        if not slip:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payslip not found")
        if actor.effective_role in HR_MANAGERS:
            is_global, scoped_hid = await self._require_hr_scope(actor, slip.hospital_id)
            if not is_global and slip.hospital_id != scoped_hid:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital payslip access forbidden")
        else:
            my_staff = await self._resolve_employee_self_staff(actor)
            if slip.staff_id != my_staff.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot view another employee's payslip")
        return PayslipOut.model_validate(slip)
