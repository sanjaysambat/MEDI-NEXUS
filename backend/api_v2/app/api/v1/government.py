"""MediNexus AI API v2 - Government Healthcare Router.

Public health scheme directory, informational eligibility evaluation,
public hospital discovery, and administrative version management.
"""

from typing import Annotated, Any
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_optional_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.government import (
    EligibilityCheckRequest,
    EligibilityCheckResponse,
    GovernmentHospitalListResponse,
    GovernmentResourceCreate,
    GovernmentResourceListResponse,
    GovernmentResourceResponse,
    GovernmentSchemeCreate,
    GovernmentSchemeListResponse,
    GovernmentSchemeResponse,
    GovernmentSchemeRevisionResponse,
    GovernmentSchemeUpdate,
    PaginationMeta,
    SchemeVerificationUpdate,
)
from app.services.government import GovernmentService

router = APIRouter()


# ---------------------------------------------------------------------------
# Public Scheme Directory & Revisions
# ---------------------------------------------------------------------------


@router.get(
    "/schemes",
    response_model=GovernmentSchemeListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Government Healthcare Schemes",
    description="Publicly discover and filter official health assistance, insurance, and welfare schemes.",
)
async def list_schemes(
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User | None, Depends(get_optional_current_user)] = None,
    page: int = Query(default=1, ge=1, description="Page number"),
    limit: int = Query(default=20, ge=1, le=100, description="Items per page (1-100)"),
    search: str | None = Query(default=None, max_length=200, description="Keyword search in name, description, benefits"),
    category: str | None = Query(default=None, max_length=80, description="Category filter"),
    region: str | None = Query(default=None, max_length=160, description="State or jurisdiction filter"),
    target_group: str | None = Query(default=None, max_length=200, description="Target beneficiary group filter"),
    include_inactive: bool = Query(default=False, description="Admin-only: include inactive/archived schemes"),
) -> GovernmentSchemeListResponse:
    """Retrieve paginated government schemes catalog."""
    service = GovernmentService(db)
    items, total = await service.list_schemes(
        user=user,
        page=page,
        limit=limit,
        search=search,
        category=category,
        region=region,
        target_group=target_group,
        include_inactive=include_inactive,
    )
    return GovernmentSchemeListResponse(
        success=True,
        message="Government healthcare schemes retrieved successfully",
        data=items,
        items=items,
        meta=PaginationMeta(page=page, limit=limit, total=total),
        page=page,
        page_size=limit,
        total=total,
    )


@router.get(
    "/schemes/search",
    response_model=GovernmentSchemeListResponse,
    status_code=status.HTTP_200_OK,
    summary="Search Government Healthcare Schemes",
    description="Convenience search endpoint for government schemes matching keyword queries.",
)
async def search_schemes(
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User | None, Depends(get_optional_current_user)] = None,
    q: str | None = Query(default=None, max_length=200, description="Search query"),
    search: str | None = Query(default=None, max_length=200, description="Search query alias"),
    category: str | None = Query(default=None, max_length=80, description="Category filter"),
    region: str | None = Query(default=None, max_length=160, description="State or jurisdiction filter"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
) -> GovernmentSchemeListResponse:
    """Search schemes by keyword query."""
    service = GovernmentService(db)
    query_term = q or search
    items, total = await service.list_schemes(
        user=user,
        page=page,
        limit=limit,
        search=query_term,
        category=category,
        region=region,
        include_inactive=False,
    )
    return GovernmentSchemeListResponse(
        success=True,
        message="Government healthcare schemes search completed",
        data=items,
        items=items,
        meta=PaginationMeta(page=page, limit=limit, total=total),
        page=page,
        page_size=limit,
        total=total,
    )


@router.get(
    "/categories",
    status_code=status.HTTP_200_OK,
    summary="List Government Scheme Categories",
    description="Returns distinct registered scheme categories for frontend filter dropdowns.",
)
async def list_categories(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Retrieve distinct scheme categories."""
    service = GovernmentService(db)
    categories = await service.get_categories()
    return {
        "success": True,
        "message": "Scheme categories retrieved successfully",
        "data": categories,
        "categories": categories,
    }


@router.get(
    "/schemes/{scheme_id}",
    status_code=status.HTTP_200_OK,
    summary="Get Government Scheme Details",
    description="Retrieve details of a government scheme by ID.",
)
async def get_scheme(
    scheme_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User | None, Depends(get_optional_current_user)] = None,
) -> dict[str, Any]:
    """Fetch single government scheme detail."""
    service = GovernmentService(db)
    scheme = await service.get_scheme(user, scheme_id)
    scheme_dict = scheme.model_dump(mode="json", by_alias=True)
    return {
        "success": True,
        "message": "Government scheme retrieved successfully",
        "data": scheme_dict,
        **scheme_dict,
    }


@router.get(
    "/schemes/{scheme_id}/revisions",
    status_code=status.HTTP_200_OK,
    summary="Get Scheme Revision History",
    description="Inspect audit history of previous versions and revisions for a government scheme.",
)
async def scheme_revisions(
    scheme_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User | None, Depends(get_optional_current_user)] = None,
) -> dict[str, Any]:
    """Fetch historical version snapshots for a scheme."""
    service = GovernmentService(db)
    revisions = await service.revisions(user, scheme_id)
    rev_dicts = [r.model_dump(mode="json", by_alias=True) for r in revisions]
    return {
        "success": True,
        "message": "Scheme revisions retrieved successfully",
        "data": rev_dicts,
        "revisions": rev_dicts,
    }


@router.post(
    "/schemes/{scheme_id}/eligibility-check",
    status_code=status.HTTP_200_OK,
    summary="Informational Eligibility Evaluation",
    description="Check user-provided answers against non-binding configured eligibility rules without storing PHI.",
)
async def check_eligibility(
    scheme_id: uuid.UUID,
    data: EligibilityCheckRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User | None, Depends(get_optional_current_user)] = None,
) -> dict[str, Any]:
    """Evaluate informational eligibility estimate."""
    service = GovernmentService(db)
    eval_res = await service.check_eligibility(user, scheme_id, data)
    res_dict = eval_res.model_dump(mode="json", by_alias=True)
    return {
        "success": True,
        "message": "Informational estimate only; official eligibility must be confirmed with the source",
        "data": res_dict,
        **res_dict,
    }


# ---------------------------------------------------------------------------
# Public Hospitals & Health Resources
# ---------------------------------------------------------------------------


@router.get(
    "/hospitals",
    response_model=GovernmentHospitalListResponse,
    status_code=status.HTTP_200_OK,
    summary="Discover Public Government Hospitals",
    description="Discover verified public government hospital facilities with location and service filters.",
)
async def government_hospitals(
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=200),
    city: str | None = Query(default=None, max_length=120),
    state: str | None = Query(default=None, max_length=120),
    department_or_service: str | None = Query(default=None, max_length=120),
    emergency: bool | None = Query(default=None),
    latitude: float | None = Query(default=None, ge=-90, le=90),
    longitude: float | None = Query(default=None, ge=-180, le=180),
) -> GovernmentHospitalListResponse:
    """Retrieve public government hospitals."""
    service = GovernmentService(db)
    items, total = await service.hospitals(
        page=page,
        limit=limit,
        search=search,
        city=city,
        state_param=state,
        department_or_service=department_or_service,
        emergency=emergency,
        latitude=latitude,
        longitude=longitude,
    )
    return GovernmentHospitalListResponse(
        success=True,
        message="Government hospitals retrieved successfully",
        data=items,
        items=items,
        meta=PaginationMeta(page=page, limit=limit, total=total),
        page=page,
        page_size=limit,
        total=total,
    )


@router.get(
    "/resources",
    response_model=GovernmentResourceListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Government Health Resources",
    description="Discover government public health advisories, portals, and emergency helplines.",
)
async def list_resources(
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User | None, Depends(get_optional_current_user)] = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    category: str | None = Query(default=None, max_length=80),
    search: str | None = Query(default=None, max_length=200),
    include_inactive: bool = Query(default=False),
) -> GovernmentResourceListResponse:
    """Retrieve public government health resources."""
    service = GovernmentService(db)
    items, total = await service.list_resources(
        user=user,
        page=page,
        limit=limit,
        category=category,
        search=search,
        include_inactive=include_inactive,
    )
    return GovernmentResourceListResponse(
        success=True,
        message="Government health resources retrieved successfully",
        data=items,
        items=items,
        meta=PaginationMeta(page=page, limit=limit, total=total),
        page=page,
        page_size=limit,
        total=total,
    )


# ---------------------------------------------------------------------------
# Administrative Management (require_roles(Role.SYSTEM_ADMIN))
# ---------------------------------------------------------------------------


@router.post(
    "/admin/schemes",
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Create Government Scheme",
    description="Record a new government healthcare assistance scheme with source verification.",
)
async def create_scheme(
    data: GovernmentSchemeCreate,
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Administrative creation of scheme."""
    service = GovernmentService(db)
    scheme = await service.create_scheme(current_user, data)
    scheme_dict = scheme.model_dump(mode="json", by_alias=True)
    return {
        "success": True,
        "message": "Scheme information recorded",
        "data": scheme_dict,
        **scheme_dict,
    }


@router.put(
    "/admin/schemes/{scheme_id}",
    status_code=status.HTTP_200_OK,
    summary="Admin: Update Government Scheme",
    description="Update an existing government healthcare scheme and preserve versioned snapshot.",
)
@router.patch(
    "/admin/schemes/{scheme_id}",
    status_code=status.HTTP_200_OK,
    summary="Admin: Partially Update Government Scheme",
    description="Partially update an existing government healthcare scheme while preserving omitted fields.",
)
async def update_scheme(
    scheme_id: uuid.UUID,
    data: GovernmentSchemeUpdate,
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Administrative update of scheme."""
    service = GovernmentService(db)
    scheme = await service.update_scheme(current_user, scheme_id, data)
    scheme_dict = scheme.model_dump(mode="json", by_alias=True)
    return {
        "success": True,
        "message": "Scheme information updated and versioned",
        "data": scheme_dict,
        **scheme_dict,
    }


@router.patch(
    "/admin/schemes/{scheme_id}/verification",
    status_code=status.HTTP_200_OK,
    summary="Admin: Update Scheme Verification",
    description="Update verification evidence and status for a government scheme.",
)
async def update_scheme_verification(
    scheme_id: uuid.UUID,
    data: SchemeVerificationUpdate,
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Administrative update of scheme verification."""
    service = GovernmentService(db)
    scheme = await service.update_verification(current_user, scheme_id, data)
    scheme_dict = scheme.model_dump(mode="json", by_alias=True)
    return {
        "success": True,
        "message": "Scheme verification information updated",
        "data": scheme_dict,
        **scheme_dict,
    }


@router.post(
    "/admin/resources",
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Create Health Resource",
    description="Record a new government health helpline, portal, or advisory resource.",
)
async def create_resource(
    data: GovernmentResourceCreate,
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Administrative creation of public health resource."""
    service = GovernmentService(db)
    resource = await service.create_resource(current_user, data)
    res_dict = resource.model_dump(mode="json", by_alias=True)
    return {
        "success": True,
        "message": "Government health resource recorded",
        "data": res_dict,
        **res_dict,
    }


@router.put(
    "/admin/resources/{resource_id}",
    status_code=status.HTTP_200_OK,
    summary="Admin: Update Health Resource",
    description="Update an existing government health resource.",
)
async def update_resource(
    resource_id: uuid.UUID,
    data: GovernmentResourceCreate,
    current_user: Annotated[User, Depends(require_roles(Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Administrative update of public health resource."""
    service = GovernmentService(db)
    resource = await service.update_resource(current_user, resource_id, data)
    res_dict = resource.model_dump(mode="json", by_alias=True)
    return {
        "success": True,
        "message": "Government health resource updated",
        "data": res_dict,
        **res_dict,
    }
