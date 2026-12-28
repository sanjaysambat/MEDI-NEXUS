"""MediNexus AI API v2 - Hospital and Healthcare Facility Router.

Public hospital directory discovery, proximity distance calculations,
facility departments, clinician affiliations, and administrator management.
"""

from datetime import date
from typing import Annotated, Any
import uuid

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_active_user, get_optional_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.appointment import (
    HospitalCalendarExceptionCreate,
    HospitalCalendarExceptionResponse,
)
from app.schemas.hospital import (
    HospitalCreate,
    HospitalDepartmentCreate,
    HospitalDepartmentResponse,
    HospitalDepartmentUpdate,
    HospitalDetailResponse,
    HospitalDoctorResponse,
    HospitalListResponse,
    HospitalResponse,
    HospitalServiceCreate,
    HospitalServiceResponse,
    HospitalServiceUpdate,
    HospitalStatsResponse,
    HospitalUpdate,
    PaginationMeta,
    SingleHospitalResponse,
)
from app.services.appointment import AppointmentService
from app.services.hospital import HospitalService

router = APIRouter()


# ---------------------------------------------------------------------------
# Public Hospital Directory & Search
# ---------------------------------------------------------------------------


@router.get(
    "",
    response_model=HospitalListResponse,
    status_code=status.HTTP_200_OK,
    summary="List and Search Hospitals",
    description="Publicly discover and filter healthcare facilities by type, city, emergency availability, or proximity.",
)
async def list_hospitals(
    page: Annotated[int, Query(ge=1, description="Page index")] = 1,
    limit: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
    search: Annotated[str | None, Query(max_length=200, description="Keyword search")] = None,
    type: Annotated[str | None, Query(description="Hospital type (GOVERNMENT or PRIVATE)")] = None,
    city: Annotated[str | None, Query(max_length=120, description="City location")] = None,
    state: Annotated[str | None, Query(max_length=120, description="State / Province")] = None,
    emergency: Annotated[bool | None, Query(description="Filter 24/7 emergency facilities")] = None,
    lat: Annotated[float | None, Query(ge=-90.0, le=90.0, description="User latitude for proximity")] = None,
    lng: Annotated[float | None, Query(ge=-180.0, le=180.0, description="User longitude for proximity")] = None,
    latitude: Annotated[float | None, Query(ge=-90.0, le=90.0, description="Alias for user latitude")] = None,
    longitude: Annotated[float | None, Query(ge=-180.0, le=180.0, description="Alias for user longitude")] = None,
    verification: Annotated[str | None, Query(description="Filter by verification status")] = None,
    db: AsyncSession = Depends(get_db),
    user: Annotated[User | None, Depends(get_optional_current_user)] = None,
) -> HospitalListResponse:
    """Public search and listing of healthcare facilities with optional distance calculation."""
    user_lat = latitude if latitude is not None else lat
    user_lon = longitude if longitude is not None else lng

    service = HospitalService(db)
    items, total = await service.list_hospitals(
        page=page,
        limit=limit,
        search=search,
        hospital_type=type,
        city=city,
        state=state,
        emergency=emergency,
        latitude=user_lat,
        longitude=user_lon,
        verification=verification,
    )

    return HospitalListResponse(
        success=True,
        message="Hospitals retrieved successfully",
        data=items,
        items=items,
        meta=PaginationMeta(page=page, limit=limit, total=total),
        page=page,
        page_size=limit,
        total=total,
    )


# ---------------------------------------------------------------------------
# Hospital Administrator Portal Endpoints (/me/*)
# ---------------------------------------------------------------------------


@router.get(
    "/me",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_200_OK,
    summary="Get My Hospital Profile",
)
async def get_my_hospital_profile(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
) -> SingleHospitalResponse:
    """Retrieve hospital profile administered by the current user."""
    service = HospitalService(db)
    hospital = await service.get_my_hospital(current_user)
    detail = await service.get_hospital_detail(hospital.id)
    return SingleHospitalResponse(success=True, message="Hospital profile retrieved", data=detail)


@router.get(
    "/me/stats",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_200_OK,
    summary="Get My Hospital Dashboard Metrics",
)
async def get_my_hospital_stats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
) -> SingleHospitalResponse:
    """Retrieve operational metrics for the current hospital administrator."""
    service = HospitalService(db)
    stats = await service.get_my_hospital_stats(current_user)
    return SingleHospitalResponse(success=True, message="Hospital metrics retrieved", data=stats)


@router.get(
    "/me/departments",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_200_OK,
    summary="Get My Hospital Departments",
)
async def get_my_hospital_departments(
    search: Annotated[str | None, Query(max_length=120)] = None,
    is_active: Annotated[bool | None, Query()] = True,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
) -> SingleHospitalResponse:
    """Retrieve departments for the current hospital administrator."""
    service = HospitalService(db)
    hospital = await service.get_my_hospital(current_user)
    depts = await service.list_departments(
        hospital.id, search=search, is_active=is_active, skip=skip, limit=limit
    )
    return SingleHospitalResponse(success=True, message="Departments retrieved", data=depts)


@router.get(
    "/me/doctors",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_200_OK,
    summary="Get My Hospital Affiliated Doctors",
)
async def get_my_hospital_doctors(
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
) -> SingleHospitalResponse:
    """Retrieve affiliated doctors for the current hospital administrator."""
    service = HospitalService(db)
    hospital = await service.get_my_hospital(current_user)
    docs, _ = await service.list_doctors(hospital.id, page=page, limit=limit)
    return SingleHospitalResponse(success=True, message="Doctors retrieved", data=docs)


@router.get(
    "/me/services",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_200_OK,
    summary="Get My Hospital Services",
)
async def get_my_hospital_services(
    search: Annotated[str | None, Query(max_length=120)] = None,
    is_active: Annotated[bool | None, Query()] = True,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
) -> SingleHospitalResponse:
    """Retrieve services for the current hospital administrator."""
    service = HospitalService(db)
    hospital = await service.get_my_hospital(current_user)
    svcs = await service.list_services(
        hospital.id, search=search, is_active=is_active, skip=skip, limit=limit
    )
    return SingleHospitalResponse(success=True, message="Services retrieved", data=svcs)


@router.get(
    "/me/appointments",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_200_OK,
    summary="Get My Hospital Appointments",
)
async def get_my_hospital_appointments(
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
) -> SingleHospitalResponse:
    """Retrieve scheduled appointments for the hospital's affiliated staff."""
    service = HospitalService(db)
    hospital = await service.get_my_hospital(current_user)
    appts = await service.list_my_appointments(
        hospital.id, status_filter=status_filter, search=search, skip=skip, limit=limit
    )
    return SingleHospitalResponse(success=True, message="Appointments retrieved", data=appts)


# ---------------------------------------------------------------------------
# Individual Facility Details & Associated Entities
# ---------------------------------------------------------------------------


@router.get(
    "/{hospital_id}",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Hospital Detail",
)
async def get_hospital_detail(
    hospital_id: uuid.UUID,
    lat: Annotated[float | None, Query(ge=-90.0, le=90.0)] = None,
    lng: Annotated[float | None, Query(ge=-180.0, le=180.0)] = None,
    db: AsyncSession = Depends(get_db),
    user: Annotated[User | None, Depends(get_optional_current_user)] = None,
) -> SingleHospitalResponse:
    """Retrieve full details, capability counts, and optional proximity distance for a facility."""
    service = HospitalService(db)
    detail = await service.get_hospital_detail(hospital_id, user_lat=lat, user_lon=lng)
    return SingleHospitalResponse(success=True, message="Hospital details retrieved", data=detail)


@router.get(
    "/{hospital_id}/departments",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_200_OK,
    summary="List Hospital Departments",
)
async def list_hospital_departments(
    hospital_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: Annotated[User | None, Depends(get_optional_current_user)] = None,
) -> SingleHospitalResponse:
    """Retrieve active clinical departments of a facility."""
    service = HospitalService(db)
    depts = await service.list_departments(hospital_id)
    return SingleHospitalResponse(success=True, message="Departments retrieved", data=depts)


@router.get(
    "/{hospital_id}/services",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_200_OK,
    summary="List Hospital Services",
)
async def list_hospital_services(
    hospital_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: Annotated[User | None, Depends(get_optional_current_user)] = None,
) -> SingleHospitalResponse:
    """Retrieve active clinical and diagnostic services of a facility."""
    service = HospitalService(db)
    svcs = await service.list_services(hospital_id)
    return SingleHospitalResponse(success=True, message="Services retrieved", data=svcs)


@router.get(
    "/{hospital_id}/doctors",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_200_OK,
    summary="List Doctors Affiliated with Hospital",
)
async def list_hospital_doctors(
    hospital_id: uuid.UUID,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    db: AsyncSession = Depends(get_db),
    user: Annotated[User | None, Depends(get_optional_current_user)] = None,
) -> SingleHospitalResponse:
    """Retrieve affiliated doctors for a facility."""
    service = HospitalService(db)
    docs, _ = await service.list_doctors(hospital_id, page=page, limit=limit)
    return SingleHospitalResponse(success=True, message="Doctors retrieved", data=docs)


# ---------------------------------------------------------------------------
# Administration & Governance Mutations
# ---------------------------------------------------------------------------


@router.post(
    "",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register New Hospital Facility",
)
async def create_hospital(
    body: HospitalCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
) -> SingleHospitalResponse:
    """Register a new healthcare facility with role and audit logging."""
    service = HospitalService(db)
    detail = await service.create_hospital(user=current_user, data=body)
    return SingleHospitalResponse(success=True, message="Hospital facility created successfully", data=detail)


@router.put(
    "/{hospital_id}",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Hospital Facility",
)
async def update_hospital(
    hospital_id: uuid.UUID,
    body: HospitalUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
) -> SingleHospitalResponse:
    """Update hospital facility profile enforcing IDOR and permission checks."""
    service = HospitalService(db)
    detail = await service.update_hospital(user=current_user, hospital_id=hospital_id, data=body)
    return SingleHospitalResponse(success=True, message="Hospital facility updated successfully", data=detail)


@router.post(
    "/{hospital_id}/departments",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add Department to Hospital",
)
async def add_hospital_department(
    hospital_id: uuid.UUID,
    body: HospitalDepartmentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
) -> SingleHospitalResponse:
    """Register a new clinical department for a facility."""
    service = HospitalService(db)
    dept = await service.create_department(user=current_user, hospital_id=hospital_id, data=body)
    return SingleHospitalResponse(success=True, message="Department added successfully", data=dept)


@router.patch(
    "/{hospital_id}/departments/{department_id}",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Hospital Department",
)
async def update_hospital_department(
    hospital_id: uuid.UUID,
    department_id: uuid.UUID,
    body: HospitalDepartmentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
) -> SingleHospitalResponse:
    """Update a clinical department for a facility."""
    service = HospitalService(db)
    dept = await service.update_department(
        user=current_user, hospital_id=hospital_id, department_id=department_id, data=body
    )
    return SingleHospitalResponse(success=True, message="Department updated successfully", data=dept)


@router.delete(
    "/{hospital_id}/departments/{department_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Hospital Department",
)
async def delete_hospital_department(
    hospital_id: uuid.UUID,
    department_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
) -> None:
    """Delete a clinical department from a facility."""
    service = HospitalService(db)
    await service.delete_department(user=current_user, hospital_id=hospital_id, department_id=department_id)


@router.post(
    "/{hospital_id}/services",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add Service to Hospital",
)
async def add_hospital_service(
    hospital_id: uuid.UUID,
    body: HospitalServiceCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
) -> SingleHospitalResponse:
    """Register a new service for a facility."""
    service = HospitalService(db)
    svc = await service.create_service(user=current_user, hospital_id=hospital_id, data=body)
    return SingleHospitalResponse(success=True, message="Service added successfully", data=svc)


@router.patch(
    "/{hospital_id}/services/{service_id}",
    response_model=SingleHospitalResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Hospital Service",
)
async def update_hospital_service(
    hospital_id: uuid.UUID,
    service_id: uuid.UUID,
    body: HospitalServiceUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
) -> SingleHospitalResponse:
    """Update a healthcare service for a facility."""
    service = HospitalService(db)
    svc = await service.update_service(
        user=current_user, hospital_id=hospital_id, service_id=service_id, data=body
    )
    return SingleHospitalResponse(success=True, message="Service updated successfully", data=svc)


@router.delete(
    "/{hospital_id}/services/{service_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Hospital Service",
)
async def delete_hospital_service(
    hospital_id: uuid.UUID,
    service_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
) -> None:
    """Delete a healthcare service from a facility."""
    service = HospitalService(db)
    await service.delete_service(user=current_user, hospital_id=hospital_id, service_id=service_id)


# ---------------------------------------------------------------------------
# Hospital Calendar & Leave Exceptions
# ---------------------------------------------------------------------------


@router.get(
    "/{hospital_id}/calendar-exceptions",
    response_model=list[HospitalCalendarExceptionResponse],
    status_code=status.HTTP_200_OK,
    summary="List Hospital Calendar Exceptions",
    description="List facility closures and holidays for this hospital.",
)
async def list_facility_calendar_exceptions(
    hospital_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None, description="Start date filter"),
    to_date: date | None = Query(default=None, description="End date filter"),
) -> list[HospitalCalendarExceptionResponse]:
    """List calendar exceptions for this hospital."""
    service = AppointmentService(db)
    return await service.list_hospital_calendar_exceptions(hospital_id, from_date=from_date, to_date=to_date)


@router.post(
    "/{hospital_id}/calendar-exceptions",
    response_model=HospitalCalendarExceptionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Hospital Calendar Exception",
    description="Record a facility closure or holiday for this hospital.",
)
async def create_facility_calendar_exception(
    hospital_id: uuid.UUID,
    body: HospitalCalendarExceptionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
) -> HospitalCalendarExceptionResponse:
    """Create a calendar exception for this hospital."""
    service = AppointmentService(db)
    return await service.create_hospital_calendar_exception(current_user, hospital_id, body)


@router.delete(
    "/{hospital_id}/calendar-exceptions/{exception_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Hospital Calendar Exception",
    description="Delete a facility closure or holiday for this hospital.",
)
async def delete_facility_calendar_exception(
    hospital_id: uuid.UUID,
    exception_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
) -> None:
    """Delete a calendar exception for this hospital."""
    service = AppointmentService(db)
    await service.delete_hospital_calendar_exception(current_user, exception_id)

