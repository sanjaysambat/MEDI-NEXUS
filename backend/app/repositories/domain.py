import uuid
from datetime import datetime, date

from sqlalchemy import func, select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import ACTIVE, Appointment
from app.models.profiles import DoctorProfile, Hospital, PatientProfile, Verification
from app.models.user import User
from app.models.schedule import DoctorScheduleSlot, DoctorScheduleException
from app.models.hospital_ext import HospitalDepartment, HospitalService
from app.models.notification import Notification
from app.models.audit import AuditLog


class DoctorRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list(self, page: int, limit: int, search: str | None, specialty: str | None,
                   language: str | None = None, experience_min: int | None = None,
                   experience_max: int | None = None, consultation_mode: str | None = None,
                   hospital_id: uuid.UUID | None = None):
        q = (select(DoctorProfile, User, Hospital).join(User, User.id == DoctorProfile.user_id)
             .outerjoin(Hospital, Hospital.id == DoctorProfile.hospital_id)
             .where(DoctorProfile.verification == Verification.VERIFIED))
        if specialty:
            q = q.where(DoctorProfile.specialty.ilike(specialty))
        if search:
            q = q.where(User.full_name.ilike(f"%{search}%"))
        if language:
            q = q.where(DoctorProfile.languages.ilike(f"%{language}%"))
        if experience_min is not None:
            q = q.where(DoctorProfile.experience_years >= experience_min)
        if experience_max is not None:
            q = q.where(DoctorProfile.experience_years <= experience_max)
        if consultation_mode:
            q = q.where(DoctorProfile.consultation_modes.ilike(f"%{consultation_mode}%"))
        if hospital_id:
            q = q.where(DoctorProfile.hospital_id == hospital_id)
            
        total = (await self.db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
        rows = (await self.db.execute(q.order_by(User.full_name).offset((page - 1) * limit).limit(limit))).all()
        return rows, total

    async def get(self, id_: uuid.UUID) -> DoctorProfile | None:
        return await self.db.get(DoctorProfile, id_)

    async def get_detail(self, id_: uuid.UUID):
        q = (select(DoctorProfile, User, Hospital).join(User, User.id == DoctorProfile.user_id)
             .outerjoin(Hospital, Hospital.id == DoctorProfile.hospital_id)
             .where(DoctorProfile.id == id_))
        return (await self.db.execute(q)).first()

    async def by_user(self, user_id: uuid.UUID) -> DoctorProfile | None:
        q = select(DoctorProfile).where(DoctorProfile.user_id == user_id)
        return (await self.db.execute(q)).scalar_one_or_none()

    async def list_by_hospital(self, hospital_id: uuid.UUID, page: int, limit: int):
        q = (select(DoctorProfile, User).join(User, User.id == DoctorProfile.user_id)
             .where(DoctorProfile.hospital_id == hospital_id))
        total = (await self.db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
        rows = (await self.db.execute(q.order_by(User.full_name).offset((page - 1) * limit).limit(limit))).all()
        return rows, total

    async def lock(self, id_: uuid.UUID) -> DoctorProfile | None:
        q = select(DoctorProfile).where(DoctorProfile.id == id_).with_for_update()
        return (await self.db.execute(q)).scalar_one_or_none()


class HospitalRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list(self, page: int, limit: int, search: str | None, emergency: bool | None,
                   city: str | None = None, specialty: str | None = None, verification: str | None = None,
                   hospital_type: str | None = None, state: str | None = None):
        q = select(Hospital)
        if search:
            q = q.where(
                Hospital.name.ilike(f"%{search}%")
                | Hospital.departments.ilike(f"%{search}%")
            )
        if emergency is not None:
            q = q.where(Hospital.emergency == emergency)
        if city:
            q = q.where(Hospital.city.ilike(f"%{city}%"))
        if state:
            q = q.where(Hospital.state.ilike(f"%{state}%"))
        if hospital_type:
            q = q.where(Hospital.type == hospital_type)
        if verification:
            q = q.where(Hospital.verification == verification)
        if specialty:
            term = f"%{specialty}%"
            q = q.where(
                Hospital.id.in_(
                    select(HospitalDepartment.hospital_id).where(
                        HospitalDepartment.name.ilike(term)
                    )
                )
                | Hospital.id.in_(
                    select(HospitalService.hospital_id).where(
                        HospitalService.name.ilike(term)
                    )
                )
            )
            
        total = (await self.db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
        rows = (await self.db.execute(q.order_by(Hospital.name).offset((page - 1) * limit).limit(limit))).scalars().all()
        return rows, total

    async def get(self, id_: uuid.UUID) -> Hospital | None:
        return await self.db.get(Hospital, id_)

    async def get_detail(self, id_: uuid.UUID):
        # returns hospital and counts in a tuple
        h = await self.get(id_)
        if not h:
            return None
        dept_count = (await self.db.execute(select(func.count(HospitalDepartment.id)).where(HospitalDepartment.hospital_id == id_))).scalar_one()
        svc_count = (await self.db.execute(select(func.count(HospitalService.id)).where(HospitalService.hospital_id == id_))).scalar_one()
        doc_count = (await self.db.execute(select(func.count(DoctorProfile.id)).where(DoctorProfile.hospital_id == id_))).scalar_one()
        return h, dept_count, svc_count, doc_count

    async def by_admin(self, user_id: uuid.UUID) -> Hospital | None:
        q = select(Hospital).where(Hospital.admin_user_id == user_id)
        return (await self.db.execute(q)).scalar_one_or_none()


class PatientRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def by_user(self, user_id: uuid.UUID) -> PatientProfile | None:
        q = select(PatientProfile).where(PatientProfile.user_id == user_id)
        return (await self.db.execute(q)).scalar_one_or_none()


class AppointmentRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, id_: uuid.UUID) -> Appointment | None:
        return await self.db.get(Appointment, id_)

    async def overlapping(self, doctor_id: uuid.UUID, start: datetime, end: datetime) -> bool:
        q = select(func.count()).select_from(Appointment).where(
            Appointment.doctor_id == doctor_id, Appointment.status.in_(ACTIVE),
            Appointment.start_time < end, Appointment.end_time > start)
        return (await self.db.execute(q)).scalar_one() > 0

    async def list_for(self, patient_user_id: uuid.UUID | None, doctor_id: uuid.UUID | None, page: int, limit: int):
        q = (select(Appointment, DoctorProfile, User)
             .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
             .join(User, User.id == DoctorProfile.user_id))
        if patient_user_id:
            q = q.where(Appointment.patient_user_id == patient_user_id)
        if doctor_id:
            q = q.where(Appointment.doctor_id == doctor_id)
        total = (await self.db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
        rows = (await self.db.execute(q.order_by(Appointment.start_time.desc()).offset((page - 1) * limit).limit(limit))).all()
        return rows, total

    async def list_today_for_doctor(self, doctor_id: uuid.UUID) -> list[Appointment]:
        today = datetime.utcnow().date()
        start = datetime(today.year, today.month, today.day)
        end = datetime(today.year, today.month, today.day, 23, 59, 59)
        q = select(Appointment).where(
            Appointment.doctor_id == doctor_id,
            Appointment.start_time >= start,
            Appointment.start_time <= end
        ).order_by(Appointment.start_time)
        return list((await self.db.execute(q)).scalars().all())

    async def count_by_status(self, doctor_id: uuid.UUID) -> dict[str, int]:
        q = select(Appointment.status, func.count(Appointment.id)).where(Appointment.doctor_id == doctor_id).group_by(Appointment.status)
        rows = (await self.db.execute(q)).all()
        return {r[0].value: r[1] for r in rows}

    async def list_by_hospital(self, hospital_id: uuid.UUID, page: int, limit: int):
        q = (select(Appointment, DoctorProfile, User)
             .join(DoctorProfile, DoctorProfile.id == Appointment.doctor_id)
             .join(User, User.id == DoctorProfile.user_id)
             .where(DoctorProfile.hospital_id == hospital_id))
        total = (await self.db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
        rows = (await self.db.execute(q.order_by(Appointment.start_time.desc()).offset((page - 1) * limit).limit(limit))).all()
        return rows, total


class ScheduleRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_for_doctor(self, doctor_id: uuid.UUID) -> list[DoctorScheduleSlot]:
        q = select(DoctorScheduleSlot).where(DoctorScheduleSlot.doctor_id == doctor_id).order_by(DoctorScheduleSlot.day_of_week, DoctorScheduleSlot.start_time)
        return list((await self.db.execute(q)).scalars().all())

    async def replace_all(self, doctor_id: uuid.UUID, slots: list[DoctorScheduleSlot]):
        await self.db.execute(delete(DoctorScheduleSlot).where(DoctorScheduleSlot.doctor_id == doctor_id))
        if slots:
            self.db.add_all(slots)

    async def list_exceptions(self, doctor_id: uuid.UUID, from_date: date | None = None, to_date: date | None = None) -> list[DoctorScheduleException]:
        q = select(DoctorScheduleException).where(DoctorScheduleException.doctor_id == doctor_id)
        if from_date:
            q = q.where(DoctorScheduleException.exception_date >= from_date)
        if to_date:
            q = q.where(DoctorScheduleException.exception_date <= to_date)
        q = q.order_by(DoctorScheduleException.exception_date)
        return list((await self.db.execute(q)).scalars().all())

    async def add_exception(self, exc: DoctorScheduleException) -> DoctorScheduleException:
        self.db.add(exc)
        return exc

    async def delete_exception(self, doctor_id: uuid.UUID, exc_id: uuid.UUID) -> bool:
        q = delete(DoctorScheduleException).where(DoctorScheduleException.id == exc_id, DoctorScheduleException.doctor_id == doctor_id)
        r = await self.db.execute(q)
        return r.rowcount > 0


class HospitalDepartmentRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list(self, hospital_id: uuid.UUID) -> list[HospitalDepartment]:
        q = select(HospitalDepartment).where(HospitalDepartment.hospital_id == hospital_id, HospitalDepartment.is_active == True)
        return list((await self.db.execute(q)).scalars().all())

    async def get(self, id_: uuid.UUID) -> HospitalDepartment | None:
        return await self.db.get(HospitalDepartment, id_)

    async def add(self, dept: HospitalDepartment) -> HospitalDepartment:
        self.db.add(dept)
        return dept

    async def delete(self, id_: uuid.UUID) -> bool:
        # soft delete
        d = await self.get(id_)
        if d:
            d.is_active = False
            return True
        return False


class HospitalServiceRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list(self, hospital_id: uuid.UUID) -> list[HospitalService]:
        q = select(HospitalService).where(HospitalService.hospital_id == hospital_id, HospitalService.is_active == True)
        return list((await self.db.execute(q)).scalars().all())

    async def get(self, id_: uuid.UUID) -> HospitalService | None:
        return await self.db.get(HospitalService, id_)

    async def add(self, svc: HospitalService) -> HospitalService:
        self.db.add(svc)
        return svc

    async def delete(self, id_: uuid.UUID) -> bool:
        s = await self.get(id_)
        if s:
            s.is_active = False
            return True
        return False


class NotificationRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, notif: Notification) -> Notification:
        self.db.add(notif)
        return notif

    async def list_for_user(self, user_id: uuid.UUID, page: int, limit: int):
        q = select(Notification).where(Notification.user_id == user_id)
        total = (await self.db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
        rows = (await self.db.execute(q.order_by(Notification.created_at.desc()).offset((page - 1) * limit).limit(limit))).scalars().all()
        return rows, total

    async def mark_read(self, user_id: uuid.UUID, notif_id: uuid.UUID) -> bool:
        q = select(Notification).where(Notification.id == notif_id, Notification.user_id == user_id)
        n = (await self.db.execute(q)).scalar_one_or_none()
        if n:
            n.is_read = True
            n.read_at = datetime.utcnow()
            return True
        return False

    async def mark_all_read(self, user_id: uuid.UUID):
        from sqlalchemy import update
        q = update(Notification).where(Notification.user_id == user_id, Notification.is_read == False).values(is_read=True, read_at=datetime.utcnow())
        await self.db.execute(q)


class AuditLogRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, log: AuditLog) -> AuditLog:
        self.db.add(log)
        return log
