import uuid
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFound
from app.models.schedule import DoctorScheduleSlot, DoctorScheduleException
from app.models.user import User
from app.repositories.domain import DoctorRepository, ScheduleRepository
from app.schemas.domain import (
    DoctorScheduleIn,
    DoctorScheduleOut,
    ScheduleExceptionIn,
    ScheduleExceptionOut,
)


class ScheduleService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = ScheduleRepository(db)
        self.doctors = DoctorRepository(db)

    async def _get_doctor_profile(self, user: User):
        doc = await self.doctors.by_user(user.id)
        if doc is None:
            raise NotFound("Doctor profile")
        return doc

    async def get_schedule(self, user: User) -> list[DoctorScheduleOut]:
        doc = await self._get_doctor_profile(user)
        slots = await self.repo.list_for_doctor(doc.id)
        return [DoctorScheduleOut.model_validate(s, from_attributes=True) for s in slots]

    async def update_schedule(self, user: User, data: list[DoctorScheduleIn]) -> list[DoctorScheduleOut]:
        doc = await self._get_doctor_profile(user)
        slots = [
            DoctorScheduleSlot(
                doctor_id=doc.id,
                day_of_week=item.day_of_week,
                start_time=item.start_time,
                end_time=item.end_time,
                slot_duration=item.slot_duration,
                is_available=item.is_available,
            )
            for item in data
        ]
        await self.repo.replace_all(doc.id, slots)
        await self.db.flush()
        updated = await self.repo.list_for_doctor(doc.id)
        return [DoctorScheduleOut.model_validate(s, from_attributes=True) for s in updated]

    async def get_exceptions(self, user: User) -> list[ScheduleExceptionOut]:
        doc = await self._get_doctor_profile(user)
        excs = await self.repo.list_exceptions(doc.id)
        return [ScheduleExceptionOut.model_validate(e, from_attributes=True) for e in excs]

    async def add_exception(self, user: User, data: ScheduleExceptionIn) -> ScheduleExceptionOut:
        doc = await self._get_doctor_profile(user)
        exc = DoctorScheduleException(
            doctor_id=doc.id,
            exception_date=data.exception_date,
            reason=data.reason or "Off day",
            exception_type=data.exception_type or "leave",
            start_time=data.start_time,
            end_time=data.end_time,
            is_available=data.is_available,
        )
        created = await self.repo.add_exception(exc)
        await self.db.flush()
        return ScheduleExceptionOut.model_validate(created, from_attributes=True)

    async def delete_exception(self, user: User, exception_id: uuid.UUID) -> None:
        doc = await self._get_doctor_profile(user)
        deleted = await self.repo.delete_exception(doc.id, exception_id)
        if not deleted:
            raise NotFound("Schedule exception")
        await self.db.flush()
