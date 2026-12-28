import secrets
import uuid
from datetime import date, datetime
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, Forbidden, NotFound
from app.models.base import utcnow
from app.models.insurance import (
    InsuranceClaim,
    InsurancePolicy,
    InsurancePreAuthorization,
    InsuranceProvider,
    InsuranceWorkflowEvent,
)
from app.models.profiles import DoctorProfile, Hospital, PatientProfile
from app.models.user import Role, User
from app.repositories.insurance import InsuranceRepository
from app.schemas.insurance import (
    CoverageDetails,
    InsuranceClaimCreate,
    InsuranceDocumentChecklistItem,
    InsuranceClaimOut,
    InsuranceClaimUpdate,
    InsurancePolicyCreate,
    InsurancePolicyOut,
    InsurancePreAuthorizationCreate,
    InsurancePreAuthorizationOut,
    InsuranceProviderCreate,
    InsuranceProviderOut,
    InsuranceSummaryOut,
    InsuranceTimelineEventOut,
)
from app.services.audit import AuditService
from app.services.notifications import NotificationService

CLAIM_TRANSITIONS: dict[str, set[str]] = {
    "SUBMITTED": {
        "UNDER_REVIEW",
        "ADDITIONAL_INFORMATION_REQUIRED",
        "APPROVED",
        "REJECTED",
    },
    "UNDER_REVIEW": {
        "ADDITIONAL_INFORMATION_REQUIRED",
        "APPROVED",
        "REJECTED",
    },
    "ADDITIONAL_INFORMATION_REQUIRED": {
        "UNDER_REVIEW",
        "APPROVED",
        "REJECTED",
    },
    "APPROVED": {"SETTLED"},
}

PREAUTH_TRANSITIONS: dict[str, set[str]] = {
    "SUBMITTED": {
        "UNDER_REVIEW",
        "ADDITIONAL_INFORMATION_REQUIRED",
        "APPROVED",
        "REJECTED",
    },
    "UNDER_REVIEW": {
        "ADDITIONAL_INFORMATION_REQUIRED",
        "APPROVED",
        "REJECTED",
    },
    "ADDITIONAL_INFORMATION_REQUIRED": {
        "UNDER_REVIEW",
        "APPROVED",
        "REJECTED",
    },
}

DOCUMENT_CHECKLIST: dict[str, tuple[tuple[str, str], ...]] = {
    "CASHLESS": (
        ("POLICY_DOCUMENT", "Policy document"),
        ("HOSPITAL_ESTIMATE", "Hospital estimate"),
        ("TREATMENT_PLAN", "Treatment plan"),
    ),
    "REIMBURSEMENT": (
        ("POLICY_DOCUMENT", "Policy document"),
        ("HOSPITAL_BILL", "Hospital bill"),
        ("DISCHARGE_SUMMARY", "Discharge summary"),
    ),
    "PHARMACY": (
        ("POLICY_DOCUMENT", "Policy document"),
        ("PRESCRIPTION", "Prescription"),
        ("PHARMACY_RECEIPT", "Pharmacy receipt"),
    ),
}


class InsuranceService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = InsuranceRepository(db)

    async def _patient(self, user: User) -> PatientProfile:
        if user.role != Role.PATIENT:
            raise Forbidden("Only patients can manage their insurance policies")
        patient = await self.repo.patient_for_user(user.id)
        if patient is None:
            raise NotFound("Patient profile")
        return patient

    async def _provider_for_agent(self, user: User) -> InsuranceProvider:
        if user.role != Role.INSURANCE_AGENT:
            raise Forbidden("Insurance-provider access is required")
        provider = await self.repo.provider_for_owner(user.id)
        if provider is None or provider.verification_status != "VERIFIED":
            raise Forbidden("No verified insurance-provider scope is assigned")
        return provider

    async def create_provider(
        self, actor: User, data: InsuranceProviderCreate
    ) -> InsuranceProviderOut:
        if actor.role != Role.SYSTEM_ADMIN:
            raise Forbidden()
        if data.owner_user_id is not None:
            owner = await self.db.get(User, data.owner_user_id)
            if owner is None or owner.role != Role.INSURANCE_AGENT:
                raise AppError(
                    "INVALID_PROVIDER_OWNER",
                    "The provider owner must be an existing insurance agent",
                )
        provider = InsuranceProvider(
            owner_user_id=data.owner_user_id,
            name=data.name,
            code=data.code,
            address=data.address,
            phone=data.phone,
            email=str(data.email) if data.email else None,
            website=str(data.website) if data.website else None,
            support_information=data.support_information,
            verification_status="PENDING",
        )
        self.db.add(provider)
        await self.db.flush()
        await AuditService(self.db).log(
            actor.id, "INSURANCE_PROVIDER_CREATED", "insurance_provider", str(provider.id)
        )
        return self._provider_out(provider)

    async def list_providers(self, user: User) -> list[InsuranceProviderOut]:
        if user.role == Role.SYSTEM_ADMIN:
            providers = await self.repo.list_providers(include_unverified=True)
        elif user.role == Role.INSURANCE_AGENT:
            provider = await self.repo.provider_for_owner(user.id)
            providers = [provider] if provider is not None else []
        else:
            providers = await self.repo.list_providers()
        return [self._provider_out(item) for item in providers if item is not None]

    async def set_provider_status(
        self, actor: User, provider_id: uuid.UUID, status: str
    ) -> InsuranceProviderOut:
        if actor.role != Role.SYSTEM_ADMIN:
            raise Forbidden()
        provider = await self.repo.provider(provider_id)
        if provider is None:
            raise NotFound("Insurance provider")
        provider.verification_status = status
        await AuditService(self.db).log(
            actor.id,
            "INSURANCE_PROVIDER_STATUS_CHANGED",
            "insurance_provider",
            str(provider.id),
            {"status": status},
        )
        return self._provider_out(provider)

    async def list_policies(self, user: User) -> list[InsurancePolicyOut]:
        patient = await self._patient(user)
        rows = await self.repo.list_policies(patient.id)
        return [self._policy_out(policy, provider) for policy, provider in rows]

    async def create_policy(
        self, user: User, data: InsurancePolicyCreate
    ) -> InsurancePolicyOut:
        patient = await self._patient(user)
        if data.end_date is not None and data.end_date < data.start_date:
            raise AppError("INVALID_POLICY_DATES", "Policy end date precedes its start date")
        provider = await self.repo.provider(data.provider_id)
        if provider is None or provider.verification_status == "SUSPENDED":
            raise NotFound("Insurance provider")
        raw_number = "".join(data.policy_number.split())
        masked_reference = (
            f"****{raw_number[-4:]}" if len(raw_number) > 4 else "****"
        )
        policy = InsurancePolicy(
            patient_id=patient.id,
            provider_id=provider.id,
            policy_number_reference=masked_reference,
            policy_type=data.policy_type,
            start_date=data.start_date,
            end_date=data.end_date,
            status="ACTIVE",
            coverage_summary=data.coverage_summary,
            coverage_details=(
                data.coverage_details.model_dump(exclude_none=True)
                if data.coverage_details
                else None
            ),
        )
        self.db.add(policy)
        await self.db.flush()
        await AuditService(self.db).log(
            user.id,
            "POLICY_CREATED",
            "insurance_policy",
            str(policy.id),
            {"provider_id": str(provider.id)},
        )
        return self._policy_out(policy, provider)

    async def get_policy(
        self, actor: User, policy_id: uuid.UUID
    ) -> InsurancePolicyOut:
        row = await self.repo.policy(policy_id)
        if row is None:
            raise NotFound("Insurance policy")
        policy, provider = row
        if not await self._can_read_policy(actor, policy, provider):
            raise NotFound("Insurance policy")
        return self._policy_out(policy, provider)

    async def _can_read_policy(
        self, actor: User, policy: InsurancePolicy, provider: InsuranceProvider
    ) -> bool:
        if actor.role == Role.SYSTEM_ADMIN:
            return True
        if actor.role == Role.PATIENT:
            patient = await self.repo.patient_for_user(actor.id)
            return patient is not None and patient.id == policy.patient_id
        if actor.role == Role.INSURANCE_AGENT:
            return provider.owner_user_id == actor.id
        return False

    async def create_claim(
        self, user: User, data: InsuranceClaimCreate
    ) -> InsuranceClaimOut:
        patient = await self._patient(user)
        policy_row = await self.repo.policy(data.policy_id)
        if policy_row is None or policy_row[0].patient_id != patient.id:
            raise NotFound("Insurance policy")
        policy, provider = policy_row
        if provider.verification_status == "SUSPENDED":
            raise AppError("PROVIDER_UNAVAILABLE", "This insurance provider is unavailable")
        if data.service_date > date.today():
            raise AppError(
                "INVALID_SERVICE_DATE",
                "Future treatment should use a preauthorization request",
            )
        if data.hospital_id is not None and await self.repo.hospital(data.hospital_id) is None:
            raise NotFound("Hospital")
        claim = InsuranceClaim(
            patient_id=patient.id,
            policy_id=policy.id,
            hospital_id=data.hospital_id,
            claim_reference=f"MNX-{secrets.token_hex(6).upper()}",
            claim_type=data.claim_type,
            service_date=data.service_date,
            amount=data.amount,
            status="DRAFT",
            description=data.description,
        )
        self.db.add(claim)
        await self.db.flush()
        await self._record_event(
            user, claim=claim, event_type="CLAIM_CREATED", message="Claim draft created"
        )
        await AuditService(self.db).log(
            user.id, "CLAIM_CREATED", "insurance_claim", str(claim.id)
        )
        return self._claim_out(claim, provider)

    async def list_claims(
        self, user: User, page: int, limit: int
    ) -> tuple[list[InsuranceClaimOut], int]:
        filters: dict[str, uuid.UUID] = {}
        if user.role == Role.PATIENT:
            patient = await self._patient(user)
            filters["patient_id"] = patient.id
        elif user.role == Role.INSURANCE_AGENT:
            await self._provider_for_agent(user)
            filters["provider_owner_id"] = user.id
        elif user.role == Role.HOSPITAL_ADMIN:
            filters["hospital_admin_id"] = user.id
        elif user.role == Role.SYSTEM_ADMIN:
            pass
        else:
            raise Forbidden()
        rows, total = await self.repo.claim_page(
            **filters, limit=limit, offset=(page - 1) * limit
        )
        hospital_view = user.role == Role.HOSPITAL_ADMIN
        return (
            [self._claim_out(claim, provider, hospital_view) for claim, _, provider in rows],
            total,
        )

    async def get_claim(
        self, user: User, claim_id: uuid.UUID
    ) -> InsuranceClaimOut:
        row = await self.repo.claim(claim_id)
        if row is None:
            raise NotFound("Insurance claim")
        claim, _, provider = row
        if not await self._can_access_claim(user, claim, provider):
            raise NotFound("Insurance claim")
        if user.role in {Role.PATIENT, Role.INSURANCE_AGENT}:
            await AuditService(self.db).log(
                user.id, "CLAIM_VIEWED", "insurance_claim", str(claim.id)
            )
        return self._claim_out(claim, provider, user.role == Role.HOSPITAL_ADMIN)

    async def update_draft_claim(
        self, user: User, claim_id: uuid.UUID, data: InsuranceClaimUpdate
    ) -> InsuranceClaimOut:
        row = await self.repo.claim(claim_id)
        if row is None:
            raise NotFound("Insurance claim")
        claim, _, provider = row
        patient = await self._patient(user)
        if claim.patient_id != patient.id:
            raise NotFound("Insurance claim")
        if claim.status != "DRAFT":
            raise AppError("CLAIM_NOT_EDITABLE", "Only draft claims can be edited", 409)
        if "hospital_id" in data.model_fields_set:
            if data.hospital_id is not None and await self.repo.hospital(data.hospital_id) is None:
                raise NotFound("Hospital")
            claim.hospital_id = data.hospital_id
        if "service_date" in data.model_fields_set:
            if data.service_date is None or data.service_date > date.today():
                raise AppError("INVALID_SERVICE_DATE", "Enter a valid past or current service date")
            claim.service_date = data.service_date
        if "amount" in data.model_fields_set:
            claim.amount = data.amount
        if "description" in data.model_fields_set:
            claim.description = data.description
        await AuditService(self.db).log(
            user.id, "CLAIM_UPDATED", "insurance_claim", str(claim.id)
        )
        return self._claim_out(claim, provider)

    async def submit_claim(self, user: User, claim_id: uuid.UUID) -> InsuranceClaimOut:
        row = await self.repo.claim(claim_id)
        if row is None:
            raise NotFound("Insurance claim")
        claim, _, provider = row
        patient = await self._patient(user)
        if claim.patient_id != patient.id:
            raise NotFound("Insurance claim")
        if claim.status != "DRAFT":
            raise AppError("INVALID_CLAIM_TRANSITION", "Only draft claims can be submitted", 409)
        claim.status = "SUBMITTED"
        claim.submitted_at = utcnow()
        await self._record_event(
            user, claim=claim, event_type="CLAIM_SUBMITTED", message="Claim submitted"
        )
        await AuditService(self.db).log(
            user.id, "CLAIM_SUBMITTED", "insurance_claim", str(claim.id)
        )
        return self._claim_out(claim, provider)

    async def cancel_draft_claim(self, user: User, claim_id: uuid.UUID) -> InsuranceClaimOut:
        row = await self.repo.claim(claim_id)
        if row is None:
            raise NotFound("Insurance claim")
        claim, _, provider = row
        patient = await self._patient(user)
        if claim.patient_id != patient.id:
            raise NotFound("Insurance claim")
        if claim.status != "DRAFT":
            raise AppError("INVALID_CLAIM_TRANSITION", "Only draft claims can be cancelled", 409)
        claim.status = "CANCELLED"
        await self._record_event(
            user, claim=claim, event_type="CLAIM_STATUS_CHANGED", message="Claim cancelled"
        )
        await AuditService(self.db).log(
            user.id,
            "CLAIM_STATUS_CHANGED",
            "insurance_claim",
            str(claim.id),
            {"status": claim.status},
        )
        return self._claim_out(claim, provider)

    async def update_claim_status(
        self, user: User, claim_id: uuid.UUID, new_status: str
    ) -> InsuranceClaimOut:
        row = await self.repo.claim(claim_id)
        if row is None:
            raise NotFound("Insurance claim")
        claim, _, provider = row
        if not await self._can_manage_claim(user, claim, provider):
            raise NotFound("Insurance claim")
        if user.role == Role.HOSPITAL_ADMIN and new_status not in {
            "UNDER_REVIEW",
            "ADDITIONAL_INFORMATION_REQUIRED",
        }:
            raise Forbidden("Hospital users can record review and information-request statuses only")
        if new_status not in CLAIM_TRANSITIONS.get(claim.status, set()):
            raise AppError(
                "INVALID_CLAIM_TRANSITION",
                f"Claim cannot move from {claim.status} to {new_status}",
                409,
            )
        claim.status = new_status
        await self._record_event(
            user,
            claim=claim,
            event_type="CLAIM_STATUS_CHANGED",
            message=f"Claim status recorded as {new_status.replace('_', ' ').lower()}",
        )
        await AuditService(self.db).log(
            user.id,
            "CLAIM_STATUS_CHANGED",
            "insurance_claim",
            str(claim.id),
            {"status": new_status},
        )
        await self._notify_patient(claim.patient_id, "claim")
        return self._claim_out(claim, provider)

    async def claim_timeline(
        self, user: User, claim_id: uuid.UUID
    ) -> list[InsuranceTimelineEventOut]:
        row = await self.repo.claim(claim_id)
        if row is None:
            raise NotFound("Insurance claim")
        claim, _, provider = row
        if not await self._can_access_claim(user, claim, provider):
            raise NotFound("Insurance claim")
        events = await self.repo.events_for_claim(claim.id)
        return [InsuranceTimelineEventOut.model_validate(item) for item in events]

    async def create_preauthorization(
        self, user: User, data: InsurancePreAuthorizationCreate
    ) -> InsurancePreAuthorizationOut:
        patient = await self._patient(user)
        policy_row = await self.repo.policy(data.policy_id)
        if policy_row is None or policy_row[0].patient_id != patient.id:
            raise NotFound("Insurance policy")
        if data.service_date < date.today():
            raise AppError("INVALID_SERVICE_DATE", "Preauthorization date must not be in the past")
        hospital = await self.repo.hospital(data.hospital_id)
        if hospital is None:
            raise NotFound("Hospital")
        if data.doctor_id is not None:
            doctor = await self.db.get(DoctorProfile, data.doctor_id)
            if doctor is None or doctor.hospital_id != hospital.id:
                raise NotFound("Doctor at this hospital")
        policy, provider = policy_row
        preauth = InsurancePreAuthorization(
            patient_id=patient.id,
            policy_id=policy.id,
            hospital_id=hospital.id,
            doctor_id=data.doctor_id,
            request_reference=f"PA-{secrets.token_hex(6).upper()}",
            service_date=data.service_date,
            amount=data.amount,
            status="DRAFT",
            description=data.description,
        )
        self.db.add(preauth)
        await self.db.flush()
        await self._record_event(
            user,
            preauthorization=preauth,
            event_type="PREAUTH_CREATED",
            message="Preauthorization draft created",
        )
        await AuditService(self.db).log(
            user.id,
            "PREAUTH_CREATED",
            "insurance_preauthorization",
            str(preauth.id),
        )
        return self._preauth_out(preauth, provider, hospital)

    async def list_preauthorizations(
        self, user: User
    ) -> list[InsurancePreAuthorizationOut]:
        if user.role == Role.PATIENT:
            patient = await self._patient(user)
            rows = await self.repo.patient_preauthorizations(patient.id)
        elif user.role == Role.INSURANCE_AGENT:
            await self._provider_for_agent(user)
            rows = await self.repo.provider_preauthorizations(user.id)
        elif user.role == Role.HOSPITAL_ADMIN:
            rows = await self.repo.hospital_preauthorizations(user.id)
        elif user.role == Role.SYSTEM_ADMIN:
            rows = await self.repo.all_preauthorizations()
        else:
            raise Forbidden()
        return [
            self._preauth_out(request, provider, hospital)
            for request, _, provider, hospital in rows
        ]

    async def get_preauthorization(
        self, user: User, request_id: uuid.UUID
    ) -> InsurancePreAuthorizationOut:
        row = await self.repo.preauthorization(request_id)
        if row is None:
            raise NotFound("Preauthorization")
        request, _, provider, hospital = row
        if not await self._can_access_preauthorization(user, request, provider, hospital):
            raise NotFound("Preauthorization")
        return self._preauth_out(request, provider, hospital)

    async def submit_preauthorization(
        self, user: User, request_id: uuid.UUID
    ) -> InsurancePreAuthorizationOut:
        row = await self.repo.preauthorization(request_id)
        if row is None:
            raise NotFound("Preauthorization")
        request, _, provider, hospital = row
        patient = await self._patient(user)
        if request.patient_id != patient.id:
            raise NotFound("Preauthorization")
        if request.status != "DRAFT":
            raise AppError(
                "INVALID_PREAUTH_TRANSITION",
                "Only draft preauthorizations can be submitted",
                409,
            )
        request.status = "SUBMITTED"
        request.submitted_at = utcnow()
        await self._record_event(
            user,
            preauthorization=request,
            event_type="PREAUTH_SUBMITTED",
            message="Preauthorization submitted",
        )
        await AuditService(self.db).log(
            user.id,
            "PREAUTH_SUBMITTED",
            "insurance_preauthorization",
            str(request.id),
        )
        return self._preauth_out(request, provider, hospital)

    async def update_preauthorization_status(
        self, user: User, request_id: uuid.UUID, new_status: str
    ) -> InsurancePreAuthorizationOut:
        row = await self.repo.preauthorization(request_id)
        if row is None:
            raise NotFound("Preauthorization")
        request, _, provider, hospital = row
        if not await self._can_manage_preauthorization(
            user, request, provider, hospital
        ):
            raise NotFound("Preauthorization")
        if user.role == Role.HOSPITAL_ADMIN and new_status not in {
            "UNDER_REVIEW",
            "ADDITIONAL_INFORMATION_REQUIRED",
        }:
            raise Forbidden("Hospital users can record review and information-request statuses only")
        if new_status not in PREAUTH_TRANSITIONS.get(request.status, set()):
            raise AppError(
                "INVALID_PREAUTH_TRANSITION",
                f"Preauthorization cannot move from {request.status} to {new_status}",
                409,
            )
        request.status = new_status
        await self._record_event(
            user,
            preauthorization=request,
            event_type="PREAUTH_STATUS_CHANGED",
            message=f"Preauthorization status recorded as {new_status.replace('_', ' ').lower()}",
        )
        await AuditService(self.db).log(
            user.id,
            "PREAUTH_STATUS_CHANGED",
            "insurance_preauthorization",
            str(request.id),
            {"status": new_status},
        )
        await self._notify_patient(request.patient_id, "preauthorization")
        return self._preauth_out(request, provider, hospital)

    async def preauthorization_timeline(
        self, user: User, request_id: uuid.UUID
    ) -> list[InsuranceTimelineEventOut]:
        row = await self.repo.preauthorization(request_id)
        if row is None:
            raise NotFound("Preauthorization")
        request, _, provider, hospital = row
        if not await self._can_access_preauthorization(user, request, provider, hospital):
            raise NotFound("Preauthorization")
        events = await self.repo.events_for_preauthorization(request.id)
        return [InsuranceTimelineEventOut.model_validate(item) for item in events]

    async def summary(self, user: User) -> InsuranceSummaryOut:
        patient = await self._patient(user)
        data = await self.repo.summary(patient.id, date.today())
        return InsuranceSummaryOut(**data)

    async def _can_access_claim(
        self, user: User, claim: InsuranceClaim, provider: InsuranceProvider
    ) -> bool:
        if user.role == Role.SYSTEM_ADMIN:
            return True
        if user.role == Role.PATIENT:
            patient = await self.repo.patient_for_user(user.id)
            return patient is not None and patient.id == claim.patient_id
        if user.role == Role.INSURANCE_AGENT:
            return provider.owner_user_id == user.id
        if user.role == Role.HOSPITAL_ADMIN and claim.hospital_id is not None:
            hospital = await self.repo.hospital(claim.hospital_id)
            return hospital is not None and hospital.admin_user_id == user.id
        return False

    async def _can_access_preauthorization(
        self,
        user: User,
        request: InsurancePreAuthorization,
        provider: InsuranceProvider,
        hospital: Hospital,
    ) -> bool:
        if user.role == Role.SYSTEM_ADMIN:
            return True
        if user.role == Role.PATIENT:
            patient = await self.repo.patient_for_user(user.id)
            return patient is not None and patient.id == request.patient_id
        if user.role == Role.INSURANCE_AGENT:
            return provider.owner_user_id == user.id
        return (
            user.role == Role.HOSPITAL_ADMIN
            and hospital.admin_user_id == user.id
        )

    async def _can_manage_provider(
        self, user: User, provider: InsuranceProvider
    ) -> bool:
        if user.role == Role.SYSTEM_ADMIN:
            return True
        return (
            user.role == Role.INSURANCE_AGENT
            and provider.owner_user_id == user.id
            and provider.verification_status == "VERIFIED"
        )

    async def _can_manage_claim(
        self, user: User, claim: InsuranceClaim, provider: InsuranceProvider
    ) -> bool:
        if await self._can_manage_provider(user, provider):
            return True
        if user.role == Role.HOSPITAL_ADMIN and claim.hospital_id is not None:
            hospital = await self.repo.hospital(claim.hospital_id)
            return hospital is not None and hospital.admin_user_id == user.id
        return False

    async def _can_manage_preauthorization(
        self,
        user: User,
        request: InsurancePreAuthorization,
        provider: InsuranceProvider,
        hospital: Hospital,
    ) -> bool:
        return await self._can_manage_provider(user, provider) or (
            user.role == Role.HOSPITAL_ADMIN
            and hospital.admin_user_id == user.id
        )

    async def _record_event(
        self,
        actor: User,
        *,
        event_type: str,
        message: str,
        claim: InsuranceClaim | None = None,
        preauthorization: InsurancePreAuthorization | None = None,
    ) -> None:
        event = InsuranceWorkflowEvent(
            claim_id=claim.id if claim else None,
            preauthorization_id=preauthorization.id if preauthorization else None,
            actor_user_id=actor.id,
            event_type=event_type,
            status=(claim.status if claim else preauthorization.status),
            message=message,
        )
        self.db.add(event)

    async def _notify_patient(self, patient_id: uuid.UUID, workflow: str) -> None:
        patient = await self.db.get(PatientProfile, patient_id)
        if patient is None:
            return
        title = (
            "Insurance claim status updated"
            if workflow == "claim"
            else "Preauthorization status updated"
        )
        await NotificationService(self.db).send(
            patient.user_id,
            "INSURANCE_UPDATE",
            title,
            "There is an update to your insurance request. Sign in to review it securely.",
        )

    @staticmethod
    def _provider_out(provider: InsuranceProvider) -> InsuranceProviderOut:
        return InsuranceProviderOut(
            id=provider.id,
            name=provider.name,
            code=provider.code,
            address=provider.address,
            phone=provider.phone,
            email=provider.email,
            website=provider.website,
            support_information=provider.support_information,
            verification_status=provider.verification_status,
        )

    @staticmethod
    def _policy_out(
        policy: InsurancePolicy, provider: InsuranceProvider
    ) -> InsurancePolicyOut:
        today = date.today()
        if policy.status != "ACTIVE":
            eligibility = "INACTIVE"
        elif policy.end_date is not None and policy.end_date < today:
            eligibility = "EXPIRED"
        elif provider.verification_status != "VERIFIED":
            eligibility = "PENDING_VERIFICATION"
        elif policy.start_date > today:
            eligibility = "INACTIVE"
        else:
            eligibility = "ACTIVE"
        return InsurancePolicyOut(
            id=policy.id,
            provider_id=provider.id,
            provider_name=provider.name,
            policy_number_reference=policy.policy_number_reference,
            policy_type=policy.policy_type,
            start_date=policy.start_date,
            end_date=policy.end_date,
            status=policy.status,
            eligibility_status=eligibility,
            eligibility_source="PLATFORM_DATES_AND_RECORDED_PROVIDER_STATUS",
            coverage_summary=policy.coverage_summary,
            coverage_details=(
                CoverageDetails.model_validate(policy.coverage_details)
                if policy.coverage_details
                else None
            ),
        )

    @staticmethod
    def _claim_out(
        claim: InsuranceClaim,
        provider: InsuranceProvider,
        hospital_view: bool = False,
    ) -> InsuranceClaimOut:
        return InsuranceClaimOut(
            id=claim.id,
            claim_reference=claim.claim_reference,
            policy_id=claim.policy_id,
            provider_name=provider.name,
            hospital_id=claim.hospital_id,
            claim_type=claim.claim_type,
            service_date=claim.service_date,
            amount=Decimal(claim.amount) if claim.amount is not None else None,
            status=claim.status,
            description=None if hospital_view else claim.description,
            submitted_at=claim.submitted_at,
            created_at=claim.created_at,
            updated_at=claim.updated_at,
            decision_source="PLATFORM_RECORDED",
            document_attachment_available=False,
            document_checklist=[
                InsuranceDocumentChecklistItem(
                    document_type=document_type, label=label
                )
                for document_type, label in DOCUMENT_CHECKLIST[claim.claim_type]
            ],
        )

    @staticmethod
    def _preauth_out(
        request: InsurancePreAuthorization,
        provider: InsuranceProvider,
        hospital: Hospital,
    ) -> InsurancePreAuthorizationOut:
        return InsurancePreAuthorizationOut(
            id=request.id,
            request_reference=request.request_reference,
            policy_id=request.policy_id,
            provider_name=provider.name,
            hospital_id=hospital.id,
            hospital_name=hospital.name,
            doctor_id=request.doctor_id,
            service_date=request.service_date,
            amount=Decimal(request.amount) if request.amount is not None else None,
            status=request.status,
            description=request.description,
            submitted_at=request.submitted_at,
            created_at=request.created_at,
            updated_at=request.updated_at,
            decision_source="PLATFORM_RECORDED",
            document_attachment_available=False,
        )
