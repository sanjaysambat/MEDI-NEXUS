"""MediNexus AI API v2 - Enterprise IAM, HR, Employee Self-Service & Quality Service."""

from datetime import datetime, timezone
import secrets
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile
from app.models.hospital import Hospital
from app.models.hr_quality import (
    ClinicalQualityAudit,
    EmployeeHrRequest,
    HrStaffMember,
    QualityCorrectiveAction,
    QualityIndicatorRecord,
)
from app.models.insurance import InsuranceProvider
from app.models.pharmacy import Pharmacy
from app.models.user import RefreshToken, Role, User
from app.schemas.enterprise_iam import (
    AdminUserCreate,
    AdminUserOut,
    AdminUserUpdate,
    EmployeeHrRequestCreate,
    EmployeeHrRequestOut,
    EmployeeHrRequestUpdate,
    EmployeeSelfProfileOut,
    EmployeeSelfProfileUpdate,
    FacilityAssignmentRequest,
    HrStaffCreate,
    HrStaffOut,
    HrStaffUpdate,
    PaginationEnvelopeMeta,
    QualityAuditCreate,
    QualityAuditOut,
    QualityAuditUpdate,
    QualityCapaCreate,
    QualityCapaOut,
    QualityCapaUpdate,
    QualityIndicatorCreate,
    QualityIndicatorOut,
    QualityIndicatorUpdate,
)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def resolve_actor_hospital_scope(
    db: AsyncSession, actor: User
) -> tuple[bool, uuid.UUID | None]:
    """Resolve whether caller is platform-global vs facility-scoped and return assigned hospital_id.

    Returns:
        (is_global_admin: bool, hospital_id: uuid.UUID | None)
    """
    role = actor.effective_role
    if role == Role.SYSTEM_ADMIN:
        return True, None

    if role == Role.HOSPITAL_ADMIN:
        owned_hid = await db.scalar(
            select(Hospital.id).where(Hospital.admin_user_id == actor.id).limit(1)
        )
        if owned_hid:
            return False, owned_hid

    staff_hid = await db.scalar(
        select(HrStaffMember.hospital_id)
        .where(HrStaffMember.user_id == actor.id, HrStaffMember.hospital_id.is_not(None))
        .limit(1)
    )
    if staff_hid:
        return False, staff_hid

    doc_hid = await db.scalar(
        select(DoctorProfile.hospital_id)
        .where(DoctorProfile.user_id == actor.id, DoctorProfile.hospital_id.is_not(None))
        .limit(1)
    )
    if doc_hid:
        return False, doc_hid

    return False, None


def _enforce_hospital_record_access(
    is_global: bool,
    actor_hospital_id: uuid.UUID | None,
    record_hospital_id: uuid.UUID | None,
    *,
    resource_label: str = "facility record",
    actor_user_id: uuid.UUID | None = None,
    record_creator_id: uuid.UUID | None = None,
) -> None:
    """Block cross-facility access or unauthorized access by unbound facility users."""
    if is_global:
        return
    if actor_hospital_id is not None:
        if record_hospital_id is None or record_hospital_id != actor_hospital_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Cross-facility access forbidden for {resource_label}",
            )
        return
    # Unbound facility actor: reject any record owned by a hospital or a different creator
    if record_hospital_id is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Cross-facility access forbidden for {resource_label}",
        )
    if actor_user_id is not None and record_creator_id is not None and actor_user_id != record_creator_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Cross-facility access forbidden for unbound {resource_label}",
        )


class HrDirectoryService:
    """Service layer for HR Staff Directory and Credentialing CRUD."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_staff(
        self,
        *,
        actor: User | None = None,
        search: str | None = None,
        department: str | None = None,
        employment_status: str | None = None,
        verification_status: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[HrStaffOut], PaginationEnvelopeMeta]:
        stmt = select(HrStaffMember)
        if actor is not None:
            is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
            if not is_global:
                if actor_hid is not None:
                    stmt = stmt.where(HrStaffMember.hospital_id == actor_hid)
                else:
                    stmt = stmt.where(HrStaffMember.hospital_id.is_(None))
        if search:
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    HrStaffMember.full_name.ilike(term),
                    HrStaffMember.email.ilike(term),
                    HrStaffMember.employee_code.ilike(term),
                    HrStaffMember.role_title.ilike(term),
                )
            )
        if department:
            stmt = stmt.where(HrStaffMember.department.ilike(f"%{department.strip()}%"))
        if employment_status:
            stmt = stmt.where(HrStaffMember.employment_status == employment_status.strip().upper())
        if verification_status:
            stmt = stmt.where(HrStaffMember.verification_status == verification_status.strip().upper())

        total = (await self.db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (
            await self.db.execute(
                stmt.order_by(HrStaffMember.created_at.desc()).offset((page - 1) * limit).limit(limit)
            )
        ).scalars().all()
        return [HrStaffOut.model_validate(r) for r in rows], PaginationEnvelopeMeta(page=page, limit=limit, total=total)

    async def get_staff(self, staff_id: uuid.UUID, actor: User | None = None) -> HrStaffOut:
        row = await self.db.get(HrStaffMember, staff_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="HR staff record not found")
        if actor is not None:
            is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
            _enforce_hospital_record_access(is_global, actor_hid, row.hospital_id, resource_label="HR staff record")
        return HrStaffOut.model_validate(row)

    async def create_staff(self, actor: User, payload: HrStaffCreate) -> HrStaffOut:
        is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
        target_hid = payload.hospital_id
        if not is_global:
            if actor_hid is not None:
                if target_hid is not None and target_hid != actor_hid:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Cannot create HR staff record for a different hospital",
                    )
                target_hid = actor_hid
            elif target_hid is not None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Unassigned facility administrator cannot create hospital-scoped HR staff records",
                )

        code = payload.employee_code.strip().upper()
        existing = await self.db.scalar(select(HrStaffMember).where(HrStaffMember.employee_code == code))
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Employee code '{code}' already exists",
            )
        normalized_email = payload.email.strip().lower()
        resolved_user_id = payload.user_id
        if resolved_user_id is not None:
            linked_user = await self.db.get(User, resolved_user_id)
            if linked_user is None or not linked_user.is_active or linked_user.role == Role.PATIENT:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Linked user_id must reference an active non-patient staff user account",
                )
        else:
            matched_user = await self.db.scalar(
                select(User).where(
                    User.email == normalized_email,
                    User.is_active.is_(True),
                    User.role != Role.PATIENT,
                ).limit(1)
            )
            if matched_user:
                resolved_user_id = matched_user.id

        row = HrStaffMember(
            user_id=resolved_user_id,
            hospital_id=target_hid,
            employee_code=code,
            full_name=payload.full_name.strip(),
            email=normalized_email,
            phone=payload.phone.strip() if payload.phone else None,
            role_title=payload.role_title.strip(),
            department=payload.department.strip(),
            employment_status=payload.employment_status,
            license_number=payload.license_number.strip() if payload.license_number else None,
            license_expiry=payload.license_expiry,
            verification_status=payload.verification_status,
        )
        self.db.add(row)
        await self.db.flush()
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="HR_STAFF_CREATED",
                entity_type="hr_staff_record",
                entity_id=str(row.id),
                log_metadata={"employee_code": row.employee_code, "department": row.department},
            )
        )
        await self.db.commit()
        await self.db.refresh(row)
        return HrStaffOut.model_validate(row)

    async def update_staff(self, actor: User, staff_id: uuid.UUID, payload: HrStaffUpdate) -> HrStaffOut:
        row = await self.db.get(HrStaffMember, staff_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="HR staff record not found")
        is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
        _enforce_hospital_record_access(is_global, actor_hid, row.hospital_id, resource_label="HR staff record")
        updates = payload.model_dump(exclude_unset=True)
        for k, v in updates.items():
            if isinstance(v, str):
                v = v.strip().lower() if k == "email" else v.strip()
            setattr(row, k, v)
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="HR_STAFF_UPDATED",
                entity_type="hr_staff_record",
                entity_id=str(row.id),
                log_metadata={"updated_fields": list(updates.keys())},
            )
        )
        await self.db.commit()
        await self.db.refresh(row)
        return HrStaffOut.model_validate(row)

    async def delete_staff(self, actor: User, staff_id: uuid.UUID) -> None:
        row = await self.db.get(HrStaffMember, staff_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="HR staff record not found")
        is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
        _enforce_hospital_record_access(is_global, actor_hid, row.hospital_id, resource_label="HR staff record")
        code = row.employee_code
        await self.db.delete(row)
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="HR_STAFF_DELETED",
                entity_type="hr_staff_record",
                entity_id=str(staff_id),
                log_metadata={"employee_code": code},
            )
        )
        await self.db.commit()


class EmployeeSelfService:
    """Strict self-scoped workforce self-service domain layer (ID-less /me endpoints)."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_my_profile(self, current_user: User) -> EmployeeSelfProfileOut:
        staff = await self.db.scalar(select(HrStaffMember).where(HrStaffMember.user_id == current_user.id))
        role_val = current_user.effective_role.value if hasattr(current_user.effective_role, "value") else str(current_user.effective_role)
        return EmployeeSelfProfileOut(
            id=current_user.id,
            email=current_user.email,
            full_name=current_user.full_name,
            phone=current_user.phone,
            role=role_val,
            is_active=current_user.is_active,
            email_verified=current_user.email_verified,
            department=staff.department if staff else None,
            role_title=staff.role_title if staff else None,
            employee_code=staff.employee_code if staff else None,
        )

    async def update_my_profile(
        self, current_user: User, payload: EmployeeSelfProfileUpdate
    ) -> EmployeeSelfProfileOut:
        updates = payload.model_dump(exclude_unset=True)
        if "full_name" in updates and updates["full_name"] is not None:
            current_user.full_name = updates["full_name"].strip()
        if "phone" in updates:
            current_user.phone = updates["phone"].strip() if updates["phone"] else None
        self.db.add(
            AuditLog(
                user_id=current_user.id,
                action="EMPLOYEE_PROFILE_UPDATED",
                entity_type="user",
                entity_id=str(current_user.id),
                log_metadata={"updated_fields": list(updates.keys())},
            )
        )
        await self.db.commit()
        await self.db.refresh(current_user)
        return await self.get_my_profile(current_user)

    async def list_my_requests(
        self,
        current_user: User,
        *,
        search: str | None = None,
        status_filter: str | None = None,
        request_type: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[EmployeeHrRequestOut], PaginationEnvelopeMeta]:
        stmt = select(EmployeeHrRequest).where(EmployeeHrRequest.user_id == current_user.id)
        if search:
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(EmployeeHrRequest.subject.ilike(term), EmployeeHrRequest.description.ilike(term))
            )
        if status_filter:
            stmt = stmt.where(EmployeeHrRequest.status == status_filter.strip().upper())
        if request_type:
            stmt = stmt.where(EmployeeHrRequest.request_type == request_type.strip().upper())

        total = (await self.db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (
            await self.db.execute(
                stmt.order_by(EmployeeHrRequest.created_at.desc()).offset((page - 1) * limit).limit(limit)
            )
        ).scalars().all()
        return [EmployeeHrRequestOut.model_validate(r) for r in rows], PaginationEnvelopeMeta(page=page, limit=limit, total=total)

    async def create_my_request(
        self, current_user: User, payload: EmployeeHrRequestCreate
    ) -> EmployeeHrRequestOut:
        row = EmployeeHrRequest(
            user_id=current_user.id,
            request_type=payload.request_type,
            subject=payload.subject.strip(),
            description=payload.description.strip(),
            priority=payload.priority,
            status="OPEN",
        )
        self.db.add(row)
        await self.db.flush()
        self.db.add(
            AuditLog(
                user_id=current_user.id,
                action="EMPLOYEE_HR_REQUEST_CREATED",
                entity_type="employee_hr_request",
                entity_id=str(row.id),
                log_metadata={"request_type": row.request_type},
            )
        )
        await self.db.commit()
        await self.db.refresh(row)
        return EmployeeHrRequestOut.model_validate(row)

    async def update_my_request(
        self, current_user: User, request_id: uuid.UUID, payload: EmployeeHrRequestUpdate
    ) -> EmployeeHrRequestOut:
        row = await self.db.get(EmployeeHrRequest, request_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="HR request not found")
        if row.user_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot modify another employee's HR request")
        if row.status in ("RESOLVED", "CANCELLED"):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Closed HR requests cannot be modified")
        updates = payload.model_dump(exclude_unset=True)
        for k, v in updates.items():
            setattr(row, k, v.strip() if isinstance(v, str) and k in ("subject", "description") else v)
        self.db.add(
            AuditLog(
                user_id=current_user.id,
                action="EMPLOYEE_HR_REQUEST_UPDATED",
                entity_type="employee_hr_request",
                entity_id=str(row.id),
                log_metadata={"updated_fields": list(updates.keys())},
            )
        )
        await self.db.commit()
        await self.db.refresh(row)
        return EmployeeHrRequestOut.model_validate(row)

    async def delete_my_request(self, current_user: User, request_id: uuid.UUID) -> None:
        row = await self.db.get(EmployeeHrRequest, request_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="HR request not found")
        if row.user_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete another employee's HR request")
        await self.db.delete(row)
        self.db.add(
            AuditLog(
                user_id=current_user.id,
                action="EMPLOYEE_HR_REQUEST_DELETED",
                entity_type="employee_hr_request",
                entity_id=str(request_id),
                log_metadata={"request_type": row.request_type},
            )
        )
        await self.db.commit()


class ClinicalQualityService:
    """Service layer for Clinical Quality Audits, CAPA Items, and Quality Indicators."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_audits(
        self,
        *,
        actor: User | None = None,
        search: str | None = None,
        status_filter: str | None = None,
        department: str | None = None,
        category: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[QualityAuditOut], PaginationEnvelopeMeta]:
        stmt = select(ClinicalQualityAudit)
        if actor is not None:
            is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
            if not is_global:
                if actor_hid is not None:
                    stmt = stmt.where(ClinicalQualityAudit.hospital_id == actor_hid)
                else:
                    stmt = stmt.where(ClinicalQualityAudit.hospital_id.is_(None))
        if search:
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    ClinicalQualityAudit.title.ilike(term),
                    ClinicalQualityAudit.findings_summary.ilike(term),
                    ClinicalQualityAudit.department.ilike(term),
                )
            )
        if status_filter:
            stmt = stmt.where(ClinicalQualityAudit.status == status_filter.strip().upper())
        if department:
            stmt = stmt.where(ClinicalQualityAudit.department.ilike(f"%{department.strip()}%"))
        if category:
            stmt = stmt.where(ClinicalQualityAudit.category.ilike(f"%{category.strip()}%"))

        total = (await self.db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (
            await self.db.execute(
                stmt.order_by(ClinicalQualityAudit.created_at.desc()).offset((page - 1) * limit).limit(limit)
            )
        ).scalars().all()
        return [QualityAuditOut.model_validate(r) for r in rows], PaginationEnvelopeMeta(page=page, limit=limit, total=total)

    async def get_audit(self, audit_id: uuid.UUID, actor: User | None = None) -> QualityAuditOut:
        row = await self.db.get(ClinicalQualityAudit, audit_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quality audit not found")
        if actor is not None:
            is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
            _enforce_hospital_record_access(is_global, actor_hid, row.hospital_id, resource_label="quality audit")
        return QualityAuditOut.model_validate(row)

    async def create_audit(self, actor: User, payload: QualityAuditCreate) -> QualityAuditOut:
        is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
        target_hid = payload.hospital_id
        if not is_global:
            if actor_hid is not None:
                if target_hid is not None and target_hid != actor_hid:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Cannot create quality audit for a different hospital",
                    )
                target_hid = actor_hid
            elif target_hid is not None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Unassigned quality officer cannot create hospital-scoped quality audits",
                )
        row = ClinicalQualityAudit(
            hospital_id=target_hid,
            title=payload.title.strip(),
            category=payload.category.strip(),
            department=payload.department.strip(),
            auditor_user_id=actor.id,
            auditor_name=(payload.auditor_name or actor.full_name).strip(),
            audit_date=payload.audit_date.strip(),
            status=payload.status,
            findings_summary=payload.findings_summary.strip(),
            corrective_action_required=payload.corrective_action_required,
        )
        self.db.add(row)
        await self.db.flush()
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="QUALITY_AUDIT_CREATED",
                entity_type="clinical_quality_audit",
                entity_id=str(row.id),
                log_metadata={"department": row.department, "category": row.category},
            )
        )
        await self.db.commit()
        await self.db.refresh(row)
        return QualityAuditOut.model_validate(row)

    async def update_audit(self, actor: User, audit_id: uuid.UUID, payload: QualityAuditUpdate) -> QualityAuditOut:
        row = await self.db.get(ClinicalQualityAudit, audit_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quality audit not found")
        is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
        _enforce_hospital_record_access(is_global, actor_hid, row.hospital_id, resource_label="quality audit")
        updates = payload.model_dump(exclude_unset=True)
        for k, v in updates.items():
            setattr(row, k, v.strip() if isinstance(v, str) else v)
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="QUALITY_AUDIT_UPDATED",
                entity_type="clinical_quality_audit",
                entity_id=str(row.id),
                log_metadata={"updated_fields": list(updates.keys())},
            )
        )
        await self.db.commit()
        await self.db.refresh(row)
        return QualityAuditOut.model_validate(row)

    async def delete_audit(self, actor: User, audit_id: uuid.UUID) -> None:
        row = await self.db.get(ClinicalQualityAudit, audit_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quality audit not found")
        is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
        _enforce_hospital_record_access(is_global, actor_hid, row.hospital_id, resource_label="quality audit")
        title = row.title
        await self.db.delete(row)
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="QUALITY_AUDIT_DELETED",
                entity_type="clinical_quality_audit",
                entity_id=str(audit_id),
                log_metadata={"title": title},
            )
        )
        await self.db.commit()

    async def list_capa(
        self,
        *,
        actor: User | None = None,
        search: str | None = None,
        status_filter: str | None = None,
        priority: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[QualityCapaOut], PaginationEnvelopeMeta]:
        stmt = select(QualityCorrectiveAction)
        if actor is not None:
            is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
            if not is_global:
                if actor_hid is not None:
                    stmt = stmt.where(QualityCorrectiveAction.hospital_id == actor_hid)
                else:
                    stmt = stmt.where(
                        QualityCorrectiveAction.hospital_id.is_(None),
                        QualityCorrectiveAction.created_by_user_id == actor.id,
                    )
        if search:
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(QualityCorrectiveAction.title.ilike(term), QualityCorrectiveAction.owner_name.ilike(term))
            )
        if status_filter:
            stmt = stmt.where(QualityCorrectiveAction.status == status_filter.strip().upper())
        if priority:
            stmt = stmt.where(QualityCorrectiveAction.priority == priority.strip().upper())

        total = (await self.db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (
            await self.db.execute(
                stmt.order_by(QualityCorrectiveAction.created_at.desc()).offset((page - 1) * limit).limit(limit)
            )
        ).scalars().all()
        return [QualityCapaOut.model_validate(r) for r in rows], PaginationEnvelopeMeta(page=page, limit=limit, total=total)

    async def create_capa(self, actor: User, payload: QualityCapaCreate) -> QualityCapaOut:
        is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
        target_hid = payload.hospital_id
        if payload.audit_id is not None:
            linked_audit = await self.db.get(ClinicalQualityAudit, payload.audit_id)
            if linked_audit is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked quality audit not found")
            _enforce_hospital_record_access(
                is_global,
                actor_hid,
                linked_audit.hospital_id,
                resource_label="quality audit",
                actor_user_id=actor.id,
                record_creator_id=linked_audit.auditor_user_id,
            )
            target_hid = target_hid or linked_audit.hospital_id
        if not is_global:
            if actor_hid is not None:
                if target_hid is not None and target_hid != actor_hid:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Cannot create CAPA for a different hospital",
                    )
                target_hid = actor_hid
            elif target_hid is not None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Unassigned quality officer cannot create hospital-scoped CAPA records",
                )

        row = QualityCorrectiveAction(
            hospital_id=target_hid,
            audit_id=payload.audit_id,
            title=payload.title.strip(),
            owner_name=payload.owner_name.strip(),
            due_date=payload.due_date.strip(),
            priority=payload.priority,
            status=payload.status,
            closure_notes=payload.closure_notes.strip() if payload.closure_notes else None,
            created_by_user_id=actor.id,
        )
        self.db.add(row)
        await self.db.flush()
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="QUALITY_CAPA_CREATED",
                entity_type="quality_corrective_action",
                entity_id=str(row.id),
                log_metadata={"priority": row.priority, "hospital_id": str(target_hid) if target_hid else None},
            )
        )
        await self.db.commit()
        await self.db.refresh(row)
        return QualityCapaOut.model_validate(row)

    async def update_capa(self, actor: User, action_id: uuid.UUID, payload: QualityCapaUpdate) -> QualityCapaOut:
        row = await self.db.get(QualityCorrectiveAction, action_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CAPA item not found")
        is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
        _enforce_hospital_record_access(
            is_global,
            actor_hid,
            row.hospital_id,
            resource_label="CAPA item",
            actor_user_id=actor.id,
            record_creator_id=row.created_by_user_id,
        )
        updates = payload.model_dump(exclude_unset=True)
        for k, v in updates.items():
            setattr(row, k, v.strip() if isinstance(v, str) else v)
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="QUALITY_CAPA_UPDATED",
                entity_type="quality_corrective_action",
                entity_id=str(row.id),
                log_metadata={"updated_fields": list(updates.keys())},
            )
        )
        await self.db.commit()
        await self.db.refresh(row)
        return QualityCapaOut.model_validate(row)

    async def delete_capa(self, actor: User, action_id: uuid.UUID) -> None:
        row = await self.db.get(QualityCorrectiveAction, action_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CAPA item not found")
        is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
        _enforce_hospital_record_access(
            is_global,
            actor_hid,
            row.hospital_id,
            resource_label="CAPA item",
            actor_user_id=actor.id,
            record_creator_id=row.created_by_user_id,
        )
        await self.db.delete(row)
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="QUALITY_CAPA_DELETED",
                entity_type="quality_corrective_action",
                entity_id=str(action_id),
                log_metadata={"title": row.title},
            )
        )
        await self.db.commit()

    async def list_indicators(
        self,
        *,
        actor: User | None = None,
        search: str | None = None,
        category: str | None = None,
        status_filter: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[QualityIndicatorOut], PaginationEnvelopeMeta]:
        stmt = select(QualityIndicatorRecord)
        if actor is not None:
            is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
            if not is_global:
                if actor_hid is not None:
                    stmt = stmt.where(QualityIndicatorRecord.hospital_id == actor_hid)
                else:
                    stmt = stmt.where(
                        QualityIndicatorRecord.hospital_id.is_(None),
                        QualityIndicatorRecord.created_by_user_id == actor.id,
                    )
        if search:
            term = f"%{search.strip()}%"
            stmt = stmt.where(or_(QualityIndicatorRecord.name.ilike(term), QualityIndicatorRecord.notes.ilike(term)))
        if category:
            stmt = stmt.where(QualityIndicatorRecord.category.ilike(f"%{category.strip()}%"))
        if status_filter:
            stmt = stmt.where(QualityIndicatorRecord.status == status_filter.strip().upper())

        total = (await self.db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (
            await self.db.execute(
                stmt.order_by(QualityIndicatorRecord.created_at.desc()).offset((page - 1) * limit).limit(limit)
            )
        ).scalars().all()
        return [QualityIndicatorOut.model_validate(r) for r in rows], PaginationEnvelopeMeta(page=page, limit=limit, total=total)

    async def create_indicator(self, actor: User, payload: QualityIndicatorCreate) -> QualityIndicatorOut:
        is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
        target_hid = payload.hospital_id
        if not is_global:
            if actor_hid is not None:
                if target_hid is not None and target_hid != actor_hid:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Cannot create quality indicator for a different hospital",
                    )
                target_hid = actor_hid
            elif target_hid is not None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Unassigned quality officer cannot create hospital-scoped indicators",
                )
        row = QualityIndicatorRecord(
            hospital_id=target_hid,
            name=payload.name.strip(),
            category=payload.category.strip(),
            current_value=payload.current_value.strip() if payload.current_value else None,
            benchmark_target=payload.benchmark_target.strip(),
            status=payload.status,
            is_measured=payload.is_measured,
            notes=payload.notes.strip() if payload.notes else None,
            created_by_user_id=actor.id,
        )
        self.db.add(row)
        await self.db.flush()
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="QUALITY_INDICATOR_CREATED",
                entity_type="quality_indicator",
                entity_id=str(row.id),
                log_metadata={"category": row.category, "hospital_id": str(target_hid) if target_hid else None},
            )
        )
        await self.db.commit()
        await self.db.refresh(row)
        return QualityIndicatorOut.model_validate(row)

    async def update_indicator(
        self, actor: User, indicator_id: uuid.UUID, payload: QualityIndicatorUpdate
    ) -> QualityIndicatorOut:
        row = await self.db.get(QualityIndicatorRecord, indicator_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quality indicator not found")
        is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
        _enforce_hospital_record_access(
            is_global,
            actor_hid,
            row.hospital_id,
            resource_label="quality indicator",
            actor_user_id=actor.id,
            record_creator_id=row.created_by_user_id,
        )
        updates = payload.model_dump(exclude_unset=True)
        for k, v in updates.items():
            setattr(row, k, v.strip() if isinstance(v, str) else v)
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="QUALITY_INDICATOR_UPDATED",
                entity_type="quality_indicator",
                entity_id=str(row.id),
                log_metadata={"updated_fields": list(updates.keys())},
            )
        )
        await self.db.commit()
        await self.db.refresh(row)
        return QualityIndicatorOut.model_validate(row)

    async def delete_indicator(self, actor: User, indicator_id: uuid.UUID) -> None:
        row = await self.db.get(QualityIndicatorRecord, indicator_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quality indicator not found")
        is_global, actor_hid = await resolve_actor_hospital_scope(self.db, actor)
        _enforce_hospital_record_access(
            is_global,
            actor_hid,
            row.hospital_id,
            resource_label="quality indicator",
            actor_user_id=actor.id,
            record_creator_id=row.created_by_user_id,
        )
        await self.db.delete(row)
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="QUALITY_INDICATOR_DELETED",
                entity_type="quality_indicator",
                entity_id=str(indicator_id),
                log_metadata={"name": row.name},
            )
        )
        await self.db.commit()


class AdminUserGovernanceService:
    """Super Admin IAM User Management Service (SYSTEM_ADMIN only)."""

    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def _to_out(
        user: User,
        *,
        hospital_id: uuid.UUID | None = None,
        insurance_provider_id: uuid.UUID | None = None,
        pharmacy_id: uuid.UUID | None = None,
    ) -> AdminUserOut:
        return AdminUserOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            role=user.role.value if hasattr(user.role, "value") else str(user.role),
            is_active=user.is_active,
            email_verified=user.email_verified,
            failed_logins=user.failed_logins,
            locked_until=user.locked_until,
            hospital_id=hospital_id,
            insurance_provider_id=insurance_provider_id,
            pharmacy_id=pharmacy_id,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )

    async def _to_out_enriched(self, user: User) -> AdminUserOut:
        hosp_id = await self.db.scalar(
            select(Hospital.id).where(Hospital.admin_user_id == user.id).limit(1)
        )
        if not hosp_id:
            hosp_id = await self.db.scalar(
                select(HrStaffMember.hospital_id)
                .where(HrStaffMember.user_id == user.id, HrStaffMember.hospital_id.is_not(None))
                .limit(1)
            )
        prov_id = await self.db.scalar(
            select(InsuranceProvider.id).where(InsuranceProvider.owner_user_id == user.id).limit(1)
        )
        pharm_id = await self.db.scalar(
            select(Pharmacy.id).where(func.lower(Pharmacy.email) == user.email.lower()).limit(1)
        )
        return self._to_out(
            user,
            hospital_id=hosp_id,
            insurance_provider_id=prov_id,
            pharmacy_id=pharm_id,
        )

    async def _apply_facility_or_provider_binding(
        self,
        actor: User,
        target: User,
        *,
        hospital_id: uuid.UUID | None = None,
        insurance_provider_id: uuid.UUID | None = None,
        pharmacy_id: uuid.UUID | None = None,
        department: str | None = None,
        role_title: str | None = None,
        license_number: str | None = None,
    ) -> tuple[uuid.UUID | None, uuid.UUID | None, uuid.UUID | None]:
        """Bind a facility-scoped or provider-scoped role cleanly to its facility/provider."""
        role = target.role
        hospital_roles = {
            Role.HOSPITAL_ADMIN,
            Role.NURSE,
            Role.PARAMEDIC,
            Role.RADIOLOGIST,
            Role.HR_ADMIN,
            Role.QUALITY_ADMIN,
            Role.DOCTOR,
        }

        if insurance_provider_id is not None and role != Role.INSURANCE_AGENT:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Only INSURANCE_AGENT accounts can own an insurance provider",
            )
        if pharmacy_id is not None and role != Role.PHARMACY_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Only PHARMACY_ADMIN accounts can be bound to a pharmacy facility",
            )
        if hospital_id is not None and role not in hospital_roles:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Role '{role.value}' cannot be bound to a hospital facility",
            )

        if hospital_id is not None:
            hosp = await self.db.get(Hospital, hospital_id)
            if hosp is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital facility not found")
            if role == Role.HOSPITAL_ADMIN:
                if hosp.admin_user_id is not None and hosp.admin_user_id != target.id:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Target hospital is already owned by another Hospital Admin",
                    )
                hosp.admin_user_id = target.id
            else:
                staff = await self.db.scalar(select(HrStaffMember).where(HrStaffMember.user_id == target.id))
                if staff:
                    staff.hospital_id = hosp.id
                    if department:
                        staff.department = department.strip()
                    if role_title:
                        staff.role_title = role_title.strip()
                    if license_number:
                        staff.license_number = license_number.strip()
                else:
                    emp_code = f"STAFF-{role.value[:4]}-{secrets.token_hex(3).upper()}"
                    self.db.add(
                        HrStaffMember(
                            user_id=target.id,
                            hospital_id=hosp.id,
                            employee_code=emp_code,
                            full_name=target.full_name,
                            email=target.email,
                            phone=target.phone,
                            role_title=(role_title or role.value.replace("_", " ").title()).strip(),
                            department=(department or "Clinical Operations").strip(),
                            employment_status="ACTIVE",
                            license_number=license_number.strip() if license_number else None,
                            verification_status="VERIFIED" if target.email_verified else "PENDING",
                        )
                    )
                if role == Role.DOCTOR:
                    doc_profile = await self.db.scalar(
                        select(DoctorProfile).where(DoctorProfile.user_id == target.id)
                    )
                    if doc_profile is not None:
                        doc_profile.hospital_id = hosp.id

        if insurance_provider_id is not None:
            provider = await self.db.get(InsuranceProvider, insurance_provider_id)
            if provider is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Insurance provider not found",
                )
            if provider.owner_user_id is not None and provider.owner_user_id != target.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Target insurance provider is already owned by another agent",
                )
            existing_owned = await self.db.scalar(
                select(InsuranceProvider).where(
                    InsuranceProvider.owner_user_id == target.id,
                    InsuranceProvider.id != provider.id,
                )
            )
            if existing_owned:
                existing_owned.owner_user_id = None
            provider.owner_user_id = target.id
            if provider.verification_status == "PENDING":
                provider.verification_status = "VERIFIED"

        if pharmacy_id is not None:
            pharmacy = await self.db.get(Pharmacy, pharmacy_id)
            if pharmacy is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pharmacy not found")
            if pharmacy.email and pharmacy.email.lower() != target.email.lower():
                other_owner = await self.db.scalar(
                    select(User.id).where(
                        func.lower(User.email) == pharmacy.email.lower(),
                        User.id != target.id,
                        User.deleted_at.is_(None),
                    )
                )
                if other_owner:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Target pharmacy is already assigned to another Pharmacy Admin",
                    )
            pharmacy.email = target.email
            self.db.add(
                AuditLog(
                    user_id=actor.id,
                    action="PHARMACY_OWNER_ASSIGNED",
                    entity_type="pharmacy",
                    entity_id=str(pharmacy.id),
                    log_metadata={"owner_user_id": str(target.id)},
                )
            )

        return hospital_id, insurance_provider_id, pharmacy_id

    async def list_users(
        self,
        *,
        search: str | None = None,
        role_filter: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[AdminUserOut], PaginationEnvelopeMeta]:
        stmt = select(User).where(User.deleted_at.is_(None))
        if search:
            term = f"%{search.strip()}%"
            stmt = stmt.where(or_(User.email.ilike(term), User.full_name.ilike(term)))
        if role_filter:
            stmt = stmt.where(User.role == role_filter.strip().upper())
        if is_active is not None:
            stmt = stmt.where(User.is_active == is_active)

        total = (await self.db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (
            await self.db.execute(
                stmt.order_by(User.created_at.desc()).offset((page - 1) * limit).limit(limit)
            )
        ).scalars().all()
        enriched = [await self._to_out_enriched(u) for u in rows]
        return enriched, PaginationEnvelopeMeta(page=page, limit=limit, total=total)

    async def create_user(self, actor: User, payload: AdminUserCreate) -> AdminUserOut:
        normalized_email = payload.email.strip().lower()
        existing = await self.db.scalar(select(User).where(User.email == normalized_email))
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists",
            )
        user = User(
            email=normalized_email,
            hashed_password=hash_password(payload.password),
            full_name=payload.full_name.strip(),
            phone=payload.phone.strip() if payload.phone else None,
            role=payload.role,
            is_active=payload.is_active,
            email_verified=payload.email_verified,
        )
        self.db.add(user)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Database schema rejected primary role '{payload.role.value}'. "
                    "Migration 0018_expand_users_role_check is required before persisting expanded primary roles."
                ),
            ) from exc

        await self._apply_facility_or_provider_binding(
            actor,
            user,
            hospital_id=payload.hospital_id,
            insurance_provider_id=payload.insurance_provider_id,
            pharmacy_id=payload.pharmacy_id,
            department=payload.department,
            role_title=payload.role_title,
            license_number=payload.license_number,
        )

        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="ADMIN_USER_CREATED",
                entity_type="user",
                entity_id=str(user.id),
                log_metadata={
                    "assigned_role": payload.role.value,
                    "is_active": payload.is_active,
                    "hospital_id": str(payload.hospital_id) if payload.hospital_id else None,
                    "insurance_provider_id": str(payload.insurance_provider_id) if payload.insurance_provider_id else None,
                    "pharmacy_id": str(payload.pharmacy_id) if payload.pharmacy_id else None,
                },
            )
        )
        await self.db.commit()
        await self.db.refresh(user)
        return await self._to_out_enriched(user)

    async def update_user(self, actor: User, target_user_id: uuid.UUID, payload: AdminUserUpdate) -> AdminUserOut:
        target = await self.db.get(User, target_user_id)
        if target is None or target.deleted_at is not None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User account not found")
        if target.id == actor.id and (payload.is_active is False or (payload.role and payload.role != Role.SYSTEM_ADMIN)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot deactivate or demote your own administrator session",
            )
        prev_active = target.is_active
        prev_role = target.role
        updates = payload.model_dump(exclude_unset=True)
        reset_lockout = updates.pop("reset_lockout", False)
        hospital_id = updates.pop("hospital_id", None)
        insurance_provider_id = updates.pop("insurance_provider_id", None)
        pharmacy_id = updates.pop("pharmacy_id", None)
        if reset_lockout:
            target.failed_logins = 0
            target.locked_until = None
        for k, v in updates.items():
            if isinstance(v, str) and not hasattr(v, "value"):
                v = v.strip()
            setattr(target, k, v)

        # Immediately revoke active refresh tokens when user is deactivated or role changes
        if (prev_active and not target.is_active) or (target.role != prev_role):
            await self.db.execute(
                update(RefreshToken)
                .where(RefreshToken.user_id == target.id, RefreshToken.revoked.is_(False))
                .values(revoked=True)
            )

        if any(x is not None for x in (hospital_id, insurance_provider_id, pharmacy_id)):
            await self._apply_facility_or_provider_binding(
                actor,
                target,
                hospital_id=hospital_id,
                insurance_provider_id=insurance_provider_id,
                pharmacy_id=pharmacy_id,
            )

        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="ADMIN_USER_UPDATED",
                entity_type="user",
                entity_id=str(target.id),
                log_metadata={"updated_fields": list(updates.keys()), "reset_lockout": bool(reset_lockout)},
            )
        )
        attempted_role_value = target.role.value if hasattr(target.role, "value") else str(target.role)
        try:
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Database schema rejected updated role '{attempted_role_value}'. "
                    "Migration 0018_expand_users_role_check is required before persisting expanded primary roles."
                ),
            ) from exc
        await self.db.refresh(target)
        return await self._to_out_enriched(target)

    async def assign_facility_ownership(
        self, actor: User, target_user_id: uuid.UUID, payload: FacilityAssignmentRequest
    ) -> AdminUserOut:
        """Bind an existing user to a Hospital, InsuranceProvider, or Pharmacy with ownership checks."""
        target = await self.db.get(User, target_user_id)
        if target is None or target.deleted_at is not None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User account not found")

        await self._apply_facility_or_provider_binding(
            actor,
            target,
            hospital_id=payload.hospital_id,
            insurance_provider_id=payload.insurance_provider_id,
            pharmacy_id=payload.pharmacy_id,
            department=payload.department,
            role_title=payload.role_title,
            license_number=payload.license_number,
        )
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="FACILITY_OWNERSHIP_ASSIGNED",
                entity_type="user",
                entity_id=str(target.id),
                log_metadata={
                    "role": target.role.value,
                    "hospital_id": str(payload.hospital_id) if payload.hospital_id else None,
                    "insurance_provider_id": str(payload.insurance_provider_id) if payload.insurance_provider_id else None,
                    "pharmacy_id": str(payload.pharmacy_id) if payload.pharmacy_id else None,
                },
            )
        )
        await self.db.commit()
        await self.db.refresh(target)
        return await self._to_out_enriched(target)

    async def delete_user(self, actor: User, target_user_id: uuid.UUID) -> None:
        target = await self.db.get(User, target_user_id)
        if target is None or target.deleted_at is not None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User account not found")
        if target.id == actor.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot delete your own administrator account",
            )
        target.is_active = False
        target.deleted_at = _now_utc()
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == target.id, RefreshToken.revoked.is_(False))
            .values(revoked=True)
        )
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action="ADMIN_USER_DELETED",
                entity_type="user",
                entity_id=str(target.id),
                log_metadata={"soft_deleted": True},
            )
        )
        await self.db.commit()
