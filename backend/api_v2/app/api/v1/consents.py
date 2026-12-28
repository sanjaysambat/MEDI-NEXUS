"""MediNexus AI API v2 - Patient Consent, Governance & Regulatory Compliance Router.

Provides patient-controlled consent granting, revocation, listing, single-record retrieval,
granular scope checking, verification tokens, and compliance audit trail logging.
Strict zero-trust security and RBAC validation enforced across all endpoints.
"""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.consent import (
    ConsentCheckRequest,
    ConsentCheckResponse,
    ConsentCreate,
    ConsentListResponse,
    ConsentOut,
    ConsentRevokeRequest,
    ConsentVerifyTokenIn,
    RegulatoryAttestationIn,
    RegulatoryAttestationOut,
)
from app.services.consent import ConsentService

router = APIRouter()


# ---------------------------------------------------------------------------
# 1. Patient Consent Lifecycle Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "",
    response_model=ConsentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Grant Patient Consent",
    description="Grants patient-controlled consent for clinician or facility access to health data under granular scopes.",
)
async def grant_consent(
    payload: ConsentCreate,
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConsentOut:
    """Grant patient consent for clinical data access."""
    service = ConsentService(db)
    return await service.grant_consent(current_user, payload)


@router.get(
    "",
    response_model=ConsentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Consents",
    description="Lists consent records accessible to the authenticated patient, doctor, or administrator.",
)
async def list_consents(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    active_only: Annotated[bool, Query(description="Filter active unexpired consents")] = False,
    consent_type: Annotated[str | None, Query(description="Filter by consent scope/type")] = None,
    doctor_id: Annotated[uuid.UUID | None, Query(description="Filter by doctor profile ID")] = None,
    patient_id: Annotated[uuid.UUID | None, Query(description="Filter by patient profile ID")] = None,
    page: Annotated[int, Query(ge=1, description="Page number")] = 1,
    limit: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
) -> ConsentListResponse:
    """List consent records."""
    service = ConsentService(db)
    return await service.list_consents(
        user=current_user,
        active_only=active_only,
        consent_type=consent_type,
        doctor_id=doctor_id,
        patient_id=patient_id,
        page=page,
        limit=limit,
    )


@router.get(
    "/history",
    response_model=ConsentListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Consent Audit History",
    description="Retrieves complete consent lifecycle history including revoked and expired records.",
)
async def get_consent_history(
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    patient_id: Annotated[uuid.UUID | None, Query(description="Target patient profile ID")] = None,
    page: Annotated[int, Query(ge=1, description="Page number")] = 1,
    limit: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
) -> ConsentListResponse:
    """Retrieve full consent history."""
    service = ConsentService(db)
    return await service.get_consent_history(
        user=current_user,
        patient_id=patient_id,
        page=page,
        limit=limit,
    )


# ---------------------------------------------------------------------------
# 2. Authorization Verification & Compliance Checks (Read-Only)
# ---------------------------------------------------------------------------


@router.post(
    "/check",
    response_model=ConsentCheckResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify Consent Access (Read-Only)",
    description="Read-only authorization check evaluating clinician relationship, active consent scopes, and break-glass status.",
)
async def check_consent(
    payload: ConsentCheckRequest,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConsentCheckResponse:
    """Evaluate whether access is authorized under the requested clinical scope."""
    service = ConsentService(db)
    return await service.check_consent(current_user, payload)


@router.post(
    "/verify-token",
    response_model=ConsentOut,
    status_code=status.HTTP_200_OK,
    summary="Verify Signed Consent Token",
    description="Validates a cryptographic JWT consent token for zero-trust external verification.",
)
async def verify_consent_token(
    payload: ConsentVerifyTokenIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConsentOut:
    """Verify signed consent token."""
    service = ConsentService(db)
    return await service.verify_consent_token(current_user, payload.token)


@router.post(
    "/attestation",
    response_model=RegulatoryAttestationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Record Regulatory Compliance Attestation",
    description="Records an immutable compliance attestation entry (HIPAA, GDPR, ABDM, DISHA) into audit logs.",
)
async def record_attestation(
    payload: RegulatoryAttestationIn,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RegulatoryAttestationOut:
    """Record regulatory compliance attestation."""
    service = ConsentService(db)
    return await service.record_attestation(current_user, payload)


# ---------------------------------------------------------------------------
# 3. Single Consent Operations & Revocation
# ---------------------------------------------------------------------------


@router.get(
    "/{consent_id}",
    response_model=ConsentOut,
    status_code=status.HTTP_200_OK,
    summary="Get Consent by ID",
    description="Retrieves a single consent record with anti-IDOR authorization checks.",
)
async def get_consent_by_id(
    consent_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConsentOut:
    """Retrieve single consent record."""
    service = ConsentService(db)
    return await service.get_consent(current_user, consent_id)


@router.patch(
    "/{consent_id}/revoke",
    response_model=ConsentOut,
    status_code=status.HTTP_200_OK,
    summary="Revoke Consent (PATCH)",
    description="Revokes an active consent record. Immediately invalidates clinician access under that scope.",
)
async def revoke_consent_patch(
    consent_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: ConsentRevokeRequest | None = None,
) -> ConsentOut:
    """Revoke consent record via PATCH."""
    service = ConsentService(db)
    reason = payload.reason if payload else None
    return await service.revoke_consent(current_user, consent_id, reason=reason)


@router.post(
    "/{consent_id}/revoke",
    response_model=ConsentOut,
    status_code=status.HTTP_200_OK,
    summary="Revoke Consent (POST)",
    description="Revokes an active consent record. Immediately invalidates clinician access under that scope.",
)
async def revoke_consent_post(
    consent_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: ConsentRevokeRequest | None = None,
) -> ConsentOut:
    """Revoke consent record via POST."""
    service = ConsentService(db)
    reason = payload.reason if payload else None
    return await service.revoke_consent(current_user, consent_id, reason=reason)
