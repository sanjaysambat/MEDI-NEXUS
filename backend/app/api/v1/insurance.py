import uuid

from fastapi import APIRouter, Query

from app.core.dependencies import CurrentUser, DB
from app.schemas.common import ok
from app.schemas.insurance import (
    InsuranceClaimCreate,
    InsuranceClaimStatusUpdate,
    InsuranceClaimUpdate,
    InsurancePolicyCreate,
    InsurancePreAuthorizationCreate,
    InsurancePreAuthorizationStatusUpdate,
    InsuranceProviderCreate,
    InsuranceProviderStatusUpdate,
)
from app.services.insurance import InsuranceService

router = APIRouter(prefix="/insurance", tags=["Insurance"])


@router.get("/providers")
async def list_providers(db: DB, user: CurrentUser):
    return ok(await InsuranceService(db).list_providers(user))


@router.post("/providers", status_code=201)
async def create_provider(data: InsuranceProviderCreate, db: DB, user: CurrentUser):
    provider = await InsuranceService(db).create_provider(user, data)
    return ok(provider, "Provider information recorded for platform use")


@router.patch("/providers/{provider_id}/status")
async def update_provider_status(
    provider_id: uuid.UUID,
    data: InsuranceProviderStatusUpdate,
    db: DB,
    user: CurrentUser,
):
    provider = await InsuranceService(db).set_provider_status(
        user, provider_id, data.verification_status
    )
    return ok(provider, "Provider status updated")


@router.get("/summary")
async def summary(db: DB, user: CurrentUser):
    return ok(await InsuranceService(db).summary(user))


@router.get("/policies")
async def list_policies(db: DB, user: CurrentUser):
    return ok(await InsuranceService(db).list_policies(user))


@router.post("/policies", status_code=201)
async def create_policy(data: InsurancePolicyCreate, db: DB, user: CurrentUser):
    policy = await InsuranceService(db).create_policy(user, data)
    return ok(policy, "Policy information recorded")


@router.get("/policies/{policy_id}")
async def get_policy(policy_id: uuid.UUID, db: DB, user: CurrentUser):
    return ok(await InsuranceService(db).get_policy(user, policy_id))


@router.get("/claims")
async def list_claims(
    db: DB,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=50),
):
    claims, total = await InsuranceService(db).list_claims(user, page, limit)
    return {
        "success": True,
        "data": claims,
        "meta": {"page": page, "limit": limit, "total": total},
        "message": "Request completed successfully",
    }


@router.post("/claims", status_code=201)
async def create_claim(data: InsuranceClaimCreate, db: DB, user: CurrentUser):
    claim = await InsuranceService(db).create_claim(user, data)
    return ok(claim, "Claim draft created")


@router.get("/claims/{claim_id}")
async def get_claim(claim_id: uuid.UUID, db: DB, user: CurrentUser):
    return ok(await InsuranceService(db).get_claim(user, claim_id))


@router.patch("/claims/{claim_id}")
async def update_claim(
    claim_id: uuid.UUID,
    data: InsuranceClaimUpdate,
    db: DB,
    user: CurrentUser,
):
    claim = await InsuranceService(db).update_draft_claim(user, claim_id, data)
    return ok(claim, "Draft claim updated")


@router.post("/claims/{claim_id}/submit")
async def submit_claim(claim_id: uuid.UUID, db: DB, user: CurrentUser):
    claim = await InsuranceService(db).submit_claim(user, claim_id)
    return ok(claim, "Claim submitted to the platform workflow")


@router.post("/claims/{claim_id}/cancel")
async def cancel_claim(claim_id: uuid.UUID, db: DB, user: CurrentUser):
    claim = await InsuranceService(db).cancel_draft_claim(user, claim_id)
    return ok(claim, "Draft claim cancelled")


@router.patch("/claims/{claim_id}/status")
async def update_claim_status(
    claim_id: uuid.UUID,
    data: InsuranceClaimStatusUpdate,
    db: DB,
    user: CurrentUser,
):
    claim = await InsuranceService(db).update_claim_status(
        user, claim_id, data.status
    )
    return ok(claim, "Claim status recorded in the platform workflow")


@router.get("/claims/{claim_id}/timeline")
async def claim_timeline(claim_id: uuid.UUID, db: DB, user: CurrentUser):
    return ok(await InsuranceService(db).claim_timeline(user, claim_id))


@router.get("/preauthorizations")
async def list_preauthorizations(db: DB, user: CurrentUser):
    return ok(await InsuranceService(db).list_preauthorizations(user))


@router.post("/preauthorizations", status_code=201)
async def create_preauthorization(
    data: InsurancePreAuthorizationCreate,
    db: DB,
    user: CurrentUser,
):
    request = await InsuranceService(db).create_preauthorization(user, data)
    return ok(request, "Preauthorization draft created")


@router.get("/preauthorizations/{request_id}")
async def get_preauthorization(
    request_id: uuid.UUID, db: DB, user: CurrentUser
):
    return ok(await InsuranceService(db).get_preauthorization(user, request_id))


@router.post("/preauthorizations/{request_id}/submit")
async def submit_preauthorization(
    request_id: uuid.UUID, db: DB, user: CurrentUser
):
    request = await InsuranceService(db).submit_preauthorization(user, request_id)
    return ok(request, "Preauthorization submitted to the platform workflow")


@router.patch("/preauthorizations/{request_id}/status")
async def update_preauthorization_status(
    request_id: uuid.UUID,
    data: InsurancePreAuthorizationStatusUpdate,
    db: DB,
    user: CurrentUser,
):
    request = await InsuranceService(db).update_preauthorization_status(
        user, request_id, data.status
    )
    return ok(request, "Preauthorization status recorded in the platform workflow")


@router.get("/preauthorizations/{request_id}/timeline")
async def preauthorization_timeline(
    request_id: uuid.UUID, db: DB, user: CurrentUser
):
    return ok(
        await InsuranceService(db).preauthorization_timeline(user, request_id)
    )
