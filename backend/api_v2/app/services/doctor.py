"""MediNexus AI API v2 - Doctor Service.

Encapsulates doctor profile lifecycle, duplicate protection, ownership isolation,
and public directory discovery for verified practitioners.
"""

from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital
from app.models.user import User
from app.schemas.doctor import (
    DoctorDirectoryItem,
    DoctorDirectoryResponse,
    DoctorProfileCreate,
    DoctorProfileResponse,
    DoctorProfileUpdate,
)


class DoctorService:
    """Service orchestrating doctor profile lifecycle and public directory queries."""

    def __init__(self, db: AsyncSession):
        self.db = db

    def _build_profile_response(
        self,
        profile: DoctorProfile,
        user: User | None = None,
    ) -> DoctorProfileResponse:
        """Compose a detailed DoctorProfileResponse blending profile and user attributes."""
        u = user or profile.user
        h = profile.hospital
        return DoctorProfileResponse(
            id=profile.id,
            user_id=profile.user_id,
            name=u.full_name if u else "",
            email=u.email if u else "",
            phone=u.phone if u else None,
            specialty=profile.specialty,
            sub_specialty=profile.sub_specialty,
            qualification=profile.qualification,
            registration_number=profile.registration_number,
            experience_years=profile.experience_years,
            languages=profile.languages,
            bio=profile.bio,
            consultation_fee=profile.consultation_fee,
            consultation_modes=profile.consultation_modes,
            work_start_hour=profile.work_start_hour,
            work_end_hour=profile.work_end_hour,
            slot_minutes=profile.slot_minutes,
            hospital_id=profile.hospital_id,
            hospital_name=h.name if h else None,
            verification=profile.verification,
            created_at=profile.created_at,
            updated_at=profile.updated_at,
        )

    async def get_own_profile(self, user: User) -> DoctorProfileResponse:
        """Retrieve the authenticated doctor's profile."""
        stmt = select(DoctorProfile).where(DoctorProfile.user_id == user.id)
        result = await self.db.execute(stmt)
        profile = result.scalar_one_or_none()

        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor profile not found",
            )

        return self._build_profile_response(profile, user)

    async def get_doctor_by_id(self, doctor_id: uuid.UUID) -> DoctorDirectoryItem:
        """Retrieve a sanitized public profile for a verified practitioner by doctor UUID."""
        stmt = (
            select(DoctorProfile, User, Hospital)
            .join(User, User.id == DoctorProfile.user_id)
            .outerjoin(Hospital, Hospital.id == DoctorProfile.hospital_id)
            .where(
                DoctorProfile.id == doctor_id,
                DoctorProfile.verification == VerificationStatus.VERIFIED,
                User.deleted_at.is_(None),
                User.is_active.is_(True),
            )
        )
        res = await self.db.execute(stmt)
        row = res.first()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor profile not found",
            )
        d, u, h = row
        return DoctorDirectoryItem(
            id=d.id,
            name=u.full_name,
            specialty=d.specialty,
            sub_specialty=d.sub_specialty,
            qualification=d.qualification,
            experience_years=d.experience_years,
            languages=d.languages,
            bio=d.bio,
            consultation_fee=d.consultation_fee,
            consultation_modes=d.consultation_modes,
            hospital_name=h.name if h else None,
        )

    async def create_profile(
        self,
        user: User,
        data: DoctorProfileCreate,
    ) -> DoctorProfileResponse:
        """Create a new doctor profile bound to the authenticated user."""
        # 1. Prevent duplicate doctor profiles for the same user
        existing_stmt = select(DoctorProfile).where(DoctorProfile.user_id == user.id)
        existing = (await self.db.execute(existing_stmt)).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Doctor profile already exists for this user",
            )

        # 2. Check registration number uniqueness if provided
        if data.registration_number:
            reg_clean = data.registration_number.strip()
            reg_stmt = select(DoctorProfile).where(
                DoctorProfile.registration_number == reg_clean
            )
            reg_exists = (await self.db.execute(reg_stmt)).scalar_one_or_none()
            if reg_exists is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A doctor with this registration number already exists",
                )

        # 3. Check hospital affiliation if provided
        if data.hospital_id:
            hosp_stmt = select(Hospital).where(Hospital.id == data.hospital_id)
            hospital = (await self.db.execute(hosp_stmt)).scalar_one_or_none()
            if hospital is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Referenced hospital profile does not exist",
                )

        # 4. Construct and save doctor profile (initial verification is always PENDING)
        profile = DoctorProfile(
            user_id=user.id,
            specialty=data.specialty.strip(),
            sub_specialty=data.sub_specialty.strip() if data.sub_specialty else None,
            qualification=data.qualification.strip() if data.qualification else None,
            registration_number=data.registration_number.strip() if data.registration_number else None,
            experience_years=data.experience_years,
            languages=data.languages.strip() if data.languages else "English",
            bio=data.bio.strip() if data.bio else None,
            consultation_fee=data.consultation_fee,
            consultation_modes=data.consultation_modes.strip() if data.consultation_modes else "In-person",
            work_start_hour=data.work_start_hour,
            work_end_hour=data.work_end_hour,
            slot_minutes=data.slot_minutes,
            hospital_id=data.hospital_id,
            verification=VerificationStatus.PENDING,
        )

        self.db.add(profile)
        await self.db.commit()
        await self.db.refresh(profile)

        return self._build_profile_response(profile, user)

    async def update_own_profile(
        self,
        user: User,
        data: DoctorProfileUpdate,
    ) -> DoctorProfileResponse:
        """Update permitted self-editable fields for the authenticated doctor."""
        stmt = select(DoctorProfile).where(DoctorProfile.user_id == user.id)
        result = await self.db.execute(stmt)
        profile = result.scalar_one_or_none()

        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor profile not found",
            )

        update_dict = data.model_dump(exclude_unset=True)

        # Verify registration number uniqueness if updated
        if "registration_number" in update_dict and update_dict["registration_number"]:
            reg_clean = update_dict["registration_number"].strip()
            reg_stmt = select(DoctorProfile).where(
                DoctorProfile.registration_number == reg_clean,
                DoctorProfile.id != profile.id,
            )
            reg_exists = (await self.db.execute(reg_stmt)).scalar_one_or_none()
            if reg_exists is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A doctor with this registration number already exists",
                )

        if "hospital_id" in update_dict:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Hospital binding and reassignment must be performed by an authorized administrator",
            )

        for field, value in update_dict.items():
            if isinstance(value, str):
                cleaned = value.strip()
                setattr(profile, field, cleaned if cleaned else None)
            else:
                setattr(profile, field, value)

        await self.db.commit()
        await self.db.refresh(profile)

        return self._build_profile_response(profile, user)

    async def list_public_doctors(
        self,
        page: int = 1,
        page_size: int = 20,
        specialty: str | None = None,
        search: str | None = None,
    ) -> DoctorDirectoryResponse:
        """Query sanitized public directory of verified practitioners with pagination and filtering."""
        q = (
            select(DoctorProfile, User, Hospital)
            .join(User, User.id == DoctorProfile.user_id)
            .outerjoin(Hospital, Hospital.id == DoctorProfile.hospital_id)
            .where(
                DoctorProfile.verification == VerificationStatus.VERIFIED,
                User.deleted_at.is_(None),
                User.is_active.is_(True),
            )
        )

        if specialty:
            spec_clean = specialty.strip()
            q = q.where(DoctorProfile.specialty.ilike(f"%{spec_clean}%"))

        if search:
            search_clean = f"%{search.strip()}%"
            q = q.where(
                or_(
                    User.full_name.ilike(search_clean),
                    DoctorProfile.specialty.ilike(search_clean),
                    DoctorProfile.sub_specialty.ilike(search_clean),
                )
            )

        # Compute total matching records
        count_stmt = select(func.count()).select_from(q.subquery())
        total = (await self.db.execute(count_stmt)).scalar_one()

        # Apply deterministic sorting and bounded pagination
        stmt = (
            q.order_by(User.full_name.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = (await self.db.execute(stmt)).all()

        items = [
            DoctorDirectoryItem(
                id=d.id,
                name=u.full_name,
                specialty=d.specialty,
                sub_specialty=d.sub_specialty,
                qualification=d.qualification,
                experience_years=d.experience_years,
                languages=d.languages,
                bio=d.bio,
                consultation_fee=d.consultation_fee,
                consultation_modes=d.consultation_modes,
                hospital_name=h.name if h else None,
            )
            for d, u, h in rows
        ]

        return DoctorDirectoryResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )
