import uuid

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.core.dependencies import CurrentUser, DB
from app.core.exceptions import AppError
from app.schemas.common import ok, paged
from app.schemas.emergency import (
    AmbulanceResourceCreate,
    BloodAvailabilityCreate,
    BloodGroup,
    BloodBankCreate,
    BreakGlassRequest,
    EmergencyProfileUpdate,
)
from app.services.emergency import EmergencyService

router = APIRouter(prefix="/emergency", tags=["Emergency Healthcare"])


def _validate_location(latitude: float | None, longitude: float | None) -> None:
    if (latitude is None) != (longitude is None):
        raise AppError(
            "INCOMPLETE_LOCATION",
            "Provide both latitude and longitude, or search without location",
        )


@router.get("/hospitals")
async def emergency_hospitals(
    db: DB,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=50),
    search: str | None = Query(None, max_length=160),
    city: str | None = Query(None, max_length=120),
    state: str | None = Query(None, max_length=120),
    department: str | None = Query(None, max_length=120),
    latitude: float | None = Query(None, ge=-90, le=90),
    longitude: float | None = Query(None, ge=-180, le=180),
    radius_km: float = Query(50, gt=0, le=200),
):
    _validate_location(latitude, longitude)
    items, total = await EmergencyService(db).hospitals(
        page=page,
        limit=limit,
        search=search,
        city=city,
        state=state,
        department=department,
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
    )
    return paged(items, page, limit, total)


@router.get("/ambulances")
async def ambulances(
    db: DB,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=50),
    city: str | None = Query(None, max_length=120),
    service_type: str | None = Query(None, max_length=80),
    availability_status: str | None = Query(
        None, pattern="^(AVAILABLE|UNAVAILABLE|UNKNOWN|STALE)$"
    ),
    latitude: float | None = Query(None, ge=-90, le=90),
    longitude: float | None = Query(None, ge=-180, le=180),
    radius_km: float = Query(50, gt=0, le=200),
):
    _validate_location(latitude, longitude)
    items, total = await EmergencyService(db).ambulances(
        page=page,
        limit=limit,
        city=city,
        service_type=service_type,
        availability_status=availability_status,
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
    )
    return paged(items, page, limit, total)


@router.get("/blood-banks")
async def blood_banks(
    db: DB,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=50),
    city: str | None = Query(None, max_length=120),
    blood_group: BloodGroup | None = None,
    component_type: str | None = Query(None, max_length=80),
    availability_status: str | None = Query(
        None, pattern="^(AVAILABLE|UNAVAILABLE|UNKNOWN|STALE)$"
    ),
    latitude: float | None = Query(None, ge=-90, le=90),
    longitude: float | None = Query(None, ge=-180, le=180),
    radius_km: float = Query(50, gt=0, le=200),
):
    _validate_location(latitude, longitude)
    items, total = await EmergencyService(db).blood_banks(
        page=page,
        limit=limit,
        city=city,
        blood_group=blood_group,
        component_type=component_type,
        availability_status=availability_status,
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
    )
    return paged(items, page, limit, total)


@router.get("/blood-banks/{bank_id}/availability")
async def blood_bank_availability(
    bank_id: uuid.UUID,
    db: DB,
    blood_group: BloodGroup | None = None,
    component_type: str | None = Query(None, max_length=80),
):
    return ok(
        await EmergencyService(db).blood_bank_availability(
            bank_id, blood_group, component_type
        )
    )


@router.get("/profile")
async def my_emergency_profile(db: DB, user: CurrentUser):
    return ok(await EmergencyService(db).emergency_profile(user))


@router.patch("/profile")
async def update_my_emergency_profile(
    data: EmergencyProfileUpdate, db: DB, user: CurrentUser
):
    return ok(await EmergencyService(db).update_emergency_profile(user, data))


@router.post("/access", status_code=201)
async def request_break_glass_access(
    data: BreakGlassRequest, db: DB, user: CurrentUser
):
    return ok(
        await EmergencyService(db).create_break_glass_grant(
            user, data.patient_id, data.reason
        ),
        "Emergency profile access granted for 15 minutes and logged",
    )


@router.get("/access/{grant_id}/profile")
async def emergency_profile_by_grant(
    grant_id: uuid.UUID, db: DB, user: CurrentUser
):
    result = await EmergencyService(db).emergency_access_profile(user, grant_id)
    if result is None:
        return JSONResponse(
            status_code=410,
            content={
                "success": False,
                "error": {
                    "code": "EMERGENCY_ACCESS_EXPIRED",
                    "message": "Emergency profile access has expired",
                },
            },
        )
    return ok(result, "Minimal emergency profile accessed and audited")


@router.post("/access/{grant_id}/revoke")
async def revoke_emergency_access(
    grant_id: uuid.UUID, db: DB, user: CurrentUser
):
    return ok(await EmergencyService(db).revoke_emergency_access(user, grant_id))


@router.post("/admin/ambulances", status_code=201)
async def create_ambulance_resource(
    data: AmbulanceResourceCreate, db: DB, user: CurrentUser
):
    return ok(await EmergencyService(db).create_ambulance(user, data))


@router.get("/admin/ambulances")
async def list_admin_ambulances(
    db: DB,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
):
    items, total = await EmergencyService(db).admin_ambulances(user, page, limit)
    return paged(items, page, limit, total)


@router.put("/admin/ambulances/{resource_id}")
async def update_ambulance_resource(
    resource_id: uuid.UUID,
    data: AmbulanceResourceCreate,
    db: DB,
    user: CurrentUser,
):
    return ok(
        await EmergencyService(db).update_ambulance(user, resource_id, data)
    )


@router.post("/admin/blood-banks", status_code=201)
async def create_blood_bank(data: BloodBankCreate, db: DB, user: CurrentUser):
    return ok(await EmergencyService(db).create_blood_bank(user, data))


@router.get("/admin/blood-banks")
async def list_admin_blood_banks(
    db: DB,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
):
    items, total = await EmergencyService(db).admin_blood_banks(user, page, limit)
    return paged(items, page, limit, total)


@router.post("/admin/blood-banks/{bank_id}/availability")
async def update_blood_availability(
    bank_id: uuid.UUID,
    data: BloodAvailabilityCreate,
    db: DB,
    user: CurrentUser,
):
    return ok(
        await EmergencyService(db).update_blood_availability(user, bank_id, data)
    )
