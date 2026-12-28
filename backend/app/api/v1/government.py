import uuid

from fastapi import APIRouter, Query

from app.core.dependencies import CurrentUser, DB
from app.schemas.common import ok, paged
from app.schemas.government import (
    EligibilityCheckRequest,
    GovernmentResourceCreate,
    GovernmentSchemeCreate,
    GovernmentSchemeUpdate,
    HospitalFinderOut,
    SchemeVerificationUpdate,
)
from app.services.government import GovernmentService

router = APIRouter(prefix="/government", tags=["Government Healthcare"])


@router.get("/schemes")
async def list_schemes(
    db: DB,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=200),
    category: str | None = Query(None, max_length=80),
    region: str | None = Query(None, max_length=160),
    target_group: str | None = Query(None, max_length=200),
    include_inactive: bool = False,
):
    items, total = await GovernmentService(db).list_schemes(
        user,
        page=page,
        limit=limit,
        search=search,
        category=category,
        region=region,
        target_group=target_group,
        include_inactive=include_inactive,
    )
    return paged(items, page, limit, total)


@router.get("/schemes/{scheme_id}")
async def get_scheme(scheme_id: uuid.UUID, db: DB, user: CurrentUser):
    return ok(await GovernmentService(db).get_scheme(user, scheme_id))


@router.get("/schemes/{scheme_id}/revisions")
async def scheme_revisions(scheme_id: uuid.UUID, db: DB, user: CurrentUser):
    return ok(await GovernmentService(db).revisions(user, scheme_id))


@router.post("/schemes/{scheme_id}/eligibility-check")
async def check_eligibility(
    scheme_id: uuid.UUID,
    data: EligibilityCheckRequest,
    db: DB,
    user: CurrentUser,
):
    return ok(
        await GovernmentService(db).check_eligibility(user, scheme_id, data),
        "Informational estimate only; official eligibility must be confirmed with the source",
    )


@router.get("/hospitals")
async def government_hospitals(
    db: DB,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=200),
    city: str | None = Query(None, max_length=120),
    state: str | None = Query(None, max_length=120),
    department_or_service: str | None = Query(None, max_length=120),
    emergency: bool | None = None,
    latitude: float | None = Query(None, ge=-90, le=90),
    longitude: float | None = Query(None, ge=-180, le=180),
):
    items, total = await GovernmentService(db).hospitals(
        page=page,
        limit=limit,
        search=search,
        city=city,
        state=state,
        department_or_service=department_or_service,
        emergency=emergency,
        latitude=latitude,
        longitude=longitude,
    )
    return paged(
        [HospitalFinderOut.model_validate(item) for item in items],
        page,
        limit,
        total,
    )


@router.get("/resources")
async def list_resources(
    db: DB,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    category: str | None = Query(None, max_length=80),
    search: str | None = Query(None, max_length=200),
    include_inactive: bool = False,
):
    items, total = await GovernmentService(db).list_resources(
        user,
        page=page,
        limit=limit,
        category=category,
        search=search,
        include_inactive=include_inactive,
    )
    return paged(items, page, limit, total)


@router.post("/admin/schemes", status_code=201)
async def create_scheme(data: GovernmentSchemeCreate, db: DB, user: CurrentUser):
    return ok(await GovernmentService(db).create_scheme(user, data), "Scheme information recorded")


@router.put("/admin/schemes/{scheme_id}")
async def update_scheme(
    scheme_id: uuid.UUID,
    data: GovernmentSchemeUpdate,
    db: DB,
    user: CurrentUser,
):
    return ok(
        await GovernmentService(db).update_scheme(user, scheme_id, data),
        "Scheme information updated and versioned",
    )


@router.patch("/admin/schemes/{scheme_id}/verification")
async def update_scheme_verification(
    scheme_id: uuid.UUID,
    data: SchemeVerificationUpdate,
    db: DB,
    user: CurrentUser,
):
    return ok(
        await GovernmentService(db).update_verification(user, scheme_id, data),
        "Scheme verification information updated",
    )


@router.post("/admin/resources", status_code=201)
async def create_resource(data: GovernmentResourceCreate, db: DB, user: CurrentUser):
    return ok(
        await GovernmentService(db).create_resource(user, data),
        "Government health resource recorded",
    )


@router.put("/admin/resources/{resource_id}")
async def update_resource(
    resource_id: uuid.UUID,
    data: GovernmentResourceCreate,
    db: DB,
    user: CurrentUser,
):
    return ok(
        await GovernmentService(db).update_resource(user, resource_id, data),
        "Government health resource updated",
    )
