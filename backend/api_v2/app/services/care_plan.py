"""MediNexus AI API v2 - Multidisciplinary Clinical Care Plan Service."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import HealthTimelineEvent, TimelineEventType
from app.models.core_clinical import CarePlanItem, ClinicalCarePlan
from app.models.doctor import DoctorProfile
from app.models.inpatient import InpatientAdmission
from app.models.user import Role, User
from app.schemas.care_plan import (
    CarePlanCloseIn,
    CarePlanCreate,
    CarePlanItemCreate,
    CarePlanItemOut,
    CarePlanItemStatus,
    CarePlanItemUpdate,
    CarePlanOut,
    CarePlanStatus,
    CarePlanUpdate,
)
from app.services.clinical_access import ClinicalAccessHelper, utcnow_naive

CLOSED_CARE_PLAN_STATUSES = frozenset(
    {
        CarePlanStatus.CLOSED.value,
        CarePlanStatus.COMPLETED.value,
        CarePlanStatus.CANCELLED.value,
    }
)


class CarePlanService:
    """Service orchestrating multidisciplinary patient care plans, goals, and outcomes."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.access = ClinicalAccessHelper(db)

    async def _get_authorized_plan(
        self, actor: User, plan_id: uuid.UUID, *, for_write: bool = False
    ) -> ClinicalCarePlan:
        plan = await self.db.get(ClinicalCarePlan, plan_id)
        if not plan:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Care plan not found",
            )
        role = actor.effective_role
        if role == Role.PATIENT:
            if for_write:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Patients have read-only access to clinical care plans",
                )
            await self.access.enforce_patient_clinical_access(actor, plan.patient_id)
            return plan

        # Check explicit multidisciplinary team inclusion on same hospital or standard access
        team_ids = set(plan.care_team_user_ids or [])
        if str(actor.id) in team_ids:
            await self.access.enforce_facility_scope(
                actor, plan.hospital_id, resource_label="clinical care plan"
            )
            return plan

        await self.access.enforce_patient_clinical_access(
            actor, plan.patient_id, hospital_id=plan.hospital_id
        )
        return plan

    async def create_care_plan(self, actor: User, payload: CarePlanCreate) -> CarePlanOut:
        role = actor.effective_role
        if role not in (Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized doctors or hospital/system administrators can initiate care plans",
            )

        hospital_id = payload.hospital_id
        if payload.admission_id:
            adm = await self.db.get(InpatientAdmission, payload.admission_id)
            if not adm or adm.patient_id != payload.patient_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Admission not found for target patient",
                )
            hospital_id = hospital_id or adm.hospital_id

        patient = await self.access.enforce_patient_clinical_access(
            actor, payload.patient_id, hospital_id=hospital_id
        )

        lead_doctor_id: uuid.UUID | None = None
        if role == Role.DOCTOR:
            doc = await self.access.get_verified_doctor_or_403(actor.id)
            lead_doctor_id = doc.id
            hospital_id = hospital_id or doc.hospital_id

        await self.access.enforce_facility_scope(
            actor, hospital_id, resource_label="clinical care plan"
        )

        if payload.review_date and payload.review_date < payload.start_date:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Review date cannot precede care plan start date",
            )

        team_strs = list(
            dict.fromkeys([str(actor.id), *(str(u) for u in payload.care_team_user_ids)])
        )
        plan = ClinicalCarePlan(
            id=uuid.uuid4(),
            patient_id=patient.id,
            hospital_id=hospital_id,
            lead_doctor_id=lead_doctor_id,
            admission_id=payload.admission_id,
            title=payload.title.strip(),
            clinical_summary=payload.clinical_summary,
            primary_diagnosis_code=(
                payload.primary_diagnosis_code.strip().upper()
                if payload.primary_diagnosis_code
                else None
            ),
            status=CarePlanStatus.ACTIVE.value,
            priority=payload.priority.strip().upper(),
            start_date=payload.start_date,
            review_date=payload.review_date,
            care_team_user_ids=team_strs,
            created_by_user_id=actor.id,
            version=1,
        )
        self.db.add(plan)
        await self.db.flush()

        for item_in in payload.items:
            item = CarePlanItem(
                id=uuid.uuid4(),
                care_plan_id=plan.id,
                item_type=item_in.item_type.value,
                title=item_in.title.strip(),
                description=item_in.description,
                responsible_user_id=item_in.responsible_user_id,
                responsible_role=(
                    item_in.responsible_role.strip().upper()
                    if item_in.responsible_role
                    else None
                ),
                target_date=item_in.target_date,
                status=CarePlanItemStatus.PLANNED.value,
            )
            self.db.add(item)

        self.db.add(
            HealthTimelineEvent(
                id=uuid.uuid4(),
                patient_id=patient.id,
                event_type=TimelineEventType.MEDICAL_RECORD.value,
                event_date=utcnow_naive(),
                title=f"Care Plan Started: {plan.title}",
                description=plan.clinical_summary or "Multidisciplinary care plan initiated.",
                source_table="clinical_care_plans",
                source_id=str(plan.id),
                doctor_id=lead_doctor_id,
            )
        )
        await self.access.log_audit(
            actor.id,
            "CARE_PLAN_CREATED",
            "clinical_care_plan",
            str(plan.id),
            {"patient_id": str(patient.id), "item_count": len(payload.items)},
        )
        await self.db.commit()
        await self.db.refresh(plan)
        return CarePlanOut.model_validate(plan)

    async def list_care_plans(
        self,
        actor: User,
        *,
        patient_id: uuid.UUID | None = None,
        status_filter: str | None = None,
        limit: int = 50,
    ) -> list[CarePlanOut]:
        role = actor.effective_role
        stmt = select(ClinicalCarePlan)

        if patient_id is not None:
            await self.access.enforce_patient_clinical_access(actor, patient_id)
            stmt = stmt.where(ClinicalCarePlan.patient_id == patient_id)
        elif role == Role.PATIENT:
            pat = await self.access.get_patient_by_user_or_404(actor.id)
            stmt = stmt.where(ClinicalCarePlan.patient_id == pat.id)
        elif role == Role.HOSPITAL_ADMIN:
            hids = await self.access.get_owned_hospital_ids(actor)
            if not hids:
                return []
            stmt = stmt.where(ClinicalCarePlan.hospital_id.in_(hids))
        elif role == Role.NURSE:
            hids = await self.access.get_staff_hospital_ids(actor)
            if not hids:
                return []
            stmt = stmt.where(ClinicalCarePlan.hospital_id.in_(hids))
        elif role == Role.DOCTOR:
            doc = await self.access.get_verified_doctor_or_403(actor.id)
            if doc.hospital_id:
                stmt = stmt.where(
                    (ClinicalCarePlan.lead_doctor_id == doc.id)
                    | (ClinicalCarePlan.hospital_id == doc.hospital_id)
                )
            else:
                stmt = stmt.where(ClinicalCarePlan.lead_doctor_id == doc.id)
        elif role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions to view care plans",
            )

        if status_filter:
            stmt = stmt.where(ClinicalCarePlan.status == status_filter.strip().upper())

        rows = (
            await self.db.execute(
                stmt.order_by(desc(ClinicalCarePlan.updated_at)).limit(limit)
            )
        ).scalars().all()
        return [CarePlanOut.model_validate(r) for r in rows]

    async def get_care_plan(self, actor: User, plan_id: uuid.UUID) -> CarePlanOut:
        plan = await self._get_authorized_plan(actor, plan_id, for_write=False)
        return CarePlanOut.model_validate(plan)

    async def update_care_plan(
        self, actor: User, plan_id: uuid.UUID, payload: CarePlanUpdate
    ) -> CarePlanOut:
        role = actor.effective_role
        if role not in (
            Role.DOCTOR,
            Role.NURSE,
            Role.HOSPITAL_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role to update care plan",
            )

        stmt = (
            select(ClinicalCarePlan)
            .where(ClinicalCarePlan.id == plan_id)
            .with_for_update()
        )
        plan = (await self.db.execute(stmt)).scalar_one_or_none()
        if not plan:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Care plan not found"
            )
        await self._get_authorized_plan(actor, plan_id, for_write=True)

        if plan.status in CLOSED_CARE_PLAN_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot modify care plan in terminal status '{plan.status}'",
            )
        if payload.expected_version is not None and plan.version != payload.expected_version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Care plan version conflict: reload latest version before saving",
            )

        fields = payload.model_fields_set
        if "status" in fields and payload.status is not None:
            if payload.status.value in CLOSED_CARE_PLAN_STATUSES:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Use the dedicated /close endpoint with outcome_summary to finalize a care plan",
                )
            plan.status = payload.status.value

        if "title" in fields and payload.title is not None:
            plan.title = payload.title.strip()
        if "clinical_summary" in fields:
            plan.clinical_summary = payload.clinical_summary
        if "primary_diagnosis_code" in fields:
            plan.primary_diagnosis_code = (
                payload.primary_diagnosis_code.strip().upper()
                if payload.primary_diagnosis_code
                else None
            )
        if "priority" in fields and payload.priority is not None:
            plan.priority = payload.priority.strip().upper()
        if "review_date" in fields:
            if payload.review_date and payload.review_date < plan.start_date:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Review date cannot precede care plan start date",
                )
            plan.review_date = payload.review_date
        if "outcome_summary" in fields:
            plan.outcome_summary = payload.outcome_summary
        if "care_team_user_ids" in fields and payload.care_team_user_ids is not None:
            plan.care_team_user_ids = list(
                dict.fromkeys([str(u) for u in payload.care_team_user_ids])
            )

        plan.version += 1
        await self.access.log_audit(
            actor.id,
            "CARE_PLAN_UPDATED",
            "clinical_care_plan",
            str(plan.id),
            {"updated_fields": sorted(fields), "version": plan.version},
        )
        await self.db.commit()
        await self.db.refresh(plan)
        return CarePlanOut.model_validate(plan)

    async def add_item(
        self, actor: User, plan_id: uuid.UUID, payload: CarePlanItemCreate
    ) -> CarePlanItemOut:
        role = actor.effective_role
        if role not in (
            Role.DOCTOR,
            Role.NURSE,
            Role.HOSPITAL_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role to add care plan items",
            )
        plan = await self._get_authorized_plan(actor, plan_id, for_write=True)
        if plan.status in CLOSED_CARE_PLAN_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot add items to a care plan in status '{plan.status}'",
            )

        item = CarePlanItem(
            id=uuid.uuid4(),
            care_plan_id=plan.id,
            item_type=payload.item_type.value,
            title=payload.title.strip(),
            description=payload.description,
            responsible_user_id=payload.responsible_user_id,
            responsible_role=(
                payload.responsible_role.strip().upper()
                if payload.responsible_role
                else None
            ),
            target_date=payload.target_date,
            status=CarePlanItemStatus.PLANNED.value,
        )
        self.db.add(item)
        plan.version += 1
        await self.access.log_audit(
            actor.id,
            "CARE_PLAN_ITEM_ADDED",
            "care_plan_item",
            str(item.id),
            {"care_plan_id": str(plan.id), "item_type": item.item_type},
        )
        await self.db.commit()
        await self.db.refresh(item)
        return CarePlanItemOut.model_validate(item)

    async def update_item(
        self,
        actor: User,
        plan_id: uuid.UUID,
        item_id: uuid.UUID,
        payload: CarePlanItemUpdate,
    ) -> CarePlanItemOut:
        role = actor.effective_role
        if role not in (
            Role.DOCTOR,
            Role.NURSE,
            Role.HOSPITAL_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role to update care plan items",
            )
        plan = await self._get_authorized_plan(actor, plan_id, for_write=True)
        if plan.status in CLOSED_CARE_PLAN_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot update items of a care plan in status '{plan.status}'",
            )
        item = await self.db.get(CarePlanItem, item_id)
        if not item or item.care_plan_id != plan.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Care plan item not found",
            )

        fields = payload.model_fields_set
        if "title" in fields and payload.title is not None:
            item.title = payload.title.strip()
        if "description" in fields:
            item.description = payload.description
        if "responsible_user_id" in fields:
            item.responsible_user_id = payload.responsible_user_id
        if "responsible_role" in fields:
            item.responsible_role = (
                payload.responsible_role.strip().upper()
                if payload.responsible_role
                else None
            )
        if "target_date" in fields:
            item.target_date = payload.target_date
        if "outcome_notes" in fields:
            item.outcome_notes = payload.outcome_notes
        if "status" in fields and payload.status is not None:
            item.status = payload.status.value
            if payload.status in (
                CarePlanItemStatus.ACHIEVED,
                CarePlanItemStatus.MET,
                CarePlanItemStatus.DISCONTINUED,
            ):
                item.completed_at = utcnow_naive()
                item.completed_by_user_id = actor.id

        plan.version += 1
        await self.access.log_audit(
            actor.id,
            "CARE_PLAN_ITEM_UPDATED",
            "care_plan_item",
            str(item.id),
            {"care_plan_id": str(plan.id), "status": item.status},
        )
        await self.db.commit()
        await self.db.refresh(item)
        return CarePlanItemOut.model_validate(item)

    async def close_care_plan(
        self, actor: User, plan_id: uuid.UUID, payload: CarePlanCloseIn
    ) -> CarePlanOut:
        role = actor.effective_role
        if role not in (Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized doctors or facility/system administrators can close a care plan",
            )
        if payload.final_status.value not in CLOSED_CARE_PLAN_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="final_status must be COMPLETED, CLOSED, or CANCELLED",
            )

        stmt = (
            select(ClinicalCarePlan)
            .where(ClinicalCarePlan.id == plan_id)
            .with_for_update()
        )
        plan = (await self.db.execute(stmt)).scalar_one_or_none()
        if not plan:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Care plan not found"
            )
        await self._get_authorized_plan(actor, plan_id, for_write=True)

        if plan.status in CLOSED_CARE_PLAN_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Care plan is already finalized in status '{plan.status}'",
            )

        now = utcnow_naive()
        plan.status = payload.final_status.value
        plan.outcome_summary = payload.outcome_summary.strip()
        plan.closed_at = now
        plan.closed_by_user_id = actor.id
        plan.version += 1

        await self.access.log_audit(
            actor.id,
            "CARE_PLAN_CLOSED",
            "clinical_care_plan",
            str(plan.id),
            {"final_status": plan.status},
        )
        await self.db.commit()
        await self.db.refresh(plan)
        return CarePlanOut.model_validate(plan)
