"""MediNexus AI API v2 - Interoperability & External Data Exchange Router.

Exposes consent-aware FHIR R4-compatible endpoints, deterministic patient export bundles,
structural resource validation, and ABDM integration readiness metadata.
Strict zero-trust authentication, RBAC, and Anti-IDOR boundary validation enforced.
"""

from typing import Annotated, Any
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.interoperability import (
    ABDMGatewayStatusResponse,
    FHIRValidationRequest,
    FHIRValidationResponse,
)
from app.services.interoperability import InteroperabilityService

router = APIRouter()


# ---------------------------------------------------------------------------
# 1. FHIR Patient & Bundle Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/patients/{patient_id}",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Get FHIR Patient Resource",
    description="Retrieves a patient record formatted as a standard FHIR R4 Patient resource.",
)
async def get_fhir_patient(
    patient_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Retrieve FHIR Patient resource."""
    service = InteroperabilityService(db)
    return await service.get_patient_resource(current_user, patient_id)


@router.get(
    "/patients/{patient_id}/bundle",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Export FHIR Patient Bundle",
    description="Compiles and exports a deterministic, consent-scoped FHIR R4 Bundle for the requested patient.",
)
async def get_fhir_patient_bundle(
    patient_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100, description="Max entries per clinical section")] = 20,
) -> dict[str, Any]:
    """Export consent-scoped FHIR Bundle."""
    service = InteroperabilityService(db)
    return await service.get_patient_bundle(current_user, patient_id, limit=limit)


# ---------------------------------------------------------------------------
# 2. Granular FHIR Domain Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/appointments/{appointment_id}",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Get FHIR Appointment Resource",
    description="Retrieves an appointment formatted as a standard FHIR R4 Appointment resource.",
)
async def get_fhir_appointment(
    appointment_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Retrieve FHIR Appointment resource."""
    service = InteroperabilityService(db)
    return await service.get_appointment_resource(current_user, appointment_id)


@router.get(
    "/observations/{patient_id}",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Get FHIR Observations Collection",
    description="Retrieves vitals and diagnostic observations for a patient as a FHIR Bundle.",
)
async def get_fhir_observations(
    patient_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100, description="Max observation items")] = 20,
) -> dict[str, Any]:
    """Retrieve FHIR Observation collection."""
    service = InteroperabilityService(db)
    return await service.get_observations(current_user, patient_id, limit=limit)


@router.get(
    "/diagnostic-reports/{patient_id}",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Get FHIR Diagnostic Reports Collection",
    description="Retrieves diagnostic reports and laboratory findings for a patient as a FHIR Bundle.",
)
async def get_fhir_diagnostic_reports(
    patient_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100, description="Max diagnostic report items")] = 20,
) -> dict[str, Any]:
    """Retrieve FHIR DiagnosticReport collection."""
    service = InteroperabilityService(db)
    return await service.get_diagnostic_reports(current_user, patient_id, limit=limit)


@router.get(
    "/medication-requests/{patient_id}",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Get FHIR Medication Requests Collection",
    description="Retrieves active and historical prescriptions for a patient as a FHIR Bundle.",
)
async def get_fhir_medication_requests(
    patient_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100, description="Max prescription items")] = 20,
) -> dict[str, Any]:
    """Retrieve FHIR MedicationRequest collection."""
    service = InteroperabilityService(db)
    return await service.get_medication_requests(current_user, patient_id, limit=limit)


@router.get(
    "/encounters/{patient_id}",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Get FHIR Encounters Collection",
    description="Retrieves clinical encounters and consultation visits for a patient as a FHIR Bundle.",
)
async def get_fhir_encounters(
    patient_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100, description="Max encounter items")] = 20,
) -> dict[str, Any]:
    """Retrieve FHIR Encounter collection."""
    service = InteroperabilityService(db)
    return await service.get_encounters(current_user, patient_id, limit=limit)


@router.get(
    "/consent/{patient_id}",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Get FHIR Consent Resource Collection",
    description="Retrieves patient privacy and data-sharing consents formatted as a FHIR Bundle.",
)
async def get_fhir_consent(
    patient_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100, description="Max consent items")] = 20,
) -> dict[str, Any]:
    """Retrieve FHIR Consent collection."""
    service = InteroperabilityService(db)
    return await service.get_consent_resource(current_user, patient_id, limit=limit)


@router.get(
    "/care-plans/{patient_id}",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Get FHIR CarePlan Resource Collection",
    description="Retrieves patient multidisciplinary CarePlans formatted as a FHIR R4 Bundle.",
)
async def get_fhir_care_plans(
    patient_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.PATIENT, Role.DOCTOR, Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100, description="Max care plan items")] = 20,
) -> dict[str, Any]:
    """Retrieve FHIR CarePlan collection."""
    service = InteroperabilityService(db)
    return await service.get_care_plans(current_user, patient_id, limit=limit)


# ---------------------------------------------------------------------------
# 3. Structural Validation & Gateway Metadata
# ---------------------------------------------------------------------------


@router.post(
    "/validate",
    response_model=FHIRValidationResponse,
    status_code=status.HTTP_200_OK,
    summary="Validate FHIR Resource (Read-Only)",
    description="Performs strict structural validation on a candidate FHIR resource. Zero database mutation is executed.",
)
async def validate_fhir_resource(
    payload: FHIRValidationRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FHIRValidationResponse:
    """Validate candidate FHIR resource structurally."""
    service = InteroperabilityService(db)
    return await service.validate_resource(current_user, payload.resource)


@router.get(
    "/abdm/status",
    response_model=ABDMGatewayStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get ABDM Gateway Readiness Status",
    description="Returns the truthful integration readiness status for Ayushman Bharat Digital Mission (ABDM).",
)
async def get_abdm_gateway_status(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ABDMGatewayStatusResponse:
    """Query ABDM integration readiness report."""
    service = InteroperabilityService(db)
    return await service.get_abdm_gateway_status(current_user)
