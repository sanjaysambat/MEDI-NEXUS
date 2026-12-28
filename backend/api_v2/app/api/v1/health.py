"""MediNexus AI API v2 - Health, Readiness, Liveness & Metrics Endpoints.

Provides Kubernetes- and load-balancer-ready probe endpoints with granular status,
database connectivity testing, and truthful in-process metrics inspection.
"""

from datetime import datetime, timezone
import time

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import require_roles
from app.core.metrics import metrics
from app.core.safety import check_database_health
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.observability import (
    DependencyHealth,
    HealthReportResponse,
    HealthStatusEnum,
    LivenessResponse,
    MetricsSnapshotResponse,
    ReadinessResponse,
)

settings = get_settings()
router = APIRouter(tags=["Observability & Health"])


@router.get(
    "/health/live",
    summary="Process Liveness Probe",
    description="Confirms that the FastAPI application process is executing and responding to HTTP events.",
    response_model=LivenessResponse,
    status_code=status.HTTP_200_OK,
)
async def liveness_probe() -> LivenessResponse:
    """Return process liveness confirmation."""
    return LivenessResponse(
        status=HealthStatusEnum.HEALTHY.value,
        service="medinexus-api-v2",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@router.get(
    "/health/ready",
    summary="Application Readiness Probe",
    description="Evaluates if backend dependencies (PostgreSQL) are operational to safely route traffic.",
    response_model=ReadinessResponse,
    responses={
        200: {"description": "Service is ready to accept traffic"},
        503: {"description": "Service or dependencies are unavailable"},
    },
)
async def readiness_probe(
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> ReadinessResponse:
    """Evaluate database connectivity to confirm traffic routing readiness."""
    is_healthy, db_msg = await check_database_health(db)
    now_iso = datetime.now(timezone.utc).isoformat()

    if is_healthy:
        return ReadinessResponse(
            status=HealthStatusEnum.HEALTHY.value,
            database="connected",
            service="medinexus-api-v2",
            timestamp=now_iso,
        )

    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status=HealthStatusEnum.UNAVAILABLE.value,
        database="unreachable",
        service="medinexus-api-v2",
        timestamp=now_iso,
    )


@router.get(
    "/health",
    summary="Comprehensive Operational Health Report",
    description="Detailed operational health status covering application metadata and internal dependencies.",
    response_model=HealthReportResponse,
    responses={
        200: {"description": "All systems healthy"},
        503: {"description": "One or more dependencies degraded or unavailable"},
    },
)
async def operational_health_report(
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> HealthReportResponse:
    """Return comprehensive health assessment of the service and dependencies."""
    is_healthy, db_status = await check_database_health(db)
    now_iso = datetime.now(timezone.utc).isoformat()

    db_dep = DependencyHealth(
        status="healthy" if is_healthy else "unavailable",
        details="Primary database async connection responsive" if is_healthy else "Database probe connection failure",
    )

    overall_status = HealthStatusEnum.HEALTHY.value if is_healthy else HealthStatusEnum.UNAVAILABLE.value
    if not is_healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthReportResponse(
        status=overall_status,
        service="medinexus-api-v2",
        version=settings.VERSION,
        environment=settings.ENVIRONMENT,
        timestamp=now_iso,
        dependencies={
            "database": db_dep,
        },
    )


@router.get(
    "/metrics",
    summary="In-Process Operational Metrics",
    description="Exposes truthful in-process counters, status code distributions, and request latency telemetry.",
    response_model=MetricsSnapshotResponse,
    status_code=status.HTTP_200_OK,
)
async def get_metrics_snapshot(
    current_user: User = Depends(require_roles(Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN)),
) -> MetricsSnapshotResponse:
    """Return immutable snapshot of application operational metrics."""
    data = metrics.get_snapshot()
    return MetricsSnapshotResponse(**data)
