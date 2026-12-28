"""MediNexus AI API v2 - Hospital and Healthcare Facility Service.

Public facility directory discovery, deterministic straight-line distance calculations,
safe clinician affiliation exposure, emergency capability filters, and administrative management.
"""

from datetime import datetime, timezone
import math
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile
from app.models.hospital import Hospital, HospitalDepartment, HospitalService as HospitalServiceModel, HospitalType
from app.models.user import Role, User
from app.schemas.hospital import (
    HospitalAppointmentResponse,
    HospitalCreate,
    HospitalDepartmentCreate,
    HospitalDepartmentResponse,
    HospitalDepartmentUpdate,
    HospitalDetailResponse,
    HospitalDoctorResponse,
    HospitalResponse,
    HospitalServiceCreate,
    HospitalServiceResponse,
    HospitalServiceUpdate,
    HospitalStatsResponse,
    HospitalUpdate,
)


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate deterministic straight-line (great-circle) distance in kilometers.

    Uses the standard Haversine formula assuming Earth radius R = 6371.0 km.
    Returns approximate straight-line distance rounded to 1 decimal place.
    """
    p = math.pi / 180.0
    dlat = (lat2 - lat1) * p
    dlon = (lon2 - lon1) * p
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(lat1 * p) * math.cos(lat2 * p) * (math.sin(dlon / 2.0) ** 2)
    )
    c = 2.0 * math.asin(math.sqrt(a))
    return round(6371.0 * c, 1)


def _split_csv(val: str | None) -> list[str]:
    """Helper to cleanly parse comma-separated string lists."""
    if not val:
        return []
    return [item.strip() for item in val.split(",") if item.strip()]


class HospitalService:
    """Enterprise domain service for Hospital and Healthcare Facilities."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # -----------------------------------------------------------------------
    # Public & Patient Facility Directory
    # -----------------------------------------------------------------------

    async def list_hospitals(
        self,
        *,
        page: int = 1,
        limit: int = 20,
        search: str | None = None,
        hospital_type: str | None = None,
        city: str | None = None,
        state: str | None = None,
        emergency: bool | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        verification: str | None = None,
    ) -> tuple[list[HospitalResponse], int]:
        """Search and filter public hospitals with optional coordinate-based distance sorting."""
        stmt = select(Hospital)

        if search:
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Hospital.name.ilike(term),
                    Hospital.departments.ilike(term),
                    Hospital.city.ilike(term),
                    Hospital.address.ilike(term),
                )
            )

        if hospital_type:
            try:
                norm_type = HospitalType(hospital_type.upper())
                stmt = stmt.where(Hospital.type == norm_type)
            except ValueError:
                pass

        if city:
            stmt = stmt.where(Hospital.city.ilike(f"%{city.strip()}%"))

        if state:
            stmt = stmt.where(Hospital.state.ilike(f"%{state.strip()}%"))

        if emergency is not None:
            stmt = stmt.where(Hospital.emergency == emergency)

        if verification:
            stmt = stmt.where(Hospital.verification == verification.upper())

        # Count total matching facilities
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self.db.execute(count_stmt)).scalar_one()

        has_coords = latitude is not None and longitude is not None

        if has_coords:
            # If coordinates are supplied, load matching facilities to compute distance
            # and sort deterministically by proximity
            rows = (await self.db.execute(stmt)).scalars().all()
            annotated: list[tuple[Hospital, float | None]] = []
            for h in rows:
                dist = None
                if h.latitude is not None and h.longitude is not None:
                    dist = haversine_distance(latitude, longitude, h.latitude, h.longitude)
                annotated.append((h, dist))

            # Primary sort: known distance ascending, None at the end, secondary sort by name
            annotated.sort(key=lambda x: (x[1] is None, x[1] if x[1] is not None else 0, x[0].name))

            offset = (page - 1) * limit
            paginated = annotated[offset : offset + limit]

            output = [
                self._build_hospital_response(h, dist)
                for h, dist in paginated
            ]
            return output, total
        else:
            # Standard database-level pagination ordered by name
            paginated_stmt = stmt.order_by(Hospital.name.asc()).offset((page - 1) * limit).limit(limit)
            rows = (await self.db.execute(paginated_stmt)).scalars().all()
            output = [self._build_hospital_response(h, None) for h in rows]
            return output, total

    async def get_hospital_detail(
        self,
        hospital_id: uuid.UUID,
        user_lat: float | None = None,
        user_lon: float | None = None,
    ) -> HospitalDetailResponse:
        """Fetch detailed hospital profile with capability counts and optional proximity distance."""
        hospital = await self.db.get(Hospital, hospital_id)
        if hospital is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Hospital facility not found",
            )

        # Count active departments
        dept_count = await self.db.scalar(
            select(func.count(HospitalDepartment.id)).where(
                HospitalDepartment.hospital_id == hospital.id,
                HospitalDepartment.is_active == True,
            )
        ) or 0

        # Count active services
        svc_count = await self.db.scalar(
            select(func.count(HospitalServiceModel.id)).where(
                HospitalServiceModel.hospital_id == hospital.id,
                HospitalServiceModel.is_active == True,
            )
        ) or 0

        # Count affiliated credentialed doctors
        doc_count = await self.db.scalar(
            select(func.count(DoctorProfile.id)).where(
                DoctorProfile.hospital_id == hospital.id
            )
        ) or 0

        # Straight-line distance
        dist = None
        if (
            user_lat is not None
            and user_lon is not None
            and hospital.latitude is not None
            and hospital.longitude is not None
        ):
            dist = haversine_distance(user_lat, user_lon, hospital.latitude, hospital.longitude)

        departments_list = _split_csv(hospital.departments)
        facilities_list = _split_csv(hospital.facilities_info)
        insurance_list = _split_csv(hospital.insurance_partners)

        return HospitalDetailResponse(
            id=hospital.id,
            name=hospital.name,
            type=hospital.type.value if hasattr(hospital.type, "value") else str(hospital.type),
            description=hospital.description,
            address=hospital.address,
            city=hospital.city,
            state=hospital.state,
            postal_code=hospital.postal_code,
            phone=hospital.phone,
            email=hospital.email,
            website=hospital.website,
            latitude=hospital.latitude,
            longitude=hospital.longitude,
            distance_km=dist,
            emergency=hospital.emergency,
            ambulance_available=hospital.ambulance_available,
            operating_hours=hospital.operating_hours,
            verification=hospital.verification,
            departments=departments_list,
            facilities=facilities_list,
            insurance_partners=insurance_list,
            department_count=dept_count,
            doctor_count=doc_count,
            service_count=svc_count,
        )

    async def list_departments(
        self,
        hospital_id: uuid.UUID,
        *,
        search: str | None = None,
        is_active: bool | None = True,
        skip: int = 0,
        limit: int = 100,
    ) -> list[HospitalDepartmentResponse]:
        """List clinical departments in a facility with optional search/filter/pagination."""
        hospital = await self.db.get(Hospital, hospital_id)
        if hospital is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Hospital facility not found",
            )

        stmt = select(HospitalDepartment).where(HospitalDepartment.hospital_id == hospital_id)
        if is_active is not None:
            stmt = stmt.where(HospitalDepartment.is_active == is_active)
        if search:
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(HospitalDepartment.name.ilike(term), HospitalDepartment.description.ilike(term))
            )
        stmt = stmt.order_by(HospitalDepartment.name.asc()).offset(skip).limit(limit)
        depts = (await self.db.execute(stmt)).scalars().all()
        return [
            HospitalDepartmentResponse(
                id=d.id,
                hospital_id=d.hospital_id,
                name=d.name,
                description=d.description,
                head_doctor_id=d.head_doctor_id,
                is_active=d.is_active,
            )
            for d in depts
        ]

    async def list_services(
        self,
        hospital_id: uuid.UUID,
        *,
        search: str | None = None,
        is_active: bool | None = True,
        skip: int = 0,
        limit: int = 100,
    ) -> list[HospitalServiceResponse]:
        """List healthcare services offered by a facility with optional search/filter/pagination."""
        hospital = await self.db.get(Hospital, hospital_id)
        if hospital is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Hospital facility not found",
            )

        stmt = select(HospitalServiceModel).where(HospitalServiceModel.hospital_id == hospital_id)
        if is_active is not None:
            stmt = stmt.where(HospitalServiceModel.is_active == is_active)
        if search:
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    HospitalServiceModel.name.ilike(term),
                    HospitalServiceModel.service_type.ilike(term),
                    HospitalServiceModel.description.ilike(term),
                )
            )
        stmt = stmt.order_by(HospitalServiceModel.name.asc()).offset(skip).limit(limit)
        svcs = (await self.db.execute(stmt)).scalars().all()
        return [
            HospitalServiceResponse(
                id=s.id,
                hospital_id=s.hospital_id,
                service_type=s.service_type,
                name=s.name,
                description=s.description,
                is_active=s.is_active,
            )
            for s in svcs
        ]

    async def list_my_appointments(
        self,
        hospital_id: uuid.UUID,
        *,
        status_filter: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[HospitalAppointmentResponse]:
        """List real persisted appointments scheduled with doctors affiliated to this hospital."""
        stmt = (
            select(Appointment)
            .join(DoctorProfile, Appointment.doctor_id == DoctorProfile.id)
            .where(DoctorProfile.hospital_id == hospital_id)
        )
        if status_filter:
            stmt = stmt.where(Appointment.status == status_filter.strip().upper())
        stmt = stmt.order_by(Appointment.start_time.desc()).offset(skip).limit(limit)
        appts = (await self.db.execute(stmt)).scalars().all()

        doc_user_ids = {
            getattr(a.doctor, "user_id", None)
            for a in appts
            if getattr(a, "doctor", None) and getattr(a.doctor, "user_id", None)
        }
        doc_users_by_id: dict[uuid.UUID, str] = {}
        if doc_user_ids:
            user_rows = (
                await self.db.execute(select(User.id, User.full_name).where(User.id.in_(list(doc_user_ids))))
            ).all()
            doc_users_by_id = {uid: full_name for uid, full_name in user_rows}

        results: list[HospitalAppointmentResponse] = []
        search_l = search.strip().lower() if search else None
        for a in appts:
            pat_name = a.patient.full_name if getattr(a, "patient", None) else "Registered Patient"
            doc = getattr(a, "doctor", None)
            doc_name = (
                doc_users_by_id.get(doc.user_id, "Staff Physician")
                if doc and getattr(doc, "user_id", None)
                else "Staff Physician"
            )
            spec = doc.specialty if doc else None
            if search_l and not (
                search_l in pat_name.lower()
                or search_l in doc_name.lower()
                or (a.reason and search_l in a.reason.lower())
            ):
                continue
            status_val = a.status.value if hasattr(a.status, "value") else str(a.status)
            results.append(
                HospitalAppointmentResponse(
                    id=a.id,
                    patient_user_id=a.patient_user_id,
                    patient_name=pat_name,
                    doctor_id=a.doctor_id,
                    doctor_name=doc_name,
                    specialty=spec,
                    start_time=a.start_time,
                    end_time=a.end_time,
                    status=status_val,
                    appointment_type=a.appointment_type,
                    reason=a.reason,
                )
            )
        return results

    async def list_doctors(
        self, hospital_id: uuid.UUID, page: int = 1, limit: int = 20
    ) -> tuple[list[HospitalDoctorResponse], int]:
        """List verified doctors affiliated with a hospital."""
        hospital = await self.db.get(Hospital, hospital_id)
        if hospital is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Hospital facility not found",
            )

        stmt = (
            select(DoctorProfile)
            .where(DoctorProfile.hospital_id == hospital_id)
            .order_by(DoctorProfile.specialty.asc())
        )
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self.db.execute(count_stmt)).scalar_one()

        paginated_stmt = stmt.offset((page - 1) * limit).limit(limit)
        docs = (await self.db.execute(paginated_stmt)).scalars().all()

        doctor_user_ids = list({d.user_id for d in docs if d.user_id})
        doctor_users_map: dict = {}
        if doctor_user_ids:
            users_res = await self.db.execute(select(User).where(User.id.in_(doctor_user_ids)))
            doctor_users_map = {u.id: u for u in users_res.scalars().all()}

        output = []
        for d in docs:
            user = doctor_users_map.get(d.user_id)
            doc_name = user.full_name if user else "Staff Physician"
            ver_str = d.verification.value if hasattr(d.verification, "value") else str(d.verification)
            output.append(
                HospitalDoctorResponse(
                    id=d.id,
                    doctor_id=d.id,
                    name=doc_name,
                    specialty=d.specialty,
                    qualification=d.qualification,
                    experience_years=d.experience_years,
                    consultation_fee=d.consultation_fee,
                    consultation_modes=d.consultation_modes,
                    verification=ver_str,
                    is_available=True,
                )
            )
        return output, total

    # -----------------------------------------------------------------------
    # Hospital Admin Portal Methods (/api/v1/hospitals/me/*)
    # -----------------------------------------------------------------------

    async def get_my_hospital(self, user: User) -> Hospital:
        """Resolve the hospital profile administered by the current authenticated user."""
        stmt = select(Hospital).where(Hospital.admin_user_id == user.id)
        hospital = await self.db.scalar(stmt)
        if hospital is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No hospital facility is associated with your administrator account",
            )
        return hospital

    async def get_my_hospital_stats(self, user: User) -> HospitalStatsResponse:
        """Calculate metrics for the current hospital administrator's dashboard."""
        hospital = await self.get_my_hospital(user)

        dept_count = await self.db.scalar(
            select(func.count(HospitalDepartment.id)).where(
                HospitalDepartment.hospital_id == hospital.id,
                HospitalDepartment.is_active == True,
            )
        ) or 0

        svc_count = await self.db.scalar(
            select(func.count(HospitalServiceModel.id)).where(
                HospitalServiceModel.hospital_id == hospital.id,
                HospitalServiceModel.is_active == True,
            )
        ) or 0

        doc_count = await self.db.scalar(
            select(func.count(DoctorProfile.id)).where(
                DoctorProfile.hospital_id == hospital.id
            )
        ) or 0

        appt_count = await self.db.scalar(
            select(func.count(Appointment.id))
            .join(DoctorProfile, Appointment.doctor_id == DoctorProfile.id)
            .where(DoctorProfile.hospital_id == hospital.id)
        ) or 0

        return HospitalStatsResponse(
            department_count=dept_count,
            doctor_count=doc_count,
            service_count=svc_count,
            appointment_count=appt_count,
        )

    # -----------------------------------------------------------------------
    # Facility Mutations & Governance
    # -----------------------------------------------------------------------

    async def create_hospital(self, user: User, data: HospitalCreate) -> HospitalDetailResponse:
        """Register a new hospital facility with audit logging."""
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only healthcare administrators may register hospital facilities",
            )

        admin_id = user.id if user.role == Role.HOSPITAL_ADMIN else None
        ver_status = "VERIFIED" if user.role == Role.SYSTEM_ADMIN else "PENDING"

        hospital = Hospital(
            name=data.name.strip(),
            type=data.type,
            description=data.description,
            address=data.address,
            city=data.city,
            state=data.state,
            postal_code=data.postal_code,
            phone=data.phone,
            email=data.email,
            website=data.website,
            latitude=data.latitude,
            longitude=data.longitude,
            emergency=data.emergency,
            ambulance_available=data.ambulance_available,
            operating_hours=data.operating_hours,
            verification=ver_status,
            admin_user_id=admin_id,
            departments=",".join(data.departments) if data.departments else "",
            facilities_info=",".join(data.facilities) if data.facilities else "",
            insurance_partners=",".join(data.insurance_partners) if data.insurance_partners else "",
        )
        self.db.add(hospital)
        await self.db.flush()

        audit = AuditLog(
            user_id=user.id,
            action="HOSPITAL_CREATED",
            entity_type="hospital_profile",
            entity_id=str(hospital.id),
            log_metadata={"name": hospital.name, "type": str(hospital.type)},
        )
        self.db.add(audit)
        await self.db.commit()
        await self.db.refresh(hospital)

        return await self.get_hospital_detail(hospital.id)

    async def update_hospital(
        self, user: User, hospital_id: uuid.UUID, data: HospitalUpdate
    ) -> HospitalDetailResponse:
        """Update an existing hospital profile with IDOR and role enforcement."""
        hospital = await self.db.get(Hospital, hospital_id)
        if hospital is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Hospital facility not found",
            )

        # IDOR check: Only SYSTEM_ADMIN or the assigned HOSPITAL_ADMIN can edit
        is_admin = user.role == Role.SYSTEM_ADMIN
        is_owner = user.role == Role.HOSPITAL_ADMIN and hospital.admin_user_id == user.id
        if not (is_admin or is_owner):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have administrative permission to modify this hospital",
            )

        updates = data.model_dump(exclude_unset=True)

        # Only SYSTEM_ADMIN may mutate verification status
        if "verification" in updates:
            if not is_admin:
                updates.pop("verification")
            else:
                hospital.verification = updates.pop("verification").upper()

        if "departments" in updates:
            hospital.departments = ",".join(updates.pop("departments") or [])

        if "facilities" in updates:
            hospital.facilities_info = ",".join(updates.pop("facilities") or [])

        if "insurance_partners" in updates:
            hospital.insurance_partners = ",".join(updates.pop("insurance_partners") or [])

        for key, val in updates.items():
            if hasattr(hospital, key):
                setattr(hospital, key, val)

        audit = AuditLog(
            user_id=user.id,
            action="HOSPITAL_UPDATED",
            entity_type="hospital_profile",
            entity_id=str(hospital.id),
            log_metadata={"updated_fields": list(updates.keys())},
        )
        self.db.add(audit)
        await self.db.commit()
        await self.db.refresh(hospital)

        return await self.get_hospital_detail(hospital.id)

    async def create_department(
        self, user: User, hospital_id: uuid.UUID, data: HospitalDepartmentCreate
    ) -> HospitalDepartmentResponse:
        """Register a new clinical department in a facility."""
        hospital = await self.db.get(Hospital, hospital_id)
        if hospital is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Hospital facility not found",
            )

        is_admin = user.role == Role.SYSTEM_ADMIN
        is_owner = user.role == Role.HOSPITAL_ADMIN and hospital.admin_user_id == user.id
        if not (is_admin or is_owner):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to manage departments for this hospital",
            )

        dept = HospitalDepartment(
            hospital_id=hospital_id,
            name=data.name.strip(),
            description=data.description,
            head_doctor_id=data.head_doctor_id,
            is_active=data.is_active,
        )
        self.db.add(dept)
        await self.db.flush()

        audit = AuditLog(
            user_id=user.id,
            action="HOSPITAL_DEPARTMENT_CREATED",
            entity_type="hospital_department",
            entity_id=str(dept.id),
            log_metadata={"hospital_id": str(hospital_id), "name": dept.name},
        )
        self.db.add(audit)
        await self.db.commit()
        await self.db.refresh(dept)

        return HospitalDepartmentResponse(
            id=dept.id,
            hospital_id=dept.hospital_id,
            name=dept.name,
            description=dept.description,
            head_doctor_id=dept.head_doctor_id,
            is_active=dept.is_active,
        )

    async def create_service(
        self, user: User, hospital_id: uuid.UUID, data: HospitalServiceCreate
    ) -> HospitalServiceResponse:
        """Register a new clinical service in a facility."""
        hospital = await self.db.get(Hospital, hospital_id)
        if hospital is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Hospital facility not found",
            )

        is_admin = user.role == Role.SYSTEM_ADMIN
        is_owner = user.role == Role.HOSPITAL_ADMIN and hospital.admin_user_id == user.id
        if not (is_admin or is_owner):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to manage services for this hospital",
            )

        svc = HospitalServiceModel(
            hospital_id=hospital_id,
            service_type=data.service_type.strip(),
            name=data.name.strip(),
            description=data.description,
            is_active=data.is_active,
        )
        self.db.add(svc)
        await self.db.flush()

        audit = AuditLog(
            user_id=user.id,
            action="HOSPITAL_SERVICE_CREATED",
            entity_type="hospital_service",
            entity_id=str(svc.id),
            log_metadata={"hospital_id": str(hospital_id), "name": svc.name},
        )
        self.db.add(audit)
        await self.db.commit()
        await self.db.refresh(svc)

        return HospitalServiceResponse(
            id=svc.id,
            hospital_id=svc.hospital_id,
            service_type=svc.service_type,
            name=svc.name,
            description=svc.description,
            is_active=svc.is_active,
        )

    async def update_department(
        self,
        user: User,
        hospital_id: uuid.UUID,
        department_id: uuid.UUID,
        data: HospitalDepartmentUpdate,
    ) -> HospitalDepartmentResponse:
        """Update an existing clinical department enforcing ownership and audit logging."""
        hospital = await self.db.get(Hospital, hospital_id)
        if hospital is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital facility not found")
        is_admin = user.role == Role.SYSTEM_ADMIN or Role.SYSTEM_ADMIN.value in user.roles_list
        is_owner = (user.role == Role.HOSPITAL_ADMIN or Role.HOSPITAL_ADMIN.value in user.roles_list) and hospital.admin_user_id == user.id
        if not (is_admin or is_owner):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions to modify this department")

        dept = await self.db.get(HospitalDepartment, department_id)
        if dept is None or dept.hospital_id != hospital_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital department not found")

        updates = data.model_dump(exclude_unset=True)
        for k, v in updates.items():
            if k == "name" and v is not None:
                v = v.strip()
            setattr(dept, k, v)
        self.db.add(
            AuditLog(
                user_id=user.id,
                action="HOSPITAL_DEPARTMENT_UPDATED",
                entity_type="hospital_department",
                entity_id=str(dept.id),
                log_metadata={"hospital_id": str(hospital_id), "updated_fields": list(updates.keys())},
            )
        )
        await self.db.commit()
        await self.db.refresh(dept)
        return HospitalDepartmentResponse(
            id=dept.id,
            hospital_id=dept.hospital_id,
            name=dept.name,
            description=dept.description,
            head_doctor_id=dept.head_doctor_id,
            is_active=dept.is_active,
        )

    async def delete_department(
        self, user: User, hospital_id: uuid.UUID, department_id: uuid.UUID
    ) -> None:
        """Delete a clinical department enforcing ownership and audit logging."""
        hospital = await self.db.get(Hospital, hospital_id)
        if hospital is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital facility not found")
        is_admin = user.role == Role.SYSTEM_ADMIN or Role.SYSTEM_ADMIN.value in user.roles_list
        is_owner = (user.role == Role.HOSPITAL_ADMIN or Role.HOSPITAL_ADMIN.value in user.roles_list) and hospital.admin_user_id == user.id
        if not (is_admin or is_owner):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions to delete this department")

        dept = await self.db.get(HospitalDepartment, department_id)
        if dept is None or dept.hospital_id != hospital_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital department not found")

        dept_name = dept.name
        await self.db.delete(dept)
        self.db.add(
            AuditLog(
                user_id=user.id,
                action="HOSPITAL_DEPARTMENT_DELETED",
                entity_type="hospital_department",
                entity_id=str(department_id),
                log_metadata={"hospital_id": str(hospital_id), "name": dept_name},
            )
        )
        await self.db.commit()

    async def update_service(
        self,
        user: User,
        hospital_id: uuid.UUID,
        service_id: uuid.UUID,
        data: HospitalServiceUpdate,
    ) -> HospitalServiceResponse:
        """Update an existing clinical service enforcing ownership and audit logging."""
        hospital = await self.db.get(Hospital, hospital_id)
        if hospital is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital facility not found")
        is_admin = user.role == Role.SYSTEM_ADMIN or Role.SYSTEM_ADMIN.value in user.roles_list
        is_owner = (user.role == Role.HOSPITAL_ADMIN or Role.HOSPITAL_ADMIN.value in user.roles_list) and hospital.admin_user_id == user.id
        if not (is_admin or is_owner):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions to modify this service")

        svc = await self.db.get(HospitalServiceModel, service_id)
        if svc is None or svc.hospital_id != hospital_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital service not found")

        updates = data.model_dump(exclude_unset=True)
        for k, v in updates.items():
            if k in ("name", "service_type") and v is not None:
                v = v.strip()
            setattr(svc, k, v)
        self.db.add(
            AuditLog(
                user_id=user.id,
                action="HOSPITAL_SERVICE_UPDATED",
                entity_type="hospital_service",
                entity_id=str(svc.id),
                log_metadata={"hospital_id": str(hospital_id), "updated_fields": list(updates.keys())},
            )
        )
        await self.db.commit()
        await self.db.refresh(svc)
        return HospitalServiceResponse(
            id=svc.id,
            hospital_id=svc.hospital_id,
            service_type=svc.service_type,
            name=svc.name,
            description=svc.description,
            is_active=svc.is_active,
        )

    async def delete_service(
        self, user: User, hospital_id: uuid.UUID, service_id: uuid.UUID
    ) -> None:
        """Delete a clinical service enforcing ownership and audit logging."""
        hospital = await self.db.get(Hospital, hospital_id)
        if hospital is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital facility not found")
        is_admin = user.role == Role.SYSTEM_ADMIN or Role.SYSTEM_ADMIN.value in user.roles_list
        is_owner = (user.role == Role.HOSPITAL_ADMIN or Role.HOSPITAL_ADMIN.value in user.roles_list) and hospital.admin_user_id == user.id
        if not (is_admin or is_owner):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions to delete this service")

        svc = await self.db.get(HospitalServiceModel, service_id)
        if svc is None or svc.hospital_id != hospital_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital service not found")

        svc_name = svc.name
        await self.db.delete(svc)
        self.db.add(
            AuditLog(
                user_id=user.id,
                action="HOSPITAL_SERVICE_DELETED",
                entity_type="hospital_service",
                entity_id=str(service_id),
                log_metadata={"hospital_id": str(hospital_id), "name": svc_name},
            )
        )
        await self.db.commit()

    # -----------------------------------------------------------------------
    # Helper Builder
    # -----------------------------------------------------------------------

    def _build_hospital_response(self, h: Hospital, dist: float | None) -> HospitalResponse:
        depts = _split_csv(h.departments)
        facs = _split_csv(h.facilities_info)
        ins = _split_csv(h.insurance_partners)
        type_str = h.type.value if hasattr(h.type, "value") else str(h.type)

        return HospitalResponse(
            id=h.id,
            name=h.name,
            type=type_str,
            distance_km=dist,
            emergency=h.emergency,
            ambulance_available=h.ambulance_available,
            departments=depts,
            facilities=facs,
            insurance=ins,
            address=h.address,
            city=h.city,
            state=h.state,
            phone=h.phone,
            verification=h.verification,
        )
