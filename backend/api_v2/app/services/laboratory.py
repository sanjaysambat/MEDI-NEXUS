"""MediNexus AI API v2 - Laboratory Directory and Catalogue Service.

Business logic for registering laboratories, listing facilities,
and maintaining diagnostic test catalogues.
"""

from collections.abc import Sequence
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.user import Role, User
from app.schemas.laboratory import LaboratoryIn, LabTestIn


class LaboratoryService:
    """Service handling laboratory directory and test formulary operations."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_laboratories(
        self,
        city: str | None = None,
        state: str | None = None,
        verification_status: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[Laboratory]:
        """Query laboratory facilities with optional filtering."""
        q = select(Laboratory)
        if city:
            q = q.where(Laboratory.city.ilike(f"%{city}%"))
        if state:
            q = q.where(Laboratory.state.ilike(f"%{state}%"))
        if verification_status:
            q = q.where(Laboratory.verification_status == verification_status)
        if search:
            q = q.where(Laboratory.name.ilike(f"%{search}%"))

        q = q.order_by(Laboratory.name).offset(skip).limit(limit)
        result = await self.db.execute(q)
        return result.scalars().all()

    async def get_laboratory(self, lab_id: uuid.UUID) -> Laboratory:
        """Retrieve single laboratory profile or raise 404."""
        lab = await self.db.get(Laboratory, lab_id)
        if not lab:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Laboratory not found",
            )
        return lab

    async def create_laboratory(self, user: User, data: LaboratoryIn) -> Laboratory:
        """Register a new diagnostic laboratory (Admin only)."""
        if user.role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators and laboratory staff can register laboratories",
            )

        if data.registration_number:
            existing = await self.db.execute(
                select(Laboratory).where(Laboratory.registration_number == data.registration_number)
            )
            if existing.scalar_one_or_none():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Laboratory with registration number '{data.registration_number}' already exists",
                )

        verification = "VERIFIED" if user.role == Role.SYSTEM_ADMIN else "PENDING"
        resolved_email = data.email or (user.email if user.role == Role.LAB_ADMIN else None)
        lab = Laboratory(
            name=data.name,
            registration_number=data.registration_number,
            address=data.address,
            city=data.city,
            state=data.state,
            phone=data.phone,
            email=resolved_email,
            verification_status=verification,
        )
        self.db.add(lab)
        await self.db.flush()
        if user.effective_role != Role.SYSTEM_ADMIN:
            self.db.add(
                AuditLog(
                    user_id=user.id,
                    action="LAB_OWNER_ASSIGNED",
                    entity_type="laboratory",
                    entity_id=str(lab.id),
                    log_metadata={"owner_user_id": str(user.id)},
                )
            )
        await self.db.commit()
        await self.db.refresh(lab)
        return lab

    async def list_lab_tests(
        self,
        lab_id: uuid.UUID | None = None,
        search: str | None = None,
        code: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[LabTest]:
        """List tests available in laboratory formulary."""
        q = select(LabTest)
        if lab_id:
            await self.get_laboratory(lab_id)
            q = q.where(LabTest.laboratory_id == lab_id)
        if search:
            q = q.where(LabTest.name.ilike(f"%{search}%"))
        if code:
            q = q.where(LabTest.code.ilike(f"%{code}%"))

        q = q.order_by(LabTest.name).offset(skip).limit(limit)
        result = await self.db.execute(q)
        return result.scalars().all()

    async def create_lab_test(self, user: User, lab_id: uuid.UUID, data: LabTestIn) -> LabTest:
        """Add a test to laboratory formulary (Facility-bound Admin only)."""
        role = user.effective_role
        if role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can add laboratory tests",
            )
        lab = await self.get_laboratory(lab_id)
        if role != Role.SYSTEM_ADMIN:
            owner_log = await self.db.scalar(
                select(AuditLog)
                .where(
                    AuditLog.entity_type == "laboratory",
                    AuditLog.entity_id == str(lab.id),
                    AuditLog.action == "LAB_OWNER_ASSIGNED",
                )
                .order_by(desc(AuditLog.created_at))
                .limit(1)
            )
            explicit_owner_id = (owner_log.log_metadata or {}).get("owner_user_id") if owner_log else None
            email_match = bool(lab.email and lab.email.lower().strip() == user.email.lower().strip())
            if explicit_owner_id != str(user.id) and not email_match:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-laboratory catalog modification is forbidden",
                )

        test = LabTest(
            laboratory_id=lab_id,
            name=data.name,
            code=data.code,
            description=data.description,
            price=data.price,
        )
        self.db.add(test)
        await self.db.commit()
        await self.db.refresh(test)
        return test
