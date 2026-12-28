"""MediNexus AI API v2 - Emergency & Critical Care Coordination Service.

Implements domain business logic for:
- Patient emergency safety profile management (allergies, meds, conditions, blood group, ranked contacts)
- Audited break-glass emergency clinician access with rate limiting and 15-minute TTL
- Emergency hospital discovery with proximity calculations and emergency capability validation
- Ambulance directory with verification checks, staleness tracking, and dispatch disclaimer
- Blood bank and component inventory tracking with freshness validation
- Operational emergency summary metrics and full HIPAA-compliant audit trail
"""

from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
import math
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import delete, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.emergency import (
    AmbulanceService,
    BloodAvailability,
    BloodBank,
    EmergencyAccessGrant,
    EmergencyContact,
    EmergencyPatientInfo,
)
from app.models.hospital import Hospital
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.schemas.emergency import (
    AmbulanceResourceIn,
    AmbulanceResourceListResponse,
    AmbulanceResourceOut,
    AmbulanceResourcePatch,
    BloodAvailabilityIn,
    BloodAvailabilityOut,
    BloodBankIn,
    BloodBankListResponse,
    BloodBankOut,
    BloodBankResult,
    BreakGlassRequest,
    EmergencyAccessGrantOut,
    EmergencyAccessProfileOut,
    EmergencyContactOut,
    EmergencyHospitalListResponse,
    EmergencyHospitalOut,
    EmergencyProfileOut,
    EmergencyProfileUpdate,
    EmergencySummaryOut,
    STANDARD_EMERGENCY_DISCLAIMER,
)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance between two geospatial coordinates in kilometers."""
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(r * c, 2)


def _validate_lat_lon(lat: float | None, lon: float | None) -> None:
    """Enforce pairwise presence and geographic bounds for coordinate filters."""
    if (lat is None and lon is not None) or (lat is not None and lon is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Both latitude and longitude must be provided together",
        )
    if lat is not None and not (-90.0 <= lat <= 90.0):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Latitude must be between -90 and 90 degrees",
        )
    if lon is not None and not (-180.0 <= lon <= 180.0):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Longitude must be between -180 and 180 degrees",
        )


def _compute_staleness(status_val: str, updated_at: datetime | None, now: datetime) -> str:
    """Dynamically mark data older than 1 hour as STALE."""
    if not updated_at:
        return "UNKNOWN"
    if now - updated_at > timedelta(hours=1):
        return "STALE"
    return status_val


class EmergencyService:
    """Domain service managing emergency critical care workflows, registries, and access."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _log_audit(
        self,
        user_id: uuid.UUID | None,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Append an audit log entry for HIPAA / regulatory compliance."""
        entry = AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            log_metadata=metadata,
        )
        self.db.add(entry)

    async def _get_patient_profile_for_user(self, user: User) -> PatientProfile:
        """Resolve the PatientProfile record belonging to the authenticated user."""
        q = select(PatientProfile).where(PatientProfile.user_id == user.id)
        pat = (await self.db.execute(q)).scalar_one_or_none()
        if not pat:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found",
            )
        return pat

    async def _require_emergency_provider(self, user: User) -> None:
        """Ensure the user is an authorized clinician or emergency coordinator."""
        roles = set(user.roles_list)
        if user.role in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN) or "PARAMEDIC" in roles:
            return

        if user.role == Role.DOCTOR:
            q = select(DoctorProfile).where(DoctorProfile.user_id == user.id)
            doc = (await self.db.execute(q)).scalar_one_or_none()
            if not doc:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Doctor profile not found",
                )
            if doc.verification != VerificationStatus.VERIFIED:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Doctor profile must be verified to request break-glass access",
                )
            return

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only verified clinicians or emergency coordinators may request break-glass access",
        )

    # -----------------------------------------------------------------------
    # 1. Patient Emergency Profile
    # -----------------------------------------------------------------------

    async def get_emergency_profile(
        self,
        user: User,
        patient_id: uuid.UUID | None = None,
    ) -> EmergencyProfileOut:
        """Retrieve patient emergency clinical safety profile."""
        if patient_id is None:
            if user.role == Role.PATIENT:
                patient_profile = await self._get_patient_profile_for_user(user)
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="patient_id parameter is required for non-patient users",
                )
        else:
            patient_profile = await self.db.get(PatientProfile, patient_id)
            if not patient_profile:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Patient profile not found",
                )
            if user.role == Role.PATIENT:
                if patient_profile.user_id != user.id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Access denied to another patient's emergency profile",
                    )
            elif user.role in (Role.DOCTOR, Role.HOSPITAL_ADMIN) or "PARAMEDIC" in set(user.roles_list):
                now = datetime.now(timezone.utc).replace(tzinfo=None)
                grant_q = select(EmergencyAccessGrant).where(
                    EmergencyAccessGrant.patient_id == patient_profile.id,
                    EmergencyAccessGrant.actor_user_id == user.id,
                    EmergencyAccessGrant.revoked_at.is_(None),
                    EmergencyAccessGrant.expires_at > now,
                )
                active_grant = (await self.db.execute(grant_q)).scalar_one_or_none()
                if not active_grant:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Break-glass emergency access grant required to view another patient's emergency profile",
                    )
            elif user.role != Role.SYSTEM_ADMIN:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied",
                )

        info_q = select(EmergencyPatientInfo).where(EmergencyPatientInfo.patient_id == patient_profile.id)
        info = (await self.db.execute(info_q)).scalar_one_or_none()

        contacts_q = (
            select(EmergencyContact)
            .where(EmergencyContact.patient_id == patient_profile.id)
            .order_by(EmergencyContact.priority.asc())
        )
        contacts = (await self.db.execute(contacts_q)).scalars().all()

        user_obj = await self.db.get(User, patient_profile.user_id)
        patient_name = user_obj.full_name if user_obj else None

        # Mask notes if viewed by clinician rather than the patient themselves or an admin
        is_owner_or_admin = (user.role == Role.PATIENT and patient_profile.user_id == user.id) or user.role == Role.SYSTEM_ADMIN
        notes = info.emergency_notes if (info and is_owner_or_admin) else None

        contacts_out = [
            EmergencyContactOut(
                id=c.id,
                name=c.name,
                relationship=c.relationship_name,
                phone=c.phone,
                priority=c.priority,
            )
            for c in contacts
        ]

        await self._log_audit(
            user.id,
            "EMERGENCY_PROFILE_VIEWED",
            "emergency_patient_info",
            str(patient_profile.id),
            {"access_type": "DIRECT" if is_owner_or_admin else "CLINICAL_BREAK_GLASS"},
        )
        await self.db.commit()

        return EmergencyProfileOut(
            patient_id=patient_profile.id,
            patient_name=patient_name,
            blood_group=patient_profile.blood_group,
            allergies=info.allergies if info else None,
            current_medications=info.current_medications if info else None,
            major_conditions=info.major_conditions if info else None,
            emergency_notes=notes,
            contacts=contacts_out,
            source="PATIENT_PROVIDED",
            last_updated_at=info.updated_at if info else patient_profile.updated_at,
        )

    async def update_emergency_profile(
        self,
        user: User,
        data: EmergencyProfileUpdate,
        patient_id: uuid.UUID | None = None,
    ) -> EmergencyProfileOut:
        """Create or update patient emergency clinical safety profile and ranked contacts."""
        if user.role == Role.PATIENT:
            patient_profile = await self._get_patient_profile_for_user(user)
        elif user.role == Role.SYSTEM_ADMIN and patient_id:
            patient_profile = await self.db.get(PatientProfile, patient_id)
            if not patient_profile:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Patient profile not found",
                )
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only patients or administrators may update emergency profiles",
            )

        now = datetime.now(timezone.utc).replace(tzinfo=None)

        if data.blood_group is not None:
            patient_profile.blood_group = data.blood_group
            patient_profile.updated_at = now

        info_q = select(EmergencyPatientInfo).where(EmergencyPatientInfo.patient_id == patient_profile.id)
        info = (await self.db.execute(info_q)).scalar_one_or_none()

        if not info:
            info = EmergencyPatientInfo(
                patient_id=patient_profile.id,
                allergies=data.allergies,
                current_medications=data.current_medications,
                major_conditions=data.major_conditions,
                emergency_notes=data.emergency_notes,
                created_at=now,
                updated_at=now,
            )
            self.db.add(info)
        else:
            if data.allergies is not None:
                info.allergies = data.allergies
            if data.current_medications is not None:
                info.current_medications = data.current_medications
            if data.major_conditions is not None:
                info.major_conditions = data.major_conditions
            if data.emergency_notes is not None:
                info.emergency_notes = data.emergency_notes
            info.updated_at = now

        # Update emergency contacts if provided
        if data.contacts is not None:
            priorities = [c.priority for c in data.contacts]
            if len(priorities) != len(set(priorities)):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Each emergency contact must have a distinct priority rank (1-5)",
                )

            await self.db.execute(
                delete(EmergencyContact).where(EmergencyContact.patient_id == patient_profile.id)
            )
            for c in data.contacts:
                contact = EmergencyContact(
                    patient_id=patient_profile.id,
                    name=c.name,
                    relationship_name=c.relationship,
                    phone=c.phone,
                    priority=c.priority,
                    created_at=now,
                    updated_at=now,
                )
                self.db.add(contact)

        await self._log_audit(
            user.id,
            "EMERGENCY_PROFILE_UPDATED",
            "emergency_patient_info",
            str(patient_profile.id),
            {
                "contacts_count": len(data.contacts) if data.contacts is not None else 0,
                "blood_group": data.blood_group,
            },
        )
        await self.db.commit()

        # Reload contacts
        contacts_q = (
            select(EmergencyContact)
            .where(EmergencyContact.patient_id == patient_profile.id)
            .order_by(EmergencyContact.priority.asc())
        )
        contacts = (await self.db.execute(contacts_q)).scalars().all()

        user_obj = await self.db.get(User, patient_profile.user_id)
        patient_name = user_obj.full_name if user_obj else None

        contacts_out = [
            EmergencyContactOut(
                id=c.id,
                name=c.name,
                relationship=c.relationship_name,
                phone=c.phone,
                priority=c.priority,
            )
            for c in contacts
        ]

        return EmergencyProfileOut(
            patient_id=patient_profile.id,
            patient_name=patient_name,
            blood_group=patient_profile.blood_group,
            allergies=info.allergies,
            current_medications=info.current_medications,
            major_conditions=info.major_conditions,
            emergency_notes=info.emergency_notes,
            contacts=contacts_out,
            source="PATIENT_PROVIDED",
            last_updated_at=info.updated_at,
        )

    # -----------------------------------------------------------------------
    # 2. Break-Glass Emergency Access
    # -----------------------------------------------------------------------

    async def create_break_glass_grant(
        self,
        user: User,
        data: BreakGlassRequest,
    ) -> EmergencyAccessGrantOut:
        """Create an audited 15-minute break-glass emergency access grant."""
        await self._require_emergency_provider(user)

        patient = await self.db.get(PatientProfile, data.patient_id)
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target patient profile not found",
            )

        now = datetime.now(timezone.utc).replace(tzinfo=None)

        # Rate limit check: maximum 5 requests per hour per actor
        one_hour_ago = now - timedelta(hours=1)
        count_q = select(func.count(EmergencyAccessGrant.id)).where(
            EmergencyAccessGrant.actor_user_id == user.id,
            EmergencyAccessGrant.created_at >= one_hour_ago,
        )
        count_res = (await self.db.execute(count_q)).scalar_one()
        if count_res >= 5:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Break-glass rate limit exceeded (maximum 5 requests per hour)",
            )

        # Check for active existing grant for this patient and actor
        active_q = select(EmergencyAccessGrant).where(
            EmergencyAccessGrant.actor_user_id == user.id,
            EmergencyAccessGrant.patient_id == data.patient_id,
            EmergencyAccessGrant.revoked_at.is_(None),
            EmergencyAccessGrant.expires_at > now,
        )
        existing = (await self.db.execute(active_q)).scalar_one_or_none()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An active break-glass emergency access grant already exists for this patient",
            )

        expires_at = now + timedelta(minutes=15)
        grant = EmergencyAccessGrant(
            patient_id=data.patient_id,
            actor_user_id=user.id,
            reason=data.reason,
            scope="MINIMAL_EMERGENCY_PROFILE",
            expires_at=expires_at,
            created_at=now,
            updated_at=now,
        )
        self.db.add(grant)
        await self.db.flush()

        await self._log_audit(
            user.id,
            "EMERGENCY_ACCESS_GRANTED",
            "emergency_access_grant",
            str(grant.id),
            {
                "patient_id": str(data.patient_id),
                "reason": data.reason,
                "scope": grant.scope,
                "expires_at": expires_at.isoformat(),
            },
        )
        await self.db.commit()
        await self.db.refresh(grant)

        return EmergencyAccessGrantOut(
            id=grant.id,
            patient_id=grant.patient_id,
            actor_user_id=grant.actor_user_id,
            reason=grant.reason,
            scope=grant.scope,
            expires_at=grant.expires_at,
            revoked_at=grant.revoked_at,
            active=True,
            created_at=grant.created_at,
        )

    async def emergency_access_profile(
        self,
        user: User,
        grant_id: uuid.UUID,
    ) -> EmergencyAccessProfileOut:
        """Access minimal emergency profile through an active break-glass grant."""
        grant = await self.db.get(EmergencyAccessGrant, grant_id)
        if not grant:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Emergency access grant not found",
            )

        if user.role != Role.SYSTEM_ADMIN and grant.actor_user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this emergency grant",
            )

        if grant.revoked_at is not None:
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="Emergency access grant has been revoked",
            )

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if now > grant.expires_at:
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="Emergency access grant has expired",
            )

        # Mark grant as used
        grant.used_at = now
        grant.updated_at = now

        patient = await self.db.get(PatientProfile, grant.patient_id)
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target patient profile not found",
            )

        info_q = select(EmergencyPatientInfo).where(EmergencyPatientInfo.patient_id == patient.id)
        info = (await self.db.execute(info_q)).scalar_one_or_none()

        contacts_q = (
            select(EmergencyContact)
            .where(EmergencyContact.patient_id == patient.id)
            .order_by(EmergencyContact.priority.asc())
        )
        contacts = (await self.db.execute(contacts_q)).scalars().all()

        user_obj = await self.db.get(User, patient.user_id)
        patient_name = user_obj.full_name if user_obj else None

        contacts_out = [
            EmergencyContactOut(
                id=c.id,
                name=c.name,
                relationship=c.relationship_name,
                phone=c.phone,
                priority=c.priority,
            )
            for c in contacts
        ]

        # Break-glass view masks patient emergency personal notes to preserve privacy
        profile_out = EmergencyProfileOut(
            patient_id=patient.id,
            patient_name=patient_name,
            blood_group=patient.blood_group,
            allergies=info.allergies if info else None,
            current_medications=info.current_medications if info else None,
            major_conditions=info.major_conditions if info else None,
            emergency_notes=None,
            contacts=contacts_out,
            source="PATIENT_PROVIDED",
            last_updated_at=info.updated_at if info else patient.updated_at,
        )

        grant_out = EmergencyAccessGrantOut(
            id=grant.id,
            patient_id=grant.patient_id,
            actor_user_id=grant.actor_user_id,
            reason=grant.reason,
            scope=grant.scope,
            expires_at=grant.expires_at,
            revoked_at=grant.revoked_at,
            active=True,
            created_at=grant.created_at,
        )

        await self._log_audit(
            user.id,
            "EMERGENCY_ACCESS_USED",
            "emergency_access_grant",
            str(grant.id),
        )
        await self._log_audit(
            user.id,
            "EMERGENCY_PROFILE_VIEWED",
            "emergency_patient_info",
            str(patient.id),
            {"grant_id": str(grant.id), "scope": grant.scope},
        )
        await self.db.commit()

        return EmergencyAccessProfileOut(grant=grant_out, profile=profile_out)

    async def revoke_emergency_access(
        self,
        user: User,
        grant_id: uuid.UUID,
    ) -> EmergencyAccessGrantOut:
        """Revoke an active break-glass emergency access grant."""
        grant = await self.db.get(EmergencyAccessGrant, grant_id)
        if not grant:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Emergency access grant not found",
            )

        is_actor = grant.actor_user_id == user.id
        is_admin = user.role == Role.SYSTEM_ADMIN
        is_patient = False
        if user.role == Role.PATIENT:
            pat_q = select(PatientProfile).where(PatientProfile.user_id == user.id)
            pat = (await self.db.execute(pat_q)).scalar_one_or_none()
            if pat and pat.id == grant.patient_id:
                is_patient = True

        if not (is_actor or is_patient or is_admin):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to revoke this emergency access grant",
            )

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if grant.revoked_at is None:
            grant.revoked_at = now
            grant.updated_at = now
            await self._log_audit(
                user.id,
                "EMERGENCY_ACCESS_REVOKED",
                "emergency_access_grant",
                str(grant.id),
                {"revoked_by_role": user.role.value},
            )
            await self.db.commit()
            await self.db.refresh(grant)

        return EmergencyAccessGrantOut(
            id=grant.id,
            patient_id=grant.patient_id,
            actor_user_id=grant.actor_user_id,
            reason=grant.reason,
            scope=grant.scope,
            expires_at=grant.expires_at,
            revoked_at=grant.revoked_at,
            active=False,
            created_at=grant.created_at,
        )

    async def list_grants(
        self,
        user: User,
        patient_id: uuid.UUID | None = None,
    ) -> list[EmergencyAccessGrantOut]:
        """List break-glass grants filtered by role context."""
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if user.role == Role.PATIENT:
            pat = await self._get_patient_profile_for_user(user)
            q = select(EmergencyAccessGrant).where(EmergencyAccessGrant.patient_id == pat.id)
        elif user.role in (Role.DOCTOR, Role.HOSPITAL_ADMIN) or "PARAMEDIC" in set(user.roles_list):
            q = select(EmergencyAccessGrant).where(EmergencyAccessGrant.actor_user_id == user.id)
            if patient_id:
                q = q.where(EmergencyAccessGrant.patient_id == patient_id)
        elif user.role == Role.SYSTEM_ADMIN:
            q = select(EmergencyAccessGrant)
            if patient_id:
                q = q.where(EmergencyAccessGrant.patient_id == patient_id)
        else:
            return []

        q = q.order_by(EmergencyAccessGrant.created_at.desc())
        grants = (await self.db.execute(q)).scalars().all()

        return [
            EmergencyAccessGrantOut(
                id=g.id,
                patient_id=g.patient_id,
                actor_user_id=g.actor_user_id,
                reason=g.reason,
                scope=g.scope,
                expires_at=g.expires_at,
                revoked_at=g.revoked_at,
                active=(g.revoked_at is None and g.expires_at > now),
                created_at=g.created_at,
            )
            for g in grants
        ]

    # -----------------------------------------------------------------------
    # 3. Emergency Hospital Discovery
    # -----------------------------------------------------------------------

    async def hospitals(
        self,
        page: int = 1,
        limit: int = 20,
        search: str | None = None,
        city: str | None = None,
        state: str | None = None,
        department: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        radius_km: float | None = None,
    ) -> EmergencyHospitalListResponse:
        """Discover accredited healthcare facilities with active emergency units."""
        _validate_lat_lon(latitude, longitude)

        q = select(Hospital).where(Hospital.emergency.is_(True))

        if city:
            q = q.where(Hospital.city.ilike(f"%{city}%"))
        if state:
            q = q.where(Hospital.state.ilike(f"%{state}%"))
        if department:
            q = q.where(Hospital.departments.ilike(f"%{department}%"))
        if search:
            term = f"%{search}%"
            q = q.where(
                or_(
                    Hospital.name.ilike(term),
                    Hospital.city.ilike(term),
                    Hospital.address.ilike(term),
                )
            )

        all_hospitals = (await self.db.execute(q)).scalars().all()

        # Geospatial proximity computation and radius filtering
        computed_hospitals: list[tuple[Hospital, float | None]] = []
        for h in all_hospitals:
            dist: float | None = None
            if latitude is not None and longitude is not None and h.latitude is not None and h.longitude is not None:
                dist = _haversine_km(latitude, longitude, h.latitude, h.longitude)
                if radius_km is not None and dist > radius_km:
                    continue
            computed_hospitals.append((h, dist))

        # Sort by distance if location provided, else by name
        if latitude is not None and longitude is not None:
            computed_hospitals.sort(key=lambda item: (item[1] is None, item[1]))
        else:
            computed_hospitals.sort(key=lambda item: item[0].name.lower())

        total = len(computed_hospitals)
        start = (page - 1) * limit
        paginated = computed_hospitals[start : start + limit]

        items = []
        for h, dist in paginated:
            depts = [d.strip() for d in h.departments.split(",") if d.strip()] if h.departments else []
            items.append(
                EmergencyHospitalOut(
                    id=h.id,
                    name=h.name,
                    distance_km=dist,
                    address=h.address,
                    city=h.city,
                    state=h.state,
                    phone=h.phone,
                    emergency_available=True,
                    departments=depts,
                    verification_status="VERIFIED",
                    services=["Emergency Care", "Trauma Unit", "Intensive Care"],
                    availability_source="PLATFORM_RECORDED_AVAILABILITY",
                )
            )

        return EmergencyHospitalListResponse(
            items=items,
            total=total,
            page=page,
            page_size=limit,
        )

    # -----------------------------------------------------------------------
    # 4. Ambulance Resource Directory
    # -----------------------------------------------------------------------

    async def ambulances(
        self,
        page: int = 1,
        limit: int = 20,
        city: str | None = None,
        service_type: str | None = None,
        availability_status: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        radius_km: float | None = None,
    ) -> AmbulanceResourceListResponse:
        """Search verified and active ambulance services with staleness tracking."""
        _validate_lat_lon(latitude, longitude)

        q = select(AmbulanceService).where(
            AmbulanceService.active_status.is_(True),
            AmbulanceService.verification_status == "VERIFIED",
        )

        if city:
            q = q.where(AmbulanceService.city.ilike(f"%{city}%"))
        if service_type:
            q = q.where(AmbulanceService.service_type.ilike(f"%{service_type}%"))
        if availability_status:
            q = q.where(AmbulanceService.availability_status == availability_status)

        all_ambulances = (await self.db.execute(q)).scalars().all()
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        computed_ambulances: list[tuple[AmbulanceService, str, float | None]] = []
        for amb in all_ambulances:
            effective_status = _compute_staleness(amb.availability_status, amb.availability_updated_at, now)
            dist: float | None = None
            if latitude is not None and longitude is not None and amb.latitude is not None and amb.longitude is not None:
                dist = _haversine_km(latitude, longitude, amb.latitude, amb.longitude)
                if radius_km is not None and dist > radius_km:
                    continue
            computed_ambulances.append((amb, effective_status, dist))

        if latitude is not None and longitude is not None:
            computed_ambulances.sort(key=lambda item: (item[2] is None, item[2]))
        else:
            computed_ambulances.sort(key=lambda item: item[0].provider_name.lower())

        total = len(computed_ambulances)
        start = (page - 1) * limit
        paginated = computed_ambulances[start : start + limit]

        items = [
            AmbulanceResourceOut(
                id=amb.id,
                provider_name=amb.provider_name,
                service_type=amb.service_type,
                contact_phone=amb.contact_phone,
                official_reference_url=amb.official_reference_url,
                coverage_area=amb.coverage_area,
                city=amb.city,
                state=amb.state,
                distance_km=dist,
                availability_status=eff_status,
                availability_updated_at=amb.availability_updated_at,
                verification_status=amb.verification_status,
                active_status=amb.active_status,
                dispatch_integration_available=False,
                notice="Live CAD dispatch is deferred. Use official contact phone for emergency response.",
            )
            for amb, eff_status, dist in paginated
        ]

        return AmbulanceResourceListResponse(
            items=items,
            total=total,
            page=page,
            page_size=limit,
        )

    async def create_ambulance(
        self,
        user: User,
        data: AmbulanceResourceIn,
    ) -> AmbulanceResourceOut:
        """Register a new ambulance service resource (Admin only)."""
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        amb = AmbulanceService(
            provider_name=data.provider_name,
            service_type=data.service_type,
            contact_phone=data.contact_phone,
            official_reference_url=str(data.official_reference_url) if data.official_reference_url else None,
            coverage_area=data.coverage_area,
            city=data.city,
            state=data.state,
            latitude=data.latitude,
            longitude=data.longitude,
            availability_status=data.availability_status,
            availability_updated_at=data.availability_updated_at or now,
            verification_status=data.verification_status,
            active_status=data.active_status,
            updated_by_user_id=user.id,
            created_at=now,
            updated_at=now,
        )
        self.db.add(amb)
        await self.db.flush()

        await self._log_audit(
            user.id,
            "AMBULANCE_RESOURCE_CREATED",
            "ambulance_service",
            str(amb.id),
            {"provider_name": data.provider_name, "service_type": data.service_type},
        )
        await self.db.commit()
        await self.db.refresh(amb)

        return AmbulanceResourceOut(
            id=amb.id,
            provider_name=amb.provider_name,
            service_type=amb.service_type,
            contact_phone=amb.contact_phone,
            official_reference_url=amb.official_reference_url,
            coverage_area=amb.coverage_area,
            city=amb.city,
            state=amb.state,
            distance_km=None,
            availability_status=amb.availability_status,
            availability_updated_at=amb.availability_updated_at,
            verification_status=amb.verification_status,
            active_status=amb.active_status,
            dispatch_integration_available=False,
            notice="Live CAD dispatch is deferred. Use official contact phone for emergency response.",
        )

    async def admin_ambulances(
        self,
        page: int = 1,
        limit: int = 50,
    ) -> AmbulanceResourceListResponse:
        """List all ambulance services including unverified and inactive (Admin only)."""
        count_q = select(func.count(AmbulanceService.id))
        total = (await self.db.execute(count_q)).scalar_one()

        q = (
            select(AmbulanceService)
            .order_by(AmbulanceService.created_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        ambulances = (await self.db.execute(q)).scalars().all()

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        items = [
            AmbulanceResourceOut(
                id=amb.id,
                provider_name=amb.provider_name,
                service_type=amb.service_type,
                contact_phone=amb.contact_phone,
                official_reference_url=amb.official_reference_url,
                coverage_area=amb.coverage_area,
                city=amb.city,
                state=amb.state,
                distance_km=None,
                availability_status=_compute_staleness(amb.availability_status, amb.availability_updated_at, now),
                availability_updated_at=amb.availability_updated_at,
                verification_status=amb.verification_status,
                active_status=amb.active_status,
                dispatch_integration_available=False,
                notice="Live CAD dispatch is deferred. Use official contact phone for emergency response.",
            )
            for amb in ambulances
        ]

        return AmbulanceResourceListResponse(
            items=items,
            total=total,
            page=page,
            page_size=limit,
        )

    async def update_ambulance(
        self,
        user: User,
        resource_id: uuid.UUID,
        data: AmbulanceResourcePatch,
    ) -> AmbulanceResourceOut:
        """Update ambulance resource status and directory details (Admin only)."""
        amb = await self.db.get(AmbulanceService, resource_id)
        if not amb:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ambulance resource not found",
            )

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        patch_data = data.model_dump(exclude_unset=True)

        if "official_reference_url" in patch_data and patch_data["official_reference_url"] is not None:
            amb.official_reference_url = str(patch_data["official_reference_url"])
        for field, value in patch_data.items():
            if field != "official_reference_url" and hasattr(amb, field):
                setattr(amb, field, value)

        amb.updated_by_user_id = user.id
        amb.updated_at = now

        await self._log_audit(
            user.id,
            "AMBULANCE_RESOURCE_UPDATED",
            "ambulance_service",
            str(amb.id),
            patch_data,
        )
        await self.db.commit()
        await self.db.refresh(amb)

        return AmbulanceResourceOut(
            id=amb.id,
            provider_name=amb.provider_name,
            service_type=amb.service_type,
            contact_phone=amb.contact_phone,
            official_reference_url=amb.official_reference_url,
            coverage_area=amb.coverage_area,
            city=amb.city,
            state=amb.state,
            distance_km=None,
            availability_status=_compute_staleness(amb.availability_status, amb.availability_updated_at, now),
            availability_updated_at=amb.availability_updated_at,
            verification_status=amb.verification_status,
            active_status=amb.active_status,
            dispatch_integration_available=False,
            notice="Live CAD dispatch is deferred. Use official contact phone for emergency response.",
        )

    # -----------------------------------------------------------------------
    # 5. Blood Bank Directory & Availability
    # -----------------------------------------------------------------------

    async def blood_banks(
        self,
        page: int = 1,
        limit: int = 20,
        city: str | None = None,
        blood_group: str | None = None,
        component_type: str | None = None,
        availability_status: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        radius_km: float | None = None,
    ) -> BloodBankListResponse:
        """Search verified blood banks and component availability with staleness tracking."""
        _validate_lat_lon(latitude, longitude)
        if blood_group:
            blood_group = blood_group.replace(" ", "+").strip()

        q = select(BloodBank).where(
            BloodBank.active_status.is_(True),
            BloodBank.verification_status == "VERIFIED",
        )

        if city:
            q = q.where(BloodBank.city.ilike(f"%{city}%"))

        all_banks = (await self.db.execute(q)).scalars().all()
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        results: list[BloodBankResult] = []
        for bank in all_banks:
            dist: float | None = None
            if latitude is not None and longitude is not None and bank.latitude is not None and bank.longitude is not None:
                dist = _haversine_km(latitude, longitude, bank.latitude, bank.longitude)
                if radius_km is not None and dist > radius_km:
                    continue

            # Fetch component availability for this bank
            avail_q = select(BloodAvailability).where(BloodAvailability.blood_bank_id == bank.id)
            if blood_group:
                avail_q = avail_q.where(BloodAvailability.blood_group == blood_group)
            if component_type:
                avail_q = avail_q.where(BloodAvailability.component_type.ilike(f"%{component_type}%"))

            avail_records = (await self.db.execute(avail_q)).scalars().all()

            avail_outs: list[BloodAvailabilityOut] = []
            for rec in avail_records:
                eff_status = _compute_staleness(rec.availability_status, rec.availability_updated_at, now)
                if availability_status and eff_status != availability_status:
                    continue
                avail_outs.append(
                    BloodAvailabilityOut(
                        blood_group=rec.blood_group,
                        component_type=rec.component_type,
                        availability_status=eff_status,
                        availability_updated_at=rec.availability_updated_at,
                        verification_status=rec.verification_status,
                    )
                )

            # If specific blood inventory was requested but none matched, exclude this bank
            if (blood_group or component_type or availability_status) and not avail_outs:
                continue

            bank_out = BloodBankOut(
                id=bank.id,
                name=bank.name,
                hospital_id=bank.hospital_id,
                address=bank.address,
                city=bank.city,
                state=bank.state,
                phone=bank.phone,
                official_reference_url=bank.official_reference_url,
                distance_km=dist,
                verification_status=bank.verification_status,
                active_status=bank.active_status,
            )
            results.append(BloodBankResult(bank=bank_out, availability=avail_outs))

        if latitude is not None and longitude is not None:
            results.sort(key=lambda r: (r.bank.distance_km is None, r.bank.distance_km))
        else:
            results.sort(key=lambda r: r.bank.name.lower())

        total = len(results)
        start = (page - 1) * limit
        paginated = results[start : start + limit]

        return BloodBankListResponse(
            items=paginated,
            total=total,
            page=page,
            page_size=limit,
        )

    async def blood_bank_availability(
        self,
        bank_id: uuid.UUID,
        blood_group: str | None = None,
        component_type: str | None = None,
    ) -> list[BloodAvailabilityOut]:
        """Get inventory availability for a specific blood bank facility."""
        bank = await self.db.get(BloodBank, bank_id)
        if not bank:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Blood bank facility not found",
            )

        if blood_group:
            blood_group = blood_group.replace(" ", "+").strip()

        q = select(BloodAvailability).where(BloodAvailability.blood_bank_id == bank_id)
        if blood_group:
            q = q.where(BloodAvailability.blood_group == blood_group)
        if component_type:
            q = q.where(BloodAvailability.component_type.ilike(f"%{component_type}%"))

        records = (await self.db.execute(q)).scalars().all()
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        return [
            BloodAvailabilityOut(
                blood_group=r.blood_group,
                component_type=r.component_type,
                availability_status=_compute_staleness(r.availability_status, r.availability_updated_at, now),
                availability_updated_at=r.availability_updated_at,
                verification_status=r.verification_status,
            )
            for r in records
        ]

    async def create_blood_bank(
        self,
        user: User,
        data: BloodBankIn,
    ) -> BloodBankOut:
        """Register a blood bank facility (Admin only)."""
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        bank = BloodBank(
            name=data.name,
            hospital_id=data.hospital_id,
            address=data.address,
            city=data.city,
            state=data.state,
            phone=data.phone,
            latitude=data.latitude,
            longitude=data.longitude,
            official_reference_url=str(data.official_reference_url) if data.official_reference_url else None,
            verification_status=data.verification_status,
            active_status=data.active_status,
            updated_by_user_id=user.id,
            created_at=now,
            updated_at=now,
        )
        self.db.add(bank)
        await self.db.flush()

        await self._log_audit(
            user.id,
            "BLOOD_BANK_CREATED",
            "blood_bank",
            str(bank.id),
            {"name": data.name, "city": data.city},
        )
        await self.db.commit()
        await self.db.refresh(bank)

        return BloodBankOut.model_validate(bank)

    async def admin_blood_banks(
        self,
        page: int = 1,
        limit: int = 50,
    ) -> BloodBankListResponse:
        """List all blood banks including unverified facilities (Admin only)."""
        count_q = select(func.count(BloodBank.id))
        total = (await self.db.execute(count_q)).scalar_one()

        q = (
            select(BloodBank)
            .order_by(BloodBank.created_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        banks = (await self.db.execute(q)).scalars().all()

        items = [
            BloodBankResult(
                bank=BloodBankOut.model_validate(b),
                availability=[],
            )
            for b in banks
        ]

        return BloodBankListResponse(
            items=items,
            total=total,
            page=page,
            page_size=limit,
        )

    async def update_blood_availability(
        self,
        user: User,
        bank_id: uuid.UUID,
        data: BloodAvailabilityIn,
    ) -> BloodAvailabilityOut:
        """Create or update component inventory for a blood bank facility."""
        bank = await self.db.get(BloodBank, bank_id)
        if not bank:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Blood bank facility not found",
            )

        if user.role != Role.SYSTEM_ADMIN:
            if user.role == Role.HOSPITAL_ADMIN:
                hosp_q = select(Hospital).where(Hospital.admin_user_id == user.id)
                hosp = (await self.db.execute(hosp_q)).scalar_one_or_none()
                if not hosp or bank.hospital_id != hosp.id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Hospital admin is not affiliated with this blood bank",
                    )
            else:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Not authorized to update blood inventory",
                )

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        q = select(BloodAvailability).where(
            BloodAvailability.blood_bank_id == bank_id,
            BloodAvailability.blood_group == data.blood_group,
            BloodAvailability.component_type == data.component_type,
        )
        rec = (await self.db.execute(q)).scalar_one_or_none()

        if rec:
            rec.availability_status = data.availability_status
            rec.availability_updated_at = data.availability_updated_at or now
            rec.verification_status = data.verification_status
            rec.updated_by_user_id = user.id
            rec.updated_at = now
        else:
            rec = BloodAvailability(
                blood_bank_id=bank_id,
                blood_group=data.blood_group,
                component_type=data.component_type,
                availability_status=data.availability_status,
                availability_updated_at=data.availability_updated_at or now,
                verification_status=data.verification_status,
                updated_by_user_id=user.id,
                created_at=now,
                updated_at=now,
            )
            self.db.add(rec)

        await self._log_audit(
            user.id,
            "BLOOD_AVAILABILITY_UPDATED",
            "blood_availability",
            str(bank_id),
            {
                "blood_group": data.blood_group,
                "component_type": data.component_type,
                "status": data.availability_status,
            },
        )
        await self.db.commit()
        await self.db.refresh(rec)

        return BloodAvailabilityOut(
            blood_group=rec.blood_group,
            component_type=rec.component_type,
            availability_status=rec.availability_status,
            availability_updated_at=rec.availability_updated_at,
            verification_status=rec.verification_status,
        )

    # -----------------------------------------------------------------------
    # 6. Operational Summary
    # -----------------------------------------------------------------------

    async def emergency_summary(self, user: User) -> EmergencySummaryOut:
        """Aggregated operational metrics for emergency and critical care domains."""
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        hosp_cnt_q = select(func.count(Hospital.id)).where(Hospital.emergency.is_(True))
        hosp_count = (await self.db.execute(hosp_cnt_q)).scalar_one()

        amb_cnt_q = select(func.count(AmbulanceService.id)).where(
            AmbulanceService.verification_status == "VERIFIED",
            AmbulanceService.active_status.is_(True),
        )
        amb_count = (await self.db.execute(amb_cnt_q)).scalar_one()

        blood_cnt_q = select(func.count(BloodBank.id)).where(
            BloodBank.verification_status == "VERIFIED",
            BloodBank.active_status.is_(True),
        )
        blood_count = (await self.db.execute(blood_cnt_q)).scalar_one()

        has_profile = False
        if user.role == Role.PATIENT:
            pat_q = select(PatientProfile).where(PatientProfile.user_id == user.id)
            pat = (await self.db.execute(pat_q)).scalar_one_or_none()
            if pat:
                info_cnt_q = select(func.count(EmergencyPatientInfo.id)).where(
                    EmergencyPatientInfo.patient_id == pat.id
                )
                info_count = (await self.db.execute(info_cnt_q)).scalar_one()
                has_profile = info_count > 0

                grants_cnt_q = select(func.count(EmergencyAccessGrant.id)).where(
                    EmergencyAccessGrant.patient_id == pat.id,
                    EmergencyAccessGrant.revoked_at.is_(None),
                    EmergencyAccessGrant.expires_at > now,
                )
                active_grants_count = (await self.db.execute(grants_cnt_q)).scalar_one()
            else:
                active_grants_count = 0
        elif user.role in (Role.DOCTOR, Role.HOSPITAL_ADMIN) or "PARAMEDIC" in set(user.roles_list):
            grants_cnt_q = select(func.count(EmergencyAccessGrant.id)).where(
                EmergencyAccessGrant.actor_user_id == user.id,
                EmergencyAccessGrant.revoked_at.is_(None),
                EmergencyAccessGrant.expires_at > now,
            )
            active_grants_count = (await self.db.execute(grants_cnt_q)).scalar_one()
        else:
            grants_cnt_q = select(func.count(EmergencyAccessGrant.id)).where(
                EmergencyAccessGrant.revoked_at.is_(None),
                EmergencyAccessGrant.expires_at > now,
            )
            active_grants_count = (await self.db.execute(grants_cnt_q)).scalar_one()

        return EmergencySummaryOut(
            emergency_hospitals_count=hosp_count,
            verified_ambulance_services_count=amb_count,
            verified_blood_banks_count=blood_count,
            active_emergency_grants_count=active_grants_count,
            has_emergency_profile=has_profile,
            disclaimer=STANDARD_EMERGENCY_DISCLAIMER,
        )
