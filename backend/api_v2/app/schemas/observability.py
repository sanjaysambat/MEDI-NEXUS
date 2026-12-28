"""MediNexus AI API v2 - Observability & Reliability Schemas.

Pydantic schemas for health, liveness, readiness, in-process metrics, and error contracts.
Enforces strict schema validation (extra='forbid') and deterministic serialization.
"""

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class HealthStatusEnum(str, Enum):
    """Operational state classification for application and dependencies."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


class LivenessResponse(BaseModel):
    """Liveness probe contract verifying that the process is alive and event loop is responsive."""

    model_config = ConfigDict(extra="forbid")

    status: str = Field(default="healthy", description="Process liveness state")
    service: str = Field(default="medinexus-api-v2", description="Application service identifier")
    timestamp: str = Field(description="ISO 8601 UTC timestamp of the probe")


class ReadinessResponse(BaseModel):
    """Readiness probe contract evaluating if the application can safely serve traffic."""

    model_config = ConfigDict(extra="forbid")

    status: str = Field(description="Aggregate readiness state (healthy, degraded, unavailable)")
    database: str = Field(description="Core database connectivity status (connected, unreachable)")
    service: str = Field(default="medinexus-api-v2", description="Application service identifier")
    timestamp: str = Field(description="ISO 8601 UTC timestamp of the probe")


class DependencyHealth(BaseModel):
    """Component status detail for a specific dependency."""

    model_config = ConfigDict(extra="forbid")

    status: str = Field(description="Component health state")
    details: str = Field(description="Sanitized non-sensitive diagnostic summary")


class HealthReportResponse(BaseModel):
    """Comprehensive operational health check payload for orchestration and monitoring."""

    model_config = ConfigDict(extra="forbid")

    status: str = Field(description="Aggregate system health status")
    service: str = Field(default="medinexus-api-v2", description="Application service identifier")
    version: str = Field(default="2.0.0", description="API version")
    environment: str = Field(description="Current deployment environment")
    timestamp: str = Field(description="ISO 8601 UTC timestamp of report")
    dependencies: dict[str, DependencyHealth] = Field(description="Per-dependency health evaluation")


class LatencySummary(BaseModel):
    """Request latency statistics summary."""

    model_config = ConfigDict(extra="forbid")

    count: int = Field(description="Total requests measured")
    avg_ms: float = Field(description="Average latency in milliseconds")
    min_ms: float = Field(description="Minimum latency observed")
    max_ms: float = Field(description="Maximum latency observed")


class SecurityMetrics(BaseModel):
    """Security events counters."""

    model_config = ConfigDict(extra="forbid")

    auth_failures_total: int = Field(description="Count of 401 Unauthorized responses")
    authz_denials_total: int = Field(description="Count of 403 Forbidden responses")
    rate_limit_events_total: int = Field(description="Count of 429 Rate Limit responses")


class ReliabilityMetrics(BaseModel):
    """Reliability and error counters."""

    model_config = ConfigDict(extra="forbid")

    database_errors_total: int = Field(description="Count of database operational failures")
    domain_errors_total: int = Field(description="Count of 5xx domain exceptions")
    slow_requests_total: int = Field(description="Count of requests exceeding slow request threshold")


class MetricsSnapshotResponse(BaseModel):
    """Truthful in-process metrics snapshot contract."""

    model_config = ConfigDict(extra="forbid")

    provider: str = Field(default="in_process", description="Metrics engine provider")
    external_integration: str = Field(default="DEFERRED", description="External exporter status")
    timestamp: str = Field(description="ISO 8601 UTC timestamp of metrics collection")
    uptime_seconds: float = Field(description="Application uptime in seconds")
    requests_total: int = Field(description="Total requests processed")
    status_code_distribution: dict[str, int] = Field(description="Count distribution by HTTP status code")
    http_methods: dict[str, int] = Field(description="Count distribution by HTTP method")
    latency_summary_ms: LatencySummary = Field(description="Latency statistics in ms")
    security_metrics: SecurityMetrics = Field(description="Security event telemetry")
    reliability_metrics: ReliabilityMetrics = Field(description="Reliability and failure telemetry")


class ErrorDetailsItem(BaseModel):
    """Granular error detail."""

    model_config = ConfigDict(extra="forbid")

    field: str | None = Field(default=None, description="Affected field name")
    message: str = Field(description="Human readable explanation")
    type: str | None = Field(default=None, description="Issue classification")


class StructuredErrorBody(BaseModel):
    """Structured machine-readable error body."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(description="Standardized error code")
    message: str = Field(description="High-level error explanation")
    request_id: str = Field(description="Trace correlation ID")
    details: list[dict[str, Any]] = Field(default_factory=list, description="Sub-issues")


class StandardErrorEnvelope(BaseModel):
    """Standardized error envelope providing both backward compatible detail and structured error."""

    model_config = ConfigDict(extra="forbid")

    detail: Any = Field(description="FastAPI backward-compatible detail payload")
    error: StructuredErrorBody = Field(description="API v2 structured error payload")
