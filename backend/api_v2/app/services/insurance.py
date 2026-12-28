"""MediNexus AI API v2 - Insurance & Claims Processing Service.

Implements domain business logic for:
- Insurance provider accreditation and management
- Patient policy registry with coverage verification
- Benefit eligibility checking (local policy rule evaluation with deferred external clearinghouse notice)
- Insurance claims lifecycle (DRAFT -> SUBMITTED -> UNDER_REVIEW -> APPROVED/REJECTED -> SETTLED / CANCELLED)
- Prior authorization requests (DRAFT -> SUBMITTED -> UNDER_REVIEW -> APPROVED/REJECTED)
- Clinical evidence linking (consultation appointments, EHR records, diagnostic reports, prescriptions)
- Comprehensive audit trail and timeline event recording
- Strict multi-tenant RBAC and IDOR prevention
"""

from collections.abc import Sequence
from datetime import date, datetime, timezone
from decimal import Decimal
import json
import secrets
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment
from app.models.audit import AuditLog
from app.models.diagnostic_report import MedicalReport
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital
from app.models.insurance import (
    InsuranceClaim,
    InsurancePolicy,
    InsurancePreAuthorization,
    InsuranceProvider,
    InsuranceWorkflowEvent,
)
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.prescription import Prescription
from app.models.user import Role, User
from app.schemas.insurance import (
    CoverageDetails,
    EligibilityCheckIn,
    EligibilityCheckOut,
    InsuranceClaimIn,
    InsuranceClaimListResponse,
    InsuranceClaimOut,
    InsuranceClaimPatch,
    InsuranceClaimStatusPatch,
    InsurancePolicyIn,
    InsurancePolicyListResponse,
    InsurancePolicyOut,
    InsurancePreAuthorizationIn,
    InsurancePreAuthorizationListResponse,
    InsurancePreAuthorizationOut,
    InsurancePreAuthorizationStatusPatch,
    InsuranceProviderIn,
    InsuranceProviderOut,
    InsuranceSummaryOut,
    InsuranceWorkflowEventOut,
    STANDARD_INSURANCE_DISCLAIMER,
)
from app.services.ehr import EHRService

CLAIM_TRANSITIONS: dict[str, set[str]] = {
    "SUBMITTED": {
        "UNDER_REVIEW",
        "ADDITIONAL_INFORMATION_REQUIRED",
        "APPROVED",
        "REJECTED",
        "CANCELLED",
    },
    "UNDER_REVIEW": {
        "ADDITIONAL_INFORMATION_REQUIRED",
        "APPROVED",
        "REJECTED",
        "CANCELLED",
    },
    "ADDITIONAL_INFORMATION_REQUIRED": {
        "UNDER_REVIEW",
        "APPROVED",
        "REJECTED",
        "CANCELLED",
    },
    "APPROVED": {"SETTLED"},
}

PREAUTH_TRANSITIONS: dict[str, set[str]] = {
    "SUBMITTED": {
        "UNDER_REVIEW",
        "ADDITIONAL_INFORMATION_REQUIRED",
        "APPROVED",
        "REJECTED",
        "CANCELLED",
    },
    "UNDER_REVIEW": {
        "ADDITIONAL_INFORMATION_REQUIRED",
        "APPROVED",
        "REJECTED",
        "CANCELLED",
    },
    "ADDITIONAL_INFORMATION_REQUIRED": {
        "UNDER_REVIEW",
        "APPROVED",
        "REJECTED",
        "CANCELLED",
    },
}

EVIDENCE_MARKER = "\n\n[CLINICAL_EVIDENCE]\n"


def _encode_description(user_description: str | None, evidence: dict[str, Any] | None) -> str | None:
    if not evidence:
        return user_description
    encoded_evidence = json.dumps(evidence)
    if user_description:
        return f"{user_description}{EVIDENCE_MARKER}{encoded_evidence}"
    return f"{EVIDENCE_MARKER}{encoded_evidence}"


def _decode_description(raw_description: str | None) -> tuple[str | None, dict[str, Any] | None]:
    if not raw_description:
        return None, None
    if EVIDENCE_MARKER in raw_description:
        parts = raw_description.split(EVIDENCE_MARKER, 1)
        user_desc = parts[0].strip() or None
        try:
            evidence = json.loads(parts[1].strip())
            return user_desc, evidence
        except Exception:
            return user_desc, None
    return raw_description, None


class InsuranceService:
    """Domain service for insurance coverage, claims processing, and prior authorizations."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _log_audit(
        self,
        user_id: uuid.UUID | None,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        """Helper to append an audit log entry for HIPAA / regulatory compliance."""
        try:
            entry = AuditLog(
                user_id=user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                log_metadata=metadata,
            )
            self.db.add(entry)
            await self.db.commit()
        except Exception:
            await self.db.rollback()

    async def _patient(self, user: User) -> PatientProfile:
        q = select(PatientProfile).where(PatientProfile.user_id == user.id)
        pat = (await self.db.execute(q)).scalar_one_or_none()
        if not pat:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient profile not found",
            )
        return pat

    async def _provider_for_agent(self, user: User) -> InsuranceProvider:
        if user.effective_role != Role.INSURANCE_AGENT:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insurance agent role required",
            )
        q = select(InsuranceProvider).where(InsuranceProvider.owner_user_id == user.id)
        prov = (await self.db.execute(q)).scalar_one_or_none()
        if not prov:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No insurance provider assigned to this agent account",
            )
        if prov.verification_status != "VERIFIED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Assigned provider '{prov.name}' status is {prov.verification_status}; verified scope required",
            )
        return prov

    async def _record_event(
        self,
        actor: User,
        *,
        event_type: str,
        status_str: str,
        message: str,
        claim: InsuranceClaim | None = None,
        preauthorization: InsurancePreAuthorization | None = None,
    ) -> InsuranceWorkflowEvent:
        event = InsuranceWorkflowEvent(
            claim_id=claim.id if claim else None,
            preauthorization_id=preauthorization.id if preauthorization else None,
            actor_user_id=actor.id,
            event_type=event_type,
            status=status_str,
            message=message[:240],
        )
        self.db.add(event)
        await self.db.flush()
        return event

    async def _validate_clinical_evidence(
        self,
        patient_id: uuid.UUID,
        patient_user_id: uuid.UUID,
        *,
        appointment_id: uuid.UUID | None = None,
        medical_record_id: uuid.UUID | None = None,
        diagnostic_report_id: uuid.UUID | None = None,
        prescription_id: uuid.UUID | None = None,
    ) -> dict[str, str]:
        evidence: dict[str, str] = {}
        if appointment_id:
            appt = await self.db.get(Appointment, appointment_id)
            if not appt or appt.patient_user_id != patient_user_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Referenced appointment not found or does not belong to this patient",
                )
            evidence["appointment_id"] = str(appointment_id)
        if medical_record_id:
            rec = await self.db.get(MedicalRecord, medical_record_id)
            if not rec or rec.patient_id != patient_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Referenced medical record not found or does not belong to this patient",
                )
            evidence["medical_record_id"] = str(medical_record_id)
        if diagnostic_report_id:
            rep = await self.db.get(MedicalReport, diagnostic_report_id)
            if not rep or rep.patient_id != patient_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Referenced diagnostic report not found or does not belong to this patient",
                )
            evidence["diagnostic_report_id"] = str(diagnostic_report_id)
        if prescription_id:
            rx = await self.db.get(Prescription, prescription_id)
            if not rx or rx.patient_id != patient_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Referenced prescription not found or does not belong to this patient",
                )
            evidence["prescription_id"] = str(prescription_id)
        return evidence

    def _policy_out(self, policy: InsurancePolicy, provider: InsuranceProvider) -> InsurancePolicyOut:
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
            patient_id=policy.patient_id,
            provider_id=provider.id,
            provider_name=provider.name,
            policy_number_reference=policy.policy_number_reference,
            policy_type=policy.policy_type,
            start_date=policy.start_date,
            end_date=policy.end_date,
            status=policy.status,
            eligibility_status=eligibility,
            coverage_summary=policy.coverage_summary,
            coverage_details=policy.coverage_details,
            created_at=policy.created_at,
        )

    def _claim_out(
        self,
        claim: InsuranceClaim,
        provider: InsuranceProvider,
        hospital: Hospital | None = None,
    ) -> InsuranceClaimOut:
        user_desc, evidence = _decode_description(claim.description)
        hosp_name = None
        if hospital:
            hosp_name = hospital.name
        elif getattr(claim, "hospital", None):
            hosp_name = claim.hospital.name

        return InsuranceClaimOut(
            id=claim.id,
            claim_reference=claim.claim_reference,
            patient_id=claim.patient_id,
            policy_id=claim.policy_id,
            provider_name=provider.name,
            hospital_id=claim.hospital_id,
            hospital_name=hosp_name,
            claim_type=claim.claim_type,
            service_date=claim.service_date,
            amount=Decimal(str(claim.amount)) if claim.amount is not None else None,
            status=claim.status,
            description=user_desc,
            submitted_at=claim.submitted_at,
            clinical_evidence=evidence,
            created_at=claim.created_at,
            updated_at=claim.updated_at,
        )

    def _preauth_out(
        self,
        preauth: InsurancePreAuthorization,
        provider: InsuranceProvider,
        hospital: Hospital | None = None,
        doctor: DoctorProfile | None = None,
    ) -> InsurancePreAuthorizationOut:
        user_desc, evidence = _decode_description(preauth.description)
        hosp_name = hospital.name if hospital else (preauth.hospital.name if getattr(preauth, "hospital", None) else None)
        doc_name = None
        if doctor and getattr(doctor, "user", None):
            raw_name = doctor.user.full_name or ""
            doc_name = raw_name if raw_name.startswith("Dr.") else f"Dr. {raw_name}"
        elif getattr(preauth, "doctor", None) and getattr(preauth.doctor, "user", None):
            raw_name = preauth.doctor.user.full_name or ""
            doc_name = raw_name if raw_name.startswith("Dr.") else f"Dr. {raw_name}"

        return InsurancePreAuthorizationOut(
            id=preauth.id,
            request_reference=preauth.request_reference,
            patient_id=preauth.patient_id,
            policy_id=preauth.policy_id,
            provider_name=provider.name,
            hospital_id=preauth.hospital_id,
            hospital_name=hosp_name,
            doctor_id=preauth.doctor_id,
            doctor_name=doc_name,
            service_date=preauth.service_date,
            amount=Decimal(str(preauth.amount)) if preauth.amount is not None else None,
            status=preauth.status,
            description=user_desc,
            submitted_at=preauth.submitted_at,
            clinical_evidence=evidence,
            created_at=preauth.created_at,
            updated_at=preauth.updated_at,
        )

    # -----------------------------------------------------------------------
    # Provider Operations
    # -----------------------------------------------------------------------

    async def list_providers(self, actor: User) -> list[InsuranceProviderOut]:
        role = actor.effective_role
        if role == Role.SYSTEM_ADMIN:
            q = select(InsuranceProvider).order_by(InsuranceProvider.name)
        elif role == Role.INSURANCE_AGENT:
            q = select(InsuranceProvider).where(InsuranceProvider.owner_user_id == actor.id)
        else:
            q = select(InsuranceProvider).where(InsuranceProvider.verification_status == "VERIFIED").order_by(InsuranceProvider.name)

        rows = (await self.db.execute(q)).scalars().all()
        return [
            InsuranceProviderOut(
                id=p.id,
                name=p.name,
                code=p.code,
                address=p.address,
                phone=p.phone,
                email=p.email,
                website=p.website,
                support_information=p.support_information,
                verification_status=p.verification_status,
            )
            for p in rows
        ]

    async def create_provider(self, actor: User, payload: InsuranceProviderIn) -> InsuranceProviderOut:
        if actor.effective_role != Role.SYSTEM_ADMIN:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="System administrator access required")

        if payload.owner_user_id:
            owner = await self.db.get(User, payload.owner_user_id)
            if not owner or (
                owner.role != Role.INSURANCE_AGENT and owner.effective_role != Role.INSURANCE_AGENT
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Provider owner must be an active insurance agent user account",
                )

        provider = InsuranceProvider(
            owner_user_id=payload.owner_user_id,
            name=payload.name,
            code=payload.code,
            address=payload.address,
            phone=payload.phone,
            email=str(payload.email) if payload.email else None,
            website=str(payload.website) if payload.website else None,
            support_information=payload.support_information,
            verification_status="PENDING",
        )
        self.db.add(provider)
        await self.db.commit()
        await self.db.refresh(provider)

        await self._log_audit(actor.id, "PROVIDER_CREATED", "insurance_provider", str(provider.id))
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

    async def set_provider_status(
        self, actor: User, provider_id: uuid.UUID, new_status: str
    ) -> InsuranceProviderOut:
        if actor.effective_role != Role.SYSTEM_ADMIN:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="System administrator access required")

        provider = await self.db.get(InsuranceProvider, provider_id)
        if not provider:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance provider not found")

        provider.verification_status = new_status
        await self.db.commit()
        await self.db.refresh(provider)

        await self._log_audit(
            actor.id, "PROVIDER_STATUS_UPDATED", "insurance_provider", str(provider.id), {"status": new_status}
        )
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

    # -----------------------------------------------------------------------
    # Policy Operations
    # -----------------------------------------------------------------------

    async def list_policies(
        self,
        actor: User,
        *,
        patient_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> InsurancePolicyListResponse:
        q = select(InsurancePolicy, InsuranceProvider).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        )

        role = actor.effective_role
        if role == Role.PATIENT:
            patient = await self._patient(actor)
            q = q.where(InsurancePolicy.patient_id == patient.id)
        elif role == Role.INSURANCE_AGENT:
            provider = await self._provider_for_agent(actor)
            q = q.where(InsurancePolicy.provider_id == provider.id)
            if patient_id:
                q = q.where(InsurancePolicy.patient_id == patient_id)
        elif role == Role.SYSTEM_ADMIN:
            if patient_id:
                q = q.where(InsurancePolicy.patient_id == patient_id)
        elif role == Role.DOCTOR:
            if not patient_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="patient_id query parameter is required for clinician policy lookup",
                )
            doc_q = select(DoctorProfile).where(DoctorProfile.user_id == actor.id)
            doc = (await self.db.execute(doc_q)).scalar_one_or_none()
            if not doc or doc.verification != VerificationStatus.VERIFIED:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verified doctor profile required")
            has_access, _ = await EHRService(self.db).check_doctor_patient_access(doc.id, patient_id)
            if not has_access:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="No established clinical relationship with patient",
                )
            q = q.where(InsurancePolicy.patient_id == patient_id)
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized")

        count_q = select(func.count()).select_from(q.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        offset = max(0, (page - 1) * page_size)
        q = q.order_by(desc(InsurancePolicy.created_at)).offset(offset).limit(page_size)
        rows = (await self.db.execute(q)).all()

        items = [self._policy_out(pol, prov) for pol, prov in rows]
        return InsurancePolicyListResponse(items=items, total=total, page=page, page_size=page_size)

    async def create_policy(self, actor: User, payload: InsurancePolicyIn) -> InsurancePolicyOut:
        # Resolve patient
        role = actor.effective_role
        if role == Role.PATIENT:
            patient = await self._patient(actor)
        elif role in (Role.SYSTEM_ADMIN, Role.INSURANCE_AGENT):
            if not payload.patient_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="patient_id is required when creating policy as administrator or agent",
                )
            patient = await self.db.get(PatientProfile, payload.patient_id)
            if not patient:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to register policy")

        if payload.end_date and payload.end_date < payload.start_date:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Policy end date precedes start date",
            )

        provider = await self.db.get(InsuranceProvider, payload.provider_id)
        if not provider or provider.verification_status == "SUSPENDED":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Insurance provider not found or suspended",
            )

        if role == Role.INSURANCE_AGENT:
            agent_provider = await self._provider_for_agent(actor)
            if agent_provider.id != provider.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Agents can only register policies under their own insurance provider",
                )

        raw_number = "".join(payload.policy_number.split())
        masked_reference = f"****{raw_number[-4:]}" if len(raw_number) > 4 else "****"

        coverage_dict = (
            payload.coverage_details.model_dump(exclude_none=True)
            if payload.coverage_details
            else None
        )

        policy = InsurancePolicy(
            patient_id=patient.id,
            provider_id=provider.id,
            policy_number_reference=masked_reference,
            policy_type=payload.policy_type,
            start_date=payload.start_date,
            end_date=payload.end_date,
            status="ACTIVE",
            coverage_summary=payload.coverage_summary,
            coverage_details=coverage_dict,
        )
        self.db.add(policy)
        await self.db.commit()
        await self.db.refresh(policy)

        await self._log_audit(
            actor.id,
            "POLICY_REGISTERED",
            "insurance_policy",
            str(policy.id),
            {"provider_id": str(provider.id), "patient_id": str(patient.id)},
        )
        return self._policy_out(policy, provider)

    async def get_policy(self, actor: User, policy_id: uuid.UUID) -> InsurancePolicyOut:
        q = select(InsurancePolicy, InsuranceProvider).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).where(InsurancePolicy.id == policy_id)
        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance policy not found")
        policy, provider = row

        role = actor.effective_role
        if role == Role.PATIENT:
            patient = await self._patient(actor)
            if policy.patient_id != patient.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance policy not found")
        elif role == Role.INSURANCE_AGENT:
            agent_provider = await self._provider_for_agent(actor)
            if policy.provider_id != agent_provider.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance policy not found")
        elif role == Role.DOCTOR:
            doc_q = select(DoctorProfile).where(DoctorProfile.user_id == actor.id)
            doc = (await self.db.execute(doc_q)).scalar_one_or_none()
            if not doc or doc.verification != VerificationStatus.VERIFIED:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verified doctor profile required")
            has_access, _ = await EHRService(self.db).check_doctor_patient_access(doc.id, policy.patient_id)
            if not has_access:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No established clinical relationship")
        elif role == Role.SYSTEM_ADMIN:
            pass
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized")

        await self._log_audit(actor.id, "POLICY_VIEWED", "insurance_policy", str(policy.id))
        return self._policy_out(policy, provider)

    # -----------------------------------------------------------------------
    # Eligibility & Benefit Verification
    # -----------------------------------------------------------------------

    async def check_eligibility(self, actor: User, payload: EligibilityCheckIn) -> EligibilityCheckOut:
        patient = await self.db.get(PatientProfile, payload.patient_id)
        if not patient:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")

        role = actor.effective_role
        if role == Role.PATIENT:
            if patient.user_id != actor.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
        elif role == Role.DOCTOR:
            doc_q = select(DoctorProfile).where(DoctorProfile.user_id == actor.id)
            doc = (await self.db.execute(doc_q)).scalar_one_or_none()
            if not doc or doc.verification != VerificationStatus.VERIFIED:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verified doctor profile required")
            has_access, _ = await EHRService(self.db).check_doctor_patient_access(doc.id, patient.id)
            if not has_access:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="No established clinical relationship with patient",
                )
        elif role == Role.INSURANCE_AGENT:
            await self._provider_for_agent(actor)
        elif role == Role.SYSTEM_ADMIN:
            pass
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized")

        policies: list[InsurancePolicy] = []
        if payload.policy_id:
            pol_q = select(InsurancePolicy).where(
                InsurancePolicy.id == payload.policy_id,
                InsurancePolicy.patient_id == patient.id,
            )
            pol = (await self.db.execute(pol_q)).scalar_one_or_none()
            if not pol:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Insurance policy not found for patient",
                )
            policies = [pol]
        else:
            pol_q = select(InsurancePolicy).where(
                InsurancePolicy.patient_id == patient.id,
                InsurancePolicy.status == "ACTIVE",
            ).order_by(desc(InsurancePolicy.created_at))
            policies = list((await self.db.execute(pol_q)).scalars().all())

        if role == Role.INSURANCE_AGENT:
            agent_prov = await self._provider_for_agent(actor)
            policies = [p for p in policies if p.provider_id == agent_prov.id]

        if not policies:
            await self._log_audit(
                actor.id, "ELIGIBILITY_CHECKED", "patient_profile", str(patient.id), {"status": "INELIGIBLE"}
            )
            return EligibilityCheckOut(
                patient_id=patient.id,
                policy_id=None,
                provider_name=None,
                policy_type=None,
                status="INELIGIBLE",
                service_type=payload.service_type,
                coverage_confirmed=False,
                limitations=["No active insurance policies registered for patient"],
                requires_manual_verification=True,
                source="PLATFORM_RECORDED_POLICY",
                notice="No active coverage contract found for patient.",
                disclaimer=STANDARD_INSURANCE_DISCLAIMER,
            )

        policy = policies[0]
        provider = await self.db.get(InsuranceProvider, policy.provider_id)
        provider_name = provider.name if provider else "Unknown Provider"

        limitations: list[str] = []
        today = date.today()
        status_str = "ELIGIBLE"
        coverage_confirmed = True

        if policy.status != "ACTIVE":
            status_str = "INELIGIBLE"
            coverage_confirmed = False
            limitations.append(f"Policy status is {policy.status}")
        elif policy.start_date > today:
            status_str = "INELIGIBLE"
            coverage_confirmed = False
            limitations.append(f"Policy coverage commences on {policy.start_date.isoformat()}")
        elif policy.end_date and policy.end_date < today:
            status_str = "INELIGIBLE"
            coverage_confirmed = False
            limitations.append(f"Policy expired on {policy.end_date.isoformat()}")

        if provider and provider.verification_status != "VERIFIED":
            status_str = "PENDING"
            coverage_confirmed = False
            limitations.append(f"Insurance provider verification is {provider.verification_status.lower()}")

        if policy.coverage_details and isinstance(policy.coverage_details, dict):
            svc = payload.service_type.lower()
            if svc in policy.coverage_details and policy.coverage_details[svc] is False:
                status_str = "INELIGIBLE"
                coverage_confirmed = False
                limitations.append(f"Service category '{payload.service_type}' is explicitly excluded under this plan")

            if "exclusions" in policy.coverage_details and isinstance(policy.coverage_details["exclusions"], list):
                for excl in policy.coverage_details["exclusions"]:
                    if svc in excl.lower():
                        status_str = "INELIGIBLE"
                        coverage_confirmed = False
                        limitations.append(f"Exclusion applies: {excl}")

            if "waiting_periods" in policy.coverage_details and isinstance(policy.coverage_details["waiting_periods"], list):
                for wp in policy.coverage_details["waiting_periods"]:
                    limitations.append(f"Waiting period clause: {wp}")

        notice = (
            "Patient coverage verified against local policy documents. External EDI 270/271 payer clearance is deferred to insurer adjudication."
            if coverage_confirmed
            else "Coverage verification failed or requires manual insurer review."
        )

        await self._log_audit(
            actor.id,
            "ELIGIBILITY_CHECKED",
            "insurance_policy",
            str(policy.id),
            {"patient_id": str(patient.id), "status": status_str, "service_type": payload.service_type},
        )

        return EligibilityCheckOut(
            patient_id=patient.id,
            policy_id=policy.id,
            provider_name=provider_name,
            policy_type=policy.policy_type,
            status=status_str,
            service_type=payload.service_type,
            coverage_confirmed=coverage_confirmed,
            limitations=limitations,
            requires_manual_verification=True,
            source="PLATFORM_RECORDED_POLICY",
            notice=notice,
            disclaimer=STANDARD_INSURANCE_DISCLAIMER,
        )

    # -----------------------------------------------------------------------
    # Claims Processing
    # -----------------------------------------------------------------------

    async def list_scoped_patients(self, actor: User, search: str | None = None) -> list[dict[str, Any]]:
        """List patient identifiers strictly scoped to insurance/hospital authority."""
        role = actor.effective_role
        q = select(PatientProfile, User).join(User, PatientProfile.user_id == User.id)
        clean_search = (search or "").strip().lower()

        if role == Role.INSURANCE_AGENT:
            agent_prov = await self._provider_for_agent(actor)
            if clean_search:
                pattern = f"%{clean_search}%"
                q = q.where(or_(User.full_name.ilike(pattern), User.email.ilike(pattern)))
            else:
                q = q.join(
                    InsurancePolicy, InsurancePolicy.patient_id == PatientProfile.id
                ).where(InsurancePolicy.provider_id == agent_prov.id)
        elif role == Role.HOSPITAL_ADMIN:
            owned_hids = (
                await self.db.execute(select(Hospital.id).where(Hospital.admin_user_id == actor.id))
            ).scalars().all()
            if not owned_hids:
                return []
            if clean_search:
                pattern = f"%{clean_search}%"
                q = q.where(or_(User.full_name.ilike(pattern), User.email.ilike(pattern)))
            else:
                q = q.join(
                    DoctorProfile,
                    DoctorProfile.hospital_id.in_(owned_hids),
                    isouter=True,
                )
        elif role == Role.DOCTOR:
            doc = await self.db.scalar(select(DoctorProfile).where(DoctorProfile.user_id == actor.id))
            if not doc:
                return []
            appt_uids = select(Appointment.patient_user_id).where(Appointment.doctor_id == doc.id)
            q = q.where(PatientProfile.user_id.in_(appt_uids))
            if clean_search:
                pattern = f"%{clean_search}%"
                q = q.where(or_(User.full_name.ilike(pattern), User.email.ilike(pattern)))
        elif role == Role.SYSTEM_ADMIN:
            if clean_search:
                pattern = f"%{clean_search}%"
                q = q.where(or_(User.full_name.ilike(pattern), User.email.ilike(pattern)))
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized")

        rows = (await self.db.execute(q.distinct().limit(50))).all()
        out: list[dict[str, Any]] = []
        for pat, usr in rows:
            email_parts = (usr.email or "").split("@")
            masked_email = (
                f"{email_parts[0][:2]}***@{email_parts[1]}" if len(email_parts) == 2 else ""
            )
            out.append(
                {
                    "id": str(pat.id),
                    "fullName": usr.full_name,
                    "city": pat.city,
                    "maskedEmail": masked_email,
                }
            )
        return out

    async def create_claim(self, actor: User, payload: InsuranceClaimIn) -> InsuranceClaimOut:
        role = actor.effective_role
        agent_provider: InsuranceProvider | None = None
        if role == Role.PATIENT:
            patient = await self._patient(actor)
        elif role == Role.INSURANCE_AGENT:
            agent_provider = await self._provider_for_agent(actor)
            if payload.patient_id:
                patient = await self.db.get(PatientProfile, payload.patient_id)
                if not patient:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
            else:
                pol_lookup = await self.db.get(InsurancePolicy, payload.policy_id)
                if not pol_lookup or pol_lookup.provider_id != agent_provider.id:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance policy not found")
                patient = await self.db.get(PatientProfile, pol_lookup.patient_id)
                if not patient:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
        elif role in (Role.SYSTEM_ADMIN, Role.DOCTOR, Role.HOSPITAL_ADMIN):
            if payload.patient_id:
                patient = await self.db.get(PatientProfile, payload.patient_id)
                if not patient:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
            else:
                pol_lookup = await self.db.get(InsurancePolicy, payload.policy_id)
                if not pol_lookup:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail="patient_id is required when creating claim as clinician/staff",
                    )
                patient = await self.db.get(PatientProfile, pol_lookup.patient_id)
                if not patient:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to create insurance claims")

        if payload.service_date > date.today():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Claim service date cannot be in the future. For future procedures, use pre-authorization.",
            )

        q = select(InsurancePolicy, InsuranceProvider).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).where(
            InsurancePolicy.id == payload.policy_id,
            InsurancePolicy.patient_id == patient.id,
        )
        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance policy not found for patient")
        policy, provider = row

        if agent_provider and policy.provider_id != agent_provider.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agents can only draft claims for their own insurance provider policies",
            )

        if provider.verification_status == "SUSPENDED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This insurance provider is currently suspended from processing claims",
            )

        hospital: Hospital | None = None
        if payload.hospital_id:
            hospital = await self.db.get(Hospital, payload.hospital_id)
            if not hospital:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")

        # Validate clinical evidence
        evidence = await self._validate_clinical_evidence(
            patient.id,
            patient.user_id,
            appointment_id=payload.appointment_id,
            medical_record_id=payload.medical_record_id,
            diagnostic_report_id=payload.diagnostic_report_id,
            prescription_id=payload.prescription_id,
        )
        full_description = _encode_description(payload.description, evidence if evidence else None)

        claim_ref = f"MNX-{secrets.token_hex(6).upper()}"
        claim = InsuranceClaim(
            patient_id=patient.id,
            policy_id=policy.id,
            hospital_id=payload.hospital_id,
            claim_reference=claim_ref,
            claim_type=payload.claim_type,
            service_date=payload.service_date,
            amount=payload.amount,
            status="DRAFT",
            description=full_description,
        )
        self.db.add(claim)
        await self.db.flush()

        await self._record_event(
            actor,
            event_type="CLAIM_CREATED",
            status_str="DRAFT",
            message="Claim draft created",
            claim=claim,
        )
        await self.db.commit()
        await self.db.refresh(claim)

        await self._log_audit(actor.id, "CLAIM_CREATED", "insurance_claim", str(claim.id))
        return self._claim_out(claim, provider, hospital)

    async def list_claims(
        self,
        actor: User,
        *,
        page: int = 1,
        page_size: int = 20,
        status_filter: str | None = None,
        claim_type_filter: str | None = None,
    ) -> InsuranceClaimListResponse:
        q = select(InsuranceClaim, InsuranceProvider, Hospital).join(
            InsurancePolicy, InsuranceClaim.policy_id == InsurancePolicy.id
        ).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).outerjoin(
            Hospital, InsuranceClaim.hospital_id == Hospital.id
        )

        role = actor.effective_role
        if role == Role.PATIENT:
            patient = await self._patient(actor)
            q = q.where(InsuranceClaim.patient_id == patient.id)
        elif role == Role.INSURANCE_AGENT:
            agent_prov = await self._provider_for_agent(actor)
            q = q.where(InsurancePolicy.provider_id == agent_prov.id)
        elif role == Role.HOSPITAL_ADMIN:
            q = q.where(Hospital.admin_user_id == actor.id)
        elif role == Role.SYSTEM_ADMIN:
            pass
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized")

        if status_filter:
            q = q.where(InsuranceClaim.status == status_filter)
        if claim_type_filter:
            q = q.where(InsuranceClaim.claim_type == claim_type_filter)

        count_q = select(func.count()).select_from(q.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        offset = max(0, (page - 1) * page_size)
        q = q.order_by(desc(InsuranceClaim.created_at)).offset(offset).limit(page_size)
        rows = (await self.db.execute(q)).all()

        items = [self._claim_out(cl, prov, hosp) for cl, prov, hosp in rows]
        return InsuranceClaimListResponse(items=items, total=total, page=page, page_size=page_size)

    async def get_claim(self, actor: User, claim_id: uuid.UUID) -> InsuranceClaimOut:
        q = select(InsuranceClaim, InsuranceProvider, Hospital).join(
            InsurancePolicy, InsuranceClaim.policy_id == InsurancePolicy.id
        ).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).outerjoin(
            Hospital, InsuranceClaim.hospital_id == Hospital.id
        ).where(InsuranceClaim.id == claim_id).with_for_update(of=InsuranceClaim)

        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        claim, provider, hospital = row

        role = actor.effective_role
        if role == Role.PATIENT:
            patient = await self._patient(actor)
            if claim.patient_id != patient.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        elif role == Role.INSURANCE_AGENT:
            agent_prov = await self._provider_for_agent(actor)
            if provider.id != agent_prov.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        elif role == Role.HOSPITAL_ADMIN:
            if not hospital or hospital.admin_user_id != actor.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        elif role == Role.DOCTOR:
            doc_q = select(DoctorProfile).where(DoctorProfile.user_id == actor.id)
            doc = (await self.db.execute(doc_q)).scalar_one_or_none()
            if not doc or doc.verification != VerificationStatus.VERIFIED:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verified doctor profile required")
            has_access, _ = await EHRService(self.db).check_doctor_patient_access(doc.id, claim.patient_id)
            if not has_access:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No established clinical relationship")
        elif role == Role.SYSTEM_ADMIN:
            pass
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized")

        await self._log_audit(actor.id, "CLAIM_VIEWED", "insurance_claim", str(claim.id))
        return self._claim_out(claim, provider, hospital)

    async def update_draft_claim(
        self, actor: User, claim_id: uuid.UUID, payload: InsuranceClaimPatch
    ) -> InsuranceClaimOut:
        q = select(InsuranceClaim, InsuranceProvider, Hospital).join(
            InsurancePolicy, InsuranceClaim.policy_id == InsurancePolicy.id
        ).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).outerjoin(
            Hospital, InsuranceClaim.hospital_id == Hospital.id
        ).where(InsuranceClaim.id == claim_id).with_for_update(of=InsuranceClaim)

        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        claim, provider, hospital = row

        role = actor.effective_role
        if role == Role.PATIENT:
            patient = await self._patient(actor)
            if claim.patient_id != patient.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        elif role != Role.SYSTEM_ADMIN:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the patient or administrator can edit draft claims")

        if claim.status != "DRAFT":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Only draft claims can be edited; current status is '{claim.status}'",
            )

        if payload.service_date is not None:
            if payload.service_date > date.today():
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Claim service date cannot be in the future",
                )
            claim.service_date = payload.service_date

        if payload.hospital_id is not None:
            hosp = await self.db.get(Hospital, payload.hospital_id)
            if not hosp:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")
            claim.hospital_id = payload.hospital_id
            hospital = hosp

        if payload.amount is not None:
            claim.amount = payload.amount

        if payload.description is not None:
            _, existing_evidence = _decode_description(claim.description)
            claim.description = _encode_description(payload.description, existing_evidence)

        await self.db.commit()
        await self.db.refresh(claim)

        await self._log_audit(actor.id, "CLAIM_UPDATED", "insurance_claim", str(claim.id))
        return self._claim_out(claim, provider, hospital)

    async def submit_claim(self, actor: User, claim_id: uuid.UUID) -> InsuranceClaimOut:
        q = select(InsuranceClaim, InsuranceProvider, Hospital).join(
            InsurancePolicy, InsuranceClaim.policy_id == InsurancePolicy.id
        ).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).outerjoin(
            Hospital, InsuranceClaim.hospital_id == Hospital.id
        ).where(InsuranceClaim.id == claim_id).with_for_update(of=InsuranceClaim)

        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        claim, provider, hospital = row

        role = actor.effective_role
        if role == Role.PATIENT:
            patient = await self._patient(actor)
            if claim.patient_id != patient.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        elif role == Role.INSURANCE_AGENT:
            agent_prov = await self._provider_for_agent(actor)
            if provider.id != agent_prov.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        elif role != Role.SYSTEM_ADMIN:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only patient or authorized insurer/admin can submit claims")

        if claim.status != "DRAFT":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Only draft claims can be submitted; current status is '{claim.status}'",
            )

        claim.status = "SUBMITTED"
        claim.submitted_at = datetime.now(timezone.utc).replace(tzinfo=None)

        await self._record_event(
            actor,
            event_type="CLAIM_SUBMITTED",
            status_str="SUBMITTED",
            message="Claim formally submitted for adjudication",
            claim=claim,
        )
        await self.db.commit()
        await self.db.refresh(claim)

        await self._log_audit(actor.id, "CLAIM_SUBMITTED", "insurance_claim", str(claim.id))
        return self._claim_out(claim, provider, hospital)

    async def cancel_draft_claim(self, actor: User, claim_id: uuid.UUID) -> InsuranceClaimOut:
        q = select(InsuranceClaim, InsuranceProvider, Hospital).join(
            InsurancePolicy, InsuranceClaim.policy_id == InsurancePolicy.id
        ).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).outerjoin(
            Hospital, InsuranceClaim.hospital_id == Hospital.id
        ).where(InsuranceClaim.id == claim_id).with_for_update(of=InsuranceClaim)

        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        claim, provider, hospital = row

        role = actor.effective_role
        if role == Role.PATIENT:
            patient = await self._patient(actor)
            if claim.patient_id != patient.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        elif role == Role.INSURANCE_AGENT:
            agent_prov = await self._provider_for_agent(actor)
            if provider.id != agent_prov.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        elif role != Role.SYSTEM_ADMIN:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only patient or authorized insurer/admin can cancel draft claims")

        if claim.status != "DRAFT":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Only draft claims can be cancelled via this endpoint; current status is '{claim.status}'",
            )

        claim.status = "CANCELLED"
        await self._record_event(
            actor,
            event_type="CLAIM_CANCELLED",
            status_str="CANCELLED",
            message="Claim draft cancelled by applicant",
            claim=claim,
        )
        await self.db.commit()
        await self.db.refresh(claim)

        await self._log_audit(actor.id, "CLAIM_CANCELLED", "insurance_claim", str(claim.id))
        return self._claim_out(claim, provider, hospital)

    async def update_claim_status(
        self, actor: User, claim_id: uuid.UUID, payload: InsuranceClaimStatusPatch
    ) -> InsuranceClaimOut:
        q = select(InsuranceClaim, InsuranceProvider, Hospital).join(
            InsurancePolicy, InsuranceClaim.policy_id == InsurancePolicy.id
        ).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).outerjoin(
            Hospital, InsuranceClaim.hospital_id == Hospital.id
        ).where(InsuranceClaim.id == claim_id).with_for_update(of=InsuranceClaim)

        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        claim, provider, hospital = row

        # Permission check
        role = actor.effective_role
        if role == Role.INSURANCE_AGENT:
            agent_prov = await self._provider_for_agent(actor)
            if provider.id != agent_prov.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
        elif role == Role.HOSPITAL_ADMIN:
            if not hospital or hospital.admin_user_id != actor.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance claim not found")
            if payload.status not in ("UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Hospital staff can only record review and information-request statuses",
                )
        elif role == Role.SYSTEM_ADMIN:
            pass
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to adjust claim adjudication status")

        # State transition validation
        allowed_transitions = CLAIM_TRANSITIONS.get(claim.status, set())
        if payload.status not in allowed_transitions:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Claim cannot transition from '{claim.status}' to '{payload.status}'. Allowed: {sorted(list(allowed_transitions))}",
            )

        claim.status = payload.status
        msg = payload.message or f"Claim status updated to {payload.status.replace('_', ' ').lower()}"
        await self._record_event(
            actor,
            event_type="CLAIM_STATUS_CHANGED",
            status_str=payload.status,
            message=msg,
            claim=claim,
        )
        await self.db.commit()
        await self.db.refresh(claim)

        await self._log_audit(
            actor.id,
            "CLAIM_STATUS_CHANGED",
            "insurance_claim",
            str(claim.id),
            {"status": payload.status, "message": payload.message},
        )
        return self._claim_out(claim, provider, hospital)

    async def get_claim_timeline(self, actor: User, claim_id: uuid.UUID) -> list[InsuranceWorkflowEventOut]:
        # Validate read access first
        await self.get_claim(actor, claim_id)

        q = select(InsuranceWorkflowEvent).where(
            InsuranceWorkflowEvent.claim_id == claim_id
        ).order_by(InsuranceWorkflowEvent.created_at.asc())

        events = (await self.db.execute(q)).scalars().all()
        return [
            InsuranceWorkflowEventOut(
                id=e.id,
                claim_id=e.claim_id,
                preauthorization_id=e.preauthorization_id,
                event_type=e.event_type,
                status=e.status,
                message=e.message,
                created_at=e.created_at,
            )
            for e in events
        ]

    # -----------------------------------------------------------------------
    # Prior Authorizations
    # -----------------------------------------------------------------------

    async def create_preauthorization(
        self, actor: User, payload: InsurancePreAuthorizationIn
    ) -> InsurancePreAuthorizationOut:
        role = actor.effective_role
        agent_provider: InsuranceProvider | None = None
        if role == Role.PATIENT:
            patient = await self._patient(actor)
        elif role == Role.INSURANCE_AGENT:
            agent_provider = await self._provider_for_agent(actor)
            if payload.patient_id:
                patient = await self.db.get(PatientProfile, payload.patient_id)
                if not patient:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
            else:
                pol_lookup = await self.db.get(InsurancePolicy, payload.policy_id)
                if not pol_lookup or pol_lookup.provider_id != agent_provider.id:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance policy not found")
                patient = await self.db.get(PatientProfile, pol_lookup.patient_id)
                if not patient:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
        elif role in (Role.SYSTEM_ADMIN, Role.DOCTOR, Role.HOSPITAL_ADMIN):
            if payload.patient_id:
                patient = await self.db.get(PatientProfile, payload.patient_id)
                if not patient:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
            else:
                pol_lookup = await self.db.get(InsurancePolicy, payload.policy_id)
                if not pol_lookup:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail="patient_id is required when creating prior authorization as staff",
                    )
                patient = await self.db.get(PatientProfile, pol_lookup.patient_id)
                if not patient:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient profile not found")
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized")

        if payload.service_date < date.today():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Pre-authorization service date must be current or future.",
            )

        q = select(InsurancePolicy, InsuranceProvider).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).where(
            InsurancePolicy.id == payload.policy_id,
            InsurancePolicy.patient_id == patient.id,
        )
        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance policy not found for patient")
        policy, provider = row

        if agent_provider and policy.provider_id != agent_provider.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agents can only draft prior authorizations for their own insurance provider policies",
            )

        hospital = await self.db.get(Hospital, payload.hospital_id)
        if not hospital:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found")

        doctor: DoctorProfile | None = None
        if payload.doctor_id:
            doctor = await self.db.get(DoctorProfile, payload.doctor_id)
            if not doctor:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor profile not found")

        # Validate clinical evidence
        evidence = await self._validate_clinical_evidence(
            patient.id,
            patient.user_id,
            appointment_id=payload.appointment_id,
            medical_record_id=payload.medical_record_id,
        )
        full_description = _encode_description(payload.description, evidence if evidence else None)

        req_ref = f"PA-{secrets.token_hex(6).upper()}"
        preauth = InsurancePreAuthorization(
            patient_id=patient.id,
            policy_id=policy.id,
            hospital_id=hospital.id,
            doctor_id=payload.doctor_id,
            request_reference=req_ref,
            service_date=payload.service_date,
            amount=payload.amount,
            status="DRAFT",
            description=full_description,
        )
        self.db.add(preauth)
        await self.db.flush()

        await self._record_event(
            actor,
            event_type="PREAUTH_CREATED",
            status_str="DRAFT",
            message="Prior authorization draft created",
            preauthorization=preauth,
        )
        await self.db.commit()
        await self.db.refresh(preauth)

        await self._log_audit(actor.id, "PREAUTH_CREATED", "insurance_preauthorization", str(preauth.id))
        return self._preauth_out(preauth, provider, hospital, doctor)

    async def list_preauthorizations(
        self,
        actor: User,
        *,
        page: int = 1,
        page_size: int = 20,
        status_filter: str | None = None,
    ) -> InsurancePreAuthorizationListResponse:
        q = select(InsurancePreAuthorization, InsuranceProvider, Hospital, DoctorProfile).join(
            InsurancePolicy, InsurancePreAuthorization.policy_id == InsurancePolicy.id
        ).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).join(
            Hospital, InsurancePreAuthorization.hospital_id == Hospital.id
        ).outerjoin(
            DoctorProfile, InsurancePreAuthorization.doctor_id == DoctorProfile.id
        )

        role = actor.effective_role
        if role == Role.PATIENT:
            patient = await self._patient(actor)
            q = q.where(InsurancePreAuthorization.patient_id == patient.id)
        elif role == Role.INSURANCE_AGENT:
            agent_prov = await self._provider_for_agent(actor)
            q = q.where(InsurancePolicy.provider_id == agent_prov.id)
        elif role == Role.HOSPITAL_ADMIN:
            q = q.where(Hospital.admin_user_id == actor.id)
        elif role == Role.DOCTOR:
            doc_q = select(DoctorProfile).where(DoctorProfile.user_id == actor.id)
            doc = (await self.db.execute(doc_q)).scalar_one_or_none()
            if not doc:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor profile not found")
            q = q.where(InsurancePreAuthorization.doctor_id == doc.id)
        elif role == Role.SYSTEM_ADMIN:
            pass
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized")

        if status_filter:
            q = q.where(InsurancePreAuthorization.status == status_filter)

        count_q = select(func.count()).select_from(q.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        offset = max(0, (page - 1) * page_size)
        q = q.order_by(desc(InsurancePreAuthorization.created_at)).offset(offset).limit(page_size)
        rows = (await self.db.execute(q)).all()

        items = [self._preauth_out(pa, prov, hosp, doc) for pa, prov, hosp, doc in rows]
        return InsurancePreAuthorizationListResponse(items=items, total=total, page=page, page_size=page_size)

    async def get_preauthorization(self, actor: User, preauth_id: uuid.UUID) -> InsurancePreAuthorizationOut:
        q = select(InsurancePreAuthorization, InsuranceProvider, Hospital, DoctorProfile).join(
            InsurancePolicy, InsurancePreAuthorization.policy_id == InsurancePolicy.id
        ).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).join(
            Hospital, InsurancePreAuthorization.hospital_id == Hospital.id
        ).outerjoin(
            DoctorProfile, InsurancePreAuthorization.doctor_id == DoctorProfile.id
        ).where(InsurancePreAuthorization.id == preauth_id).with_for_update(of=InsurancePreAuthorization)

        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
        preauth, provider, hospital, doctor = row

        role = actor.effective_role
        if role == Role.PATIENT:
            patient = await self._patient(actor)
            if preauth.patient_id != patient.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
        elif role == Role.INSURANCE_AGENT:
            agent_prov = await self._provider_for_agent(actor)
            if provider.id != agent_prov.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
        elif role == Role.HOSPITAL_ADMIN:
            if hospital.admin_user_id != actor.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
        elif role == Role.DOCTOR:
            doc_q = select(DoctorProfile).where(DoctorProfile.user_id == actor.id)
            doc = (await self.db.execute(doc_q)).scalar_one_or_none()
            if not doc or (preauth.doctor_id != doc.id and not (await EHRService(self.db).check_doctor_patient_access(doc.id, preauth.patient_id))[0]):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No authorized clinical relationship")
        elif role == Role.SYSTEM_ADMIN:
            pass
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized")

        await self._log_audit(actor.id, "PREAUTH_VIEWED", "insurance_preauthorization", str(preauth.id))
        return self._preauth_out(preauth, provider, hospital, doctor)

    async def submit_preauthorization(self, actor: User, preauth_id: uuid.UUID) -> InsurancePreAuthorizationOut:
        q = select(InsurancePreAuthorization, InsuranceProvider, Hospital, DoctorProfile).join(
            InsurancePolicy, InsurancePreAuthorization.policy_id == InsurancePolicy.id
        ).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).join(
            Hospital, InsurancePreAuthorization.hospital_id == Hospital.id
        ).outerjoin(
            DoctorProfile, InsurancePreAuthorization.doctor_id == DoctorProfile.id
        ).where(InsurancePreAuthorization.id == preauth_id).with_for_update(of=InsurancePreAuthorization)

        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
        preauth, provider, hospital, doctor = row

        role = actor.effective_role
        if role == Role.PATIENT:
            patient = await self._patient(actor)
            if preauth.patient_id != patient.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
        elif role == Role.INSURANCE_AGENT:
            agent_prov = await self._provider_for_agent(actor)
            if provider.id != agent_prov.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
        elif role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.DOCTOR):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized to submit prior authorization")

        if preauth.status != "DRAFT":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Only draft prior authorizations can be submitted; current status is '{preauth.status}'",
            )

        preauth.status = "SUBMITTED"
        preauth.submitted_at = datetime.now(timezone.utc).replace(tzinfo=None)

        await self._record_event(
            actor,
            event_type="PREAUTH_SUBMITTED",
            status_str="SUBMITTED",
            message="Prior authorization submitted for medical necessity review",
            preauthorization=preauth,
        )
        await self.db.commit()
        await self.db.refresh(preauth)

        await self._log_audit(actor.id, "PREAUTH_SUBMITTED", "insurance_preauthorization", str(preauth.id))
        return self._preauth_out(preauth, provider, hospital, doctor)

    async def cancel_draft_preauthorization(
        self, actor: User, preauth_id: uuid.UUID
    ) -> InsurancePreAuthorizationOut:
        q = select(InsurancePreAuthorization, InsuranceProvider, Hospital, DoctorProfile).join(
            InsurancePolicy, InsurancePreAuthorization.policy_id == InsurancePolicy.id
        ).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).join(
            Hospital, InsurancePreAuthorization.hospital_id == Hospital.id
        ).outerjoin(
            DoctorProfile, InsurancePreAuthorization.doctor_id == DoctorProfile.id
        ).where(InsurancePreAuthorization.id == preauth_id).with_for_update(of=InsurancePreAuthorization)

        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
        preauth, provider, hospital, doctor = row

        role = actor.effective_role
        if role == Role.PATIENT:
            patient = await self._patient(actor)
            if preauth.patient_id != patient.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
        elif role == Role.INSURANCE_AGENT:
            agent_prov = await self._provider_for_agent(actor)
            if provider.id != agent_prov.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
        elif role == Role.HOSPITAL_ADMIN:
            if hospital.admin_user_id != actor.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
        elif role not in (Role.SYSTEM_ADMIN, Role.DOCTOR):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized to cancel draft prior authorization",
            )

        if preauth.status != "DRAFT":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Only draft prior authorizations can be cancelled; current status is '{preauth.status}'",
            )

        preauth.status = "CANCELLED"
        await self._record_event(
            actor,
            event_type="PREAUTH_CANCELLED",
            status_str="CANCELLED",
            message="Draft prior authorization cancelled",
            preauthorization=preauth,
        )
        await self.db.commit()
        await self.db.refresh(preauth)

        await self._log_audit(actor.id, "PREAUTH_CANCELLED", "insurance_preauthorization", str(preauth.id))
        return self._preauth_out(preauth, provider, hospital, doctor)

    async def update_preauthorization_status(
        self, actor: User, preauth_id: uuid.UUID, payload: InsurancePreAuthorizationStatusPatch
    ) -> InsurancePreAuthorizationOut:
        q = select(InsurancePreAuthorization, InsuranceProvider, Hospital, DoctorProfile).join(
            InsurancePolicy, InsurancePreAuthorization.policy_id == InsurancePolicy.id
        ).join(
            InsuranceProvider, InsurancePolicy.provider_id == InsuranceProvider.id
        ).join(
            Hospital, InsurancePreAuthorization.hospital_id == Hospital.id
        ).outerjoin(
            DoctorProfile, InsurancePreAuthorization.doctor_id == DoctorProfile.id
        ).where(InsurancePreAuthorization.id == preauth_id).with_for_update(of=InsurancePreAuthorization)

        row = (await self.db.execute(q)).first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
        preauth, provider, hospital, doctor = row

        role = actor.effective_role
        if role == Role.INSURANCE_AGENT:
            agent_prov = await self._provider_for_agent(actor)
            if provider.id != agent_prov.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
        elif role == Role.HOSPITAL_ADMIN:
            if hospital.admin_user_id != actor.id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prior authorization not found")
            if payload.status not in ("UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Hospital staff can only record review and information-request statuses",
                )
        elif role == Role.SYSTEM_ADMIN:
            pass
        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized")

        allowed_transitions = PREAUTH_TRANSITIONS.get(preauth.status, set())
        if payload.status not in allowed_transitions:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Prior authorization cannot transition from '{preauth.status}' to '{payload.status}'. Allowed: {sorted(list(allowed_transitions))}",
            )

        preauth.status = payload.status
        msg = payload.message or f"Prior authorization status updated to {payload.status.replace('_', ' ').lower()}"
        await self._record_event(
            actor,
            event_type="PREAUTH_STATUS_CHANGED",
            status_str=payload.status,
            message=msg,
            preauthorization=preauth,
        )
        await self.db.commit()
        await self.db.refresh(preauth)

        await self._log_audit(
            actor.id,
            "PREAUTH_STATUS_CHANGED",
            "insurance_preauthorization",
            str(preauth.id),
            {"status": payload.status, "message": payload.message},
        )
        return self._preauth_out(preauth, provider, hospital, doctor)

    async def get_preauthorization_timeline(
        self, actor: User, preauth_id: uuid.UUID
    ) -> list[InsuranceWorkflowEventOut]:
        await self.get_preauthorization(actor, preauth_id)

        q = select(InsuranceWorkflowEvent).where(
            InsuranceWorkflowEvent.preauthorization_id == preauth_id
        ).order_by(InsuranceWorkflowEvent.created_at.asc())

        events = (await self.db.execute(q)).scalars().all()
        return [
            InsuranceWorkflowEventOut(
                id=e.id,
                claim_id=e.claim_id,
                preauthorization_id=e.preauthorization_id,
                event_type=e.event_type,
                status=e.status,
                message=e.message,
                created_at=e.created_at,
            )
            for e in events
        ]

    # -----------------------------------------------------------------------
    # Operational Summary
    # -----------------------------------------------------------------------

    async def get_insurance_summary(self, actor: User) -> InsuranceSummaryOut:
        today = date.today()
        expiring_threshold = date.fromordinal(today.toordinal() + 30)
        role = actor.effective_role

        if role == Role.PATIENT:
            patient = await self._patient(actor)
            active_policies = (await self.db.execute(
                select(func.count(InsurancePolicy.id)).where(
                    InsurancePolicy.patient_id == patient.id,
                    InsurancePolicy.status == "ACTIVE",
                )
            )).scalar_one()

            expiring_policies = (await self.db.execute(
                select(func.count(InsurancePolicy.id)).where(
                    InsurancePolicy.patient_id == patient.id,
                    InsurancePolicy.status == "ACTIVE",
                    InsurancePolicy.end_date.is_not(None),
                    InsurancePolicy.end_date >= today,
                    InsurancePolicy.end_date <= expiring_threshold,
                )
            )).scalar_one()

            total_claims = (await self.db.execute(
                select(func.count(InsuranceClaim.id)).where(
                    InsuranceClaim.patient_id == patient.id,
                )
            )).scalar_one()

            pending_claims = (await self.db.execute(
                select(func.count(InsuranceClaim.id)).where(
                    InsuranceClaim.patient_id == patient.id,
                    InsuranceClaim.status.in_(["SUBMITTED", "UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"]),
                )
            )).scalar_one()

            pending_preauths = (await self.db.execute(
                select(func.count(InsurancePreAuthorization.id)).where(
                    InsurancePreAuthorization.patient_id == patient.id,
                    InsurancePreAuthorization.status.in_(["SUBMITTED", "UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"]),
                )
            )).scalar_one()

        elif role == Role.INSURANCE_AGENT:
            provider = await self._provider_for_agent(actor)
            active_policies = (await self.db.execute(
                select(func.count(InsurancePolicy.id)).where(
                    InsurancePolicy.provider_id == provider.id,
                    InsurancePolicy.status == "ACTIVE",
                )
            )).scalar_one()

            expiring_policies = (await self.db.execute(
                select(func.count(InsurancePolicy.id)).where(
                    InsurancePolicy.provider_id == provider.id,
                    InsurancePolicy.status == "ACTIVE",
                    InsurancePolicy.end_date.is_not(None),
                    InsurancePolicy.end_date >= today,
                    InsurancePolicy.end_date <= expiring_threshold,
                )
            )).scalar_one()

            total_claims = (await self.db.execute(
                select(func.count(InsuranceClaim.id)).join(
                    InsurancePolicy, InsuranceClaim.policy_id == InsurancePolicy.id
                ).where(
                    InsurancePolicy.provider_id == provider.id,
                )
            )).scalar_one()

            pending_claims = (await self.db.execute(
                select(func.count(InsuranceClaim.id)).join(
                    InsurancePolicy, InsuranceClaim.policy_id == InsurancePolicy.id
                ).where(
                    InsurancePolicy.provider_id == provider.id,
                    InsuranceClaim.status.in_(["SUBMITTED", "UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"]),
                )
            )).scalar_one()

            pending_preauths = (await self.db.execute(
                select(func.count(InsurancePreAuthorization.id)).join(
                    InsurancePolicy, InsurancePreAuthorization.policy_id == InsurancePolicy.id
                ).where(
                    InsurancePolicy.provider_id == provider.id,
                    InsurancePreAuthorization.status.in_(["SUBMITTED", "UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"]),
                )
            )).scalar_one()

        elif role == Role.SYSTEM_ADMIN:
            active_policies = (await self.db.execute(
                select(func.count(InsurancePolicy.id)).where(
                    InsurancePolicy.status == "ACTIVE",
                )
            )).scalar_one()

            expiring_policies = (await self.db.execute(
                select(func.count(InsurancePolicy.id)).where(
                    InsurancePolicy.status == "ACTIVE",
                    InsurancePolicy.end_date.is_not(None),
                    InsurancePolicy.end_date >= today,
                    InsurancePolicy.end_date <= expiring_threshold,
                )
            )).scalar_one()

            total_claims = (await self.db.execute(
                select(func.count(InsuranceClaim.id))
            )).scalar_one()

            pending_claims = (await self.db.execute(
                select(func.count(InsuranceClaim.id)).where(
                    InsuranceClaim.status.in_(["SUBMITTED", "UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"]),
                )
            )).scalar_one()

            pending_preauths = (await self.db.execute(
                select(func.count(InsurancePreAuthorization.id)).where(
                    InsurancePreAuthorization.status.in_(["SUBMITTED", "UNDER_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED"]),
                )
            )).scalar_one()

        else:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insurance summary not available for this role")

        return InsuranceSummaryOut(
            active_policies=active_policies,
            total_claims=total_claims,
            pending_claims=pending_claims,
            pending_preauthorizations=pending_preauths,
            expiring_policies=expiring_policies,
        )
