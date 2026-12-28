import math
import uuid

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import DB, require_roles
from app.core.exceptions import NotFound
from app.models.profiles import Hospital, HospitalType
from app.models.user import Role, User
from app.repositories.domain import HospitalRepository, HospitalDepartmentRepository, HospitalServiceRepository, DoctorRepository
from app.schemas.common import ok, paged
from app.schemas.domain import HospitalIn, HospitalOut, HospitalDetailOut, HospitalDepartmentOut, HospitalServiceOut

router = APIRouter(prefix="/hospitals", tags=["Hospitals"])
Manager = Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN))


def _km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p = math.pi / 180
    a = 0.5 - math.cos((lat2 - lat1) * p) / 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lon2 - lon1) * p)) / 2
    return round(12742 * math.asin(math.sqrt(a)), 1)


def _out(h: Hospital, lat: float | None = None, lng: float | None = None) -> HospitalOut:
    dist = _km(lat, lng, h.latitude, h.longitude) if None not in (lat, lng, h.latitude, h.longitude) else None
    return HospitalOut(id=h.id, name=h.name, type=h.type.value, distance_km=dist, emergency=h.emergency,
                       departments=[x for x in h.departments.split(",") if x])


@router.get("", summary="List hospitals (pass lat/lng to get distanceKm)")
async def list_hospitals(db: DB, page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), search: str | None = None,
                         emergency: bool | None = None, lat: float | None = None, lng: float | None = None,
                         city: str | None = None, state: str | None = None, specialty: str | None = None,
                         type: str | None = Query(None, pattern="^(GOVERNMENT|PRIVATE)$"),
                         verification: str | None = None):
    rows, total = await HospitalRepository(db).list(
        page, limit, search, emergency, city=city, state=state,
        specialty=specialty, verification=verification, hospital_type=type
    )
    items = [_out(h, lat, lng) for h in rows]
    if lat is not None and lng is not None:
        items.sort(key=lambda x: (x.distance_km is None, x.distance_km or 0))
    return paged(items, page, limit, total)


@router.get("/{hospital_id}", summary="Get one hospital detail")
async def get_hospital(hospital_id: uuid.UUID, db: DB):
    res = await HospitalRepository(db).get_detail(hospital_id)
    if res is None:
        raise NotFound("Hospital")
    h, dept_count, svc_count, doc_count = res
    out = HospitalDetailOut(
        id=h.id, name=h.name, type=h.type.value, description=h.description,
        address=h.address, city=h.city, state=h.state, postal_code=h.postal_code,
        phone=h.phone, email=h.email, website=h.website, latitude=h.latitude,
        longitude=h.longitude, emergency=h.emergency, ambulance_available=h.ambulance_available,
        operating_hours=h.operating_hours, verification=h.verification.value,
        departments=[x for x in h.departments.split(",") if x],
        facilities=[x for x in h.facilities_info.split(",") if x] if h.facilities_info else [],
        insurance_partners=[x for x in h.insurance_partners.split(",") if x] if h.insurance_partners else [],
        department_count=dept_count, doctor_count=doc_count, service_count=svc_count
    )
    return ok(out)

@router.get("/{hospital_id}/departments", summary="List departments")
async def list_departments(hospital_id: uuid.UUID, db: DB):
    rows = await HospitalDepartmentRepository(db).list(hospital_id)
    return ok([HospitalDepartmentOut.model_validate(r, from_attributes=True) for r in rows])

@router.get("/{hospital_id}/services", summary="List services")
async def list_services(hospital_id: uuid.UUID, db: DB):
    rows = await HospitalServiceRepository(db).list(hospital_id)
    return ok([HospitalServiceOut.model_validate(r, from_attributes=True) for r in rows])

@router.get("/{hospital_id}/doctors", summary="List doctors at hospital")
async def list_doctors(hospital_id: uuid.UUID, db: DB, page: int = Query(1), limit: int = Query(20)):
    from app.api.v1.doctors import _out as doc_out
    h = await HospitalRepository(db).get(hospital_id)
    if not h:
        raise NotFound("Hospital")
    rows, total = await DoctorRepository(db).list_by_hospital(hospital_id, page, limit)
    return paged([doc_out(d, u, h) for d, u in rows], page, limit, total)


@router.post("", status_code=201, summary="Create a hospital (admin)")
async def create(data: HospitalIn, db: DB, user: User = Manager):
    h = Hospital(**data.model_dump(exclude={"departments", "type"}), type=HospitalType(data.type), departments=",".join(data.departments))
    if user.role == Role.HOSPITAL_ADMIN:
        h.admin_user_id = user.id
    db.add(h)
    await db.flush()
    return ok(_out(h), "Hospital created")


@router.put("/{hospital_id}", summary="Update a hospital (system admin or its own admin)")
async def update(hospital_id: uuid.UUID, data: HospitalIn, db: DB, user: User = Manager):
    h = await HospitalRepository(db).get(hospital_id)
    if h is None or (user.role == Role.HOSPITAL_ADMIN and h.admin_user_id != user.id):
        raise NotFound("Hospital")
    for k, v in data.model_dump(exclude={"departments", "type"}).items():
        setattr(h, k, v)
    h.type, h.departments = HospitalType(data.type), ",".join(data.departments)
    return ok(_out(h), "Hospital updated")
