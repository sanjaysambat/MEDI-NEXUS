"""MediNexus AI API v2 - Phase 20 Insurance Denial Management & Disease Surveillance Service."""

from datetime import date, datetime, timezone
from decimal import Decimal
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.hospital import Hospital
from app.models.imaging import MedicalDocument
from app.models.insurance import (
    InsuranceClaim,
    InsurancePolicy,
    InsuranceProvider,
    InsuranceWorkflowEvent,
)
from app.models.user import Role, User
from app.models.workforce_ops import (
    DiseaseSurveillanceAggregate,
    InsuranceDenial,
    SurveillanceCaseDefinition,
)
from app.schemas.denial_surveillance import (
    CaseDefinitionCreateIn,
    CaseDefinitionOut,
    DenialAnalyticsOut,
    DenialAppealIn,
    DenialCreateIn,
    DenialResolveIn,
    DenialStatus,
    InsuranceDenialOut,
    SurveillanceAggregateOut,
    SurveillanceAggregateSubmitIn,
    SurveillanceSummaryExportOut,
)
from app.services.clinical_access import ClinicalAccessHelper


def _now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class InsuranceDenialService:
    """Service for classifying claim denials, managing appeals/resubmissions, and real analytics."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.access = ClinicalAccessHelper(db)

    async def _log_audit(
        self, actor: User, action: str, entity_id: str, details: dict | None = None
    ) -> None:
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action=action,
                entity_type="insurance_denials",
                entity_id=entity_id,
                log_metadata=details or {},
            )
        )

    async def _provider_for_agent(self, actor: User) -> InsuranceProvider | None:
        if actor.effective_role != Role.INSURANCE_AGENT:
            return None
        provider = await self.db.scalar(
            select(InsuranceProvider).where(InsuranceProvider.owner_user_id == actor.id).limit(1)
        )
        if not provider:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insurance agent account is not bound to an insurance provider",
            )
        return provider

    async def _enforce_denial_scope(
        self, actor: User, hospital_id: uuid.UUID | None, provider_id: uuid.UUID
    ) -> None:
        role = actor.effective_role
        if role == Role.SYSTEM_ADMIN:
            return
        if role == Role.INSURANCE_AGENT:
            provider = await self._provider_for_agent(actor)
            assert provider is not None
            if provider.id != provider_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-insurer denial access forbidden",
                )
            return
        if role == Role.HOSPITAL_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor)
            if not owned or hospital_id not in owned:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-hospital denial access forbidden",
                )
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions for insurance denial workflow",
        )

    async def list_denials(
        self, actor: User, *, status_filter: str | None = None
    ) -> list[InsuranceDenialOut]:
        role = actor.effective_role
        stmt = select(InsuranceDenial).order_by(desc(InsuranceDenial.created_at))
        if role == Role.INSURANCE_AGENT:
            provider = await self._provider_for_agent(actor)
            assert provider is not None
            stmt = stmt.where(InsuranceDenial.provider_id == provider.id)
        elif role == Role.HOSPITAL_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor)
            if not owned:
                return []
            stmt = stmt.where(InsuranceDenial.hospital_id.in_(owned))
        elif role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions to view insurance denials",
            )

        if status_filter:
            stmt = stmt.where(InsuranceDenial.status == status_filter)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [InsuranceDenialOut.model_validate(r) for r in rows]

    async def create_denial(self, actor: User, payload: DenialCreateIn) -> InsuranceDenialOut:
        claim = await self.db.get(InsuranceClaim, payload.claim_id)
        if not claim:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        policy = await self.db.get(InsurancePolicy, claim.policy_id)
        if not policy:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked insurance policy not found")

        role = actor.effective_role
        if role == Role.INSURANCE_AGENT:
            provider = await self._provider_for_agent(actor)
            assert provider is not None
            if provider.id != policy.provider_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot record denial for another insurer's claim",
                )
        elif role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only Insurance Agents or System Admins can issue claim denials",
            )

        denial = InsuranceDenial(
            claim_id=claim.id,
            patient_id=claim.patient_id,
            hospital_id=claim.hospital_id,
            provider_id=policy.provider_id,
            denial_category=payload.denial_category.value,
            denial_code=payload.denial_code,
            denial_reason=payload.denial_reason.strip(),
            denied_amount=payload.denied_amount,
            status=DenialStatus.OPEN.value,
            follow_up_deadline=payload.follow_up_deadline,
            responsible_user_id=payload.responsible_user_id,
            created_by_user_id=actor.id,
        )
        self.db.add(denial)
        claim.status = "REJECTED"
        self.db.add(
            InsuranceWorkflowEvent(
                claim_id=claim.id,
                actor_user_id=actor.id,
                event_type="CLAIM_DENIED",
                status="REJECTED",
                message=f"Claim denied ({denial.denial_category}): {denial.denial_reason[:150]}",
            )
        )
        await self.db.flush()
        await self._log_audit(
            actor,
            "INSURANCE_DENIAL_CREATED",
            str(denial.id),
            {"claim_id": str(claim.id), "category": denial.denial_category},
        )
        await self.db.commit()
        await self.db.refresh(denial)
        return InsuranceDenialOut.model_validate(denial)

    async def appeal_or_resubmit(
        self, actor: User, denial_id: uuid.UUID, payload: DenialAppealIn
    ) -> InsuranceDenialOut:
        denial = await self.db.get(InsuranceDenial, denial_id)
        if not denial:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Denial record not found")

        role = actor.effective_role
        if role == Role.HOSPITAL_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor)
            if not owned or denial.hospital_id not in owned:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital appeal forbidden")
        elif role == Role.INSURANCE_AGENT:
            provider = await self._provider_for_agent(actor)
            assert provider is not None
            if provider.id != denial.provider_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-insurer denial access forbidden")
        elif role != Role.SYSTEM_ADMIN:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for appeal")

        if payload.expected_version is not None and denial.version != payload.expected_version:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Denial record modified concurrently")
        if denial.status in (DenialStatus.OVERTURNED.value, DenialStatus.WRITTEN_OFF.value):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot appeal closed denial ({denial.status})",
            )

        # Verify supporting MedicalDocument records exist & belong to the same patient
        doc_ids_str: list[str] = []
        for doc_id in payload.supporting_document_ids:
            doc = await self.db.get(MedicalDocument, doc_id)
            if not doc or doc.status == "DELETED":
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Supporting MedicalDocument {doc_id} not found",
                )
            if doc.patient_id != denial.patient_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Supporting document belongs to a different patient",
                )
            doc_ids_str.append(str(doc.id))

        denial.appeal_justification = payload.appeal_justification.strip()
        if doc_ids_str:
            denial.supporting_document_ids = doc_ids_str
        if payload.follow_up_deadline is not None:
            denial.follow_up_deadline = payload.follow_up_deadline

        if payload.resubmit_claim:
            denial.status = DenialStatus.RESUBMITTED.value
            denial.resubmission_count += 1
            claim = await self.db.get(InsuranceClaim, denial.claim_id)
            if claim:
                claim.status = "UNDER_REVIEW"
                self.db.add(
                    InsuranceWorkflowEvent(
                        claim_id=claim.id,
                        actor_user_id=actor.id,
                        event_type="CLAIM_RESUBMITTED",
                        status="UNDER_REVIEW",
                        message=f"Claim resubmitted (#{denial.resubmission_count}) following denial appeal",
                    )
                )
        else:
            denial.status = DenialStatus.APPEAL_SUBMITTED.value

        denial.version += 1
        await self._log_audit(
            actor,
            f"INSURANCE_DENIAL_{denial.status}",
            str(denial.id),
            {"resubmission_count": denial.resubmission_count, "doc_count": len(doc_ids_str)},
        )
        await self.db.commit()
        await self.db.refresh(denial)
        return InsuranceDenialOut.model_validate(denial)

    async def resolve_denial(
        self, actor: User, denial_id: uuid.UUID, payload: DenialResolveIn
    ) -> InsuranceDenialOut:
        denial = await self.db.get(InsuranceDenial, denial_id)
        if not denial:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Denial record not found")
        if actor.effective_role == Role.INSURANCE_AGENT:
            provider = await self._provider_for_agent(actor)
            assert provider is not None
            if provider.id != denial.provider_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-insurer denial resolution forbidden")
        elif actor.effective_role != Role.SYSTEM_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only Insurance Agents or System Admins can resolve claim denials",
            )
        if payload.expected_version is not None and denial.version != payload.expected_version:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Denial record modified concurrently")

        denial.status = payload.resolution.value
        denial.version += 1
        claim = await self.db.get(InsuranceClaim, denial.claim_id)
        if claim and payload.resolution == DenialStatus.OVERTURNED:
            claim.status = "APPROVED"
            self.db.add(
                InsuranceWorkflowEvent(
                    claim_id=claim.id,
                    actor_user_id=actor.id,
                    event_type="DENIAL_OVERTURNED",
                    status="APPROVED",
                    message=payload.notes or "Denial overturned upon appeal review",
                )
            )
        await self._log_audit(
            actor,
            f"INSURANCE_DENIAL_{denial.status}",
            str(denial.id),
            {"notes": payload.notes or ""},
        )
        await self.db.commit()
        await self.db.refresh(denial)
        return InsuranceDenialOut.model_validate(denial)

    async def analytics(self, actor: User) -> DenialAnalyticsOut:
        denials = await self.list_denials(actor)
        today = date.today()
        by_category: dict[str, int] = {}
        total_denied = Decimal("0.00")
        recovered = Decimal("0.00")
        open_cnt = appealed_cnt = overturned_cnt = written_off_cnt = overdue_cnt = 0
        for d in denials:
            by_category[d.denial_category] = by_category.get(d.denial_category, 0) + 1
            total_denied += d.denied_amount
            if d.status == DenialStatus.OPEN.value:
                open_cnt += 1
            elif d.status in (DenialStatus.APPEAL_SUBMITTED.value, DenialStatus.RESUBMITTED.value):
                appealed_cnt += 1
            elif d.status == DenialStatus.OVERTURNED.value:
                overturned_cnt += 1
                recovered += d.denied_amount
            elif d.status == DenialStatus.WRITTEN_OFF.value:
                written_off_cnt += 1
            if (
                d.follow_up_deadline is not None
                and d.follow_up_deadline < today
                and d.status not in (DenialStatus.OVERTURNED.value, DenialStatus.WRITTEN_OFF.value)
            ):
                overdue_cnt += 1

        return DenialAnalyticsOut(
            total_denials=len(denials),
            open_count=open_cnt,
            appealed_or_resubmitted_count=appealed_cnt,
            overturned_count=overturned_cnt,
            written_off_count=written_off_cnt,
            total_denied_amount=total_denied,
            recovered_amount=recovered,
            by_category=by_category,
            overdue_followups=overdue_cnt,
        )


class DiseaseSurveillanceService:
    """Service for configurable epidemiological case definitions & strictly de-identified aggregates."""

    EXTERNAL_GATEWAY_NOTICE = (
        "Strictly de-identified aggregate epidemiological counts only (zero PII). "
        "Automated submission to national/state government public-health gateways (IDSP/IHIP/CDC) is not integrated."
    )

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.access = ClinicalAccessHelper(db)

    async def _log_audit(
        self, actor: User, action: str, entity_type: str, entity_id: str, details: dict | None = None
    ) -> None:
        self.db.add(
            AuditLog(
                user_id=actor.id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                log_metadata=details or {},
            )
        )

    async def list_case_definitions(self, actor: User) -> list[CaseDefinitionOut]:
        if actor.effective_role not in (
            Role.SYSTEM_ADMIN,
            Role.HOSPITAL_ADMIN,
            Role.QUALITY_ADMIN,
            Role.DOCTOR,
        ):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Surveillance access denied")
        rows = (
            await self.db.execute(
                select(SurveillanceCaseDefinition).order_by(SurveillanceCaseDefinition.code)
            )
        ).scalars().all()
        return [CaseDefinitionOut.model_validate(r) for r in rows]

    async def create_case_definition(
        self, actor: User, payload: CaseDefinitionCreateIn
    ) -> CaseDefinitionOut:
        if actor.effective_role not in (Role.SYSTEM_ADMIN, Role.QUALITY_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only System Admin or Clinical Quality Admin can publish case definitions",
            )
        definition = SurveillanceCaseDefinition(
            code=payload.code.strip().upper(),
            title=payload.title.strip(),
            clinical_criteria=payload.clinical_criteria.strip(),
            icd10_or_loinc_codes=payload.icd10_or_loinc_codes,
            severity_tier=payload.severity_tier.value,
            is_active=True,
            created_by_user_id=actor.id,
        )
        self.db.add(definition)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Case definition code '{definition.code}' already exists",
            ) from exc

        await self._log_audit(
            actor,
            "SURVEILLANCE_DEFINITION_CREATED",
            "surveillance_case_definitions",
            str(definition.id),
            {"code": definition.code},
        )
        await self.db.commit()
        await self.db.refresh(definition)
        return CaseDefinitionOut.model_validate(definition)

    async def _resolve_submit_hospital(
        self, actor: User, requested_hospital_id: uuid.UUID | None
    ) -> uuid.UUID:
        role = actor.effective_role
        if role == Role.SYSTEM_ADMIN:
            if not requested_hospital_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="hospital_id is required for SYSTEM_ADMIN",
                )
            return requested_hospital_id
        if role == Role.HOSPITAL_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor)
            if not owned:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Hospital admin has no assigned hospital")
            if requested_hospital_id and requested_hospital_id not in owned:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital surveillance submission forbidden")
            return requested_hospital_id or next(iter(owned))
        if role in (Role.QUALITY_ADMIN, Role.DOCTOR):
            hids = await self.access.get_staff_hospital_ids(actor)
            if not hids:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Clinician/Quality user has no hospital assignment")
            if requested_hospital_id and requested_hospital_id not in hids:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-hospital surveillance submission forbidden")
            return requested_hospital_id or next(iter(hids))
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to submit surveillance data")

    async def submit_aggregate(
        self, actor: User, payload: SurveillanceAggregateSubmitIn
    ) -> SurveillanceAggregateOut:
        hospital_id = await self._resolve_submit_hospital(actor, payload.hospital_id)
        hospital = await self.db.get(Hospital, hospital_id)
        if not hospital:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")
        definition = await self.db.get(SurveillanceCaseDefinition, payload.case_definition_id)
        if not definition:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case definition not found")

        agg = DiseaseSurveillanceAggregate(
            hospital_id=hospital_id,
            case_definition_id=definition.id,
            reporting_period_start=payload.reporting_period_start,
            reporting_period_end=payload.reporting_period_end,
            confirmed_case_count=payload.confirmed_case_count,
            suspected_case_count=payload.suspected_case_count,
            hospitalized_count=payload.hospitalized_count,
            age_group_breakdown=payload.age_group_breakdown,
            deidentification_status="DEIDENTIFIED_AGGREGATE_ONLY",
            export_notice=self.EXTERNAL_GATEWAY_NOTICE,
            submitted_by_user_id=actor.id,
        )
        self.db.add(agg)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Aggregate report already submitted for this hospital, case definition, and period",
            ) from exc

        await self._log_audit(
            actor,
            "SURVEILLANCE_AGGREGATE_SUBMITTED",
            "disease_surveillance_aggregates",
            str(agg.id),
            {
                "hospital_id": str(hospital_id),
                "case_definition_code": definition.code,
                "confirmed": payload.confirmed_case_count,
            },
        )
        await self.db.commit()
        await self.db.refresh(agg)
        return SurveillanceAggregateOut.model_validate(agg)

    async def list_aggregates(self, actor: User) -> list[SurveillanceAggregateOut]:
        role = actor.effective_role
        stmt = select(DiseaseSurveillanceAggregate).order_by(
            desc(DiseaseSurveillanceAggregate.reporting_period_end),
            desc(DiseaseSurveillanceAggregate.created_at),
        )
        if role == Role.SYSTEM_ADMIN:
            pass
        elif role == Role.HOSPITAL_ADMIN:
            owned = await self.access.get_owned_hospital_ids(actor)
            if not owned:
                return []
            stmt = stmt.where(DiseaseSurveillanceAggregate.hospital_id.in_(owned))
        elif role in (Role.QUALITY_ADMIN, Role.DOCTOR):
            hids = await self.access.get_staff_hospital_ids(actor)
            if not hids:
                return []
            stmt = stmt.where(DiseaseSurveillanceAggregate.hospital_id.in_(hids))
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Surveillance access denied")

        rows = (await self.db.execute(stmt)).scalars().all()
        return [SurveillanceAggregateOut.model_validate(r) for r in rows]

    async def export_population_summary(self, actor: User) -> SurveillanceSummaryExportOut:
        if actor.effective_role not in (Role.SYSTEM_ADMIN, Role.QUALITY_ADMIN, Role.HOSPITAL_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Authorized public-health, quality, or hospital admin access required for export",
            )
        items = await self.list_aggregates(actor)
        await self._log_audit(
            actor,
            "SURVEILLANCE_SUMMARY_EXPORTED",
            "disease_surveillance_aggregates",
            "SUMMARY_EXPORT",
            {"report_count": len(items)},
        )
        await self.db.commit()
        return SurveillanceSummaryExportOut(
            generated_at=_now_utc(),
            deidentification_status="DEIDENTIFIED_AGGREGATE_ONLY",
            external_gateway_connected=False,
            external_gateway_notice=self.EXTERNAL_GATEWAY_NOTICE,
            total_reports=len(items),
            total_confirmed_cases=sum(i.confirmed_case_count for i in items),
            total_suspected_cases=sum(i.suspected_case_count for i in items),
            total_hospitalized_cases=sum(i.hospitalized_count for i in items),
            items=items,
        )
