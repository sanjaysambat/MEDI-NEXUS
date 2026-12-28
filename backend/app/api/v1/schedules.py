import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencies import DB, require_roles
from app.models.user import Role, User
from app.schemas.common import ok
from app.schemas.domain import (
    DoctorScheduleIn,
    ScheduleExceptionIn,
)
from app.services.schedules import ScheduleService

router = APIRouter(tags=["Schedules"])
Doctor = Annotated[User, Depends(require_roles(Role.DOCTOR))]


@router.get("/schedule", summary="Get current doctor schedule")
@router.get("/schedules", summary="Get current doctor schedule (alias)", include_in_schema=False)
async def get_schedule(db: DB, user: Doctor):
    result = await ScheduleService(db).get_schedule(user)
    return ok(result)


@router.put("/schedule", summary="Update current doctor schedule")
@router.put("/schedules", summary="Update current doctor schedule (alias)", include_in_schema=False)
async def update_schedule(data: list[DoctorScheduleIn], db: DB, user: Doctor):
    result = await ScheduleService(db).update_schedule(user, data)
    return ok(result, "Schedule updated successfully")


@router.get("/schedule/exceptions", summary="Get doctor schedule exceptions")
@router.get("/schedules/exceptions", summary="Get doctor schedule exceptions (alias)", include_in_schema=False)
async def get_exceptions(db: DB, user: Doctor):
    result = await ScheduleService(db).get_exceptions(user)
    return ok(result)


@router.post("/schedule/exceptions", status_code=201, summary="Add doctor schedule exception")
@router.post("/schedules/exceptions", status_code=201, summary="Add doctor schedule exception (alias)", include_in_schema=False)
async def add_exception(data: ScheduleExceptionIn, db: DB, user: Doctor):
    result = await ScheduleService(db).add_exception(user, data)
    return ok(result, "Schedule exception added")


@router.delete("/schedule/exceptions/{exception_id}", summary="Delete doctor schedule exception")
@router.delete("/schedules/exceptions/{exception_id}", summary="Delete doctor schedule exception (alias)", include_in_schema=False)
async def delete_exception(exception_id: uuid.UUID, db: DB, user: Doctor):
    await ScheduleService(db).delete_exception(user, exception_id)
    return ok(None, "Schedule exception deleted")
