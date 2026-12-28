import uuid
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.insurance import (
    InsuranceClaim,
    InsurancePolicy,
    InsurancePreAuthorization,
    InsuranceProvider,
    InsuranceWorkflowEvent,
)
from app.models.profiles import Hospital, PatientProfile


class InsuranceRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def patient_for_user(self, user_id: uuid.UUID) -> PatientProfile | None:
        result = await self.db.execute(
            select(PatientProfile).where(PatientProfile.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def provider(self, provider_id: uuid.UUID) -> InsuranceProvider | None:
        return await self.db.get(InsuranceProvider, provider_id)

    async def provider_for_owner(self, user_id: uuid.UUID) -> InsuranceProvider | None:
        result = await self.db.execute(
            select(InsuranceProvider).where(InsuranceProvider.owner_user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def list_providers(self, include_unverified: bool = False) -> list[InsuranceProvider]:
        statement = select(InsuranceProvider)
        if not include_unverified:
            statement = statement.where(
                InsuranceProvider.verification_status == "VERIFIED"
            )
        result = await self.db.execute(statement.order_by(InsuranceProvider.name))
        return list(result.scalars().all())

    async def list_policies(
        self, patient_id: uuid.UUID
    ) -> list[tuple[InsurancePolicy, InsuranceProvider]]:
        statement = (
            select(InsurancePolicy, InsuranceProvider)
            .join(InsuranceProvider, InsuranceProvider.id == InsurancePolicy.provider_id)
            .where(InsurancePolicy.patient_id == patient_id)
            .order_by(InsurancePolicy.end_date.is_(None), InsurancePolicy.end_date)
        )
        result = await self.db.execute(statement)
        return list(result.all())

    async def policy(
        self, policy_id: uuid.UUID
    ) -> tuple[InsurancePolicy, InsuranceProvider] | None:
        statement = (
            select(InsurancePolicy, InsuranceProvider)
            .join(InsuranceProvider, InsuranceProvider.id == InsurancePolicy.provider_id)
            .where(InsurancePolicy.id == policy_id)
        )
        result = await self.db.execute(statement)
        return result.one_or_none()

    async def hospital(self, hospital_id: uuid.UUID) -> Hospital | None:
        return await self.db.get(Hospital, hospital_id)

    async def claim_page(
        self,
        *,
        limit: int,
        offset: int,
        patient_id: uuid.UUID | None = None,
        provider_owner_id: uuid.UUID | None = None,
        hospital_admin_id: uuid.UUID | None = None,
    ) -> tuple[list[tuple[InsuranceClaim, InsurancePolicy, InsuranceProvider]], int]:
        statement = (
            select(InsuranceClaim, InsurancePolicy, InsuranceProvider)
            .join(InsurancePolicy, InsurancePolicy.id == InsuranceClaim.policy_id)
            .join(InsuranceProvider, InsuranceProvider.id == InsurancePolicy.provider_id)
        )
        count_statement = (
            select(func.count(InsuranceClaim.id))
            .join(InsurancePolicy, InsurancePolicy.id == InsuranceClaim.policy_id)
            .join(InsuranceProvider, InsuranceProvider.id == InsurancePolicy.provider_id)
        )
        filters = []
        if patient_id is not None:
            filters.append(InsuranceClaim.patient_id == patient_id)
        if provider_owner_id is not None:
            filters.append(InsuranceProvider.owner_user_id == provider_owner_id)
        if hospital_admin_id is not None:
            statement = statement.join(Hospital, Hospital.id == InsuranceClaim.hospital_id)
            count_statement = count_statement.join(
                Hospital, Hospital.id == InsuranceClaim.hospital_id
            )
            filters.append(Hospital.admin_user_id == hospital_admin_id)
        if filters:
            statement = statement.where(*filters)
            count_statement = count_statement.where(*filters)
        statement = statement.order_by(InsuranceClaim.created_at.desc()).offset(offset).limit(limit)
        result = await self.db.execute(statement)
        total = await self.db.scalar(count_statement)
        return list(result.all()), total or 0

    async def claim(
        self, claim_id: uuid.UUID
    ) -> tuple[InsuranceClaim, InsurancePolicy, InsuranceProvider] | None:
        statement = (
            select(InsuranceClaim, InsurancePolicy, InsuranceProvider)
            .join(InsurancePolicy, InsurancePolicy.id == InsuranceClaim.policy_id)
            .join(InsuranceProvider, InsuranceProvider.id == InsurancePolicy.provider_id)
            .where(InsuranceClaim.id == claim_id)
        )
        result = await self.db.execute(statement)
        return result.one_or_none()

    async def provider_preauthorizations(
        self, owner_user_id: uuid.UUID
    ) -> list[tuple[InsurancePreAuthorization, InsurancePolicy, InsuranceProvider, Hospital]]:
        statement = (
            select(InsurancePreAuthorization, InsurancePolicy, InsuranceProvider, Hospital)
            .join(InsurancePolicy, InsurancePolicy.id == InsurancePreAuthorization.policy_id)
            .join(InsuranceProvider, InsuranceProvider.id == InsurancePolicy.provider_id)
            .join(Hospital, Hospital.id == InsurancePreAuthorization.hospital_id)
            .where(InsuranceProvider.owner_user_id == owner_user_id)
            .order_by(InsurancePreAuthorization.created_at.desc())
        )
        result = await self.db.execute(statement)
        return list(result.all())

    async def hospital_preauthorizations(
        self, user_id: uuid.UUID
    ) -> list[tuple[InsurancePreAuthorization, InsurancePolicy, InsuranceProvider, Hospital]]:
        statement = (
            select(InsurancePreAuthorization, InsurancePolicy, InsuranceProvider, Hospital)
            .join(InsurancePolicy, InsurancePolicy.id == InsurancePreAuthorization.policy_id)
            .join(InsuranceProvider, InsuranceProvider.id == InsurancePolicy.provider_id)
            .join(Hospital, Hospital.id == InsurancePreAuthorization.hospital_id)
            .where(Hospital.admin_user_id == user_id)
            .order_by(InsurancePreAuthorization.created_at.desc())
        )
        result = await self.db.execute(statement)
        return list(result.all())

    async def all_preauthorizations(
        self,
    ) -> list[tuple[InsurancePreAuthorization, InsurancePolicy, InsuranceProvider, Hospital]]:
        statement = (
            select(InsurancePreAuthorization, InsurancePolicy, InsuranceProvider, Hospital)
            .join(InsurancePolicy, InsurancePolicy.id == InsurancePreAuthorization.policy_id)
            .join(InsuranceProvider, InsuranceProvider.id == InsurancePolicy.provider_id)
            .join(Hospital, Hospital.id == InsurancePreAuthorization.hospital_id)
            .order_by(InsurancePreAuthorization.created_at.desc())
        )
        result = await self.db.execute(statement)
        return list(result.all())

    async def patient_preauthorizations(
        self, patient_id: uuid.UUID
    ) -> list[tuple[InsurancePreAuthorization, InsurancePolicy, InsuranceProvider, Hospital]]:
        statement = (
            select(InsurancePreAuthorization, InsurancePolicy, InsuranceProvider, Hospital)
            .join(InsurancePolicy, InsurancePolicy.id == InsurancePreAuthorization.policy_id)
            .join(InsuranceProvider, InsuranceProvider.id == InsurancePolicy.provider_id)
            .join(Hospital, Hospital.id == InsurancePreAuthorization.hospital_id)
            .where(InsurancePreAuthorization.patient_id == patient_id)
            .order_by(InsurancePreAuthorization.created_at.desc())
        )
        result = await self.db.execute(statement)
        return list(result.all())

    async def preauthorization(
        self, request_id: uuid.UUID
    ) -> tuple[InsurancePreAuthorization, InsurancePolicy, InsuranceProvider, Hospital] | None:
        statement = (
            select(InsurancePreAuthorization, InsurancePolicy, InsuranceProvider, Hospital)
            .join(InsurancePolicy, InsurancePolicy.id == InsurancePreAuthorization.policy_id)
            .join(InsuranceProvider, InsuranceProvider.id == InsurancePolicy.provider_id)
            .join(Hospital, Hospital.id == InsurancePreAuthorization.hospital_id)
            .where(InsurancePreAuthorization.id == request_id)
        )
        result = await self.db.execute(statement)
        return result.one_or_none()

    async def events_for_claim(
        self, claim_id: uuid.UUID
    ) -> list[InsuranceWorkflowEvent]:
        result = await self.db.execute(
            select(InsuranceWorkflowEvent)
            .where(InsuranceWorkflowEvent.claim_id == claim_id)
            .order_by(InsuranceWorkflowEvent.created_at, InsuranceWorkflowEvent.id)
        )
        return list(result.scalars().all())

    async def events_for_preauthorization(
        self, request_id: uuid.UUID
    ) -> list[InsuranceWorkflowEvent]:
        result = await self.db.execute(
            select(InsuranceWorkflowEvent)
            .where(InsuranceWorkflowEvent.preauthorization_id == request_id)
            .order_by(InsuranceWorkflowEvent.created_at, InsuranceWorkflowEvent.id)
        )
        return list(result.scalars().all())

    async def summary(self, patient_id: uuid.UUID, today: date) -> dict[str, int]:
        policies = await self.list_policies(patient_id)
        claims, total_claims = await self.claim_page(
            limit=1000, offset=0, patient_id=patient_id
        )
        preauthorizations = await self.patient_preauthorizations(patient_id)
        active = [
            policy
            for policy, provider in policies
            if policy.status == "ACTIVE"
            and provider.verification_status == "VERIFIED"
            and policy.start_date <= today
            and (policy.end_date is None or policy.end_date >= today)
        ]
        return {
            "active_policies": len(active),
            "total_claims": total_claims,
            "pending_claims": sum(
                claim.status
                in {"SUBMITTED", "UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"}
                for claim, _, _ in claims
            ),
            "pending_preauthorizations": sum(
                request.status
                in {"SUBMITTED", "UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"}
                for request, _, _, _ in preauthorizations
            ),
            "expiring_policies": sum(
                policy.end_date is not None
                and today <= policy.end_date <= today + timedelta(days=30)
                for policy in active
            ),
        }
