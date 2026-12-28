"""MediNexus AI API v2 - Analytics, Audit & Operational Intelligence Router.

Mounts role-scoped operational intelligence and aggregate domain analytics endpoints.
Enforces strict anti-IDOR checks, RBAC restrictions, date-range bounds, and pagination limits.
Original domain records are NEVER modified.
"""

from datetime import datetime
from typing import Annotated, Any
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.appointment import AppointmentStatus, AppointmentType
from app.models.user import Role, User
from app.schemas.analytics import (
    AnalyticsSummaryResponse,
    AppointmentAnalyticsOut,
    AuditAnalyticsResponse,
    ClinicalAIAnalyticsOut,
    DoctorAnalyticsOverview,
    EHRAnalyticsOut,
    EmergencyAnalyticsOut,
    InsuranceAnalyticsOut,
    LaboratoryAnalyticsOut,
    NotificationAnalyticsOut,
    PrescriptionAnalyticsOut,
    SystemHealthOut,
    TelemedicineAnalyticsOut,
    TimelineResponse,
)
from app.services.analytics import AnalyticsService

router = APIRouter(prefix="", tags=["Analytics & Operational Intelligence"])


# ---------------------------------------------------------------------------
# 1. Summary Overview Endpoints
# ---------------------------------------------------------------------------

@router.get(
    "/summary",
    summary="Role-Scoped Analytics Summary",
    description="Returns aggregate activity metrics scoped to the authenticated caller's role and facility boundaries.",
    response_model=AnalyticsSummaryResponse,
)
async def get_analytics_summary(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AnalyticsSummaryResponse:
    """Retrieve role-scoped analytics summary overview."""
    service = AnalyticsService(db)
    return await service.get_summary(current_user)


@router.get(
    "/patient/me/summary",
    summary="Authenticated Patient Summary",
    description="Lightweight summary of appointments, prescriptions, labs, telemedicine, and risk scores for the authenticated patient.",
    response_model=dict[str, Any],
)
async def get_my_patient_summary(
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Retrieve authenticated patient's activity summary matching frontend contract."""
    service = AnalyticsService(db)
    summary = await service.get_summary(current_user)
    return {
        "success": True,
        "data": {
            "patient_id": str(summary.patient_id) if summary.patient_id else None,
            "activity_summary": summary.activity_summary.model_dump() if summary.activity_summary else None,
            "data_quality": summary.data_quality.model_dump() if summary.data_quality else None,
            "latest_risk_scores": [rs.model_dump() for rs in summary.latest_risk_scores],
            "disclaimer": summary.disclaimer,
        },
    }


@router.get(
    "/patient/{patient_id}/summary",
    summary="Clinician View of Patient Analytics Summary",
    description="Retrieve activity metrics and risk scores for a specific patient. Patients may only view their own profile.",
    response_model=dict[str, Any],
)
async def get_patient_summary_by_id(
    patient_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Retrieve activity summary for a target patient profile."""
    service = AnalyticsService(db)
    summary = await service.get_patient_summary(current_user, patient_id)
    return {
        "success": True,
        "data": {
            "patient_id": str(summary.patient_id) if summary.patient_id else str(patient_id),
            "activity_summary": summary.activity_summary.model_dump() if summary.activity_summary else None,
            "data_quality": summary.data_quality.model_dump() if summary.data_quality else None,
            "latest_risk_scores": [rs.model_dump() for rs in summary.latest_risk_scores],
            "disclaimer": summary.disclaimer,
        },
    }


@router.get(
    "/doctor/overview",
    summary="Doctor Clinical Intelligence Overview",
    description="Aggregated risk scores, active clinical alerts, and patient volume for an attending clinician.",
    response_model=dict[str, Any],
)
async def get_doctor_overview(
    current_user: Annotated[User, Depends(require_roles(Role.DOCTOR, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    """Retrieve clinician overview matching frontend contract."""
    service = AnalyticsService(db)
    overview = await service.get_doctor_overview(current_user)
    return {
        "success": True,
        "data": overview.model_dump(),
    }


# ---------------------------------------------------------------------------
# 2. Domain Workflow Aggregation Endpoints
# ---------------------------------------------------------------------------

@router.get(
    "/appointments",
    summary="Appointment Workflow Analytics",
    description="Aggregates appointment booking volume, status distribution, and consultation modalities.",
    response_model=AppointmentAnalyticsOut,
)
async def get_appointment_analytics(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    date_from: datetime | None = Query(default=None, description="Filter appointments scheduled on or after this timestamp"),
    date_to: datetime | None = Query(default=None, description="Filter appointments scheduled on or before this timestamp"),
    status: AppointmentStatus | None = Query(default=None, description="Filter by appointment status"),
    appointment_type: AppointmentType | None = Query(default=None, description="Filter by consultation type"),
) -> AppointmentAnalyticsOut:
    """Retrieve aggregate appointment workflow metrics."""
    service = AnalyticsService(db)
    return await service.get_appointment_analytics(current_user, date_from, date_to, status, appointment_type)


@router.get(
    "/telemedicine",
    summary="Telemedicine Workflow Analytics",
    description="Aggregates consultation session volume, status states, and average consultation minutes.",
    response_model=TelemedicineAnalyticsOut,
)
async def get_telemedicine_analytics(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    date_from: datetime | None = Query(default=None, description="Filter sessions on or after this timestamp"),
    date_to: datetime | None = Query(default=None, description="Filter sessions on or before this timestamp"),
) -> TelemedicineAnalyticsOut:
    """Retrieve aggregate telemedicine session metrics."""
    service = AnalyticsService(db)
    return await service.get_telemedicine_analytics(current_user, date_from, date_to)


@router.get(
    "/prescriptions",
    summary="Prescription Workflow Analytics",
    description="Aggregates prescription volume and dispensing lifecycle states.",
    response_model=PrescriptionAnalyticsOut,
)
async def get_prescription_analytics(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    date_from: datetime | None = Query(default=None, description="Filter prescriptions on or after this timestamp"),
    date_to: datetime | None = Query(default=None, description="Filter prescriptions on or before this timestamp"),
) -> PrescriptionAnalyticsOut:
    """Retrieve aggregate prescription volume and status distributions."""
    service = AnalyticsService(db)
    return await service.get_prescription_analytics(current_user, date_from, date_to)


@router.get(
    "/laboratory",
    summary="Laboratory & Diagnostics Analytics",
    description="Aggregates diagnostic order fulfillment and laboratory report status states.",
    response_model=LaboratoryAnalyticsOut,
)
async def get_laboratory_analytics(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    date_from: datetime | None = Query(default=None, description="Filter diagnostic orders on or after this timestamp"),
    date_to: datetime | None = Query(default=None, description="Filter diagnostic orders on or before this timestamp"),
) -> LaboratoryAnalyticsOut:
    """Retrieve aggregate diagnostic order and report counts."""
    service = AnalyticsService(db)
    return await service.get_laboratory_analytics(current_user, date_from, date_to)


@router.get(
    "/ehr",
    summary="EHR & Medical Records Analytics",
    description="Aggregates clinical document types and electronic health record availability.",
    response_model=EHRAnalyticsOut,
)
async def get_ehr_analytics(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    date_from: datetime | None = Query(default=None, description="Filter medical records on or after this timestamp"),
    date_to: datetime | None = Query(default=None, description="Filter medical records on or before this timestamp"),
) -> EHRAnalyticsOut:
    """Retrieve aggregate EHR document statistics."""
    service = AnalyticsService(db)
    return await service.get_ehr_analytics(current_user, date_from, date_to)


@router.get(
    "/clinical-ai",
    summary="Clinical AI & Decision Support Analytics",
    description="Aggregates clinical rule evaluation alerts, severity categories, and decision support metrics.",
    response_model=ClinicalAIAnalyticsOut,
)
async def get_clinical_ai_analytics(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    date_from: datetime | None = Query(default=None, description="Filter alerts on or after this timestamp"),
    date_to: datetime | None = Query(default=None, description="Filter alerts on or before this timestamp"),
) -> ClinicalAIAnalyticsOut:
    """Retrieve clinical intelligence and safety alert distributions."""
    service = AnalyticsService(db)
    return await service.get_clinical_ai_analytics(current_user, date_from, date_to)


@router.get(
    "/insurance",
    summary="Insurance & Claims Processing Analytics",
    description="Aggregates health reimbursement claims, total amounts claimed, and prior authorizations.",
    response_model=InsuranceAnalyticsOut,
)
async def get_insurance_analytics(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    date_from: datetime | None = Query(default=None, description="Filter claims on or after this timestamp"),
    date_to: datetime | None = Query(default=None, description="Filter claims on or before this timestamp"),
) -> InsuranceAnalyticsOut:
    """Retrieve aggregate insurance claims and pre-authorization metrics."""
    service = AnalyticsService(db)
    return await service.get_insurance_analytics(current_user, date_from, date_to)


@router.get(
    "/emergency",
    summary="Emergency & Critical Care Analytics",
    description="Aggregates emergency profiles, break-glass access grants, ambulance resources, and blood bank availability.",
    response_model=EmergencyAnalyticsOut,
)
async def get_emergency_analytics(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    date_from: datetime | None = Query(default=None, description="Filter emergency records on or after this timestamp"),
    date_to: datetime | None = Query(default=None, description="Filter emergency records on or before this timestamp"),
) -> EmergencyAnalyticsOut:
    """Retrieve emergency resource registry metrics."""
    service = AnalyticsService(db)
    return await service.get_emergency_analytics(current_user, date_from, date_to)


@router.get(
    "/notifications",
    summary="Notification & Delivery Disposition Analytics",
    description="Aggregates notification volume, read status, channel distribution, and truthful delivery status.",
    response_model=NotificationAnalyticsOut,
)
async def get_notification_analytics(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    date_from: datetime | None = Query(default=None, description="Filter notifications on or after this timestamp"),
    date_to: datetime | None = Query(default=None, description="Filter notifications on or before this timestamp"),
) -> NotificationAnalyticsOut:
    """Retrieve notification activity and transport delivery disposition."""
    service = AnalyticsService(db)
    return await service.get_notification_analytics(current_user, date_from, date_to)


# ---------------------------------------------------------------------------
# 3. Audit & System Health Endpoints
# ---------------------------------------------------------------------------

@router.get(
    "/audit",
    summary="Regulatory Audit Trail Query",
    description="Secure paginated audit trail access for system and facility administrators. Never exposes PHI or credentials.",
    response_model=AuditAnalyticsResponse,
)
async def get_audit_trail(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    date_from: datetime | None = Query(default=None, description="Filter audit entries on or after this timestamp"),
    date_to: datetime | None = Query(default=None, description="Filter audit entries on or before this timestamp"),
    action: str | None = Query(default=None, description="Filter by audit action verb"),
    entity_type: str | None = Query(default=None, description="Filter by audited entity type"),
    limit: int = Query(default=20, ge=1, le=100, description="Page size limit"),
    offset: int = Query(default=0, ge=0, description="Offset for pagination"),
) -> AuditAnalyticsResponse:
    """Retrieve paginated audit entries with administrative RBAC enforcement."""
    service = AnalyticsService(db)
    return await service.get_audit_logs(current_user, date_from, date_to, action, entity_type, limit, offset)


@router.get(
    "/system-health",
    summary="Operational System Health Status",
    description="Administrative system health report detailing database connectivity, active subsystems, and deferred layers.",
    response_model=SystemHealthOut,
)
async def get_system_health(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SystemHealthOut:
    """Retrieve operational system health status."""
    service = AnalyticsService(db)
    return await service.get_system_health(current_user)


# ---------------------------------------------------------------------------
# 4. Patient Health Timeline
# ---------------------------------------------------------------------------

@router.get(
    "/patient/{patient_id}/timeline",
    summary="Patient Health Timeline",
    description="Paginated chronological health events for a patient with anti-IDOR boundary enforcement.",
    response_model=TimelineResponse,
)
async def get_patient_timeline(
    patient_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(default=1, ge=1, description="Page number"),
    limit: int = Query(default=20, ge=1, le=100, description="Items per page"),
) -> TimelineResponse:
    """Retrieve paginated health timeline events."""
    service = AnalyticsService(db)
    return await service.get_patient_timeline(current_user, patient_id, page, limit)
