from fastapi import APIRouter, Depends

from app.core.dependencies import DB, require_roles
from app.core.exceptions import NotFound
from app.models.user import Role, User
from app.repositories.domain import PatientRepository
from app.schemas.common import ok
from app.schemas.domain import PatientIn, PatientOut

router = APIRouter(prefix="/patients", tags=["Patients"])
Patient = Depends(require_roles(Role.PATIENT))


async def _load(db, user: User):
    p = await PatientRepository(db).by_user(user.id)
    if p is None:
        raise NotFound("Patient profile")
    return p


def _out(p, u: User) -> PatientOut:
    return PatientOut(full_name=u.full_name, email=u.email, date_of_birth=p.date_of_birth, gender=p.gender, blood_group=p.blood_group)


@router.get("/me", summary="Get my patient profile")
async def get_me(db: DB, user: User = Patient):
    return ok(_out(await _load(db, user), user))


@router.put("/me", summary="Update my patient profile")
async def update_me(data: PatientIn, db: DB, user: User = Patient):
    p = await _load(db, user)
    p.date_of_birth, p.gender, p.blood_group = data.date_of_birth, data.gender, data.blood_group
    return ok(_out(p, user), "Profile updated")
