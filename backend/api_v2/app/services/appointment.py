"""MediNexus AI API v2 - Appointment Service.

Encapsulates appointment booking, practitioner schedule discovery,
dual ownership validation, overlap conflict prevention, and cancellation workflows.
"""

from datetime import date, datetime, time, timedelta, timezone
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import (
    ACTIVE_APPOINTMENT_STATUSES,
    Appointment,
    AppointmentStatus,
    AppointmentType,
)
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.doctor_schedule import DoctorScheduleException, DoctorScheduleSlot
from app.models.hospital import Hospital
from app.models.hospital_calendar import HospitalCalendarException
from app.models.hr_quality import HrStaffMember
from app.models.notification import Notification
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.schemas.appointment import (
    AppointmentCancelRequest,
    AppointmentCreate,
    AppointmentListResponse,
    AppointmentRescheduleRequest,
    AppointmentResponse,
    DoctorAvailabilityResponse,
    DoctorScheduleExceptionCreate,
    DoctorScheduleExceptionResponse,
    HospitalCalendarExceptionCreate,
    HospitalCalendarExceptionResponse,
    TimeSlotItem,
)


def _to_naive_utc(dt: datetime) -> datetime:
    """Normalize datetime to naive UTC with zero seconds/microseconds for clean slot matching."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.replace(second=0, microsecond=0)


class AppointmentService:
    """Service orchestrating clinical appointment lifecycle and schedule availability."""

    def __init__(self, db: AsyncSession):
        self.db = db

    def _build_appointment_response(
        self,
        appointment: Appointment,
        patient_user: User | None = None,
        doctor_profile: DoctorProfile | None = None,
        doctor_user: User | None = None,
        include_doctor_notes: bool = True,
    ) -> AppointmentResponse:
        """Compose a sanitized, detailed AppointmentResponse."""
        pu = patient_user or appointment.patient
        dp = doctor_profile or appointment.doctor
        du = doctor_user or (dp.user if dp else None)

        return AppointmentResponse(
            id=appointment.id,
            patient_user_id=appointment.patient_user_id,
            patient_name=pu.full_name if pu else None,
            doctor_id=appointment.doctor_id,
            doctor_name=du.full_name if du else None,
            doctor_specialty=dp.specialty if dp else None,
            start_time=appointment.start_time,
            end_time=appointment.end_time,
            status=appointment.status,
            appointment_type=appointment.appointment_type,
            reason=appointment.reason,
            patient_notes=appointment.patient_notes,
            doctor_notes=appointment.doctor_notes if include_doctor_notes else None,
            created_at=appointment.created_at,
            updated_at=appointment.updated_at,
        )

    async def book_appointment(
        self,
        current_user: User,
        data: AppointmentCreate,
    ) -> AppointmentResponse:
        """Book a clinical appointment strictly bound to the authenticated patient."""
        # 1. Verify user has patient role
        if current_user.role != Role.PATIENT:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only patients can book appointments",
            )

        # 2. Check patient profile exists
        patient_stmt = select(PatientProfile).where(PatientProfile.user_id == current_user.id)
        patient_profile = (await self.db.execute(patient_stmt)).scalar_one_or_none()
        if patient_profile is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Patient profile must be created before booking appointments",
            )

        # 3. Verify doctor exists and is verified (row-locked per doctor to prevent double-booking races)
        doc_stmt = (
            select(DoctorProfile, User)
            .join(User, User.id == DoctorProfile.user_id)
            .where(DoctorProfile.id == data.doctor_id)
            .with_for_update(of=DoctorProfile)
        )
        doc_row = (await self.db.execute(doc_stmt)).first()
        if doc_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor not found",
            )
        doctor, doc_user = doc_row

        if doctor.verification != VerificationStatus.VERIFIED:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor is not verified or available for appointments",
            )

        # 4. Normalize and validate requested start and end times
        start = _to_naive_utc(data.start_time)
        if data.end_time:
            end = _to_naive_utc(data.end_time)
        else:
            slot_mins = doctor.slot_minutes if doctor.slot_minutes > 0 else 30
            end = start + timedelta(minutes=slot_mins)

        if start >= end:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Appointment end time must be after start time",
            )

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if start <= now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Appointment time must be in the future",
            )

        # 5. Check doctor schedule exceptions (leaves/absences)
        target_date = start.date()
        exc_stmt = select(DoctorScheduleException).where(
            DoctorScheduleException.doctor_id == doctor.id,
            DoctorScheduleException.exception_date == target_date,
        )
        exception = (await self.db.execute(exc_stmt)).scalar_one_or_none()
        if exception and not exception.is_available:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Doctor is unavailable on this date due to scheduled leave",
            )

        # 5b. Check hospital calendar exceptions (facility closures/holidays)
        if doctor.hospital_id:
            hosp_exc_stmt = select(HospitalCalendarException).where(
                HospitalCalendarException.hospital_id == doctor.hospital_id,
                HospitalCalendarException.exception_date == target_date,
            )
            hosp_exception = (await self.db.execute(hosp_exc_stmt)).scalar_one_or_none()
            if hosp_exception and hosp_exception.is_closed:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Hospital facility is closed on this date",
                )

        # 6. Validate doctor working hours or explicit slots
        day_of_week = target_date.weekday()
        slot_stmt = select(DoctorScheduleSlot).where(
            DoctorScheduleSlot.doctor_id == doctor.id,
            DoctorScheduleSlot.day_of_week == day_of_week,
        )
        custom_slots = (await self.db.execute(slot_stmt)).scalars().all()

        if custom_slots:
            available_slots = [s for s in custom_slots if s.is_available]
            if not available_slots:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Doctor has no available schedule slots on this day",
                )
            req_start_str = f"{start.hour:02d}:{start.minute:02d}"
            req_end_str = f"{end.hour:02d}:{end.minute:02d}"
            fits = any(s.start_time <= req_start_str and s.end_time >= req_end_str for s in available_slots)
            if not fits:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Appointment time is outside the doctor's scheduled working hours",
                )
        else:
            # Fallback to doctor's default working hours in DoctorProfile
            start_minutes = start.hour * 60 + start.minute
            end_minutes = end.hour * 60 + end.minute
            work_start = doctor.work_start_hour * 60
            work_end = doctor.work_end_hour * 60

            if start_minutes < work_start or end_minutes > work_end:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Appointment time is outside the doctor's working hours",
                )

        # 7. Check for overlapping conflicting appointments
        overlap_stmt = (
            select(func.count())
            .select_from(Appointment)
            .where(
                Appointment.doctor_id == doctor.id,
                Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES),
                Appointment.start_time < end,
                Appointment.end_time > start,
            )
        )
        overlap_count = (await self.db.execute(overlap_stmt)).scalar_one()
        if overlap_count > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This time slot is already booked",
            )

        # 8. Create appointment with initial status PENDING
        appointment = Appointment(
            patient_user_id=current_user.id,
            doctor_id=doctor.id,
            start_time=start,
            end_time=end,
            status=AppointmentStatus.PENDING,
            reason=data.reason.strip() if data.reason else None,
            appointment_type=data.appointment_type.strip() if data.appointment_type else "CONSULTATION",
            patient_notes=data.patient_notes.strip() if data.patient_notes else None,
        )

        self.db.add(appointment)
        await self.db.commit()
        await self.db.refresh(appointment)

        return self._build_appointment_response(
            appointment,
            patient_user=current_user,
            doctor_profile=doctor,
            doctor_user=doc_user,
            include_doctor_notes=False,
        )

    async def get_doctor_availability(
        self,
        doctor_id: uuid.UUID,
        target_date: date,
    ) -> DoctorAvailabilityResponse:
        """Generate structured schedule slots and availability flags for a practitioner on a given date."""
        # 1. Verify doctor exists and is verified
        doc_stmt = (
            select(DoctorProfile, User)
            .join(User, User.id == DoctorProfile.user_id)
            .where(DoctorProfile.id == doctor_id)
        )
        doc_row = (await self.db.execute(doc_stmt)).first()
        if doc_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor not found",
            )
        doctor, doc_user = doc_row

        if doctor.verification != VerificationStatus.VERIFIED:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor is not verified or available for appointments",
            )

        # 2. Check for schedule exceptions (full-day leaves)
        exc_stmt = select(DoctorScheduleException).where(
            DoctorScheduleException.doctor_id == doctor.id,
            DoctorScheduleException.exception_date == target_date,
        )
        exception = (await self.db.execute(exc_stmt)).scalar_one_or_none()
        if exception and not exception.is_available:
            return DoctorAvailabilityResponse(
                doctor_id=doctor.id,
                doctor_name=doc_user.full_name,
                date=target_date.isoformat(),
                available_slots=[],
            )

        # 2b. Check for hospital calendar exceptions (full-day facility closure)
        if doctor.hospital_id:
            hosp_exc_stmt = select(HospitalCalendarException).where(
                HospitalCalendarException.hospital_id == doctor.hospital_id,
                HospitalCalendarException.exception_date == target_date,
            )
            hosp_exception = (await self.db.execute(hosp_exc_stmt)).scalar_one_or_none()
            if hosp_exception and hosp_exception.is_closed:
                return DoctorAvailabilityResponse(
                    doctor_id=doctor.id,
                    doctor_name=doc_user.full_name,
                    date=target_date.isoformat(),
                    available_slots=[],
                )

        # 3. Determine schedule ranges (custom slots or default hours)
        day_of_week = target_date.weekday()
        slot_stmt = select(DoctorScheduleSlot).where(
            DoctorScheduleSlot.doctor_id == doctor.id,
            DoctorScheduleSlot.day_of_week == day_of_week,
        )
        custom_slots = (await self.db.execute(slot_stmt)).scalars().all()

        time_ranges: list[tuple[str, str, int]] = []
        if custom_slots:
            available_custom = [s for s in custom_slots if s.is_available]
            for s in available_custom:
                time_ranges.append((s.start_time, s.end_time, s.slot_duration))
        else:
            slot_duration = doctor.slot_minutes if doctor.slot_minutes > 0 else 30
            start_str = f"{doctor.work_start_hour:02d}:00"
            end_str = f"{doctor.work_end_hour:02d}:00"
            time_ranges.append((start_str, end_str, slot_duration))

        # 4. Fetch existing active bookings for that day
        day_start = datetime(target_date.year, target_date.month, target_date.day, 0, 0, 0)
        day_end = datetime(target_date.year, target_date.month, target_date.day, 23, 59, 59)

        appts_stmt = select(Appointment).where(
            Appointment.doctor_id == doctor.id,
            Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES),
            Appointment.start_time <= day_end,
            Appointment.end_time >= day_start,
        )
        existing_appts = (await self.db.execute(appts_stmt)).scalars().all()

        # 5. Build time slots and test overlaps
        slots_list: list[TimeSlotItem] = []
        for range_start_str, range_end_str, slot_dur in time_ranges:
            try:
                sh, sm = map(int, range_start_str.split(":"))
                eh, em = map(int, range_end_str.split(":"))
            except ValueError:
                continue

            current_mins = sh * 60 + sm
            end_mins = eh * 60 + em

            while current_mins + slot_dur <= end_mins:
                slot_sh, slot_sm = divmod(current_mins, 60)
                slot_eh, slot_em = divmod(current_mins + slot_dur, 60)
                s_str = f"{slot_sh:02d}:{slot_sm:02d}"
                e_str = f"{slot_eh:02d}:{slot_em:02d}"

                slot_dt_start = datetime(target_date.year, target_date.month, target_date.day, slot_sh, slot_sm)
                slot_dt_end = datetime(target_date.year, target_date.month, target_date.day, slot_eh, slot_em)

                is_booked = any(
                    a.start_time < slot_dt_end and a.end_time > slot_dt_start
                    for a in existing_appts
                )

                slots_list.append(TimeSlotItem(start_time=s_str, end_time=e_str, available=not is_booked))
                current_mins += slot_dur

        return DoctorAvailabilityResponse(
            doctor_id=doctor.id,
            doctor_name=doc_user.full_name,
            date=target_date.isoformat(),
            available_slots=slots_list,
        )

    async def list_patient_appointments(
        self,
        current_user: User,
        page: int = 1,
        page_size: int = 20,
        status_filter: AppointmentStatus | None = None,
        date_filter: date | None = None,
    ) -> AppointmentListResponse:
        """List appointments belonging strictly to the authenticated patient."""
        q = (
            select(Appointment, DoctorProfile, User)
            .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
            .join(User, User.id == DoctorProfile.user_id)
            .where(Appointment.patient_user_id == current_user.id)
        )

        if status_filter:
            q = q.where(Appointment.status == status_filter)

        if date_filter:
            day_start = datetime(date_filter.year, date_filter.month, date_filter.day, 0, 0, 0)
            day_end = datetime(date_filter.year, date_filter.month, date_filter.day, 23, 59, 59)
            q = q.where(Appointment.start_time >= day_start, Appointment.start_time <= day_end)

        count_stmt = select(func.count()).select_from(q.subquery())
        total = (await self.db.execute(count_stmt)).scalar_one()

        stmt = q.order_by(Appointment.start_time.desc()).offset((page - 1) * page_size).limit(page_size)
        rows = (await self.db.execute(stmt)).all()

        items = [
            self._build_appointment_response(
                appointment=a,
                patient_user=current_user,
                doctor_profile=dp,
                doctor_user=du,
                include_doctor_notes=False,
            )
            for a, dp, du in rows
        ]

        return AppointmentListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )

    async def list_doctor_appointments(
        self,
        current_user: User,
        page: int = 1,
        page_size: int = 20,
        status_filter: AppointmentStatus | None = None,
        date_filter: date | None = None,
    ) -> AppointmentListResponse:
        """List appointments assigned strictly to the authenticated doctor."""
        doc_stmt = select(DoctorProfile).where(DoctorProfile.user_id == current_user.id)
        doctor = (await self.db.execute(doc_stmt)).scalar_one_or_none()
        if doctor is None:
            return AppointmentListResponse(items=[], total=0, page=page, page_size=page_size)

        q = (
            select(Appointment, User)
            .join(User, User.id == Appointment.patient_user_id)
            .where(Appointment.doctor_id == doctor.id)
        )

        if status_filter:
            q = q.where(Appointment.status == status_filter)

        if date_filter:
            day_start = datetime(date_filter.year, date_filter.month, date_filter.day, 0, 0, 0)
            day_end = datetime(date_filter.year, date_filter.month, date_filter.day, 23, 59, 59)
            q = q.where(Appointment.start_time >= day_start, Appointment.start_time <= day_end)

        count_stmt = select(func.count()).select_from(q.subquery())
        total = (await self.db.execute(count_stmt)).scalar_one()

        stmt = q.order_by(Appointment.start_time.asc()).offset((page - 1) * page_size).limit(page_size)
        rows = (await self.db.execute(stmt)).all()

        items = [
            self._build_appointment_response(
                appointment=a,
                patient_user=pu,
                doctor_profile=doctor,
                doctor_user=current_user,
                include_doctor_notes=True,
            )
            for a, pu in rows
        ]

        return AppointmentListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )

    async def list_shift_appointments(
        self,
        current_user: User,
        page: int = 1,
        page_size: int = 20,
        status_filter: AppointmentStatus | None = None,
        date_filter: date | None = None,
    ) -> AppointmentListResponse:
        """List facility-scoped appointments for nurses, hospital admins, or assigned doctors."""
        role = current_user.effective_role
        if role == Role.DOCTOR:
            return await self.list_doctor_appointments(
                current_user=current_user,
                page=page,
                page_size=page_size,
                status_filter=status_filter,
                date_filter=date_filter,
            )

        from sqlalchemy.orm import aliased

        patient_u = aliased(User)
        doctor_u = aliased(User)
        q = (
            select(Appointment, DoctorProfile, patient_u, doctor_u)
            .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
            .join(patient_u, patient_u.id == Appointment.patient_user_id)
            .join(doctor_u, doctor_u.id == DoctorProfile.user_id)
        )

        if role == Role.NURSE:
            staff_hids = list(
                (
                    await self.db.execute(
                        select(HrStaffMember.hospital_id).where(
                            HrStaffMember.user_id == current_user.id,
                            HrStaffMember.hospital_id.is_not(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
            if not staff_hids:
                return AppointmentListResponse(items=[], total=0, page=page, page_size=page_size)
            q = q.where(DoctorProfile.hospital_id.in_(staff_hids))
        elif role == Role.HOSPITAL_ADMIN:
            owned_hids = list(
                (
                    await self.db.execute(
                        select(Hospital.id).where(Hospital.admin_user_id == current_user.id)
                    )
                )
                .scalars()
                .all()
            )
            if not owned_hids:
                return AppointmentListResponse(items=[], total=0, page=page, page_size=page_size)
            q = q.where(DoctorProfile.hospital_id.in_(owned_hids))
        elif role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for facility shift appointments",
            )

        if status_filter:
            q = q.where(Appointment.status == status_filter)
        if date_filter:
            day_start = datetime(date_filter.year, date_filter.month, date_filter.day, 0, 0, 0)
            day_end = datetime(date_filter.year, date_filter.month, date_filter.day, 23, 59, 59)
            q = q.where(Appointment.start_time >= day_start, Appointment.start_time <= day_end)

        total = int((await self.db.execute(select(func.count()).select_from(q.subquery()))).scalar_one() or 0)
        rows = (
            await self.db.execute(
                q.order_by(Appointment.start_time.asc()).offset((page - 1) * page_size).limit(page_size)
            )
        ).all()

        items = [
            self._build_appointment_response(
                appointment=appt,
                patient_user=pat_u,
                doctor_profile=doc_prof,
                doctor_user=doc_u,
                include_doctor_notes=True,
            )
            for appt, doc_prof, pat_u, doc_u in rows
        ]
        return AppointmentListResponse(items=items, total=total, page=page, page_size=page_size)

    async def get_appointment_by_id(
        self,
        current_user: User,
        appointment_id: uuid.UUID,
    ) -> AppointmentResponse:
        """Retrieve a single appointment enforcing dual ownership validation."""
        q = (
            select(Appointment, DoctorProfile, User)
            .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
            .join(User, User.id == DoctorProfile.user_id)
            .where(Appointment.id == appointment_id)
            .with_for_update(of=DoctorProfile)
        )
        row = (await self.db.execute(q)).first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Appointment not found",
            )
        appointment, doctor, doc_user = row

        # Enforce dual ownership
        actor_role = current_user.effective_role
        is_patient = actor_role == Role.PATIENT and appointment.patient_user_id == current_user.id
        is_doctor = actor_role == Role.DOCTOR and doctor.user_id == current_user.id

        if not (is_patient or is_doctor):
            # Return 404 to prevent resource enumeration
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Appointment not found",
            )

        return self._build_appointment_response(
            appointment=appointment,
            doctor_profile=doctor,
            doctor_user=doc_user,
            include_doctor_notes=is_doctor,
        )

    async def cancel_appointment(
        self,
        current_user: User,
        appointment_id: uuid.UUID,
        data: AppointmentCancelRequest | None = None,
    ) -> AppointmentResponse:
        """Cancel an appointment subject to strict dual ownership and state transitions."""
        q = (
            select(Appointment, DoctorProfile, User)
            .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
            .join(User, User.id == DoctorProfile.user_id)
            .where(Appointment.id == appointment_id)
            .with_for_update(of=DoctorProfile)
        )
        row = (await self.db.execute(q)).first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Appointment not found",
            )
        appointment, doctor, doc_user = row

        # Enforce dual ownership
        actor_role = current_user.effective_role
        is_patient = actor_role == Role.PATIENT and appointment.patient_user_id == current_user.id
        is_doctor = actor_role == Role.DOCTOR and doctor.user_id == current_user.id

        if not (is_patient or is_doctor):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Appointment not found",
            )

        # Enforce state transition rules
        if appointment.status == AppointmentStatus.CANCELLED:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Appointment is already cancelled",
            )

        if appointment.status == AppointmentStatus.COMPLETED:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot cancel a completed appointment",
            )

        if appointment.status not in (
            AppointmentStatus.PENDING,
            AppointmentStatus.CONFIRMED,
            AppointmentStatus.CHECKED_IN,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot cancel appointment with status {appointment.status.value}",
            )

        # Apply cancellation
        appointment.status = AppointmentStatus.CANCELLED
        if data and data.cancellation_reason:
            note = f"Cancellation Reason: {data.cancellation_reason.strip()}"
            if is_doctor:
                appointment.doctor_notes = f"{appointment.doctor_notes}\n{note}".strip() if appointment.doctor_notes else note
            else:
                appointment.patient_notes = f"{appointment.patient_notes}\n{note}".strip() if appointment.patient_notes else note

        await self.db.commit()
        await self.db.refresh(appointment)

        return self._build_appointment_response(
            appointment=appointment,
            doctor_profile=doctor,
            doctor_user=doc_user,
            include_doctor_notes=is_doctor,
        )

    # -------------------------------------------------------------------------
    # Appointment Rescheduling
    # -------------------------------------------------------------------------

    async def reschedule_appointment(
        self,
        current_user: User,
        appointment_id: uuid.UUID,
        data: AppointmentRescheduleRequest,
    ) -> AppointmentResponse:
        """Reschedule an active appointment validating ownership, boundaries, conflicts, and exceptions."""
        q = (
            select(Appointment, DoctorProfile, User)
            .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
            .join(User, User.id == DoctorProfile.user_id)
            .where(Appointment.id == appointment_id)
            .with_for_update(of=DoctorProfile)
        )
        row = (await self.db.execute(q)).first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Appointment not found",
            )
        appointment, doctor, doc_user = row

        patient_user = await self.db.get(User, appointment.patient_user_id)

        # Enforce role-based ownership and permissions
        actor_role = current_user.effective_role
        is_patient = actor_role == Role.PATIENT and appointment.patient_user_id == current_user.id
        is_doctor = actor_role == Role.DOCTOR and doctor.user_id == current_user.id
        is_system_admin = actor_role == Role.SYSTEM_ADMIN

        is_hospital_admin = False
        if actor_role == Role.HOSPITAL_ADMIN:
            if doctor.hospital_id:
                hosp = await self.db.get(Hospital, doctor.hospital_id)
                if hosp and hosp.admin_user_id == current_user.id:
                    is_hospital_admin = True

        if not (is_patient or is_doctor or is_hospital_admin or is_system_admin):
            if actor_role == Role.PATIENT:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Appointment not found",
                )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions to reschedule this appointment",
            )

        # Enforce state transition rules
        if appointment.status == AppointmentStatus.CANCELLED:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot reschedule a cancelled appointment",
            )
        if appointment.status == AppointmentStatus.COMPLETED:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot reschedule a completed appointment",
            )
        if appointment.status not in (
            AppointmentStatus.PENDING,
            AppointmentStatus.CONFIRMED,
            AppointmentStatus.CHECKED_IN,
            AppointmentStatus.RESCHEDULED,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot reschedule appointment with status {appointment.status.value}",
            )

        # Normalize and validate new start/end times
        new_start = _to_naive_utc(data.new_start_time)
        slot_mins = doctor.slot_minutes if doctor.slot_minutes > 0 else 30
        if data.new_end_time:
            new_end = _to_naive_utc(data.new_end_time)
        else:
            new_end = new_start + timedelta(minutes=slot_mins)

        if new_start >= new_end:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Appointment end time must be after start time",
            )

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if new_start <= now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Appointment time must be in the future",
            )

        target_date = new_start.date()

        # Doctor leave / schedule exceptions
        exc_stmt = select(DoctorScheduleException).where(
            DoctorScheduleException.doctor_id == doctor.id,
            DoctorScheduleException.exception_date == target_date,
        )
        exception = (await self.db.execute(exc_stmt)).scalar_one_or_none()
        if exception and not exception.is_available:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Doctor is unavailable on this date due to scheduled leave",
            )

        # Hospital calendar exceptions
        if doctor.hospital_id:
            hosp_exc_stmt = select(HospitalCalendarException).where(
                HospitalCalendarException.hospital_id == doctor.hospital_id,
                HospitalCalendarException.exception_date == target_date,
            )
            hosp_exception = (await self.db.execute(hosp_exc_stmt)).scalar_one_or_none()
            if hosp_exception and hosp_exception.is_closed:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Hospital facility is closed on this date",
                )

        # Validate working hours or explicit slots
        day_of_week = target_date.weekday()
        slot_stmt = select(DoctorScheduleSlot).where(
            DoctorScheduleSlot.doctor_id == doctor.id,
            DoctorScheduleSlot.day_of_week == day_of_week,
        )
        custom_slots = (await self.db.execute(slot_stmt)).scalars().all()

        if custom_slots:
            available_slots = [s for s in custom_slots if s.is_available]
            if not available_slots:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Doctor has no available schedule slots on this day",
                )
            req_start_str = f"{new_start.hour:02d}:{new_start.minute:02d}"
            req_end_str = f"{new_end.hour:02d}:{new_end.minute:02d}"
            fits = any(s.start_time <= req_start_str and s.end_time >= req_end_str for s in available_slots)
            if not fits:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Appointment time is outside the doctor's scheduled working hours",
                )
        else:
            start_minutes = new_start.hour * 60 + new_start.minute
            end_minutes = new_end.hour * 60 + new_end.minute
            work_start = doctor.work_start_hour * 60
            work_end = doctor.work_end_hour * 60

            if start_minutes < work_start or end_minutes > work_end:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Appointment time is outside the doctor's working hours",
                )

        # Conflict & Overlap Check (Double-Booking Protection)
        # Excludes this appointment itself from the overlap check
        overlap_stmt = (
            select(func.count())
            .select_from(Appointment)
            .where(
                Appointment.id != appointment.id,
                Appointment.doctor_id == doctor.id,
                Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES),
                Appointment.start_time < new_end,
                Appointment.end_time > new_start,
            )
        )
        overlap_count = (await self.db.execute(overlap_stmt)).scalar_one()
        if overlap_count > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This time slot is already booked",
            )

        # Apply rescheduling
        old_start_str = appointment.start_time.strftime("%Y-%m-%d %H:%M UTC")
        new_start_str = new_start.strftime("%Y-%m-%d %H:%M UTC")
        history_note = f"Rescheduled from {old_start_str} to {new_start_str}."
        if data.reason:
            history_note += f" Reason: {data.reason.strip()}"

        if is_doctor or is_hospital_admin or is_system_admin:
            appointment.doctor_notes = f"{appointment.doctor_notes}\n{history_note}".strip() if appointment.doctor_notes else history_note
        else:
            appointment.patient_notes = f"{appointment.patient_notes}\n{history_note}".strip() if appointment.patient_notes else history_note

        appointment.start_time = new_start
        appointment.end_time = new_end
        appointment.status = AppointmentStatus.RESCHEDULED

        # In-App Notifications
        try:
            patient_notif = Notification(
                user_id=appointment.patient_user_id,
                type="APPOINTMENT_RESCHEDULED",
                title="Appointment Rescheduled",
                message=f"Your appointment with Dr. {doc_user.full_name} has been rescheduled to {new_start_str}.",
                channel="IN_APP",
                is_read=False,
            )
            doctor_notif = Notification(
                user_id=doc_user.id,
                type="APPOINTMENT_RESCHEDULED",
                title="Appointment Rescheduled",
                message=f"Appointment with patient {patient_user.full_name if patient_user else 'Patient'} has been rescheduled to {new_start_str}.",
                channel="IN_APP",
                is_read=False,
            )
            self.db.add(patient_notif)
            self.db.add(doctor_notif)
        except Exception:
            pass

        await self.db.commit()
        await self.db.refresh(appointment)

        return self._build_appointment_response(
            appointment=appointment,
            patient_user=patient_user,
            doctor_profile=doctor,
            doctor_user=doc_user,
            include_doctor_notes=(not is_patient),
        )

    # -------------------------------------------------------------------------
    # Doctor Schedule & Leave Exceptions
    # -------------------------------------------------------------------------

    async def create_doctor_schedule_exception(
        self,
        current_user: User,
        doctor_id: uuid.UUID | None,
        data: DoctorScheduleExceptionCreate,
    ) -> DoctorScheduleExceptionResponse:
        """Create practitioner absence or leave exception."""
        # Determine target doctor
        target_doc_id = doctor_id or data.doctor_id
        if current_user.role == Role.DOCTOR:
            own_doc = (await self.db.execute(
                select(DoctorProfile).where(DoctorProfile.user_id == current_user.id)
            )).scalar_one_or_none()
            if not own_doc:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor profile not found")
            if target_doc_id and target_doc_id != own_doc.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot create exceptions for another doctor")
            target_doc_id = own_doc.id
        elif current_user.role == Role.HOSPITAL_ADMIN:
            if not target_doc_id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="doctor_id is required")
            # Verify doctor belongs to hospital
            doc = await self.db.get(DoctorProfile, target_doc_id)
            if not doc:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found")
            if doc.hospital_id:
                hosp = await self.db.get(Hospital, doc.hospital_id)
                if not hosp or hosp.admin_user_id != current_user.id:
                    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Doctor does not belong to your hospital")
        elif current_user.role == Role.SYSTEM_ADMIN:
            if not target_doc_id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="doctor_id is required")
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to manage schedule exceptions")

        exception = DoctorScheduleException(
            doctor_id=target_doc_id,
            exception_date=data.exception_date,
            reason=data.reason.strip(),
            exception_type=data.exception_type.strip(),
            start_time=data.start_time,
            end_time=data.end_time,
            is_available=data.is_available,
        )
        self.db.add(exception)
        await self.db.commit()
        await self.db.refresh(exception)
        return DoctorScheduleExceptionResponse.model_validate(exception)

    async def list_doctor_schedule_exceptions(
        self,
        doctor_id: uuid.UUID,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> list[DoctorScheduleExceptionResponse]:
        """List schedule exceptions for a doctor."""
        stmt = (
            select(DoctorScheduleException)
            .where(DoctorScheduleException.doctor_id == doctor_id)
        )
        if from_date:
            stmt = stmt.where(DoctorScheduleException.exception_date >= from_date)
        if to_date:
            stmt = stmt.where(DoctorScheduleException.exception_date <= to_date)
        stmt = stmt.order_by(DoctorScheduleException.exception_date.asc())
        res = await self.db.execute(stmt)
        exceptions = res.scalars().all()
        return [DoctorScheduleExceptionResponse.model_validate(e) for e in exceptions]

    async def delete_doctor_schedule_exception(
        self,
        current_user: User,
        exception_id: uuid.UUID,
    ) -> dict[str, str]:
        """Delete an existing schedule exception."""
        exc = await self.db.get(DoctorScheduleException, exception_id)
        if not exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule exception not found")

        # Authorization check
        if current_user.role == Role.DOCTOR:
            doc = await self.db.get(DoctorProfile, exc.doctor_id)
            if not doc or doc.user_id != current_user.id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete another practitioner's leave exception")
        elif current_user.role == Role.HOSPITAL_ADMIN:
            doc = await self.db.get(DoctorProfile, exc.doctor_id)
            if doc and doc.hospital_id:
                hosp = await self.db.get(Hospital, doc.hospital_id)
                if not hosp or hosp.admin_user_id != current_user.id:
                    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Doctor does not belong to your hospital")
        elif current_user.role != Role.SYSTEM_ADMIN:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized")

        await self.db.delete(exc)
        await self.db.commit()
        return {"message": "Schedule exception deleted successfully"}

    # -------------------------------------------------------------------------
    # Hospital Calendar Exceptions
    # -------------------------------------------------------------------------

    async def create_hospital_calendar_exception(
        self,
        current_user: User,
        hospital_id: uuid.UUID,
        data: HospitalCalendarExceptionCreate,
    ) -> HospitalCalendarExceptionResponse:
        """Create a hospital facility calendar exception (e.g. holiday or closure)."""
        hospital = await self.db.get(Hospital, hospital_id)
        if not hospital:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")

        # Verify hospital admin authorization
        if current_user.role == Role.HOSPITAL_ADMIN and hospital.admin_user_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized: You do not manage this hospital")
        elif current_user.role not in (Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Hospital Admin authorization required")

        exception = HospitalCalendarException(
            hospital_id=hospital_id,
            exception_date=data.exception_date,
            reason=data.reason.strip(),
            exception_type=data.exception_type.strip(),
            is_closed=data.is_closed,
        )
        self.db.add(exception)
        await self.db.commit()
        await self.db.refresh(exception)
        return HospitalCalendarExceptionResponse.model_validate(exception)

    async def list_hospital_calendar_exceptions(
        self,
        hospital_id: uuid.UUID,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> list[HospitalCalendarExceptionResponse]:
        """List calendar exceptions for a hospital."""
        stmt = (
            select(HospitalCalendarException)
            .where(HospitalCalendarException.hospital_id == hospital_id)
        )
        if from_date:
            stmt = stmt.where(HospitalCalendarException.exception_date >= from_date)
        if to_date:
            stmt = stmt.where(HospitalCalendarException.exception_date <= to_date)
        stmt = stmt.order_by(HospitalCalendarException.exception_date.asc())
        res = await self.db.execute(stmt)
        exceptions = res.scalars().all()
        return [HospitalCalendarExceptionResponse.model_validate(e) for e in exceptions]

    async def delete_hospital_calendar_exception(
        self,
        current_user: User,
        exception_id: uuid.UUID,
    ) -> dict[str, str]:
        """Delete an existing hospital calendar exception."""
        exc = await self.db.get(HospitalCalendarException, exception_id)
        if not exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Calendar exception not found")

        hospital = await self.db.get(Hospital, exc.hospital_id)
        if current_user.role == Role.HOSPITAL_ADMIN and (not hospital or hospital.admin_user_id != current_user.id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to delete this calendar exception")
        elif current_user.role not in (Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized")

        await self.db.delete(exc)
        await self.db.commit()
        return {"message": "Calendar exception deleted successfully"}

    # -------------------------------------------------------------------------
    # Lifecycle Status Transitions (Check-In, Complete, Status Update)
    # -------------------------------------------------------------------------

    async def _load_authorized_appointment_for_clinical_action(
        self,
        current_user: User,
        appointment_id: uuid.UUID,
        *,
        allow_hospital_admin: bool = True,
        allow_nurse: bool = False,
    ) -> tuple[Appointment, DoctorProfile, User]:
        """Fetch appointment + doctor and enforce strict doctor/hospital/admin/nurse ownership."""
        q = (
            select(Appointment, DoctorProfile, User)
            .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
            .join(User, User.id == DoctorProfile.user_id)
            .where(Appointment.id == appointment_id)
            .with_for_update(of=DoctorProfile)
        )
        row = (await self.db.execute(q)).first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Appointment not found",
            )
        appointment, doctor, doc_user = row

        role = current_user.effective_role
        is_assigned_doctor = role == Role.DOCTOR and doctor.user_id == current_user.id
        is_system_admin = role == Role.SYSTEM_ADMIN
        is_facility_admin = False
        if allow_hospital_admin and role == Role.HOSPITAL_ADMIN and doctor.hospital_id:
            hospital = await self.db.get(Hospital, doctor.hospital_id)
            if hospital and hospital.admin_user_id == current_user.id:
                is_facility_admin = True
        is_facility_nurse = False
        if allow_nurse and role == Role.NURSE and doctor.hospital_id:
            nurse_hid = await self.db.scalar(
                select(HrStaffMember.hospital_id)
                .where(
                    HrStaffMember.user_id == current_user.id,
                    HrStaffMember.hospital_id == doctor.hospital_id,
                )
                .limit(1)
            )
            if nurse_hid is not None:
                is_facility_nurse = True

        if not (is_assigned_doctor or is_facility_admin or is_facility_nurse or is_system_admin):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Appointment not found",
            )

        return appointment, doctor, doc_user

    async def check_in_appointment(
        self,
        current_user: User,
        appointment_id: uuid.UUID,
    ) -> AppointmentResponse:
        """Mark a pending, confirmed, or rescheduled appointment as CHECKED_IN."""
        appointment, doctor, doc_user = await self._load_authorized_appointment_for_clinical_action(
            current_user, appointment_id, allow_hospital_admin=True, allow_nurse=True
        )

        if appointment.status not in (
            AppointmentStatus.PENDING,
            AppointmentStatus.CONFIRMED,
            AppointmentStatus.RESCHEDULED,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot check in appointment with status {appointment.status.value}",
            )

        appointment.status = AppointmentStatus.CHECKED_IN
        await self.db.commit()
        await self.db.refresh(appointment)

        return self._build_appointment_response(
            appointment=appointment,
            doctor_profile=doctor,
            doctor_user=doc_user,
            include_doctor_notes=True,
        )

    async def complete_appointment(
        self,
        current_user: User,
        appointment_id: uuid.UUID,
        doctor_notes: str | None = None,
    ) -> AppointmentResponse:
        """Mark an active consultation as COMPLETED with optional practitioner notes."""
        appointment, doctor, doc_user = await self._load_authorized_appointment_for_clinical_action(
            current_user, appointment_id, allow_hospital_admin=False
        )

        if appointment.status not in (
            AppointmentStatus.CONFIRMED,
            AppointmentStatus.CHECKED_IN,
            AppointmentStatus.IN_PROGRESS,
            AppointmentStatus.RESCHEDULED,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot complete appointment with status {appointment.status.value}",
            )

        appointment.status = AppointmentStatus.COMPLETED
        if doctor_notes is not None and doctor_notes.strip():
            appointment.doctor_notes = doctor_notes.strip()

        await self.db.commit()
        await self.db.refresh(appointment)

        return self._build_appointment_response(
            appointment=appointment,
            doctor_profile=doctor,
            doctor_user=doc_user,
            include_doctor_notes=True,
        )

    async def update_appointment_status(
        self,
        current_user: User,
        appointment_id: uuid.UUID,
        target_status: AppointmentStatus,
        *,
        doctor_notes: str | None = None,
        cancellation_reason: str | None = None,
    ) -> AppointmentResponse:
        """Apply validated lifecycle status transition on an appointment."""
        allow_hosp_admin = target_status in (
            AppointmentStatus.CONFIRMED,
            AppointmentStatus.CHECKED_IN,
            AppointmentStatus.NO_SHOW,
            AppointmentStatus.CANCELLED,
        )
        appointment, doctor, doc_user = await self._load_authorized_appointment_for_clinical_action(
            current_user, appointment_id, allow_hospital_admin=allow_hosp_admin
        )

        allowed_transitions: dict[AppointmentStatus, set[AppointmentStatus]] = {
            AppointmentStatus.PENDING: {
                AppointmentStatus.CONFIRMED,
                AppointmentStatus.CHECKED_IN,
                AppointmentStatus.CANCELLED,
            },
            AppointmentStatus.CONFIRMED: {
                AppointmentStatus.CHECKED_IN,
                AppointmentStatus.IN_PROGRESS,
                AppointmentStatus.COMPLETED,
                AppointmentStatus.NO_SHOW,
                AppointmentStatus.CANCELLED,
            },
            AppointmentStatus.RESCHEDULED: {
                AppointmentStatus.CONFIRMED,
                AppointmentStatus.CHECKED_IN,
                AppointmentStatus.IN_PROGRESS,
                AppointmentStatus.COMPLETED,
                AppointmentStatus.NO_SHOW,
                AppointmentStatus.CANCELLED,
            },
            AppointmentStatus.CHECKED_IN: {
                AppointmentStatus.IN_PROGRESS,
                AppointmentStatus.COMPLETED,
                AppointmentStatus.NO_SHOW,
                AppointmentStatus.CANCELLED,
            },
            AppointmentStatus.IN_PROGRESS: {
                AppointmentStatus.COMPLETED,
                AppointmentStatus.CANCELLED,
            },
        }

        if appointment.status == target_status:
            return self._build_appointment_response(
                appointment=appointment,
                doctor_profile=doctor,
                doctor_user=doc_user,
                include_doctor_notes=True,
            )

        valid_targets = allowed_transitions.get(appointment.status, set())
        if target_status not in valid_targets:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot transition appointment from {appointment.status.value} to {target_status.value}",
            )

        appointment.status = target_status
        if doctor_notes is not None and doctor_notes.strip():
            appointment.doctor_notes = doctor_notes.strip()
        if target_status == AppointmentStatus.CANCELLED and cancellation_reason and cancellation_reason.strip():
            note = f"Cancellation Reason: {cancellation_reason.strip()}"
            appointment.doctor_notes = f"{appointment.doctor_notes}\n{note}".strip() if appointment.doctor_notes else note

        await self.db.commit()
        await self.db.refresh(appointment)

        return self._build_appointment_response(
            appointment=appointment,
            doctor_profile=doctor,
            doctor_user=doc_user,
            include_doctor_notes=True,
        )
