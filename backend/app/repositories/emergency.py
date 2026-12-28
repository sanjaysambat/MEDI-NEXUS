import math
from datetime import datetime
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.emergency import (
    AmbulanceService,
    BloodAvailability,
    BloodBank,
    EmergencyAccessGrant,
    EmergencyContact,
    EmergencyPatientInfo,
)
from app.models.profiles import DoctorProfile, Hospital, PatientProfile, Verification
from app.models.user import User


class EmergencyRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def patient(self, user_id):
        result = await self.db.execute(
            select(PatientProfile, User)
            .join(User, User.id == PatientProfile.user_id)
            .where(PatientProfile.user_id == user_id)
        )
        return result.one_or_none()

    async def patient_by_id(self, patient_id):
        result = await self.db.execute(
            select(PatientProfile, User)
            .join(User, User.id == PatientProfile.user_id)
            .where(PatientProfile.id == patient_id)
        )
        return result.one_or_none()

    async def lock_patient(self, patient_id):
        result = await self.db.execute(
            select(PatientProfile)
            .where(PatientProfile.id == patient_id)
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def emergency_info(self, patient_id):
        return await self.db.scalar(
            select(EmergencyPatientInfo).where(
                EmergencyPatientInfo.patient_id == patient_id
            )
        )

    async def contacts(self, patient_id):
        result = await self.db.execute(
            select(EmergencyContact)
            .where(EmergencyContact.patient_id == patient_id)
            .order_by(EmergencyContact.priority, EmergencyContact.name)
        )
        return list(result.scalars().all())

    async def hospitals(
        self,
        *,
        page: int,
        limit: int,
        search: str | None,
        city: str | None,
        state: str | None,
        department: str | None,
        latitude: float | None,
        longitude: float | None,
        radius_km: float,
    ):
        statement = select(Hospital).where(
            Hospital.emergency.is_(True),
            Hospital.verification == Verification.VERIFIED,
        )
        if search:
            pattern = f"%{search.strip()}%"
            statement = statement.where(
                Hospital.name.ilike(pattern)
                | Hospital.departments.ilike(pattern)
                | Hospital.address.ilike(pattern)
            )
        if city:
            statement = statement.where(Hospital.city.ilike(f"%{city.strip()}%"))
        if state:
            statement = statement.where(Hospital.state.ilike(f"%{state.strip()}%"))
        if department:
            statement = statement.where(
                Hospital.departments.ilike(f"%{department.strip()}%")
            )
        if latitude is not None and longitude is not None:
            latitude_delta = radius_km / 111.0
            longitude_scale = math.cos(math.radians(latitude))
            longitude_delta = radius_km / max(111.0 * abs(longitude_scale), 0.1)
            statement = statement.where(
                Hospital.latitude.between(latitude - latitude_delta, latitude + latitude_delta),
                Hospital.longitude.between(longitude - longitude_delta, longitude + longitude_delta),
                (Hospital.latitude - latitude) * (Hospital.latitude - latitude)
                + (Hospital.longitude - longitude)
                * (Hospital.longitude - longitude)
                * longitude_scale
                * longitude_scale
                <= (radius_km / 111.0) ** 2,
            )
        total = (
            await self.db.execute(
                select(func.count()).select_from(statement.subquery())
            )
        ).scalar_one()
        if latitude is not None and longitude is not None:
            longitude_scale = math.cos(math.radians(latitude))
            approximate_distance = (
                (Hospital.latitude - latitude) * (Hospital.latitude - latitude)
                + (Hospital.longitude - longitude)
                * (Hospital.longitude - longitude)
                * longitude_scale
                * longitude_scale
            )
            statement = statement.order_by(approximate_distance, Hospital.name)
        else:
            statement = statement.order_by(Hospital.name)
        result = await self.db.execute(
            statement.offset((page - 1) * limit).limit(limit)
        )
        return list(result.scalars().all()), total

    async def ambulances(
        self,
        *,
        page: int,
        limit: int,
        city: str | None,
        service_type: str | None,
        availability_status: str | None,
        freshness_after: datetime,
        latitude: float | None,
        longitude: float | None,
        radius_km: float,
    ):
        statement = select(AmbulanceService).where(
            AmbulanceService.active_status.is_(True),
            AmbulanceService.verification_status == "VERIFIED",
        )
        if city:
            statement = statement.where(
                (AmbulanceService.city.ilike(f"%{city.strip()}%"))
                | (AmbulanceService.coverage_area.ilike(f"%{city.strip()}%"))
            )
        if service_type:
            statement = statement.where(
                AmbulanceService.service_type.ilike(f"%{service_type.strip()}%")
            )
        if availability_status == "STALE":
            statement = statement.where(
                (AmbulanceService.availability_updated_at.is_(None))
                | (AmbulanceService.availability_updated_at < freshness_after)
            )
        elif availability_status:
            statement = statement.where(
                AmbulanceService.availability_status == availability_status,
                AmbulanceService.availability_updated_at >= freshness_after,
            )
        statement = _coordinates_filter(
            statement,
            AmbulanceService.latitude,
            AmbulanceService.longitude,
            latitude,
            longitude,
            radius_km,
        )
        total = (
            await self.db.execute(
                select(func.count()).select_from(statement.subquery())
            )
        ).scalar_one()
        statement = _distance_order(
            statement,
            AmbulanceService.latitude,
            AmbulanceService.longitude,
            latitude,
            longitude,
            AmbulanceService.provider_name,
        )
        result = await self.db.execute(
            statement.offset((page - 1) * limit).limit(limit)
        )
        return list(result.scalars().all()), total

    async def all_ambulances(self, page: int, limit: int):
        statement = select(AmbulanceService).order_by(AmbulanceService.provider_name)
        total = (await self.db.execute(select(func.count(AmbulanceService.id)))).scalar_one()
        result = await self.db.execute(
            statement.offset((page - 1) * limit).limit(limit)
        )
        return list(result.scalars().all()), total

    async def all_blood_banks(self, page: int, limit: int):
        statement = select(BloodBank).order_by(BloodBank.name)
        total = (await self.db.execute(select(func.count(BloodBank.id)))).scalar_one()
        result = await self.db.execute(
            statement.offset((page - 1) * limit).limit(limit)
        )
        return list(result.scalars().all()), total

    async def blood_banks(
        self,
        *,
        page: int,
        limit: int,
        city: str | None,
        blood_group: str | None,
        component_type: str | None,
        availability_status: str | None,
        freshness_after: datetime,
        latitude: float | None,
        longitude: float | None,
        radius_km: float,
    ):
        bank_statement = select(BloodBank).where(
            BloodBank.active_status.is_(True),
            BloodBank.verification_status == "VERIFIED",
        )
        availability_statement = select(BloodAvailability.blood_bank_id).where(
            BloodAvailability.verification_status == "VERIFIED"
        )
        if city:
            bank_statement = bank_statement.where(BloodBank.city.ilike(f"%{city.strip()}%"))
        if blood_group:
            availability_statement = availability_statement.where(
                BloodAvailability.blood_group == blood_group
            )
        if component_type:
            availability_statement = availability_statement.where(
                BloodAvailability.component_type.ilike(f"%{component_type.strip()}%")
            )
        if availability_status == "STALE":
            availability_statement = availability_statement.where(
                BloodAvailability.availability_updated_at < freshness_after
            )
        elif availability_status:
            availability_statement = availability_statement.where(
                BloodAvailability.availability_status == availability_status,
                BloodAvailability.availability_updated_at >= freshness_after,
            )
        bank_statement = bank_statement.where(
            BloodBank.id.in_(availability_statement)
        )
        bank_statement = _coordinates_filter(
            bank_statement,
            BloodBank.latitude,
            BloodBank.longitude,
            latitude,
            longitude,
            radius_km,
        )
        total = (
            await self.db.execute(
                select(func.count()).select_from(bank_statement.subquery())
            )
        ).scalar_one()
        bank_statement = _distance_order(
            bank_statement,
            BloodBank.latitude,
            BloodBank.longitude,
            latitude,
            longitude,
            BloodBank.name,
        )
        banks_result = await self.db.execute(
            bank_statement.offset((page - 1) * limit).limit(limit)
        )
        banks = list(banks_result.scalars().all())
        if not banks:
            return [], total
        availability_query = select(BloodAvailability).where(
            BloodAvailability.blood_bank_id.in_([bank.id for bank in banks]),
            BloodAvailability.verification_status == "VERIFIED",
        )
        if blood_group:
            availability_query = availability_query.where(
                BloodAvailability.blood_group == blood_group
            )
        if component_type:
            availability_query = availability_query.where(
                BloodAvailability.component_type.ilike(f"%{component_type.strip()}%")
            )
        if availability_status:
            if availability_status == "STALE":
                availability_query = availability_query.where(
                    BloodAvailability.availability_updated_at < freshness_after
                )
            else:
                availability_query = availability_query.where(
                    BloodAvailability.availability_status == availability_status,
                    BloodAvailability.availability_updated_at >= freshness_after,
                )
        availability_query = availability_query.order_by(
            BloodAvailability.blood_group, BloodAvailability.component_type
        )
        availability_result = await self.db.execute(availability_query)
        by_bank = {}
        for record in availability_result.scalars().all():
            by_bank.setdefault(record.blood_bank_id, []).append(record)
        return [
            (bank, record)
            for bank in banks
            for record in by_bank.get(bank.id, [])
        ], total

    async def availability_for_bank(
        self, bank_id, *, blood_group: str | None, component_type: str | None
    ):
        statement = select(BloodAvailability).where(
            BloodAvailability.blood_bank_id == bank_id,
            BloodAvailability.verification_status == "VERIFIED",
        )
        if blood_group:
            statement = statement.where(BloodAvailability.blood_group == blood_group)
        if component_type:
            statement = statement.where(
                BloodAvailability.component_type.ilike(f"%{component_type.strip()}%")
            )
        result = await self.db.execute(
            statement.order_by(
                BloodAvailability.blood_group, BloodAvailability.component_type
            )
        )
        return list(result.scalars().all())

    async def verified_doctor(self, user_id):
        return await self.db.scalar(
            select(DoctorProfile).where(
                DoctorProfile.user_id == user_id,
                DoctorProfile.verification == Verification.VERIFIED,
            )
        )

    async def hospital_admin_has_hospital(self, user_id):
        return await self.db.scalar(
            select(Hospital.id).where(Hospital.admin_user_id == user_id).limit(1)
        )

    async def active_grant(self, actor_user_id, patient_id, now: datetime):
        return await self.db.scalar(
            select(EmergencyAccessGrant)
            .where(
                EmergencyAccessGrant.actor_user_id == actor_user_id,
                EmergencyAccessGrant.patient_id == patient_id,
                EmergencyAccessGrant.expires_at > now,
                EmergencyAccessGrant.revoked_at.is_(None),
            )
            .order_by(EmergencyAccessGrant.created_at.desc())
            .limit(1)
        )

    async def recent_grant_count(self, actor_user_id, since: datetime):
        return await self.db.scalar(
            select(func.count(EmergencyAccessGrant.id)).where(
                EmergencyAccessGrant.actor_user_id == actor_user_id,
                EmergencyAccessGrant.created_at >= since,
            )
        )

    async def grant(self, grant_id):
        return await self.db.get(EmergencyAccessGrant, grant_id)


def _coordinates_filter(
    statement,
    latitude_column,
    longitude_column,
    latitude: float | None,
    longitude: float | None,
    radius_km: float,
):
    if latitude is None or longitude is None:
        return statement
    latitude_delta = radius_km / 111.0
    longitude_delta = radius_km / max(
        111.0 * abs(math.cos(math.radians(latitude))), 0.1
    )
    longitude_scale = math.cos(math.radians(latitude))
    return statement.where(
        latitude_column.between(latitude - latitude_delta, latitude + latitude_delta),
        longitude_column.between(longitude - longitude_delta, longitude + longitude_delta),
        (latitude_column - latitude) * (latitude_column - latitude)
        + (longitude_column - longitude)
        * (longitude_column - longitude)
        * longitude_scale
        * longitude_scale
        <= (radius_km / 111.0) ** 2,
    )


def _distance_order(
    statement,
    latitude_column,
    longitude_column,
    latitude: float | None,
    longitude: float | None,
    name_column,
):
    if latitude is None or longitude is None:
        return statement.order_by(name_column)
    longitude_scale = math.cos(math.radians(latitude))
    approximate_distance = (
        (latitude_column - latitude) * (latitude_column - latitude)
        + (longitude_column - longitude)
        * (longitude_column - longitude)
        * longitude_scale
        * longitude_scale
    )
    return statement.order_by(approximate_distance, name_column)
