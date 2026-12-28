"""MediNexus AI API v2 - Inpatient Care, Wards, Beds & Admissions Service Layer.

Implements transactional business logic for ward configurations, bed states,
patient admissions, bed allocations, inter-ward transfers, and discharges.
"""

from datetime import datetime, timezone
from decimal import Decimal
import random
import secrets
import string
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.analytics import HealthTimelineEvent
from app.models.audit import AuditLog
from app.models.core_clinical import InvoiceLineItem, PatientInvoice
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalDepartment
from app.models.hr_quality import HrStaffMember
from app.models.inpatient import (
    AdmissionPriority,
    AdmissionStatus,
    AdmissionType,
    Bed,
    BedAllocation,
    BedStatus,
    BedType,
    InpatientAdmission,
    InpatientTransfer,
    Ward,
    WardType,
)
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.schemas.inpatient import (
    AdmissionCreate,
    BedAllocateRequest,
    BedAllocationResponse,
    BedCreate,
    BedResponse,
    BedUpdate,
    HospitalOccupancyResponse,
    InpatientAdmissionResponse,
    InpatientDischargeRequest,
    InpatientTransferRequest,
    InpatientTransferResponse,
    WardCreate,
    WardOccupancyStats,
    WardResponse,
    WardUpdate,
)


def _now_utc() -> datetime:
    """Return naive UTC timestamp."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _generate_admission_number() -> str:
    """Generate deterministic, human-readable admission code like ADM-20261123-X8K2."""
    date_part = _now_utc().strftime("%Y%m%d")
    chars = string.ascii_uppercase + string.digits
    rand_suffix = "".join(random.choices(chars, k=4))
    return f"ADM-{date_part}-{rand_suffix}"


class InpatientService:
    """Core domain service for inpatient care, bed allocation, and ward operations."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # -------------------------------------------------------------------------
    # Authorization & Ownership Helpers
    # -------------------------------------------------------------------------

    async def _doctor_bound_hospital_ids(self, user: User) -> set[uuid.UUID]:
        """Resolve hospital IDs explicitly affiliated with a verified doctor or HR-bound clinician."""
        hids: set[uuid.UUID] = set()
        doc_hid = await self.db.scalar(
            select(DoctorProfile.hospital_id).where(
                DoctorProfile.user_id == user.id,
                DoctorProfile.hospital_id.is_not(None),
                DoctorProfile.verification == VerificationStatus.VERIFIED,
            )
        )
        if doc_hid:
            hids.add(doc_hid)
        hr_hids = (
            await self.db.execute(
                select(HrStaffMember.hospital_id).where(
                    HrStaffMember.user_id == user.id,
                    HrStaffMember.hospital_id.is_not(None),
                )
            )
        ).scalars().all()
        hids.update(h for h in hr_hids if h is not None)
        return hids

    async def _nurse_bound_hospital_ids(self, user: User) -> set[uuid.UUID]:
        """Resolve hospital IDs bound to a nursing staff member via HR records."""
        staff_hids = (
            await self.db.execute(
                select(HrStaffMember.hospital_id).where(
                    HrStaffMember.user_id == user.id,
                    HrStaffMember.hospital_id.is_not(None),
                )
            )
        ).scalars().all()
        return {h for h in staff_hids if h is not None}

    async def verify_hospital_access(self, user: User, hospital_id: uuid.UUID) -> Hospital:
        """Ensure the user has authorized administrative or clinical scope for the hospital."""
        hosp = await self.db.get(Hospital, hospital_id)
        if not hosp:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Hospital {hospital_id} not found",
            )

        user_roles = set(user.roles_list)
        if Role.SYSTEM_ADMIN.value in user_roles:
            return hosp

        if Role.HOSPITAL_ADMIN.value in user_roles:
            if hosp.admin_user_id == user.id:
                return hosp
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have administrative authority over this hospital",
            )

        if Role.DOCTOR.value in user_roles:
            doc_hids = await self._doctor_bound_hospital_ids(user)
            if not doc_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Clinician is not bound to an authorized hospital facility",
                )
            if hospital_id not in doc_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital clinical access is forbidden",
                )
            return hosp

        if Role.NURSE.value in user_roles:
            staff_hids = await self._nurse_bound_hospital_ids(user)
            if not staff_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Nurse is not bound to an authorized hospital facility",
                )
            if hospital_id not in staff_hids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital nursing access is forbidden",
                )
            return hosp

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions for hospital inpatient operations",
        )

    # -------------------------------------------------------------------------
    # Ward Management
    # -------------------------------------------------------------------------

    async def create_ward(self, user: User, payload: WardCreate) -> WardResponse:
        """Create a new hospital ward with capacity bounds."""
        await self.verify_hospital_access(user, payload.hospital_id)

        # Check for duplicate ward name within same hospital
        existing = await self.db.execute(
            select(Ward).where(
                Ward.hospital_id == payload.hospital_id,
                func.lower(Ward.name) == payload.name.strip().lower(),
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A ward named '{payload.name}' already exists in this hospital",
            )

        ward = Ward(
            hospital_id=payload.hospital_id,
            name=payload.name.strip(),
            ward_type=WardType(payload.ward_type.value),
            department_id=payload.department_id,
            floor_location=payload.floor_location.strip() if payload.floor_location else None,
            capacity=payload.capacity,
            is_active=payload.is_active,
        )
        self.db.add(ward)
        await self.db.commit()
        await self.db.refresh(ward)

        return await self._format_ward_response(ward)

    async def list_wards(
        self,
        user: User,
        hospital_id: uuid.UUID,
        ward_type: str | None = None,
        is_active: bool | None = None,
    ) -> list[WardResponse]:
        """List all wards for a hospital with live bed counts and occupancy metrics."""
        await self.verify_hospital_access(user, hospital_id)
        query = select(Ward).where(Ward.hospital_id == hospital_id)
        if ward_type:
            query = query.where(Ward.ward_type == ward_type.upper())
        if is_active is not None:
            query = query.where(Ward.is_active == is_active)

        query = query.order_by(Ward.name)
        res = await self.db.execute(query)
        wards = list(res.scalars().all())
        return await self._format_ward_responses_batch(wards)

    async def get_ward(self, user: User, ward_id: uuid.UUID) -> WardResponse:
        """Get single ward detail by ID."""
        ward = await self.db.get(Ward, ward_id)
        if not ward:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Ward {ward_id} not found",
            )
        await self.verify_hospital_access(user, ward.hospital_id)
        return await self._format_ward_response(ward)

    async def update_ward(self, user: User, ward_id: uuid.UUID, payload: WardUpdate) -> WardResponse:
        """Update ward details."""
        ward = await self.db.get(Ward, ward_id)
        if not ward:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Ward {ward_id} not found")

        await self.verify_hospital_access(user, ward.hospital_id)

        if payload.name is not None and payload.name.strip() != ward.name:
            existing = await self.db.execute(
                select(Ward).where(
                    Ward.hospital_id == ward.hospital_id,
                    Ward.id != ward_id,
                    func.lower(Ward.name) == payload.name.strip().lower(),
                )
            )
            if existing.scalar_one_or_none():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"A ward named '{payload.name}' already exists in this hospital",
                )
            ward.name = payload.name.strip()

        if payload.ward_type is not None:
            ward.ward_type = WardType(payload.ward_type.value)
        if payload.department_id is not None:
            ward.department_id = payload.department_id
        if payload.floor_location is not None:
            ward.floor_location = payload.floor_location.strip() if payload.floor_location else None
        if payload.capacity is not None:
            ward.capacity = payload.capacity
        if payload.is_active is not None:
            ward.is_active = payload.is_active

        ward.updated_at = _now_utc()
        await self.db.commit()
        await self.db.refresh(ward)
        return await self._format_ward_response(ward)

    async def _format_ward_responses_batch(self, wards: list[Ward]) -> list[WardResponse]:
        """Batch-calculate live bed metrics and department names for wards without N+1 queries."""
        if not wards:
            return []
        ward_ids = [w.id for w in wards]
        beds_res = await self.db.execute(
            select(Bed.ward_id, Bed.status, func.count(Bed.id))
            .where(Bed.ward_id.in_(ward_ids))
            .group_by(Bed.ward_id, Bed.status)
        )
        counts_by_ward: dict[uuid.UUID, dict[Any, int]] = {wid: {} for wid in ward_ids}
        for wid, st, cnt in beds_res.all():
            counts_by_ward.setdefault(wid, {})[st] = cnt

        dept_ids = list({w.department_id for w in wards if w.department_id})
        dept_names: dict[uuid.UUID, str] = {}
        if dept_ids:
            dept_rows = (
                await self.db.execute(
                    select(HospitalDepartment.id, HospitalDepartment.name).where(HospitalDepartment.id.in_(dept_ids))
                )
            ).all()
            dept_names = {did: dname for did, dname in dept_rows}

        responses: list[WardResponse] = []
        for ward in wards:
            counts = counts_by_ward.get(ward.id, {})
            total_beds = sum(counts.values())
            available = counts.get(BedStatus.AVAILABLE.value, 0) + counts.get(BedStatus.AVAILABLE, 0)
            occupied = counts.get(BedStatus.OCCUPIED.value, 0) + counts.get(BedStatus.OCCUPIED, 0)
            maintenance = (
                counts.get(BedStatus.MAINTENANCE.value, 0)
                + counts.get(BedStatus.MAINTENANCE, 0)
                + counts.get(BedStatus.CLEANING.value, 0)
                + counts.get(BedStatus.CLEANING, 0)
                + counts.get(BedStatus.OUT_OF_SERVICE.value, 0)
                + counts.get(BedStatus.OUT_OF_SERVICE, 0)
            )
            occupancy_pct = round((occupied / total_beds) * 100, 1) if total_beds > 0 else 0.0
            responses.append(
                WardResponse(
                    id=ward.id,
                    hospital_id=ward.hospital_id,
                    name=ward.name,
                    ward_type=ward.ward_type.value if hasattr(ward.ward_type, "value") else str(ward.ward_type),
                    department_id=ward.department_id,
                    department_name=dept_names.get(ward.department_id) if ward.department_id else None,
                    floor_location=ward.floor_location,
                    capacity=ward.capacity,
                    is_active=ward.is_active,
                    total_beds=total_beds,
                    available_beds=available,
                    occupied_beds=occupied,
                    maintenance_beds=maintenance,
                    occupancy_percentage=occupancy_pct,
                    created_at=ward.created_at,
                    updated_at=ward.updated_at,
                )
            )
        return responses

    async def _format_ward_response(self, ward: Ward) -> WardResponse:
        """Calculate live bed metrics for a single ward."""
        return (await self._format_ward_responses_batch([ward]))[0]

    # -------------------------------------------------------------------------
    # Bed Management
    # -------------------------------------------------------------------------

    async def create_bed(self, user: User, payload: BedCreate) -> BedResponse:
        """Add a persistent bed to a ward."""
        ward = await self.db.get(Ward, payload.ward_id)
        if not ward:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Ward {payload.ward_id} not found")

        await self.verify_hospital_access(user, ward.hospital_id)

        # Check uniqueness of bed_number in ward
        existing = await self.db.execute(
            select(Bed).where(
                Bed.ward_id == payload.ward_id,
                func.lower(Bed.bed_number) == payload.bed_number.strip().lower(),
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Bed '{payload.bed_number}' already exists in ward '{ward.name}'",
            )

        bed = Bed(
            ward_id=payload.ward_id,
            hospital_id=ward.hospital_id,
            bed_number=payload.bed_number.strip(),
            bed_type=BedType(payload.bed_type.value),
            status=BedStatus(payload.status.value),
            is_active=payload.is_active,
        )
        self.db.add(bed)
        await self.db.commit()
        await self.db.refresh(bed)

        return await self._format_bed_response(bed)

    async def list_beds(
        self,
        user: User,
        hospital_id: uuid.UUID | None = None,
        ward_id: uuid.UUID | None = None,
        bed_status: str | None = None,
        is_active: bool | None = None,
    ) -> list[BedResponse]:
        """List beds with optional ward or hospital filtering and facility scoping."""
        query = select(Bed)
        if ward_id:
            ward = await self.db.get(Ward, ward_id)
            if not ward:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Ward {ward_id} not found")
            await self.verify_hospital_access(user, ward.hospital_id)
            query = query.where(Bed.ward_id == ward_id)
        if hospital_id:
            await self.verify_hospital_access(user, hospital_id)
            query = query.where(Bed.hospital_id == hospital_id)
        if not ward_id and not hospital_id:
            user_roles = set(user.roles_list)
            if Role.SYSTEM_ADMIN.value not in user_roles:
                if Role.HOSPITAL_ADMIN.value in user_roles:
                    owned = (await self.db.execute(select(Hospital.id).where(Hospital.admin_user_id == user.id))).scalars().all()
                    if not owned:
                        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No hospital assigned to this administrator")
                    query = query.where(Bed.hospital_id.in_(list(owned)))
                elif Role.NURSE.value in user_roles:
                    staff_hids = await self._nurse_bound_hospital_ids(user)
                    if not staff_hids:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="No hospital assigned to this nursing account",
                        )
                    query = query.where(Bed.hospital_id.in_(list(staff_hids)))
                elif Role.DOCTOR.value in user_roles:
                    doc_hids = await self._doctor_bound_hospital_ids(user)
                    if not doc_hids:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="No hospital assigned to this clinician account",
                        )
                    query = query.where(Bed.hospital_id.in_(list(doc_hids)))
                else:
                    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inpatient bed access restricted to clinical staff")
        if bed_status:
            query = query.where(Bed.status == bed_status.upper())
        if is_active is not None:
            query = query.where(Bed.is_active == is_active)

        query = query.order_by(Bed.bed_number)
        res = await self.db.execute(query)
        beds = list(res.scalars().all())
        return await self._format_bed_responses_batch(beds)

    async def get_bed(self, user: User, bed_id: uuid.UUID) -> BedResponse:
        """Get single bed detail."""
        bed = await self.db.get(Bed, bed_id)
        if not bed:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Bed {bed_id} not found")
        await self.verify_hospital_access(user, bed.hospital_id)
        return await self._format_bed_response(bed)

    async def update_bed(self, user: User, bed_id: uuid.UUID, payload: BedUpdate) -> BedResponse:
        """Update bed configuration or availability status."""
        bed = await self.db.get(Bed, bed_id)
        if not bed:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Bed {bed_id} not found")

        await self.verify_hospital_access(user, bed.hospital_id)

        if payload.bed_number is not None and payload.bed_number.strip() != bed.bed_number:
            existing = await self.db.execute(
                select(Bed).where(
                    Bed.ward_id == bed.ward_id,
                    Bed.id != bed_id,
                    func.lower(Bed.bed_number) == payload.bed_number.strip().lower(),
                )
            )
            if existing.scalar_one_or_none():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Bed '{payload.bed_number}' already exists in this ward",
                )
            bed.bed_number = payload.bed_number.strip()

        if payload.bed_type is not None:
            bed.bed_type = BedType(payload.bed_type.value)
        if payload.status is not None:
            # Cannot set to AVAILABLE if currently allocated to active admission
            new_st = BedStatus(payload.status.value)
            if new_st == BedStatus.AVAILABLE and bed.current_admission_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot set bed status to AVAILABLE while actively allocated to an admission. Discharge or transfer patient first.",
                )
            bed.status = new_st
        if payload.is_active is not None:
            bed.is_active = payload.is_active

        bed.updated_at = _now_utc()
        await self.db.commit()
        await self.db.refresh(bed)
        return await self._format_bed_response(bed)

    async def _format_bed_responses_batch(self, beds: list[Bed]) -> list[BedResponse]:
        """Batch-format bed entities with ward and occupant metadata without N+1 queries."""
        if not beds:
            return []
        ward_ids = list({b.ward_id for b in beds})
        wards_by_id = {
            w.id: w
            for w in (await self.db.execute(select(Ward).where(Ward.id.in_(ward_ids)))).scalars().all()
        }
        adm_ids = list({b.current_admission_id for b in beds if b.current_admission_id})
        adms_by_id: dict[uuid.UUID, InpatientAdmission] = {}
        pats_by_id: dict[uuid.UUID, PatientProfile] = {}
        allocs_by_bed: dict[uuid.UUID, BedAllocation] = {}
        if adm_ids:
            adms_by_id = {
                a.id: a
                for a in (
                    await self.db.execute(select(InpatientAdmission).where(InpatientAdmission.id.in_(adm_ids)))
                ).scalars().all()
            }
            pat_ids = list({a.patient_id for a in adms_by_id.values()})
            if pat_ids:
                pats_by_id = {
                    p.id: p
                    for p in (await self.db.execute(select(PatientProfile).where(PatientProfile.id.in_(pat_ids)))).scalars().all()
                }
            bed_ids = [b.id for b in beds if b.current_admission_id]
            if bed_ids:
                allocs_by_bed = {
                    al.bed_id: al
                    for al in (
                        await self.db.execute(
                            select(BedAllocation).where(
                                BedAllocation.bed_id.in_(bed_ids),
                                BedAllocation.is_active == True,
                            )
                        )
                    ).scalars().all()
                }

        responses: list[BedResponse] = []
        for bed in beds:
            ward = wards_by_id.get(bed.ward_id)
            patient_id = None
            patient_name = None
            allocated_at = None
            if bed.current_admission_id:
                adm = adms_by_id.get(bed.current_admission_id)
                if adm:
                    patient_id = adm.patient_id
                    pat = pats_by_id.get(adm.patient_id)
                    if pat and pat.user:
                        patient_name = pat.user.full_name
                    alloc = allocs_by_bed.get(bed.id)
                    if alloc:
                        allocated_at = alloc.allocated_at

            responses.append(
                BedResponse(
                    id=bed.id,
                    ward_id=bed.ward_id,
                    ward_name=ward.name if ward else None,
                    ward_type=ward.ward_type.value if ward else None,
                    hospital_id=bed.hospital_id,
                    bed_number=bed.bed_number,
                    bed_type=bed.bed_type.value if hasattr(bed.bed_type, "value") else str(bed.bed_type),
                    status=bed.status.value if hasattr(bed.status, "value") else str(bed.status),
                    is_active=bed.is_active,
                    current_admission_id=bed.current_admission_id,
                    current_patient_id=patient_id,
                    current_patient_name=patient_name,
                    allocated_at=allocated_at,
                    created_at=bed.created_at,
                    updated_at=bed.updated_at,
                )
            )
        return responses

    async def _format_bed_response(self, bed: Bed) -> BedResponse:
        """Format single bed entity with ward context and current occupant name."""
        return (await self._format_bed_responses_batch([bed]))[0]

    # -------------------------------------------------------------------------
    # Admission Lifecycle
    # -------------------------------------------------------------------------

    async def create_admission(self, user: User, payload: AdmissionCreate) -> InpatientAdmissionResponse:
        """Admit a patient to the hospital with optional atomic initial bed allocation."""
        await self.verify_hospital_access(user, payload.hospital_id)

        # Validate patient exists
        patient = await self.db.get(PatientProfile, payload.patient_id)
        if not patient:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Patient {payload.patient_id} not found")

        # Check for active existing admission in the same hospital
        active_adm = await self.db.execute(
            select(InpatientAdmission).where(
                InpatientAdmission.patient_id == payload.patient_id,
                InpatientAdmission.hospital_id == payload.hospital_id,
                InpatientAdmission.status.in_([AdmissionStatus.ADMITTED, AdmissionStatus.TRANSFERRED]),
            )
        )
        if active_adm.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Patient already has an active inpatient admission at this facility.",
            )

        # Generate unique admission number
        adm_number = _generate_admission_number()

        admission = InpatientAdmission(
            admission_number=adm_number,
            patient_id=payload.patient_id,
            hospital_id=payload.hospital_id,
            admitting_doctor_id=payload.admitting_doctor_id,
            department_id=payload.department_id,
            admission_date=_now_utc(),
            admission_reason=payload.admission_reason.strip(),
            clinical_indication=payload.clinical_indication.strip() if payload.clinical_indication else None,
            admission_type=AdmissionType(payload.admission_type.value),
            priority=AdmissionPriority(payload.priority.value),
            status=AdmissionStatus.ADMITTED,
        )
        self.db.add(admission)
        await self.db.flush()

        # If initial bed_id was provided, allocate it atomically with row lock + conditional state guard
        if payload.bed_id:
            bed = (
                await self.db.execute(
                    select(Bed).where(Bed.id == payload.bed_id).with_for_update()
                )
            ).scalar_one_or_none()
            if not bed:
                await self.db.rollback()
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Bed {payload.bed_id} not found")
            if bed.hospital_id != payload.hospital_id:
                await self.db.rollback()
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Bed belongs to a different hospital")
            if not bed.is_active or bed.status != BedStatus.AVAILABLE:
                await self.db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Bed '{bed.bed_number}' is not available (status: {bed.status.value})",
                )

            now = _now_utc()
            upd_bed = await self.db.execute(
                update(Bed)
                .where(
                    Bed.id == bed.id,
                    Bed.status == BedStatus.AVAILABLE,
                    Bed.is_active.is_(True),
                )
                .values(
                    status=BedStatus.OCCUPIED,
                    current_admission_id=admission.id,
                    updated_at=now,
                )
            )
            if (upd_bed.rowcount or 0) != 1:
                await self.db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Bed '{bed.bed_number}' was already claimed concurrently",
                )

            # Create allocation
            alloc = BedAllocation(
                admission_id=admission.id,
                bed_id=bed.id,
                patient_id=admission.patient_id,
                ward_id=bed.ward_id,
                hospital_id=admission.hospital_id,
                allocated_at=now,
                is_active=True,
                allocation_reason="Initial admission allocation",
            )
            self.db.add(alloc)

        await self.db.commit()
        await self.db.refresh(admission)
        return await self._format_admission_response(admission)

    async def list_admissions(
        self,
        user: User,
        hospital_id: uuid.UUID | None = None,
        patient_id: uuid.UUID | None = None,
        admission_status: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[InpatientAdmissionResponse]:
        """List inpatient admissions scoped strictly by user role and authority."""
        user_roles = set(user.roles_list)
        query = select(InpatientAdmission)

        # Role-based scoping:
        if Role.SYSTEM_ADMIN.value in user_roles:
            if hospital_id:
                await self.verify_hospital_access(user, hospital_id)
                query = query.where(InpatientAdmission.hospital_id == hospital_id)
        elif Role.PATIENT.value in user_roles and Role.DOCTOR.value not in user_roles and Role.HOSPITAL_ADMIN.value not in user_roles and Role.NURSE.value not in user_roles:
            # Patient can ONLY see their own admissions
            pat_res = await self.db.execute(select(PatientProfile).where(PatientProfile.user_id == user.id))
            pat = pat_res.scalar_one_or_none()
            if not pat:
                return []
            query = query.where(InpatientAdmission.patient_id == pat.id)
        elif hospital_id:
            await self.verify_hospital_access(user, hospital_id)
            query = query.where(InpatientAdmission.hospital_id == hospital_id)
        elif Role.HOSPITAL_ADMIN.value in user_roles:
            owned = (await self.db.execute(select(Hospital.id).where(Hospital.admin_user_id == user.id))).scalars().all()
            if not owned:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No hospital assigned to this administrator")
            query = query.where(InpatientAdmission.hospital_id.in_(list(owned)))
        elif Role.NURSE.value in user_roles:
            staff_hids = await self._nurse_bound_hospital_ids(user)
            if not staff_hids:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No hospital assigned to this nursing account")
            query = query.where(InpatientAdmission.hospital_id.in_(list(staff_hids)))
        elif Role.DOCTOR.value in user_roles:
            doc_hids = await self._doctor_bound_hospital_ids(user)
            if not doc_hids:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No hospital assigned to this clinician account")
            query = query.where(InpatientAdmission.hospital_id.in_(list(doc_hids)))
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inpatient admission access restricted")

        if patient_id:
            query = query.where(InpatientAdmission.patient_id == patient_id)
        if admission_status:
            query = query.where(InpatientAdmission.status == admission_status.upper())

        query = query.order_by(desc(InpatientAdmission.admission_date)).offset(skip).limit(limit)
        res = await self.db.execute(query)
        admissions = list(res.scalars().all())
        return await self._format_admission_responses_batch(admissions)

    async def get_admission(self, user: User, admission_id: uuid.UUID) -> InpatientAdmissionResponse:
        """Get admission details with IDOR protection."""
        admission = await self.db.get(InpatientAdmission, admission_id)
        if not admission:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Admission {admission_id} not found")

        # RBAC verification
        user_roles = set(user.roles_list)
        if Role.PATIENT.value in user_roles and Role.SYSTEM_ADMIN.value not in user_roles and Role.DOCTOR.value not in user_roles and Role.HOSPITAL_ADMIN.value not in user_roles:
            pat_res = await self.db.execute(select(PatientProfile).where(PatientProfile.user_id == user.id))
            pat = pat_res.scalar_one_or_none()
            if not pat or pat.id != admission.patient_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access to this admission is denied")
        elif Role.SYSTEM_ADMIN.value not in user_roles:
            await self.verify_hospital_access(user, admission.hospital_id)

        return await self._format_admission_response(admission)

    # -------------------------------------------------------------------------
    # Bed Allocation, Transfer & Discharge State Transitions
    # -------------------------------------------------------------------------

    async def allocate_bed(
        self, user: User, admission_id: uuid.UUID, payload: BedAllocateRequest
    ) -> InpatientAdmissionResponse:
        """Allocate an unallocated admission to an available bed with atomic locking."""
        admission = (
            await self.db.execute(
                select(InpatientAdmission)
                .where(InpatientAdmission.id == admission_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if not admission:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Admission {admission_id} not found")

        await self.verify_hospital_access(user, admission.hospital_id)

        if admission.status != AdmissionStatus.ADMITTED and admission.status != AdmissionStatus.TRANSFERRED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot allocate bed to an admission with status '{admission.status.value}'",
            )

        # Check if admission already has an active bed allocation
        active_alloc = await self.db.execute(
            select(BedAllocation)
            .where(
                BedAllocation.admission_id == admission.id,
                BedAllocation.is_active == True,
            )
            .with_for_update()
        )
        if active_alloc.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Admission already has an active bed allocation. Use the transfer endpoint to move the patient.",
            )

        # Lock and validate destination bed
        bed = (
            await self.db.execute(
                select(Bed).where(Bed.id == payload.bed_id).with_for_update()
            )
        ).scalar_one_or_none()
        if not bed:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Bed {payload.bed_id} not found")
        if bed.hospital_id != admission.hospital_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Bed belongs to a different hospital facility")
        if not bed.is_active or bed.status != BedStatus.AVAILABLE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Bed '{bed.bed_number}' is not available (current status: {bed.status.value})",
            )

        now = _now_utc()

        # Conditional atomic claim prevents double-booking across concurrent workers
        claim_bed = await self.db.execute(
            update(Bed)
            .where(
                Bed.id == bed.id,
                Bed.status == BedStatus.AVAILABLE,
                Bed.is_active.is_(True),
            )
            .values(
                status=BedStatus.OCCUPIED,
                current_admission_id=admission.id,
                updated_at=now,
            )
        )
        if (claim_bed.rowcount or 0) != 1:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Bed '{bed.bed_number}' was already claimed concurrently",
            )

        # Create new allocation
        alloc = BedAllocation(
            admission_id=admission.id,
            bed_id=bed.id,
            patient_id=admission.patient_id,
            ward_id=bed.ward_id,
            hospital_id=admission.hospital_id,
            allocated_at=now,
            is_active=True,
            allocation_reason=payload.allocation_reason,
        )
        self.db.add(alloc)

        admission.updated_at = now

        await self.db.commit()
        await self.db.refresh(admission)
        return await self._format_admission_response(admission)

    async def transfer_patient(
        self, user: User, admission_id: uuid.UUID, payload: InpatientTransferRequest
    ) -> InpatientTransferResponse:
        """Transfer an admitted patient to a new ward/bed, closing prior allocation transactionally."""
        admission = (
            await self.db.execute(
                select(InpatientAdmission)
                .where(InpatientAdmission.id == admission_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if not admission:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Admission {admission_id} not found")

        await self.verify_hospital_access(user, admission.hospital_id)

        if admission.status != AdmissionStatus.ADMITTED and admission.status != AdmissionStatus.TRANSFERRED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot transfer patient whose admission is '{admission.status.value}'",
            )

        # Locate and lock current active bed allocation
        res = await self.db.execute(
            select(BedAllocation)
            .where(
                BedAllocation.admission_id == admission.id,
                BedAllocation.is_active == True,
            )
            .with_for_update()
        )
        current_alloc = res.scalar_one_or_none()
        if not current_alloc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Patient currently has no active bed allocation to transfer from. Allocate a bed first.",
            )

        if payload.destination_bed_id == current_alloc.bed_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Patient is already allocated to this exact bed.",
            )

        # Deterministic lock ordering on involved Bed rows prevents deadlocks
        locked_beds = (
            await self.db.execute(
                select(Bed)
                .where(Bed.id.in_([current_alloc.bed_id, payload.destination_bed_id]))
                .order_by(Bed.id)
                .with_for_update()
            )
        ).scalars().all()
        bed_map = {b.id: b for b in locked_beds}
        source_bed = bed_map.get(current_alloc.bed_id)
        dest_bed = bed_map.get(payload.destination_bed_id)
        if not dest_bed:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Destination bed {payload.destination_bed_id} not found",
            )
        if dest_bed.hospital_id != admission.hospital_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Destination bed belongs to a different hospital",
            )
        if not dest_bed.is_active or dest_bed.status != BedStatus.AVAILABLE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Destination bed '{dest_bed.bed_number}' is unavailable (status: {dest_bed.status.value})",
            )

        now = _now_utc()

        source_ward_id = current_alloc.ward_id
        dest_ward_id = dest_bed.ward_id

        # 1. Atomically claim destination bed
        claim_dest = await self.db.execute(
            update(Bed)
            .where(
                Bed.id == dest_bed.id,
                Bed.status == BedStatus.AVAILABLE,
                Bed.is_active.is_(True),
            )
            .values(
                status=BedStatus.OCCUPIED,
                current_admission_id=admission.id,
                updated_at=now,
            )
        )
        if (claim_dest.rowcount or 0) != 1:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Destination bed '{dest_bed.bed_number}' was already claimed concurrently",
            )

        # 2. Close current allocation & release source bed
        current_alloc.is_active = False
        current_alloc.released_at = now
        current_alloc.updated_at = now

        if source_bed:
            source_bed.status = BedStatus.AVAILABLE
            source_bed.current_admission_id = None
            source_bed.updated_at = now

        # 3. Create new allocation
        new_alloc = BedAllocation(
            admission_id=admission.id,
            bed_id=dest_bed.id,
            patient_id=admission.patient_id,
            ward_id=dest_ward_id,
            hospital_id=admission.hospital_id,
            allocated_at=now,
            is_active=True,
            allocation_reason=f"Transfer: {payload.transfer_reason.strip()}",
        )
        self.db.add(new_alloc)

        # 5. Create transfer audit record
        transfer = InpatientTransfer(
            admission_id=admission.id,
            source_ward_id=source_ward_id,
            source_bed_id=current_alloc.bed_id,
            destination_ward_id=dest_ward_id,
            destination_bed_id=dest_bed.id,
            transfer_reason=payload.transfer_reason.strip(),
            requested_by_user_id=user.id,
            transferred_at=now,
            status="COMPLETED",
        )
        self.db.add(transfer)

        # 6. Update admission status
        admission.status = AdmissionStatus.TRANSFERRED
        admission.updated_at = now

        await self.db.commit()
        await self.db.refresh(transfer)

        # Load names for response
        src_w = await self.db.get(Ward, source_ward_id)
        dst_w = await self.db.get(Ward, dest_ward_id)

        return InpatientTransferResponse(
            id=transfer.id,
            admission_id=transfer.admission_id,
            source_ward_id=transfer.source_ward_id,
            source_ward_name=src_w.name if src_w else None,
            source_bed_id=transfer.source_bed_id,
            source_bed_number=source_bed.bed_number if source_bed else None,
            destination_ward_id=transfer.destination_ward_id,
            destination_ward_name=dst_w.name if dst_w else None,
            destination_bed_id=transfer.destination_bed_id,
            destination_bed_number=dest_bed.bed_number,
            transfer_reason=transfer.transfer_reason,
            requested_by_user_id=transfer.requested_by_user_id,
            transferred_at=transfer.transferred_at,
            status=transfer.status,
        )

    async def discharge_patient(
        self, user: User, admission_id: uuid.UUID, payload: InpatientDischargeRequest
    ) -> InpatientAdmissionResponse:
        """Formally discharge an inpatient, release their bed to AVAILABLE, and mark admission DISCHARGED."""
        admission = (
            await self.db.execute(
                select(InpatientAdmission)
                .where(InpatientAdmission.id == admission_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if not admission:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Admission {admission_id} not found")

        await self.verify_hospital_access(user, admission.hospital_id)

        if admission.status == AdmissionStatus.DISCHARGED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Patient has already been discharged from this admission.",
            )
        if admission.status == AdmissionStatus.CANCELLED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot discharge a cancelled admission.",
            )

        now = _now_utc()
        released_ward_type: WardType | None = None

        # Find and lock active bed allocations and release them
        active_allocs_res = await self.db.execute(
            select(BedAllocation)
            .where(
                BedAllocation.admission_id == admission.id,
                BedAllocation.is_active == True,
            )
            .with_for_update()
        )
        active_allocs = active_allocs_res.scalars().all()

        for alloc in active_allocs:
            alloc.is_active = False
            alloc.released_at = now
            alloc.updated_at = now

            # Lock and release the bed
            bed = (
                await self.db.execute(select(Bed).where(Bed.id == alloc.bed_id).with_for_update())
            ).scalar_one_or_none()
            if bed:
                bed.status = BedStatus.AVAILABLE
                bed.current_admission_id = None
                bed.updated_at = now
            ward = await self.db.get(Ward, alloc.ward_id)
            if ward:
                released_ward_type = ward.ward_type

        # Update admission record
        admission.status = AdmissionStatus.DISCHARGED
        admission.discharged_at = now
        admission.discharge_reason = payload.discharge_reason.strip()
        admission.discharge_notes = payload.discharge_notes.strip() if payload.discharge_notes else None
        admission.updated_at = now

        # 1. Generate linked Discharge Summary MedicalRecord & HealthTimelineEvent idempotently
        summary_title = f"Discharge Summary — {admission.admission_number}"
        summary_rec = (
            await self.db.execute(
                select(MedicalRecord).where(
                    MedicalRecord.patient_id == admission.patient_id,
                    MedicalRecord.record_type == "discharge_summary",
                    MedicalRecord.title == summary_title,
                )
            )
        ).scalar_one_or_none()
        if summary_rec is None:
            summary_rec = MedicalRecord(
                id=uuid.uuid4(),
                patient_id=admission.patient_id,
                doctor_id=admission.admitting_doctor_id,
                hospital_id=admission.hospital_id,
                record_type="discharge_summary",
                title=summary_title,
                description=f"Inpatient admission {admission.admission_number} discharged: {admission.discharge_reason}",
                clinical_notes=admission.discharge_notes,
                ai_generated=False,
                authored_by_clinician=True,
                created_at=now,
                updated_at=now,
            )
            self.db.add(summary_rec)
            await self.db.flush()
            self.db.add(
                AuditLog(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    action="DISCHARGE_SUMMARY_CREATED",
                    entity_type="medical_record",
                    entity_id=str(summary_rec.id),
                    log_metadata={
                        "admission_id": str(admission.id),
                        "admission_number": admission.admission_number,
                        "hospital_id": str(admission.hospital_id),
                    },
                )
            )

        existing_tl = (
            await self.db.execute(
                select(HealthTimelineEvent).where(
                    HealthTimelineEvent.patient_id == admission.patient_id,
                    HealthTimelineEvent.source_table == "medical_records",
                    HealthTimelineEvent.source_id == str(summary_rec.id),
                )
            )
        ).scalar_one_or_none()
        if existing_tl is None:
            self.db.add(
                HealthTimelineEvent(
                    id=uuid.uuid4(),
                    patient_id=admission.patient_id,
                    event_type="CLINICAL",
                    event_date=now,
                    title=summary_title,
                    description=summary_rec.description,
                    source_table="medical_records",
                    source_id=str(summary_rec.id),
                    doctor_id=admission.admitting_doctor_id,
                    extra_json={"admission_id": str(admission.id), "record_type": "discharge_summary"},
                )
            )

        # 2. Generate Draft PatientInvoice atomically if no non-VOIDED invoice exists for this admission
        existing_inv = (
            await self.db.execute(
                select(PatientInvoice)
                .where(
                    PatientInvoice.admission_id == admission.id,
                    PatientInvoice.status != "VOIDED",
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing_inv is None:
            stay_days = max(1, (now.date() - admission.admission_date.date()).days)
            if released_ward_type == WardType.ICU:
                daily_rate = Decimal("4500.00")
            elif released_ward_type in (WardType.HDU, WardType.SURGICAL, WardType.EMERGENCY):
                daily_rate = Decimal("3000.00")
            else:
                daily_rate = Decimal("1500.00")
            qty_dec = Decimal(stay_days).quantize(Decimal("0.01"))
            subtotal = (qty_dec * daily_rate).quantize(Decimal("0.01"))
            draft_inv = PatientInvoice(
                id=uuid.uuid4(),
                invoice_number=f"INV-{now.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}",
                patient_id=admission.patient_id,
                hospital_id=admission.hospital_id,
                admission_id=admission.id,
                currency="INR",
                status="DRAFT",
                subtotal_amount=subtotal,
                tax_amount=Decimal("0.00"),
                adjustment_amount=Decimal("0.00"),
                total_amount=subtotal,
                paid_amount=Decimal("0.00"),
                balance_due=subtotal,
                notes=f"Auto-generated discharge draft invoice for {admission.admission_number}",
                created_by_user_id=user.id,
                version=1,
            )
            self.db.add(draft_inv)
            await self.db.flush()
            self.db.add(
                InvoiceLineItem(
                    id=uuid.uuid4(),
                    invoice_id=draft_inv.id,
                    charge_category="INPATIENT",
                    source_entity_type="inpatient_admission",
                    source_entity_id=admission.id,
                    description=f"Inpatient stay & bed care ({admission.admission_number}, {stay_days} day(s))",
                    quantity=qty_dec,
                    unit_price=daily_rate,
                    line_total=subtotal,
                )
            )
            self.db.add(
                AuditLog(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    action="INVOICE_CREATED",
                    entity_type="patient_invoice",
                    entity_id=str(draft_inv.id),
                    log_metadata={
                        "invoice_number": draft_inv.invoice_number,
                        "admission_id": str(admission.id),
                        "status": "DRAFT",
                        "total_amount": str(subtotal),
                    },
                )
            )

        self.db.add(
            AuditLog(
                id=uuid.uuid4(),
                user_id=user.id,
                action="INPATIENT_DISCHARGED",
                entity_type="inpatient_admission",
                entity_id=str(admission.id),
                log_metadata={"hospital_id": str(admission.hospital_id), "discharge_reason": admission.discharge_reason},
            )
        )

        await self.db.commit()
        await self.db.refresh(admission)
        return await self._format_admission_response(admission)

    async def _format_admission_responses_batch(
        self, admissions: list[InpatientAdmission]
    ) -> list[InpatientAdmissionResponse]:
        """Batch-enrich admissions with patient, hospital, doctor, department, ward, and bed data without N+1 queries."""
        if not admissions:
            return []

        adm_ids = [a.id for a in admissions]
        pat_ids = list({a.patient_id for a in admissions})
        hosp_ids = list({a.hospital_id for a in admissions})
        doc_ids = list({a.admitting_doctor_id for a in admissions if a.admitting_doctor_id})
        dept_ids = list({a.department_id for a in admissions if a.department_id})

        pats_by_id = {
            p.id: p
            for p in (await self.db.execute(select(PatientProfile).where(PatientProfile.id.in_(pat_ids)))).scalars().all()
        }
        hosps_by_id = {
            h.id: h
            for h in (await self.db.execute(select(Hospital).where(Hospital.id.in_(hosp_ids)))).scalars().all()
        }
        docs_by_id = (
            {
                d.id: d
                for d in (await self.db.execute(select(DoctorProfile).where(DoctorProfile.id.in_(doc_ids)))).scalars().all()
            }
            if doc_ids
            else {}
        )
        depts_by_id = (
            {
                dp.id: dp
                for dp in (
                    await self.db.execute(select(HospitalDepartment).where(HospitalDepartment.id.in_(dept_ids)))
                ).scalars().all()
            }
            if dept_ids
            else {}
        )

        all_allocs = (
            await self.db.execute(
                select(BedAllocation)
                .where(BedAllocation.admission_id.in_(adm_ids))
                .order_by(BedAllocation.allocated_at)
            )
        ).scalars().all()

        allocs_by_adm: dict[uuid.UUID, list[BedAllocation]] = {aid: [] for aid in adm_ids}
        bed_ids: set[uuid.UUID] = set()
        ward_ids: set[uuid.UUID] = set()
        for al in all_allocs:
            allocs_by_adm.setdefault(al.admission_id, []).append(al)
            bed_ids.add(al.bed_id)
            ward_ids.add(al.ward_id)

        beds_by_id = (
            {b.id: b for b in (await self.db.execute(select(Bed).where(Bed.id.in_(list(bed_ids))))).scalars().all()}
            if bed_ids
            else {}
        )
        wards_by_id = (
            {w.id: w for w in (await self.db.execute(select(Ward).where(Ward.id.in_(list(ward_ids))))).scalars().all()}
            if ward_ids
            else {}
        )

        summary_titles = [f"Discharge Summary — {a.admission_number}" for a in admissions]
        summary_recs = (
            await self.db.execute(
                select(MedicalRecord).where(
                    MedicalRecord.patient_id.in_(pat_ids),
                    MedicalRecord.record_type == "discharge_summary",
                    MedicalRecord.title.in_(summary_titles),
                )
            )
        ).scalars().all()
        summary_by_key = {(r.patient_id, r.title): r.id for r in summary_recs}

        inv_rows = (
            await self.db.execute(
                select(PatientInvoice).where(
                    PatientInvoice.admission_id.in_(adm_ids),
                    PatientInvoice.status != "VOIDED",
                )
            )
        ).scalars().all()
        inv_by_adm = {inv.admission_id: inv for inv in inv_rows if inv.admission_id}

        responses: list[InpatientAdmissionResponse] = []
        for admission in admissions:
            patient = pats_by_id.get(admission.patient_id)
            patient_name = patient.user.full_name if patient and patient.user else None
            patient_gender = patient.gender if patient else None
            patient_blood = patient.blood_group if patient else None

            hospital = hosps_by_id.get(admission.hospital_id)
            hospital_name = hospital.name if hospital else None

            doc = docs_by_id.get(admission.admitting_doctor_id) if admission.admitting_doctor_id else None
            doctor_name = doc.user.full_name if doc and doc.user else None

            dept = depts_by_id.get(admission.department_id) if admission.department_id else None
            dept_name = dept.name if dept else None

            adm_allocs = allocs_by_adm.get(admission.id, [])
            active_alloc = next((al for al in adm_allocs if al.is_active), None)
            current_bed_id = active_alloc.bed_id if active_alloc else None
            current_ward_id = active_alloc.ward_id if active_alloc else None
            current_bed_number = beds_by_id[current_bed_id].bed_number if current_bed_id in beds_by_id else None
            current_ward_name = wards_by_id[current_ward_id].name if current_ward_id in wards_by_id else None

            formatted_allocs = [
                BedAllocationResponse(
                    id=a.id,
                    admission_id=a.admission_id,
                    bed_id=a.bed_id,
                    bed_number=beds_by_id[a.bed_id].bed_number if a.bed_id in beds_by_id else None,
                    ward_id=a.ward_id,
                    ward_name=wards_by_id[a.ward_id].name if a.ward_id in wards_by_id else None,
                    patient_id=a.patient_id,
                    hospital_id=a.hospital_id,
                    allocated_at=a.allocated_at,
                    released_at=a.released_at,
                    is_active=a.is_active,
                    allocation_reason=a.allocation_reason,
                )
                for a in adm_allocs
            ]

            responses.append(
                InpatientAdmissionResponse(
                    id=admission.id,
                    admission_number=admission.admission_number,
                    patient_id=admission.patient_id,
                    patient_name=patient_name,
                    patient_gender=patient_gender,
                    patient_blood_group=patient_blood,
                    hospital_id=admission.hospital_id,
                    hospital_name=hospital_name,
                    admitting_doctor_id=admission.admitting_doctor_id,
                    admitting_doctor_name=doctor_name,
                    department_id=admission.department_id,
                    department_name=dept_name,
                    admission_date=admission.admission_date,
                    admission_reason=admission.admission_reason,
                    clinical_indication=admission.clinical_indication,
                    admission_type=admission.admission_type.value if hasattr(admission.admission_type, "value") else str(admission.admission_type),
                    priority=admission.priority.value if hasattr(admission.priority, "value") else str(admission.priority),
                    status=admission.status.value if hasattr(admission.status, "value") else str(admission.status),
                    discharged_at=admission.discharged_at,
                    discharge_reason=admission.discharge_reason,
                    discharge_notes=admission.discharge_notes,
                    current_bed_id=current_bed_id,
                    current_bed_number=current_bed_number,
                    current_ward_id=current_ward_id,
                    current_ward_name=current_ward_name,
                    discharge_summary_record_id=summary_by_key.get((admission.patient_id, f"Discharge Summary — {admission.admission_number}")),
                    draft_invoice_id=inv_by_adm[admission.id].id if admission.id in inv_by_adm else None,
                    draft_invoice_number=inv_by_adm[admission.id].invoice_number if admission.id in inv_by_adm else None,
                    allocations=formatted_allocs,
                    created_at=admission.created_at,
                    updated_at=admission.updated_at,
                )
            )
        return responses

    async def _format_admission_response(self, admission: InpatientAdmission) -> InpatientAdmissionResponse:
        """Enrich single admission record with patient, doctor, ward, and bed metadata."""
        return (await self._format_admission_responses_batch([admission]))[0]

    # -------------------------------------------------------------------------
    # Occupancy & Hospital Capacity Analytics
    # -------------------------------------------------------------------------

    async def get_hospital_occupancy(self, user: User, hospital_id: uuid.UUID) -> HospitalOccupancyResponse:
        """Calculate authentic hospital-wide and ward-by-ward bed occupancy analytics."""
        hosp = await self.verify_hospital_access(user, hospital_id)

        # Query all wards
        wards_res = await self.db.execute(
            select(Ward).where(Ward.hospital_id == hospital_id).order_by(Ward.name)
        )
        wards = wards_res.scalars().all()
        active_wards_count = sum(1 for w in wards if w.is_active)

        # Query all beds for this hospital
        beds_res = await self.db.execute(select(Bed).where(Bed.hospital_id == hospital_id))
        all_beds = beds_res.scalars().all()

        total_beds = len(all_beds)
        available_beds = sum(1 for b in all_beds if b.status == BedStatus.AVAILABLE)
        occupied_beds = sum(1 for b in all_beds if b.status == BedStatus.OCCUPIED)
        reserved_beds = sum(1 for b in all_beds if b.status == BedStatus.RESERVED)
        maintenance_beds = sum(
            1 for b in all_beds if b.status in (BedStatus.MAINTENANCE, BedStatus.CLEANING, BedStatus.OUT_OF_SERVICE)
        )
        overall_pct = round((occupied_beds / total_beds) * 100, 1) if total_beds > 0 else 0.0

        # ICU specific metrics
        icu_ward_ids = {w.id for w in wards if w.ward_type == WardType.ICU}
        icu_beds = [b for b in all_beds if b.ward_id in icu_ward_ids or b.bed_type == BedType.ICU]
        icu_total = len(icu_beds)
        icu_available = sum(1 for b in icu_beds if b.status == BedStatus.AVAILABLE)
        icu_occupied = sum(1 for b in icu_beds if b.status == BedStatus.OCCUPIED)
        icu_pct = round((icu_occupied / icu_total) * 100, 1) if icu_total > 0 else 0.0

        # Per-ward breakdowns
        ward_stats: list[WardOccupancyStats] = []
        for w in wards:
            w_beds = [b for b in all_beds if b.ward_id == w.id]
            w_total = len(w_beds)
            w_avail = sum(1 for b in w_beds if b.status == BedStatus.AVAILABLE)
            w_occ = sum(1 for b in w_beds if b.status == BedStatus.OCCUPIED)
            w_res = sum(1 for b in w_beds if b.status == BedStatus.RESERVED)
            w_maint = sum(
                1 for b in w_beds if b.status in (BedStatus.MAINTENANCE, BedStatus.CLEANING, BedStatus.OUT_OF_SERVICE)
            )
            w_pct = round((w_occ / w_total) * 100, 1) if w_total > 0 else 0.0

            ward_stats.append(
                WardOccupancyStats(
                    ward_id=w.id,
                    ward_name=w.name,
                    ward_type=w.ward_type.value if hasattr(w.ward_type, "value") else str(w.ward_type),
                    total_beds=w_total,
                    available_beds=w_avail,
                    occupied_beds=w_occ,
                    reserved_beds=w_res,
                    maintenance_beds=w_maint,
                    occupancy_percentage=w_pct,
                )
            )

        return HospitalOccupancyResponse(
            hospital_id=hosp.id,
            hospital_name=hosp.name,
            total_wards=len(wards),
            active_wards=active_wards_count,
            total_beds=total_beds,
            available_beds=available_beds,
            occupied_beds=occupied_beds,
            reserved_beds=reserved_beds,
            maintenance_beds=maintenance_beds,
            overall_occupancy_percentage=overall_pct,
            icu_total_beds=icu_total,
            icu_available_beds=icu_available,
            icu_occupied_beds=icu_occupied,
            icu_occupancy_percentage=icu_pct,
            wards=ward_stats,
            calculated_at=_now_utc(),
        )
