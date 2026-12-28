"""MediNexus AI API v2 - Main FastAPI Application.

Entry point for the isolated MediNexus AI v2 backend service with production
hardening, observability, correlation tracing, error boundaries, and security headers.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Response, WebSocket, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.router import api_router
from app.api.v1.signaling import handle_telemedicine_signaling
from app.core.config import get_settings
from app.core.errors import (
    http_exception_handler,
    sqlalchemy_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.middleware import (
    CorrelationIdMiddleware,
    RequestTimingMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.safety import check_database_health
from app.db.session import get_db
from app.schemas.observability import (
    HealthStatusEnum,
    LivenessResponse,
    ReadinessResponse,
)

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Fail-closed startup validation for production security settings."""
    settings.validate_production_readiness()
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="MediNexus AI Clean v2 Backend API Foundation",
    docs_url=None if settings.is_production_environment else "/docs",
    redoc_url=None if settings.is_production_environment else "/redoc",
    openapi_url=None if settings.is_production_environment else "/openapi.json",
    swagger_ui_parameters={"persistAuthorization": True},
    lifespan=lifespan,
)

# Exception Handlers for consistent, machine-readable error responses with trace correlation
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(SQLAlchemyError, sqlalchemy_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)

# Middleware Pipeline (evaluated outermost to innermost)
# Outer: SecurityHeaders -> CorrelationId -> RequestTiming -> CORS -> Application
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "X-Request-ID",
        "X-Correlation-ID",
        "X-Workspace-Role",
        "X-Requested-With",
    ],
    expose_headers=["X-Request-ID", "Retry-After"],
)
app.add_middleware(RequestTimingMiddleware)
app.add_middleware(CorrelationIdMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

# Mount API v1 router
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.websocket("/ws/telemedicine/{room_id}")
async def websocket_telemedicine(
    websocket: WebSocket,
    room_id: str,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Dedicated root-level WebRTC signaling endpoint matching /ws/telemedicine/{room_id}."""
    await handle_telemedicine_signaling(websocket, room_id, db)


@app.websocket("/api/v1/telemedicine/sessions/{session_id}/ws")
async def websocket_session_alias(
    websocket: WebSocket,
    session_id: str,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Session-scoped WebRTC signaling WebSocket endpoint matching /api/v1/telemedicine/sessions/{session_id}/ws."""
    await handle_telemedicine_signaling(websocket, session_id, db)


@app.get(
    "/",
    tags=["System"],
    summary="Root Service Status",
    description="Returns the service name, version, and running status.",
    response_model=dict[str, str],
)
async def root() -> dict[str, str]:
    """Root endpoint exposing application status."""
    return {
        "message": "MediNexus AI API",
        "version": "2.0.0",
        "status": "running",
    }


@app.get(
    "/health",
    tags=["System"],
    summary="Health Check",
    description="Returns service health status for load balancers and orchestrators.",
    response_model=dict[str, str],
)
async def health() -> dict[str, str]:
    """Health check endpoint."""
    return {
        "status": "healthy",
    }


@app.get(
    "/health/live",
    tags=["System"],
    summary="Process Liveness Probe",
    description="Confirms that the FastAPI process is alive and responsive.",
    response_model=LivenessResponse,
    status_code=status.HTTP_200_OK,
)
async def health_liveness() -> LivenessResponse:
    """Root liveness probe."""
    return LivenessResponse(
        status=HealthStatusEnum.HEALTHY.value,
        service="medinexus-api-v2",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@app.get(
    "/health/ready",
    tags=["System"],
    summary="Application Readiness Probe",
    description="Confirms database connectivity and operational readiness to serve traffic.",
    response_model=ReadinessResponse,
    responses={
        200: {"description": "Service is ready to accept traffic"},
        503: {"description": "Database or critical dependency unavailable"},
    },
)
async def health_readiness(
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> ReadinessResponse:
    """Root readiness probe."""
    is_healthy, _ = await check_database_health(db)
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
