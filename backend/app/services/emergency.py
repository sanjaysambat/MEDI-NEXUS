import math
import uuid
from datetime import UTC, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, Forbidden, NotFound
from app.models.base import utcnow
from app.models.emergency import (
    AmbulanceService,
    BloodAvailability,
    BloodBank,
    EmergencyAccessGrant,
    EmergencyContact,
    EmergencyPatientInfo,
)
from app.models.profiles import Hospital, PatientProfile
from app.models.user import Role, User
from app.repositories.emergency import EmergencyRepository
from app.schemas.emergency import (
    AmbulanceResourceCreate,
    AmbulanceResourceOut,
    BloodAvailabilityCreate,
    BloodAvailabilityOut,
    BloodBankCreate,
    BloodBankOut,
    BloodBankResult,
    EmergencyAccessGrantOut,
    EmergencyAccessProfileOut,
    EmergencyContactOut,
    EmergencyHospitalOut,
    EmergencyProfileOut,
    EmergencyProfileUpdate,
)
from app.services.audit import AuditService

AVAILABILITY_MAX_AGE = timedelta(hours=1)
EMERGENCY_ACCESS_TTL = timedelta(minutes=15)
EMERGENCY_ACCESS_RATE_WINDOW = timedelta(hours=1)
EMERGENCY_ACCESS_MAX_REQUESTS = 5


class EmergencyService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = EmergencyRepository(db)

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
    ) -> tuple[list[EmergencyHospitalOut], int]:
        rows, total = await self.repo.hospitals(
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
        output = []
        for hospital in rows:
            departments = [item.strip() for item in hospital.departments.split(",") if item.strip()]
            distance = (
                _distance_km(latitude, longitude, hospital.latitude, hospital.longitude)
                if latitude is not None
                and longitude is not None
                and hospital.latitude is not None
                and hospital.longitude is not None
                else None
            )
            output.append(
                EmergencyHospitalOut(
                    id=hospital.id,
                    name=hospital.name,
                    distance_km=distance,
                    address=hospital.address,
                    city=hospital.city,
                    state=hospital.state,
                    phone=hospital.phone,
                    emergency_available=True,
                    departments=departments,
                    verification_status="VERIFIED",
                    services=departments,
                )
            )
        return output, total

    async def ambulances(
        self,
        *,
        page: int,
        limit: int,
        city: str | None,
        service_type: str | None,
        availability_status: str | None,
        latitude: float | None,
        longitude: float | None,
        radius_km: float,
    ) -> tuple[list[AmbulanceResourceOut], int]:
        rows, total = await self.repo.ambulances(
            page=page,
            limit=limit,
            city=city,
            service_type=service_type,
            availability_status=availability_status,
            freshness_after=utcnow() - AVAILABILITY_MAX_AGE,
            latitude=latitude,
            longitude=longitude,
            radius_km=radius_km,
        )
        now = utcnow()
        items = []
        for resource in rows:
            status = resource.availability_status
            if (
                resource.availability_updated_at is None
                or now - _naive_utc(resource.availability_updated_at) > AVAILABILITY_MAX_AGE
            ):
                status = "STALE"
            distance = (
                _distance_km(latitude, longitude, resource.latitude, resource.longitude)
                if latitude is not None
                and longitude is not None
                and resource.latitude is not None
                and resource.longitude is not None
                else None
            )
            items.append(
                AmbulanceResourceOut(
                    id=resource.id,
                    provider_name=resource.provider_name,
                    service_type=resource.service_type,
                    contact_phone=resource.contact_phone,
                    official_reference_url=resource.official_reference_url,
                    coverage_area=resource.coverage_area,
                    city=resource.city,
                    state=resource.state,
                    distance_km=distance,
                    availability_status=status,
                    availability_updated_at=resource.availability_updated_at,
                    verification_status=resource.verification_status,
                    active_status=resource.active_status,
                )
            )
        return items, total

    async def blood_banks(
        self,
        *,
        page: int,
        limit: int,
        city: str | None,
        blood_group: str | None,
        component_type: str | None,
        availability_status: str | None,
        latitude: float | None,
        longitude: float | None,
        radius_km: float,
    ) -> tuple[list[BloodBankResult], int]:
        rows, total = await self.repo.blood_banks(
            page=page,
            limit=limit,
            city=city,
            blood_group=blood_group,
            component_type=component_type,
            availability_status=availability_status,
            freshness_after=utcnow() - AVAILABILITY_MAX_AGE,
            latitude=latitude,
            longitude=longitude,
            radius_km=radius_km,
        )
        now = utcnow()
        grouped: dict[uuid.UUID, tuple[BloodBank, list[BloodAvailabilityOut]]] = {}
        for bank, availability in rows:
            if bank.id not in grouped:
                distance = (
                    _distance_km(latitude, longitude, bank.latitude, bank.longitude)
                    if latitude is not None
                    and longitude is not None
                    and bank.latitude is not None
                    and bank.longitude is not None
                    else None
                )
                grouped[bank.id] = (bank, [])
            status = availability.availability_status
            if (
                now - _naive_utc(availability.availability_updated_at)
                > AVAILABILITY_MAX_AGE
            ):
                status = "STALE"
            grouped[bank.id][1].append(
                BloodAvailabilityOut(
                    blood_group=availability.blood_group,
                    component_type=availability.component_type,
                    availability_status=status,
                    availability_updated_at=availability.availability_updated_at,
                    verification_status=availability.verification_status,
                )
            )
        results = []
        for bank, availability_items in grouped.values():
            distance = (
                _distance_km(latitude, longitude, bank.latitude, bank.longitude)
                if latitude is not None
                and longitude is not None
                and bank.latitude is not None
                and bank.longitude is not None
                else None
            )
            results.append(
                BloodBankResult(
                    bank=BloodBankOut(
                        id=bank.id,
                        name=bank.name,
                        hospital_id=bank.hospital_id,
                        address=bank.address,
                        city=bank.city,
                        state=bank.state,
                        phone=bank.phone,
                        official_reference_url=bank.official_reference_url,
                        distance_km=distance,
                        verification_status=bank.verification_status,
                        active_status=bank.active_status,
                    ),
                    availability=availability_items,
                )
            )
        results.sort(
            key=lambda result: (
                result.bank.distance_km is None,
                result.bank.distance_km or 0,
                result.bank.name,
            )
        )
        return results, total

    async def blood_bank_availability(
        self, bank_id: uuid.UUID, blood_group: str | None, component_type: str | None
    ) -> list[BloodAvailabilityOut]:
        bank = await self.db.get(BloodBank, bank_id)
        if bank is None or not bank.active_status or bank.verification_status != "VERIFIED":
            raise NotFound("Verified blood bank")
        rows = await self.repo.availability_for_bank(
            bank_id, blood_group=blood_group, component_type=component_type
        )
        now = utcnow()
        return [
            BloodAvailabilityOut(
                blood_group=item.blood_group,
                component_type=item.component_type,
                availability_status=(
                    "STALE"
                    if now - _naive_utc(item.availability_updated_at)
                    > AVAILABILITY_MAX_AGE
                    else item.availability_status
                ),
                availability_updated_at=item.availability_updated_at,
                verification_status=item.verification_status,
            )
            for item in rows
        ]

    async def admin_ambulances(self, actor: User, page: int, limit: int):
        self._require_admin(actor)
        rows, total = await self.repo.all_ambulances(page, limit)
        return [self._ambulance_out(item) for item in rows], total

    async def admin_blood_banks(self, actor: User, page: int, limit: int):
        self._require_admin(actor)
        rows, total = await self.repo.all_blood_banks(page, limit)
        return [self._blood_bank_out(item) for item in rows], total

    async def emergency_profile(self, user: User) -> EmergencyProfileOut:
        patient, patient_user = await self._patient_for_user(user)
        info = await self.repo.emergency_info(patient.id)
        contacts = await self.repo.contacts(patient.id)
        return self._profile_out(patient, patient_user.full_name, info, contacts)

    async def update_emergency_profile(
        self, user: User, data: EmergencyProfileUpdate
    ) -> EmergencyProfileOut:
        patient, patient_user = await self._patient_for_user(user)
        if len({contact.priority for contact in data.contacts}) != len(data.contacts):
            raise AppError(
                "DUPLICATE_CONTACT_PRIORITY",
                "Each emergency contact must have a different priority",
            )
        patient.blood_group = data.blood_group
        info = await self.repo.emergency_info(patient.id)
        if info is None:
            info = EmergencyPatientInfo(patient_id=patient.id)
            self.db.add(info)
        info.allergies = data.allergies
        info.current_medications = data.current_medications
        info.major_conditions = data.major_conditions
        info.emergency_notes = data.emergency_notes

        old_contacts = await self.repo.contacts(patient.id)
        for contact in old_contacts:
            await self.db.delete(contact)
        new_contacts = [
            EmergencyContact(
                patient_id=patient.id,
                name=contact.name,
                relationship=contact.relationship,
                phone=contact.phone,
                priority=contact.priority,
            )
            for contact in data.contacts
        ]
        self.db.add_all(new_contacts)
        await self.db.flush()
        await AuditService(self.db).log(
            user.id,
            "EMERGENCY_PROFILE_UPDATED",
            "patient_emergency_profile",
            str(patient.id),
        )
        return self._profile_out(patient, patient_user.full_name, info, new_contacts)

    async def create_break_glass_grant(
        self, actor: User, patient_id: uuid.UUID, reason: str
    ) -> EmergencyAccessGrantOut:
        await self._require_emergency_provider(actor)
        patient_row = await self.repo.patient_by_id(patient_id)
        if patient_row is None:
            raise NotFound("Patient")
        await self.repo.lock_patient(patient_id)
        now = utcnow()
        existing = await self.repo.active_grant(actor.id, patient_id, now)
        if existing is not None:
            raise AppError(
                "ACTIVE_EMERGENCY_ACCESS_EXISTS",
                "An active emergency access grant already exists for this patient",
                409,
            )
        recent_count = await self.repo.recent_grant_count(
            actor.id, now - EMERGENCY_ACCESS_RATE_WINDOW
        )
        if recent_count >= EMERGENCY_ACCESS_MAX_REQUESTS:
            raise AppError(
                "EMERGENCY_ACCESS_RATE_LIMITED",
                "Too many emergency access grants were requested. Contact your administrator.",
                429,
            )
        grant = EmergencyAccessGrant(
            patient_id=patient_id,
            actor_user_id=actor.id,
            reason=reason,
            scope="MINIMAL_EMERGENCY_PROFILE",
            expires_at=now + EMERGENCY_ACCESS_TTL,
        )
        self.db.add(grant)
        await self.db.flush()
        await AuditService(self.db).log(
            actor.id,
            "EMERGENCY_ACCESS_GRANTED",
            "emergency_access_grant",
            str(grant.id),
            {
                "patient_id": str(patient_id),
                "scope": grant.scope,
                "reason": reason,
                "expires_at": grant.expires_at.isoformat(),
            },
        )
        return self._grant_out(grant, now)

    async def emergency_access_profile(
        self, actor: User, grant_id: uuid.UUID
    ) -> EmergencyAccessProfileOut | None:
        await self._require_emergency_provider(actor)
        grant = await self.repo.grant(grant_id)
        if grant is None or grant.actor_user_id != actor.id:
            raise NotFound("Emergency access grant")
        now = utcnow()
        if grant.revoked_at is not None:
            raise AppError("EMERGENCY_ACCESS_REVOKED", "Emergency access has been revoked", 410)
        if _naive_utc(grant.expires_at) <= now:
            grant.revoked_at = now
            await AuditService(self.db).log(
                actor.id,
                "EMERGENCY_ACCESS_EXPIRED",
                "emergency_access_grant",
                str(grant.id),
                {"scope": grant.scope},
            )
            return None
        patient_row = await self.repo.patient_by_id(grant.patient_id)
        if patient_row is None:
            raise NotFound("Patient")
        patient, patient_user = patient_row
        info = await self.repo.emergency_info(patient.id)
        contacts = await self.repo.contacts(patient.id)
        grant.used_at = now
        await AuditService(self.db).log(
            actor.id,
            "EMERGENCY_ACCESS_USED",
            "emergency_access_grant",
            str(grant.id),
            {"scope": grant.scope},
        )
        await AuditService(self.db).log(
            actor.id,
            "EMERGENCY_PROFILE_VIEWED",
            "patient_emergency_profile",
            str(patient.id),
            {"scope": grant.scope, "grant_id": str(grant.id)},
        )
        profile = self._profile_out(patient, patient_user.full_name, info, contacts)
        profile.emergency_notes = None
        return EmergencyAccessProfileOut(
            grant=self._grant_out(grant, now), profile=profile
        )

    async def revoke_emergency_access(
        self, actor: User, grant_id: uuid.UUID
    ) -> EmergencyAccessGrantOut:
        grant = await self.repo.grant(grant_id)
        if grant is None:
            raise NotFound("Emergency access grant")
        patient_row = (
            await self.repo.patient(actor.id)
            if actor.role == Role.PATIENT
            else None
        )
        is_patient = patient_row is not None and patient_row[0].id == grant.patient_id
        if actor.id != grant.actor_user_id and not is_patient:
            raise NotFound("Emergency access grant")
        now = utcnow()
        if grant.revoked_at is None:
            grant.revoked_at = now
            await AuditService(self.db).log(
                actor.id,
                "EMERGENCY_ACCESS_REVOKED",
                "emergency_access_grant",
                str(grant.id),
                {"scope": grant.scope},
            )
        return self._grant_out(grant, now)

    async def create_ambulance(
        self, actor: User, data: AmbulanceResourceCreate
    ) -> AmbulanceResourceOut:
        self._require_admin(actor)
        resource = AmbulanceService(
            provider_name=data.provider_name,
            service_type=data.service_type,
            contact_phone=data.contact_phone,
            official_reference_url=(
                str(data.official_reference_url) if data.official_reference_url else None
            ),
            coverage_area=data.coverage_area,
            city=data.city,
            state=data.state,
            latitude=data.latitude,
            longitude=data.longitude,
            availability_status=data.availability_status,
            availability_updated_at=data.availability_updated_at,
            verification_status=data.verification_status,
            active_status=data.active_status,
            updated_by_user_id=actor.id,
        )
        self.db.add(resource)
        await self.db.flush()
        await AuditService(self.db).log(
            actor.id, "AMBULANCE_RESOURCE_UPDATED", "ambulance_service", str(resource.id)
        )
        return self._ambulance_out(resource)

    async def update_ambulance(
        self, actor: User, resource_id: uuid.UUID, data: AmbulanceResourceCreate
    ) -> AmbulanceResourceOut:
        self._require_admin(actor)
        resource = await self.db.get(AmbulanceService, resource_id)
        if resource is None:
            raise NotFound("Ambulance resource")
        self._set_ambulance(resource, data, actor.id)
        await AuditService(self.db).log(
            actor.id,
            "AMBULANCE_RESOURCE_UPDATED",
            "ambulance_service",
            str(resource.id),
        )
        return self._ambulance_out(resource)

    async def create_blood_bank(
        self, actor: User, data: BloodBankCreate
    ) -> BloodBankOut:
        self._require_admin(actor)
        if data.hospital_id is not None:
            hospital = await self.db.get(Hospital, data.hospital_id)
            if hospital is None:
                raise NotFound("Hospital")
        bank = BloodBank(
            name=data.name,
            hospital_id=data.hospital_id,
            address=data.address,
            city=data.city,
            state=data.state,
            phone=data.phone,
            latitude=data.latitude,
            longitude=data.longitude,
            official_reference_url=(
                str(data.official_reference_url) if data.official_reference_url else None
            ),
            verification_status=data.verification_status,
            active_status=data.active_status,
            updated_by_user_id=actor.id,
        )
        self.db.add(bank)
        await self.db.flush()
        await AuditService(self.db).log(
            actor.id, "BLOOD_BANK_RESOURCE_UPDATED", "blood_bank", str(bank.id)
        )
        return self._blood_bank_out(bank)

    async def update_blood_availability(
        self,
        actor: User,
        bank_id: uuid.UUID,
        data: BloodAvailabilityCreate,
    ) -> BloodAvailabilityOut:
        self._require_admin(actor)
        bank = await self.db.get(BloodBank, bank_id)
        if bank is None:
            raise NotFound("Blood bank")
        result = await self.db.execute(
            select(BloodAvailability).where(
                BloodAvailability.blood_bank_id == bank_id,
                BloodAvailability.blood_group == data.blood_group,
                BloodAvailability.component_type == data.component_type,
            )
        )
        item = result.scalar_one_or_none()
        if item is None:
            item = BloodAvailability(
                blood_bank_id=bank_id,
                blood_group=data.blood_group,
                component_type=data.component_type,
            )
            self.db.add(item)
        item.availability_status = data.availability_status
        item.availability_updated_at = data.availability_updated_at or utcnow()
        item.verification_status = data.verification_status
        item.updated_by_user_id = actor.id
        await self.db.flush()
        await AuditService(self.db).log(
            actor.id,
            "BLOOD_AVAILABILITY_UPDATED",
            "blood_bank",
            str(bank_id),
            {
                "blood_group": data.blood_group,
                "component_type": data.component_type,
                "availability_status": data.availability_status,
            },
        )
        status = item.availability_status
        if utcnow() - _naive_utc(item.availability_updated_at) > AVAILABILITY_MAX_AGE:
            status = "STALE"
        return BloodAvailabilityOut(
            blood_group=item.blood_group,
            component_type=item.component_type,
            availability_status=status,
            availability_updated_at=item.availability_updated_at,
            verification_status=item.verification_status,
        )

    async def _patient_for_user(self, user: User):
        if user.role != Role.PATIENT:
            raise Forbidden("Patient access is required")
        row = await self.repo.patient(user.id)
        if row is None:
            raise NotFound("Patient profile")
        return row

    async def _require_emergency_provider(self, user: User) -> None:
        if user.role == Role.DOCTOR:
            if await self.repo.verified_doctor(user.id) is None:
                raise Forbidden("A verified doctor profile is required")
            return
        if user.role == Role.HOSPITAL_ADMIN:
            if await self.repo.hospital_admin_has_hospital(user.id) is None:
                raise Forbidden("A hospital profile is required")
            return
        raise Forbidden("Only verified doctors and hospital administrators can use emergency access")

    @staticmethod
    def _require_admin(user: User) -> None:
        if user.role != Role.SYSTEM_ADMIN:
            raise Forbidden()

    @staticmethod
    def _profile_out(patient, patient_name, info, contacts):
        return EmergencyProfileOut(
            patient_name=patient_name,
            blood_group=patient.blood_group,
            allergies=info.allergies if info else None,
            current_medications=info.current_medications if info else None,
            major_conditions=info.major_conditions if info else None,
            emergency_notes=info.emergency_notes if info else None,
            contacts=[
                EmergencyContactOut(
                    id=contact.id,
                    name=contact.name,
                    relationship=contact.relationship,
                    phone=contact.phone,
                    priority=contact.priority,
                )
                for contact in contacts
            ],
            source="PATIENT_PROVIDED",
            last_updated_at=max(
                (record.updated_at for record in [info, *contacts] if record is not None),
                default=patient.updated_at,
            ),
        )

    @staticmethod
    def _grant_out(grant: EmergencyAccessGrant, now) -> EmergencyAccessGrantOut:
        return EmergencyAccessGrantOut(
            id=grant.id,
            patient_id=grant.patient_id,
            scope=grant.scope,
            expires_at=grant.expires_at,
            active=grant.revoked_at is None and _naive_utc(grant.expires_at) > now,
        )

    @staticmethod
    def _ambulance_out(resource: AmbulanceService) -> AmbulanceResourceOut:
        now = utcnow()
        status = resource.availability_status
        if (
            resource.availability_updated_at is None
            or now - _naive_utc(resource.availability_updated_at) > AVAILABILITY_MAX_AGE
        ):
            status = "STALE"
        return AmbulanceResourceOut(
            id=resource.id,
            provider_name=resource.provider_name,
            service_type=resource.service_type,
            contact_phone=resource.contact_phone,
            official_reference_url=resource.official_reference_url,
            coverage_area=resource.coverage_area,
            city=resource.city,
            state=resource.state,
            distance_km=None,
            availability_status=status,
            availability_updated_at=resource.availability_updated_at,
            verification_status=resource.verification_status,
            active_status=resource.active_status,
        )

    @staticmethod
    def _set_ambulance(resource, data, actor_id):
        resource.provider_name = data.provider_name
        resource.service_type = data.service_type
        resource.contact_phone = data.contact_phone
        resource.official_reference_url = (
            str(data.official_reference_url) if data.official_reference_url else None
        )
        resource.coverage_area = data.coverage_area
        resource.city = data.city
        resource.state = data.state
        resource.latitude = data.latitude
        resource.longitude = data.longitude
        resource.availability_status = data.availability_status
        resource.availability_updated_at = (
            data.availability_updated_at
            or (utcnow() if data.availability_status != "UNKNOWN" else None)
        )
        resource.verification_status = data.verification_status
        resource.active_status = data.active_status
        resource.updated_by_user_id = actor_id

    @staticmethod
    def _blood_bank_out(bank: BloodBank) -> BloodBankOut:
        return BloodBankOut(
            id=bank.id,
            name=bank.name,
            hospital_id=bank.hospital_id,
            address=bank.address,
            city=bank.city,
            state=bank.state,
            phone=bank.phone,
            official_reference_url=bank.official_reference_url,
            distance_km=None,
            verification_status=bank.verification_status,
            active_status=bank.active_status,
        )


def _naive_utc(value):
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo is not None else value


def _distance_km(lat1, lon1, lat2, lon2) -> float:
    radians = math.pi / 180
    delta_lat = (lat2 - lat1) * radians
    delta_lon = (lon2 - lon1) * radians
    value = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1 * radians)
        * math.cos(lat2 * radians)
        * math.sin(delta_lon / 2) ** 2
    )
    return round(12742 * math.asin(math.sqrt(min(1.0, max(0.0, value)))), 1)
