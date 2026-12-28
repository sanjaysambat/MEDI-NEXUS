"""MediNexus AI API v2 - Laboratory Directory and Catalogue Router.

Exposes endpoints for exploring licensed diagnostic laboratories and test catalogues.
"""

from collections.abc import Sequence
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.laboratory import (
    LaboratoryDetailOut,
    LaboratoryIn,
    LaboratoryOut,
    LabTestIn,
    LabTestOut,
)
from app.services.laboratory import LaboratoryService

router = APIRouter()


@router.get(
    "",
    response_model=list[LaboratoryOut],
    summary="List registered diagnostic laboratories",
    description="Public or authenticated discovery directory of registered diagnostic facilities.",
)
async def list_laboratories(
    city: str | None = Query(default=None, description="Filter by city location"),
    state: str | None = Query(default=None, description="Filter by state or province"),
    verification_status: str | None = Query(default=None, description="Filter by accreditation status"),
    search: str | None = Query(default=None, description="Search by laboratory name"),
    skip: int = Query(default=0, ge=0, description="Records to skip"),
    limit: int = Query(default=50, ge=1, le=100, description="Records to return"),
    db: AsyncSession = Depends(get_db),
) -> Sequence[LaboratoryOut]:
    service = LaboratoryService(db)
    labs = await service.list_laboratories(
        city=city,
        state=state,
        verification_status=verification_status,
        search=search,
        skip=skip,
        limit=limit,
    )
    return [LaboratoryOut.model_validate(lab) for lab in labs]


@router.get(
    "/tests",
    response_model=list[LabTestOut],
    summary="Search diagnostic test catalogue",
    description="Search formulary tests across laboratories by test name or standard code.",
)
async def search_lab_tests(
    search: str | None = Query(default=None, description="Search by test name"),
    code: str | None = Query(default=None, description="Search by test code"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> Sequence[LabTestOut]:
    service = LaboratoryService(db)
    tests = await service.list_lab_tests(search=search, code=code, skip=skip, limit=limit)
    return [LabTestOut.model_validate(t) for t in tests]


@router.get(
    "/{laboratory_id}",
    response_model=LaboratoryDetailOut,
    summary="Get laboratory details and available test catalogue",
)
async def get_laboratory(
    laboratory_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> LaboratoryDetailOut:
    service = LaboratoryService(db)
    lab = await service.get_laboratory(laboratory_id)
    tests = await service.list_lab_tests(lab_id=laboratory_id)
    lab_out = LaboratoryDetailOut.model_validate(lab)
    lab_out.tests = [LabTestOut.model_validate(t) for t in tests]
    return lab_out


@router.get(
    "/{laboratory_id}/tests",
    response_model=list[LabTestOut],
    summary="List tests offered by a specific laboratory",
)
async def list_laboratory_tests(
    laboratory_id: uuid.UUID,
    search: str | None = Query(default=None),
    code: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> Sequence[LabTestOut]:
    service = LaboratoryService(db)
    tests = await service.list_lab_tests(
        lab_id=laboratory_id, search=search, code=code, skip=skip, limit=limit
    )
    return [LabTestOut.model_validate(t) for t in tests]


@router.post(
    "",
    response_model=LaboratoryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register a diagnostic laboratory (Admin only)",
)
async def create_laboratory(
    payload: LaboratoryIn,
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> LaboratoryOut:
    service = LaboratoryService(db)
    lab = await service.create_laboratory(current_user, payload)
    return LaboratoryOut.model_validate(lab)


@router.post(
    "/{laboratory_id}/tests",
    response_model=LabTestOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add a diagnostic test to laboratory catalogue (Admin only)",
)
async def create_lab_test(
    laboratory_id: uuid.UUID,
    payload: LabTestIn,
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.LAB_ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> LabTestOut:
    service = LaboratoryService(db)
    test = await service.create_lab_test(current_user, laboratory_id, payload)
    return LabTestOut.model_validate(test)
