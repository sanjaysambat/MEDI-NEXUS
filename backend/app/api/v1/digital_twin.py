import uuid

from fastapi import APIRouter, Body

from app.core.dependencies import DB, CurrentUser
from app.core.exceptions import Forbidden
from app.models.user import Role
from app.schemas.common import ok
from app.services.digital_twin import DigitalTwinService

router = APIRouter(prefix="/digital-twin", tags=["Digital Twin"])


@router.get("/patient/me/summary")
async def get_my_digital_twin_summary(db: DB, user: CurrentUser):
    if user.role != Role.PATIENT:
        raise Forbidden("Only patients can access their own digital twin.")
    return ok(await DigitalTwinService(db).patient_summary(user))


@router.get("/patient/{patient_id}/summary")
async def get_patient_digital_twin_summary(patient_id: uuid.UUID, db: DB, user: CurrentUser):
    return ok(await DigitalTwinService(db).patient_summary(user, patient_id))


@router.post("/patient/me/scenarios")
async def create_my_scenario(db: DB, user: CurrentUser, payload: dict | None = Body(default=None)):
    if user.role != Role.PATIENT:
        raise Forbidden("Only patients can simulate their own digital twin scenarios.")
    scenario = (payload or {}).get("scenario", "FOLLOW_UP")
    return ok(await DigitalTwinService(db).simulate_scenarios(user, scenario=scenario))


@router.post("/patient/{patient_id}/scenarios")
async def create_patient_scenario(patient_id: uuid.UUID, db: DB, user: CurrentUser, payload: dict | None = Body(default=None)):
    scenario = (payload or {}).get("scenario", "FOLLOW_UP")
    return ok(await DigitalTwinService(db).simulate_scenarios(user, patient_id, scenario=scenario))
