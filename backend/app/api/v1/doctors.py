import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import DB, require_roles
from app.core.exceptions import AppError, NotFound
from app.models.profiles import DoctorProfile, Verification
from app.models.user import Role, User
from app.repositories.domain import DoctorRepository, ScheduleRepository
from app.schemas.common import ok, paged
from app.schemas.domain import DoctorOut, DoctorProfileIn, DoctorDetailOut, AvailableSlotOut, DoctorScheduleOut
from app.services.appointments import AppointmentService

router = APIRouter(prefix="/doctors", tags=["Doctors"])


def _out(d: DoctorProfile, u: User, h) -> DoctorOut:
    return DoctorOut(id=d.id, name=u.full_name, specialty=d.specialty, experience_years=d.experience_years,
                     hospital=h.name if h else None, available=d.verification == Verification.VERIFIED,
                     next_slot=None, verification=d.verification.value)


@router.get("", summary="List verified doctors")
async def list_doctors(db: DB, page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100),
                       search: str | None = None, specialty: str | None = None,
                       language: str | None = None, experience_min: int | None = None,
                       experience_max: int | None = None, consultation_mode: str | None = None,
                       hospital_id: uuid.UUID | None = None):
    rows, total = await DoctorRepository(db).list(
        page, limit, search, specialty, language, experience_min, experience_max, consultation_mode, hospital_id
    )
    return paged([_out(d, u, h) for d, u, h in rows], page, limit, total)


@router.get("/profile", summary="Get my doctor profile")
@router.get("/me", summary="Get my doctor profile")
async def get_my_profile(db: DB, user: User = Depends(require_roles(Role.DOCTOR))):
    repo = DoctorRepository(db)
    d = await repo.by_user(user.id)
    if d is None:
        raise NotFound("Doctor profile")
    row = await repo.get_detail(d.id)
    if not row:
        raise NotFound("Doctor profile")
    d, u, h = row
    return ok(DoctorDetailOut(
        id=d.id, name=u.full_name, specialty=d.specialty, sub_specialty=d.sub_specialty,
        experience_years=d.experience_years, qualification=d.qualification,
        registration_number=d.registration_number, hospital=h.name if h else None,
        hospital_id=h.id if h else None, languages=d.languages, bio=d.bio,
        consultation_fee=d.consultation_fee, consultation_modes=d.consultation_modes,
        verification=d.verification.value, work_start_hour=d.work_start_hour,
        work_end_hour=d.work_end_hour, slot_minutes=d.slot_minutes,
        available=d.verification == Verification.VERIFIED
    ))


@router.get("/{doctor_id}", summary="Get one verified doctor")
async def get_doctor(doctor_id: uuid.UUID, db: DB):
    row = await DoctorRepository(db).get_detail(doctor_id)
    if not row:
        raise NotFound("Doctor")
    d, u, h = row
    
    out = DoctorDetailOut(
        id=d.id, name=u.full_name, specialty=d.specialty, sub_specialty=d.sub_specialty,
        experience_years=d.experience_years, qualification=d.qualification,
        registration_number=d.registration_number, hospital=h.name if h else None,
        hospital_id=h.id if h else None, languages=d.languages, bio=d.bio,
        consultation_fee=d.consultation_fee, consultation_modes=d.consultation_modes,
        verification=d.verification.value, work_start_hour=d.work_start_hour,
        work_end_hour=d.work_end_hour, slot_minutes=d.slot_minutes,
        available=d.verification == Verification.VERIFIED
    )
    return ok(out)


@router.put("/profile", summary="Update my doctor profile (cannot set verification)")
async def update_profile(data: DoctorProfileIn, db: DB, user: User = Depends(require_roles(Role.DOCTOR))):
    repo = DoctorRepository(db)
    d = await repo.by_user(user.id)
    if d is None:
        raise NotFound("Doctor profile")
    for k, v in data.model_dump().items():
        setattr(d, k, v)
    return ok({"id": d.id, "verification": d.verification.value}, "Profile updated; verification pending review")


@router.post("/{doctor_id}/verify", summary="Verify or reject a doctor (admin only)")
async def verify(doctor_id: uuid.UUID, approve: bool, db: DB, _: User = Depends(require_roles(Role.SYSTEM_ADMIN))):
    d = await DoctorRepository(db).get(doctor_id)
    if d is None:
        raise NotFound("Doctor")
    if not d.registration_number:
        raise AppError("REGISTRATION_REQUIRED", "Doctor has not provided a registration number", 409)
    d.verification = Verification.VERIFIED if approve else Verification.REJECTED
    return ok({"id": d.id, "verification": d.verification.value})


@router.get("/{doctor_id}/availability", summary="Get doctor availability for a date")
async def get_availability(doctor_id: uuid.UUID, db: DB, date: date):
    slots = await AppointmentService(db).get_available_slots(doctor_id, date)
    return ok(slots)


@router.get("/{doctor_id}/schedule", summary="Get doctor schedule slots")
async def get_schedule(doctor_id: uuid.UUID, db: DB):
    slots = await ScheduleRepository(db).list_for_doctor(doctor_id)
    out = [DoctorScheduleOut.model_validate(s, from_attributes=True) for s in slots]
    return ok(out)
