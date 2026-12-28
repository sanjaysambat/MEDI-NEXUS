"""MediNexus AI API v2 - Appointments Domain Router.

Provides patient appointment booking, doctor schedule discovery,
dual ownership appointment retrieval, rescheduling, leave management,
hospital calendar exceptions, and cancellation workflows.
"""

from datetime import date, datetime
from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.appointment import AppointmentStatus
from app.models.user import Role, User
from app.schemas.appointment import (
    AppointmentCancelRequest,
    AppointmentCompleteRequest,
    AppointmentCreate,
    AppointmentListResponse,
    AppointmentRescheduleRequest,
    AppointmentResponse,
    AppointmentStatusUpdateRequest,
    DoctorAvailabilityResponse,
    DoctorScheduleExceptionCreate,
    DoctorScheduleExceptionResponse,
    HospitalCalendarExceptionCreate,
    HospitalCalendarExceptionResponse,
)
from app.services.appointment import AppointmentService

router = APIRouter()


@router.post(
    "",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Book Clinical Appointment",
    description="Allows an authenticated patient to book a slot with a verified practitioner.",
)
async def book_appointment(
    data: AppointmentCreate,
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AppointmentResponse:
    """Book a new appointment strictly bound to the authenticated patient identity."""
    service = AppointmentService(db)
    return await service.book_appointment(current_user, data)


@router.get(
    "",
    response_model=AppointmentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Patient Appointments",
    description="Retrieve paginated appointments belonging to the authenticated patient.",
)
async def list_patient_appointments(
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT))],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page (1-100)"),
    status: AppointmentStatus | None = Query(default=None, description="Filter by status"),
    date: date | None = Query(default=None, description="Filter by appointment date (YYYY-MM-DD)"),
) -> AppointmentListResponse:
    """List appointments for the authenticated patient with bounded pagination."""
    service = AppointmentService(db)
    return await service.list_patient_appointments(
        current_user=current_user,
        page=page,
        page_size=page_size,
        status_filter=status,
        date_filter=date,
    )


@router.get(
    "/doctor",
    response_model=AppointmentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Doctor Appointments",
    description="Retrieve paginated clinical appointments assigned to the authenticated doctor.",
)
async def list_doctor_appointments(
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR))],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page (1-100)"),
    status: AppointmentStatus | None = Query(default=None, description="Filter by status"),
    date: date | None = Query(default=None, description="Filter by appointment date (YYYY-MM-DD)"),
) -> AppointmentListResponse:
    """List appointments assigned to the authenticated doctor."""
    service = AppointmentService(db)
    return await service.list_doctor_appointments(
        current_user=current_user,
        page=page,
        page_size=page_size,
        status_filter=status,
        date_filter=date,
    )


@router.get(
    "/nurse/shift",
    response_model=AppointmentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Facility Shift Appointments (Nurse / Staff)",
    description="Retrieve paginated clinical appointments scoped to the authenticated nurse or hospital staff member's bound facility.",
)
async def list_shift_appointments(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.NURSE, Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(default=1, ge=1, description="Page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page (1-100)"),
    status: AppointmentStatus | None = Query(default=None, description="Filter by status"),
    date: date | None = Query(default=None, description="Filter by appointment date (YYYY-MM-DD)"),
) -> AppointmentListResponse:
    """List appointments scoped to facility shift boundaries."""
    service = AppointmentService(db)
    return await service.list_shift_appointments(
        current_user=current_user,
        page=page,
        page_size=page_size,
        status_filter=status,
        date_filter=date,
    )


@router.get(
    "/doctors/{doctor_id}/availability",
    response_model=DoctorAvailabilityResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Doctor Schedule Availability",
    description="Discover available and booked appointment slots for a practitioner on a specific date.",
)
async def get_doctor_availability(
    doctor_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    date: date | None = Query(default=None, description="Target date (defaults to today)"),
    target_date: date | None = Query(default=None, description="Alias for date"),
) -> DoctorAvailabilityResponse:
    """Public read-only schedule availability endpoint returning sanitized slots."""
    service = AppointmentService(db)
    chosen_date = date or target_date or datetime.now().date()
    return await service.get_doctor_availability(doctor_id, chosen_date)


@router.get(
    "/doctors/{doctor_id}/exceptions",
    response_model=list[DoctorScheduleExceptionResponse],
    status_code=status.HTTP_200_OK,
    summary="List Doctor Schedule Exceptions",
    description="List leaves and unavailability periods for a doctor.",
)
async def list_doctor_schedule_exceptions(
    doctor_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    from_date: date | None = Query(default=None, description="Start date filter"),
    to_date: date | None = Query(default=None, description="End date filter"),
) -> list[DoctorScheduleExceptionResponse]:
    """List doctor schedule exceptions."""
    service = AppointmentService(db)
    return await service.list_doctor_schedule_exceptions(doctor_id, from_date=from_date, to_date=to_date)


@router.post(
    "/doctors/{doctor_id}/exceptions",
    response_model=DoctorScheduleExceptionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Doctor Schedule Exception",
    description="Record doctor leave or unavailability period.",
)
async def create_doctor_schedule_exception(
    doctor_id: uuid.UUID,
    data: DoctorScheduleExceptionCreate,
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DoctorScheduleExceptionResponse:
    """Create doctor schedule exception enforcing authorization."""
    service = AppointmentService(db)
    return await service.create_doctor_schedule_exception(current_user, doctor_id, data)


@router.delete(
    "/doctors/exceptions/{exception_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Doctor Schedule Exception",
    description="Delete a doctor leave or unavailability period.",
)
async def delete_doctor_schedule_exception(
    exception_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete a doctor schedule exception."""
    service = AppointmentService(db)
    await service.delete_doctor_schedule_exception(current_user, exception_id)


@router.get(
    "/hospitals/{hospital_id}/calendar-exceptions",
    response_model=list[HospitalCalendarExceptionResponse],
    status_code=status.HTTP_200_OK,
    summary="List Hospital Calendar Exceptions",
    description="List facility closures and holidays.",
)
async def list_hospital_calendar_exceptions(
    hospital_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    from_date: date | None = Query(default=None, description="Start date filter"),
    to_date: date | None = Query(default=None, description="End date filter"),
) -> list[HospitalCalendarExceptionResponse]:
    """List hospital calendar exceptions."""
    service = AppointmentService(db)
    return await service.list_hospital_calendar_exceptions(hospital_id, from_date=from_date, to_date=to_date)


@router.post(
    "/hospitals/{hospital_id}/calendar-exceptions",
    response_model=HospitalCalendarExceptionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Hospital Calendar Exception",
    description="Record a facility closure or holiday.",
)
async def create_hospital_calendar_exception(
    hospital_id: uuid.UUID,
    data: HospitalCalendarExceptionCreate,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> HospitalCalendarExceptionResponse:
    """Create hospital calendar exception."""
    service = AppointmentService(db)
    return await service.create_hospital_calendar_exception(current_user, hospital_id, data)


@router.delete(
    "/hospitals/calendar-exceptions/{exception_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Hospital Calendar Exception",
    description="Delete a facility closure or holiday.",
)
async def delete_hospital_calendar_exception(
    exception_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete a hospital calendar exception."""
    service = AppointmentService(db)
    await service.delete_hospital_calendar_exception(current_user, exception_id)


@router.get(
    "/{appointment_id}",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Single Appointment",
    description="Retrieve a single appointment enforcing dual ownership (patient or assigned doctor only).",
)
async def get_appointment(
    appointment_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT, Role.DOCTOR))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AppointmentResponse:
    """Retrieve an appointment validating dual ownership."""
    service = AppointmentService(db)
    return await service.get_appointment_by_id(current_user, appointment_id)


@router.post(
    "/{appointment_id}/reschedule",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Reschedule Appointment",
    description="Reschedule an active appointment. Permitted for the patient, assigned doctor, or hospital admin.",
)
@router.patch(
    "/{appointment_id}/reschedule",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
async def reschedule_appointment(
    appointment_id: uuid.UUID,
    data: AppointmentRescheduleRequest,
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AppointmentResponse:
    """Reschedule an appointment subject to strict ownership, schedule validation, and conflict detection."""
    service = AppointmentService(db)
    return await service.reschedule_appointment(current_user, appointment_id, data)


@router.post(
    "/{appointment_id}/cancel",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancel Appointment",
    description="Cancel an active appointment. Permitted for the patient or assigned practitioner.",
)
@router.patch(
    "/{appointment_id}/cancel",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
@router.delete(
    "/{appointment_id}",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
async def cancel_appointment(
    appointment_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT, Role.DOCTOR))],
    db: Annotated[AsyncSession, Depends(get_db)],
    data: AppointmentCancelRequest | None = None,
) -> AppointmentResponse:
    """Cancel an appointment subject to strict dual ownership and state transitions."""
    service = AppointmentService(db)
    return await service.cancel_appointment(current_user, appointment_id, data)


@router.post(
    "/{appointment_id}/check-in",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Check In Appointment",
    description="Transition a pending, confirmed, or rescheduled appointment to CHECKED_IN.",
)
async def check_in_appointment(
    appointment_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.DOCTOR, Role.NURSE, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AppointmentResponse:
    """Check in an appointment for consultation."""
    service = AppointmentService(db)
    return await service.check_in_appointment(current_user, appointment_id)


@router.post(
    "/{appointment_id}/complete",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Complete Appointment",
    description="Mark an active appointment consultation as COMPLETED with optional clinician notes.",
)
async def complete_appointment(
    appointment_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
    data: AppointmentCompleteRequest | None = None,
) -> AppointmentResponse:
    """Mark an appointment complete."""
    service = AppointmentService(db)
    return await service.complete_appointment(
        current_user,
        appointment_id,
        doctor_notes=data.doctor_notes if data else None,
    )


@router.patch(
    "/{appointment_id}",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Appointment Status",
    description="Update appointment lifecycle status with strict transition and ownership enforcement.",
)
async def update_appointment_status(
    appointment_id: uuid.UUID,
    data: AppointmentStatusUpdateRequest,
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AppointmentResponse:
    """Update an appointment status."""
    service = AppointmentService(db)
    return await service.update_appointment_status(
        current_user,
        appointment_id,
        data.status,
        doctor_notes=data.doctor_notes,
        cancellation_reason=data.cancellation_reason,
    )
