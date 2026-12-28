"""MediNexus AI API v2 - Structured Clinical Coding (ICD-10, SNOMED CT, LOINC) Router."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.clinical_coding import (
    ClinicalCodeLinkCreate,
    ClinicalCodeLinkOut,
    CodedEntityType,
    TerminologyCatalogSearchResponse,
    TerminologyCodeSystemOut,
    TerminologyConceptCreate,
    TerminologyConceptOut,
    TerminologySystemKey,
)
from app.services.clinical_coding import ClinicalCodingService

router = APIRouter()


@router.get(
    "/systems",
    response_model=list[TerminologyCodeSystemOut],
    status_code=status.HTTP_200_OK,
    summary="List Registered Terminology Code Systems (ICD-10, SNOMED CT, LOINC)",
)
async def list_code_systems(
    _current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[TerminologyCodeSystemOut]:
    service = ClinicalCodingService(db)
    return await service.list_code_systems()


@router.get(
    "/concepts",
    response_model=TerminologyCatalogSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Search Imported Licensed Terminology Concepts",
)
async def search_concepts(
    _current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    system_key: TerminologySystemKey | None = Query(default=None),
    concept_domain: CodedEntityType | None = Query(default=None),
    query: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> TerminologyCatalogSearchResponse:
    service = ClinicalCodingService(db)
    return await service.search_concepts(
        system_key=system_key,
        concept_domain=concept_domain,
        query=query,
        limit=limit,
    )


@router.post(
    "/concepts",
    response_model=TerminologyConceptOut,
    status_code=status.HTTP_201_CREATED,
    summary="Import Licensed Terminology Concept",
)
async def import_concept(
    payload: TerminologyConceptCreate,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.SYSTEM_ADMIN, Role.QUALITY_ADMIN, Role.LAB_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TerminologyConceptOut:
    service = ClinicalCodingService(db)
    return await service.import_concept(current_user, payload)


@router.get(
    "/links",
    response_model=list[ClinicalCodeLinkOut],
    status_code=status.HTTP_200_OK,
    summary="List Structured Clinical Codes Linked to Entities",
)
async def list_clinical_code_links(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    patient_id: uuid.UUID | None = Query(default=None),
    entity_type: CodedEntityType | None = Query(default=None),
    entity_id: uuid.UUID | None = Query(default=None),
    system_key: TerminologySystemKey | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
) -> list[ClinicalCodeLinkOut]:
    service = ClinicalCodingService(db)
    return await service.list_links(
        current_user,
        patient_id=patient_id,
        entity_type=entity_type,
        entity_id=entity_id,
        system_key=system_key,
        limit=limit,
    )


@router.post(
    "/links",
    response_model=ClinicalCodeLinkOut,
    status_code=status.HTTP_201_CREATED,
    summary="Link Structured Code to Diagnosis, Procedure, Observation, or Lab Test",
)
async def link_clinical_code(
    payload: ClinicalCodeLinkCreate,
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.DOCTOR,
                Role.LAB_ADMIN,
                Role.HOSPITAL_ADMIN,
                Role.QUALITY_ADMIN,
                Role.SYSTEM_ADMIN,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ClinicalCodeLinkOut:
    service = ClinicalCodingService(db)
    return await service.link_code(current_user, payload)


@router.delete(
    "/links/{link_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove Clinical Code Link",
)
async def delete_clinical_code_link(
    link_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.DOCTOR,
                Role.LAB_ADMIN,
                Role.HOSPITAL_ADMIN,
                Role.QUALITY_ADMIN,
                Role.SYSTEM_ADMIN,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    service = ClinicalCodingService(db)
    await service.delete_link(current_user, link_id)
