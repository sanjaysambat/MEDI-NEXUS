"""MediNexus AI API v2 - Insurance & Claims Processing Router.

Provides secure REST endpoints for:
- Insurance provider discovery & administrative onboarding
- Patient policy registration & coverage verification
- Benefit eligibility checks with deferred external clearinghouse notice
- Claims lifecycle management (Draft, Submission, Review, Cancellation, Adjudication)
- Prior authorization requests & workflow tracking
- Audit event streams & operational metrics
"""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.insurance import (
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
    InsuranceProviderStatusUpdate,
    InsuranceSummaryOut,
    InsuranceWorkflowEventOut,
)
from app.services.insurance import InsuranceService

router = APIRouter()


# ---------------------------------------------------------------------------
# 1. Insurance Providers
# ---------------------------------------------------------------------------


@router.get(
    "/patients",
    summary="List scoped patients for insurance workspace",
    description="Returns safe patient references matching caller scope and optional search filter.",
)
async def list_insurance_patients(
    search: str | None = Query(default=None, description="Optional search by name or email"),
    current_user: User = Depends(require_roles(Role.INSURANCE_AGENT, Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    service = InsuranceService(db)
    return await service.list_scoped_patients(current_user, search=search)


@router.get(
    "/providers",
    response_model=list[InsuranceProviderOut],
    summary="List insurance providers",
    description="Returns registered insurance providers. Non-admins only see verified organizations.",
)
async def list_providers(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[InsuranceProviderOut]:
    service = InsuranceService(db)
    return await service.list_providers(current_user)


@router.post(
    "/providers",
    response_model=InsuranceProviderOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register insurance provider (Admin)",
    description="Registers a new healthcare insurance provider organization. System administrator only.",
)
async def create_provider(
    payload: InsuranceProviderIn,
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InsuranceProviderOut:
    service = InsuranceService(db)
    return await service.create_provider(current_user, payload)


@router.patch(
    "/providers/{provider_id}/status",
    response_model=InsuranceProviderOut,
    summary="Update provider verification status (Admin)",
    description="Verifies or suspends an insurance provider. System administrator only.",
)
async def update_provider_status(
    provider_id: uuid.UUID,
    payload: InsuranceProviderStatusUpdate,
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InsuranceProviderOut:
    service = InsuranceService(db)
    return await service.set_provider_status(current_user, provider_id, payload.verification_status)


# ---------------------------------------------------------------------------
# 2. Insurance Operational Summary
# ---------------------------------------------------------------------------


@router.get(
    "/summary",
    response_model=InsuranceSummaryOut,
    summary="Insurance operations metrics summary",
    description="Returns aggregate counts of active policies, pending claims, and authorizations scoped to caller role.",
)
async def get_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InsuranceSummaryOut:
    service = InsuranceService(db)
    return await service.get_insurance_summary(current_user)


# ---------------------------------------------------------------------------
# 3. Policies & Coverage
# ---------------------------------------------------------------------------


@router.get(
    "/policies",
    response_model=InsurancePolicyListResponse,
    summary="List insurance policies",
    description="Lists coverage policies. Patients view own policies; agents view provider policies; clinicians view linked patients.",
)
async def list_policies(
    patient_id: uuid.UUID | None = Query(default=None, description="Filter by target patient profile UUID"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InsurancePolicyListResponse:
    service = InsuranceService(db)
    return await service.list_policies(current_user, patient_id=patient_id, page=page, page_size=page_size)


@router.post(
    "/policies",
    response_model=InsurancePolicyOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register insurance policy",
    description="Creates a new insurance coverage contract for a patient. Policy number is masked for security.",
)
async def create_policy(
    payload: InsurancePolicyIn,
    current_user: User = Depends(require_roles(Role.PATIENT, Role.INSURANCE_AGENT, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InsurancePolicyOut:
    service = InsuranceService(db)
    return await service.create_policy(current_user, payload)


@router.get(
    "/policies/{policy_id}",
    response_model=InsurancePolicyOut,
    summary="Get insurance policy details",
    description="Retrieves a specific policy with coverage details and local eligibility status.",
)
async def get_policy(
    policy_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InsurancePolicyOut:
    service = InsuranceService(db)
    return await service.get_policy(current_user, policy_id)


# ---------------------------------------------------------------------------
# 4. Eligibility Check
# ---------------------------------------------------------------------------


@router.post(
    "/eligibility-check",
    response_model=EligibilityCheckOut,
    summary="Verify insurance coverage and benefit eligibility",
    description="Evaluates patient policy terms against service criteria. Returns formal adjudication disclaimer.",
)
async def check_eligibility(
    payload: EligibilityCheckIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EligibilityCheckOut:
    service = InsuranceService(db)
    return await service.check_eligibility(current_user, payload)


# ---------------------------------------------------------------------------
# 5. Claims Processing
# ---------------------------------------------------------------------------


@router.get(
    "/claims",
    response_model=InsuranceClaimListResponse,
    summary="List insurance claims",
    description="Retrieves paginated insurance claims with role-based visibility filters.",
)
async def list_claims(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None, description="Filter by status (e.g. DRAFT, SUBMITTED, APPROVED)"),
    claim_type: str | None = Query(default=None, description="Filter by claim type (CASHLESS, REIMBURSEMENT, PHARMACY)"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InsuranceClaimListResponse:
    service = InsuranceService(db)
    return await service.list_claims(
        current_user,
        page=page,
        page_size=page_size,
        status_filter=status,
        claim_type_filter=claim_type,
    )


@router.post(
    "/claims",
    response_model=InsuranceClaimOut,
    status_code=status.HTTP_201_CREATED,
    summary="Draft insurance claim",
    description="Creates a new insurance claim draft with optional clinical evidence linkage.",
)
async def create_claim(
    payload: InsuranceClaimIn,
    current_user: User = Depends(
        require_roles(Role.PATIENT, Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.INSURANCE_AGENT, Role.SYSTEM_ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> InsuranceClaimOut:
    service = InsuranceService(db)
    return await service.create_claim(current_user, payload)


@router.get(
    "/claims/{claim_id}",
    response_model=InsuranceClaimOut,
    summary="Get insurance claim details",
    description="Retrieves claim record including adjudication status and associated clinical evidence references.",
)
async def get_claim(
    claim_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InsuranceClaimOut:
    service = InsuranceService(db)
    return await service.get_claim(current_user, claim_id)


@router.patch(
    "/claims/{claim_id}",
    response_model=InsuranceClaimOut,
    summary="Update draft claim",
    description="Modifies editable details of a draft claim. Only allowed while claim is in DRAFT status.",
)
async def update_draft_claim(
    claim_id: uuid.UUID,
    payload: InsuranceClaimPatch,
    current_user: User = Depends(require_roles(Role.PATIENT, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InsuranceClaimOut:
    service = InsuranceService(db)
    return await service.update_draft_claim(current_user, claim_id, payload)


@router.post(
    "/claims/{claim_id}/submit",
    response_model=InsuranceClaimOut,
    summary="Submit draft claim",
    description="Formally submits a draft claim for insurer adjudication.",
)
async def submit_claim(
    claim_id: uuid.UUID,
    current_user: User = Depends(require_roles(Role.PATIENT, Role.INSURANCE_AGENT, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InsuranceClaimOut:
    service = InsuranceService(db)
    return await service.submit_claim(current_user, claim_id)


@router.post(
    "/claims/{claim_id}/cancel",
    response_model=InsuranceClaimOut,
    summary="Cancel draft claim",
    description="Cancels an unsubmitted draft claim.",
)
async def cancel_draft_claim(
    claim_id: uuid.UUID,
    current_user: User = Depends(require_roles(Role.PATIENT, Role.INSURANCE_AGENT, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InsuranceClaimOut:
    service = InsuranceService(db)
    return await service.cancel_draft_claim(current_user, claim_id)


@router.patch(
    "/claims/{claim_id}/status",
    response_model=InsuranceClaimOut,
    summary="Update claim adjudication status",
    description="Advances claim through the formal status machine (UNDER_REVIEW, APPROVED, REJECTED, SETTLED).",
)
async def update_claim_status(
    claim_id: uuid.UUID,
    payload: InsuranceClaimStatusPatch,
    current_user: User = Depends(require_roles(Role.INSURANCE_AGENT, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InsuranceClaimOut:
    service = InsuranceService(db)
    return await service.update_claim_status(current_user, claim_id, payload)


@router.get(
    "/claims/{claim_id}/timeline",
    response_model=list[InsuranceWorkflowEventOut],
    summary="Get claim audit lifecycle timeline",
    description="Chronological event log of claim drafting, submissions, reviews, and status transitions.",
)
async def get_claim_timeline(
    claim_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[InsuranceWorkflowEventOut]:
    service = InsuranceService(db)
    return await service.get_claim_timeline(current_user, claim_id)


# ---------------------------------------------------------------------------
# 6. Prior Authorizations
# ---------------------------------------------------------------------------


@router.get(
    "/preauthorizations",
    response_model=InsurancePreAuthorizationListResponse,
    summary="List prior authorization requests",
    description="Retrieves paginated prior authorizations matching caller's access scope.",
)
async def list_preauthorizations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None, description="Filter by status (DRAFT, SUBMITTED, APPROVED, etc.)"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InsurancePreAuthorizationListResponse:
    service = InsuranceService(db)
    return await service.list_preauthorizations(current_user, page=page, page_size=page_size, status_filter=status)


@router.post(
    "/preauthorizations",
    response_model=InsurancePreAuthorizationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Draft prior authorization request",
    description="Creates a new prior authorization request for upcoming medical procedures or hospital admission.",
)
async def create_preauthorization(
    payload: InsurancePreAuthorizationIn,
    current_user: User = Depends(
        require_roles(Role.PATIENT, Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.INSURANCE_AGENT, Role.SYSTEM_ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> InsurancePreAuthorizationOut:
    service = InsuranceService(db)
    return await service.create_preauthorization(current_user, payload)


@router.get(
    "/preauthorizations/{preauth_id}",
    response_model=InsurancePreAuthorizationOut,
    summary="Get prior authorization details",
    description="Retrieves a specific prior authorization record.",
)
async def get_preauthorization(
    preauth_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InsurancePreAuthorizationOut:
    service = InsuranceService(db)
    return await service.get_preauthorization(current_user, preauth_id)


@router.post(
    "/preauthorizations/{preauth_id}/submit",
    response_model=InsurancePreAuthorizationOut,
    summary="Submit prior authorization request",
    description="Submits a draft prior authorization for payer medical necessity review.",
)
async def submit_preauthorization(
    preauth_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(Role.PATIENT, Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.INSURANCE_AGENT, Role.SYSTEM_ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> InsurancePreAuthorizationOut:
    service = InsuranceService(db)
    return await service.submit_preauthorization(current_user, preauth_id)


@router.post(
    "/preauthorizations/{preauth_id}/cancel",
    response_model=InsurancePreAuthorizationOut,
    summary="Cancel draft prior authorization request",
    description="Cancels an unsubmitted draft prior authorization.",
)
async def cancel_draft_preauthorization(
    preauth_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(Role.PATIENT, Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.INSURANCE_AGENT, Role.SYSTEM_ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> InsurancePreAuthorizationOut:
    service = InsuranceService(db)
    return await service.cancel_draft_preauthorization(current_user, preauth_id)


@router.patch(
    "/preauthorizations/{preauth_id}/status",
    response_model=InsurancePreAuthorizationOut,
    summary="Update prior authorization review status",
    description="Advances prior authorization status through adjudication states.",
)
async def update_preauthorization_status(
    preauth_id: uuid.UUID,
    payload: InsurancePreAuthorizationStatusPatch,
    current_user: User = Depends(require_roles(Role.INSURANCE_AGENT, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> InsurancePreAuthorizationOut:
    service = InsuranceService(db)
    return await service.update_preauthorization_status(current_user, preauth_id, payload)


@router.get(
    "/preauthorizations/{preauth_id}/timeline",
    response_model=list[InsuranceWorkflowEventOut],
    summary="Get prior authorization audit timeline",
    description="Chronological event log of prior authorization lifecycle transitions.",
)
async def get_preauthorization_timeline(
    preauth_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[InsuranceWorkflowEventOut]:
    service = InsuranceService(db)
    return await service.get_preauthorization_timeline(current_user, preauth_id)
