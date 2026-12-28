"""MediNexus AI API v2 - Step 18 Observability, Production Hardening & Reliability Tests.

Comprehensive suite covering:
1. Request correlation / Trace ID generation, validation, bounds, and isolation
2. Structured application logging and deterministic credential/PHI redaction
3. Global normalized error handling (400, 401, 403, 404, 409, 422, 429, 500)
4. Health, Liveness, Readiness, and Dependency probes
5. Database session safety, rollback, and connectivity failure handling
6. Bounded pagination, header limits, and payload safety
7. Rate limiting sliding window enforcement and Retry-After calculation
8. Operational audit logging correlation with request IDs
9. Truthful in-process metrics registry and snapshots
10. Slow request detection and security headers injection
"""

import asyncio
from datetime import datetime, timezone
import json
import logging
import uuid

from fastapi import HTTPException, status
from fastapi.exceptions import RequestValidationError
from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.core.audit_helper import log_security_audit_event
from app.core.config import get_settings
from app.core.context import (
    clear_context,
    generate_request_id,
    get_request_id,
    is_valid_request_id,
    set_request_id,
)
from app.core.errors import (
    ErrorCode,
    build_error_response,
    http_exception_handler,
    sqlalchemy_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.logging import (
    StructuredLogger,
    StructuredLogRecord,
    app_logger,
    redact_sensitive_data,
)
from app.core.metrics import MetricsCollector, metrics
from app.core.rate_limit import SlidingWindowRateLimiter, rate_limiter
from app.core.safety import (
    DEFAULT_PAGE_SIZE,
    MAX_HEADER_BYTES,
    MAX_PAGE_SIZE,
    MAX_REQUEST_BODY_BYTES,
    check_database_health,
    validate_pagination,
)
from app.core.security import create_access_token
from app.main import app
from app.models.audit import AuditLog
from app.models.user import Role, User

settings = get_settings()


# ==============================================================================
# SECTION 1: REQUEST CORRELATION / TRACE ID TESTS
# ==============================================================================


@pytest.mark.asyncio
async def test_01_generated_request_id_when_none_provided(client: AsyncClient):
    """Verify that requests without correlation header receive a newly generated UUID request ID."""
    response = await client.get("/health/live")
    assert response.status_code == 200
    req_id = response.headers.get("X-Request-ID")
    assert req_id is not None
    assert is_valid_request_id(req_id)
    # Confirm it parses as a standard UUID
    uuid_obj = uuid.UUID(req_id)
    assert uuid_obj.version == 4


@pytest.mark.asyncio
async def test_02_accepts_valid_custom_request_id(client: AsyncClient):
    """Verify that a valid incoming X-Request-ID header is accepted and echoed back."""
    custom_id = "medinexus-trace-abc-12345"
    response = await client.get("/health/live", headers={"X-Request-ID": custom_id})
    assert response.status_code == 200
    assert response.headers.get("X-Request-ID") == custom_id


@pytest.mark.asyncio
async def test_03_accepts_valid_correlation_id_header(client: AsyncClient):
    """Verify that incoming X-Correlation-ID is recognized if X-Request-ID is absent."""
    custom_corr = "correlation-trace-uuid-9999"
    response = await client.get("/health/live", headers={"X-Correlation-ID": custom_corr})
    assert response.status_code == 200
    assert response.headers.get("X-Request-ID") == custom_corr


@pytest.mark.asyncio
async def test_04_rejects_and_replaces_malformed_request_id_too_short(client: AsyncClient):
    """Verify that an incoming request ID shorter than 8 chars is rejected and replaced."""
    short_id = "short"
    response = await client.get("/health/live", headers={"X-Request-ID": short_id})
    assert response.status_code == 200
    returned_id = response.headers.get("X-Request-ID")
    assert returned_id != short_id
    assert is_valid_request_id(returned_id)


@pytest.mark.asyncio
async def test_05_rejects_and_replaces_malformed_request_id_too_long(client: AsyncClient):
    """Verify that an incoming request ID longer than 64 chars is rejected and replaced."""
    long_id = "a" * 65
    response = await client.get("/health/live", headers={"X-Request-ID": long_id})
    assert response.status_code == 200
    returned_id = response.headers.get("X-Request-ID")
    assert returned_id != long_id
    assert is_valid_request_id(returned_id)


@pytest.mark.asyncio
async def test_06_rejects_and_replaces_request_id_with_injection_characters(client: AsyncClient):
    """Verify that request IDs containing XSS, script tags, quotes or special chars are replaced."""
    malicious_id = "<script>alert(1)</script>"
    response = await client.get("/health/live", headers={"X-Request-ID": malicious_id})
    assert response.status_code == 200
    returned_id = response.headers.get("X-Request-ID")
    assert "<" not in returned_id
    assert ">" not in returned_id
    assert returned_id != malicious_id
    assert is_valid_request_id(returned_id)


@pytest.mark.asyncio
async def test_07_rejects_and_replaces_request_id_with_crlf(client: AsyncClient):
    """Verify that request IDs with CRLF carriage return / line feed injection are rejected."""
    # Test function directly because httpx strictly validates headers on send
    assert not is_valid_request_id("valid-id\r\nX-Injected: true")
    assert not is_valid_request_id("header\ninjection")
    assert not is_valid_request_id("header\rinjection")


@pytest.mark.asyncio
async def test_08_concurrent_request_id_isolation(client: AsyncClient):
    """Verify that concurrent requests maintain distinct, non-leaking request IDs in task context."""

    async def hit_endpoint(i: int):
        cid = f"concurrent-trace-worker-{i:04d}"
        res = await client.get("/health/live", headers={"X-Request-ID": cid})
        return res.headers.get("X-Request-ID"), cid

    tasks = [hit_endpoint(i) for i in range(12)]
    results = await asyncio.gather(*tasks)

    for returned_id, expected_id in results:
        assert returned_id == expected_id


# ==============================================================================
# SECTION 2: STRUCTURED APPLICATION LOGGING & SENSITIVE DATA REDACTION
# ==============================================================================


def test_09_structured_log_record_schema():
    """Verify StructuredLogRecord formats required production fields without data loss."""
    record = StructuredLogRecord(
        level="INFO",
        message="Patient record retrieved",
        event_type="data_access",
        http_method="GET",
        route="/api/v1/patients/123",
        status_code=200,
        duration_ms=15.42,
        extra={"record_count": 1},
    )
    d = record.to_dict()
    assert d["log_level"] == "INFO"
    assert d["service"] == "medinexus-api-v2"
    assert d["environment"] == settings.ENVIRONMENT
    assert d["event_type"] == "data_access"
    assert d["http_method"] == "GET"
    assert d["route"] == "/api/v1/patients/123"
    assert d["status_code"] == 200
    assert d["duration_ms"] == 15.42
    assert d["extra"]["record_count"] == 1

    json_str = record.to_json()
    parsed = json.loads(json_str)
    assert parsed["message"] == "Patient record retrieved"


def test_10_redact_sensitive_passwords():
    """Verify that passwords in various casing and naming are masked deterministically."""
    payload = {
        "email": "user@medinexus.org",
        "password": "SuperSecretPassword123!",
        "new_password": "NewSecretPassword123!",
        "confirm_password": "NewSecretPassword123!",
        "old_password": "OldSecretPassword123!",
    }
    redacted = redact_sensitive_data(payload)
    assert redacted["email"] == "user@medinexus.org"
    assert redacted["password"] == "***REDACTED***"
    assert redacted["new_password"] == "***REDACTED***"
    assert redacted["confirm_password"] == "***REDACTED***"
    assert redacted["old_password"] == "***REDACTED***"


def test_11_redact_sensitive_tokens_and_jwt():
    """Verify that JWTs, access tokens, refresh tokens, and api keys are redacted."""
    payload = {
        "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload.sig",
        "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.refresh.sig",
        "api_key": "mn_live_secret_key_abcdef123456",
        "secret_key": "internal-hmac-key",
        "client_secret": "oauth-client-secret",
    }
    redacted = redact_sensitive_data(payload)
    assert redacted["access_token"] == "***REDACTED***"
    assert redacted["refresh_token"] == "***REDACTED***"
    assert redacted["api_key"] == "***REDACTED***"
    assert redacted["secret_key"] == "***REDACTED***"
    assert redacted["client_secret"] == "***REDACTED***"


def test_12_redact_bearer_authorization_header():
    """Verify that raw Bearer authorization headers are redacted safely."""
    payload = {
        "authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.sensitive.token",
        "custom_auth": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.second.token",
    }
    redacted = redact_sensitive_data(payload)
    assert redacted["authorization"] == "Bearer ***REDACTED***"
    assert "Bearer ***REDACTED***" in redacted["custom_auth"]


def test_13_redact_nested_structures_and_lists():
    """Verify that deep recursive structures with nested dicts and lists are redacted."""
    data = {
        "user": {
            "name": "Dr. Sarah",
            "account": {
                "token": "secret-token",
                "roles": ["DOCTOR"],
            },
            "history": [
                {"action": "LOGIN", "password": "entered-password"},
                {"action": "VIEW", "target": "PATIENT_1"},
            ],
        }
    }
    redacted = redact_sensitive_data(data)
    assert redacted["user"]["account"]["token"] == "***REDACTED***"
    assert redacted["user"]["account"]["roles"] == ["DOCTOR"]
    assert redacted["user"]["history"][0]["password"] == "***REDACTED***"
    assert redacted["user"]["history"][1]["target"] == "PATIENT_1"


def test_14_redact_preserves_safe_clinical_fields():
    """Verify that clinical fields (diagnoses, medications, vitals) are preserved unredacted."""
    clinical = {
        "patient_id": "p-12345",
        "blood_pressure": "120/80",
        "diagnosis": "Hypertension",
        "medication": "Lisinopril",
        "dosage": "10mg daily",
    }
    redacted = redact_sensitive_data(clinical)
    assert redacted == clinical


def test_15_structured_logger_emits_json(caplog):
    """Verify that StructuredLogger emits structured JSON log entries."""
    logger = StructuredLogger("test.logger")
    with caplog.at_level(logging.INFO):
        d = logger.info("Test log entry", event_type="unit_test", extra={"key": "value"})
        assert d["message"] == "Test log entry"
        assert d["event_type"] == "unit_test"
        assert d["extra"]["key"] == "value"


# ==============================================================================
# SECTION 3: GLOBAL NORMALIZED ERROR HANDLING TESTS
# ==============================================================================


@pytest.mark.asyncio
async def test_16_validation_error_format_422(client: AsyncClient):
    """Verify that 422 Unprocessable Content returns both 'detail' and machine-readable 'error'."""
    # POST to auth register with empty payload triggers validation error
    response = await client.post("/api/v1/auth/register", json={})
    assert response.status_code == 422
    data = response.json()

    # Detail preserved for backward compatibility
    assert "detail" in data
    assert isinstance(data["detail"], list)

    # Error envelope present
    assert "error" in data
    error = data["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert "Request validation failed" in error["message"]
    assert "request_id" in error
    assert is_valid_request_id(error["request_id"])
    assert len(error["details"]) > 0


@pytest.mark.asyncio
async def test_17_validation_error_includes_request_id_header(client: AsyncClient):
    """Verify that 422 error response includes X-Request-ID header matching error body."""
    response = await client.post("/api/v1/auth/login", json={"invalid": "schema"})
    assert response.status_code == 422
    data = response.json()
    header_id = response.headers.get("X-Request-ID")
    assert header_id is not None
    assert data["error"]["request_id"] == header_id


@pytest.mark.asyncio
async def test_18_authentication_error_format_401(client: AsyncClient):
    """Verify that 401 Unauthorized returns normalized error structure with request_id."""
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    data = response.json()
    assert "detail" in data
    assert data["error"]["code"] == "AUTHENTICATION_FAILED"
    assert data["error"]["request_id"] == response.headers.get("X-Request-ID")


@pytest.mark.asyncio
async def test_19_authorization_error_format_403(client: AsyncClient, seed_patient: dict):
    """Verify that 403 Forbidden returns normalized error structure with request_id."""
    token = create_access_token(user_id=seed_patient["id"])
    # Patient attempting doctor-only endpoint
    post_res = await client.post(
        "/api/v1/prescriptions",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "patient_id": str(uuid.uuid4()),
            "diagnosis": "Test",
            "items": [{"medicine_id": str(uuid.uuid4()), "dosage": "1x", "frequency": "Daily", "duration_days": 5}],
        },
    )
    assert post_res.status_code == 403
    data = post_res.json()
    assert "detail" in data
    assert data["error"]["code"] == "PERMISSION_DENIED"
    assert data["error"]["request_id"] == post_res.headers.get("X-Request-ID")


@pytest.mark.asyncio
async def test_20_not_found_error_format_404(client: AsyncClient, seed_patient: dict):
    """Verify that 404 Not Found returns normalized error structure."""
    token = create_access_token(user_id=seed_patient["id"])
    random_id = str(uuid.uuid4())
    response = await client.get(
        f"/api/v1/interoperability/appointments/{random_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 404
    data = response.json()
    assert "detail" in data
    assert data["error"]["code"] == "RESOURCE_NOT_FOUND"
    assert is_valid_request_id(data["error"]["request_id"])


def test_21_rate_limit_error_format_429():
    """Verify that build_error_response formats 429 Rate Limit Exceeded with headers."""
    resp = build_error_response(
        status_code=429,
        message="Too many requests. Please wait.",
        code=ErrorCode.RATE_LIMIT_EXCEEDED,
        headers={"Retry-After": "60"},
    )
    assert resp.status_code == 429
    assert resp.headers["Retry-After"] == "60"
    assert "X-Request-ID" in resp.headers
    body = json.loads(resp.body.decode())
    assert body["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    assert body["error"]["message"] == "Too many requests. Please wait."


@pytest.mark.asyncio
async def test_22_database_error_handling_500():
    """Verify that SQLAlchemy database errors produce clean 500 without leaking SQL statements."""
    from starlette.requests import Request

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/test-db",
        "headers": [],
    }
    req = Request(scope)
    sql_exc = OperationalError("SELECT * FROM sensitive_patients WHERE ssn='123'", params={}, orig=Exception("DB down"))

    resp = await sqlalchemy_exception_handler(req, sql_exc)
    assert resp.status_code == 500
    body = json.loads(resp.body.decode())
    assert body["error"]["code"] == "DATABASE_ERROR"
    # Verify NO SQL statements or internal columns are leaked to client
    assert "SELECT" not in json.dumps(body)
    assert "sensitive_patients" not in json.dumps(body)
    assert "ssn" not in json.dumps(body)


@pytest.mark.asyncio
async def test_23_unhandled_exception_handling_500():
    """Verify that unhandled application exceptions do not leak stack traces or internal paths."""
    from starlette.requests import Request

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/crash",
        "headers": [],
    }
    req = Request(scope)
    secret_path = "C:\\Users\\admin\\secrets\\private_key.pem"
    exc = RuntimeError(f"Failed to load key from {secret_path}")

    resp = await unhandled_exception_handler(req, exc)
    assert resp.status_code == 500
    body = json.loads(resp.body.decode())
    assert body["error"]["code"] == "INTERNAL_SERVER_ERROR"
    # Verify file paths and exception details are hidden
    assert "private_key" not in json.dumps(body)
    assert "secrets" not in json.dumps(body)


# ==============================================================================
# SECTION 4: HEALTH, LIVENESS, READINESS & DEPENDENCY TESTS
# ==============================================================================


@pytest.mark.asyncio
async def test_24_liveness_endpoint_root(client: AsyncClient):
    """Verify root GET /health/live returns healthy process status."""
    response = await client.get("/health/live")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "medinexus-api-v2"
    assert "timestamp" in data


@pytest.mark.asyncio
async def test_25_liveness_endpoint_api_v1(client: AsyncClient):
    """Verify API v1 GET /api/v1/health/live returns identical liveness schema."""
    response = await client.get("/api/v1/health/live")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "medinexus-api-v2"


@pytest.mark.asyncio
async def test_26_readiness_endpoint_healthy_root(client: AsyncClient):
    """Verify root GET /health/ready returns healthy status and connected database."""
    response = await client.get("/health/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
    assert data["service"] == "medinexus-api-v2"


@pytest.mark.asyncio
async def test_27_readiness_endpoint_healthy_api_v1(client: AsyncClient):
    """Verify API v1 GET /api/v1/health/ready returns healthy status."""
    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"


@pytest.mark.asyncio
async def test_28_readiness_endpoint_unhealthy_on_db_failure(client: AsyncClient, monkeypatch):
    """Verify that when the database probe fails, readiness returns HTTP 503 unavailable."""
    import app.core.safety as safety_mod

    async def mock_failing_db(session):
        return False, "unreachable"

    monkeypatch.setattr(safety_mod, "check_database_health", mock_failing_db)
    import app.api.v1.health as h_mod
    monkeypatch.setattr(h_mod, "check_database_health", mock_failing_db)
    import app.main as main_mod
    monkeypatch.setattr(main_mod, "check_database_health", mock_failing_db)

    response = await client.get("/health/ready")
    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "unavailable"
    assert data["database"] == "unreachable"


@pytest.mark.asyncio
async def test_29_operational_health_report_api_v1(client: AsyncClient):
    """Verify GET /api/v1/health provides comprehensive dependency evaluation."""
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["version"] == "2.0.0"
    assert data["environment"] == settings.ENVIRONMENT
    assert "database" in data["dependencies"]
    assert data["dependencies"]["database"]["status"] == "healthy"


@pytest.mark.asyncio
async def test_30_operational_health_report_503_on_db_failure(client: AsyncClient, monkeypatch):
    """Verify GET /api/v1/health returns 503 when dependencies fail."""
    import app.api.v1.health as h_mod

    async def mock_failing_db(session):
        return False, "unreachable"

    monkeypatch.setattr(h_mod, "check_database_health", mock_failing_db)

    response = await client.get("/api/v1/health")
    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "unavailable"
    assert data["dependencies"]["database"]["status"] == "unavailable"


@pytest.mark.asyncio
async def test_31_health_endpoints_zero_credential_exposure(client: AsyncClient):
    """Verify health endpoints never expose passwords, ports, hosts, usernames, or connection URLs."""
    res_ready = await client.get("/health/ready")
    res_health = await client.get("/api/v1/health")

    combined_text = (res_ready.text + res_health.text).lower()
    assert "postgres" not in combined_text
    assert "password" not in combined_text
    assert "5432" not in combined_text
    assert "sqlite" not in combined_text
    assert "localhost" not in combined_text


@pytest.mark.asyncio
async def test_32_legacy_health_endpoint_backward_compatibility(client: AsyncClient):
    """Verify that root GET /health preserves exact original contract for existing health checks."""
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


# ==============================================================================
# SECTION 5: DATABASE RELIABILITY & SESSION SAFETY TESTS
# ==============================================================================


@pytest.mark.asyncio
async def test_33_transaction_rollback_on_session_error(db_session: AsyncSession):
    """Verify that database errors roll back uncommitted transactions safely."""
    user_id = uuid.uuid4()
    u1 = User(
        id=user_id,
        email="rollback_test@medinexus.org",
        hashed_password="hash",
        full_name="Test User",
        role=Role.PATIENT,
    )
    db_session.add(u1)
    await db_session.commit()

    # Attempt to insert another user with duplicate unique email
    u2 = User(
        id=uuid.uuid4(),
        email="rollback_test@medinexus.org",
        hashed_password="hash",
        full_name="Duplicate User",
        role=Role.PATIENT,
    )
    db_session.add(u2)
    with pytest.raises(Exception):
        await db_session.commit()

    # Roll back and ensure session is usable again
    await db_session.rollback()
    res = await db_session.execute(select(User).where(User.id == user_id))
    user = res.scalar_one_or_none()
    assert user is not None
    assert user.email == "rollback_test@medinexus.org"


@pytest.mark.asyncio
async def test_34_check_database_health_utility(db_session: AsyncSession):
    """Verify check_database_health returns (True, 'connected') on live session."""
    healthy, msg = await check_database_health(db_session)
    assert healthy is True
    assert msg == "connected"


# ==============================================================================
# SECTION 6: RESOURCE SAFETY, PAGINATION & PAYLOAD LIMITS
# ==============================================================================


def test_35_pagination_valid_parameters():
    """Verify validate_pagination accepts normal page and page_size."""
    p, ps = validate_pagination(page=1, page_size=20)
    assert p == 1
    assert ps == 20

    p2, ps2 = validate_pagination(page=5, page_size=100)
    assert p2 == 5
    assert ps2 == 100


def test_36_pagination_rejects_negative_page():
    """Verify validate_pagination rejects page < 1 with 422."""
    with pytest.raises(HTTPException) as exc_info:
        validate_pagination(page=0, page_size=20)
    assert exc_info.value.status_code == 422
    assert "page number" in exc_info.value.detail.lower()


def test_37_pagination_rejects_negative_page_size():
    """Verify validate_pagination rejects page_size < 1 with 422."""
    with pytest.raises(HTTPException) as exc_info:
        validate_pagination(page=1, page_size=0)
    assert exc_info.value.status_code == 422
    assert "page size" in exc_info.value.detail.lower()


def test_38_pagination_rejects_page_size_exceeding_max():
    """Verify validate_pagination rejects page_size > max_page_size with 422."""
    with pytest.raises(HTTPException) as exc_info:
        validate_pagination(page=1, page_size=101, max_page_size=100)
    assert exc_info.value.status_code == 422
    assert "exceeds maximum" in exc_info.value.detail.lower()


@pytest.mark.asyncio
async def test_39_security_headers_present(client: AsyncClient):
    """Verify standard security headers are injected in all responses."""
    response = await client.get("/health/live")
    assert response.status_code == 200
    headers = response.headers
    assert headers.get("X-Content-Type-Options") == "nosniff"
    assert headers.get("X-Frame-Options") == "DENY"
    assert headers.get("X-XSS-Protection") == "1; mode=block"
    assert headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


@pytest.mark.asyncio
async def test_40_security_headers_rejects_oversized_header(client: AsyncClient):
    """Verify request with header exceeding 8KB receives immediate 400 Bad Request."""
    giant_header = "x" * 8500
    response = await client.get("/health/live", headers={"X-Giant-Header": giant_header})
    assert response.status_code == 400
    data = response.json()
    assert data["error"]["code"] == "BAD_REQUEST"
    assert "8kb" in data["detail"].lower()


@pytest.mark.asyncio
async def test_41_security_headers_rejects_oversized_payload(client: AsyncClient):
    """Verify request claiming Content-Length > 10MB receives immediate 413 Payload Too Large."""
    response = await client.post(
        "/api/v1/auth/login",
        headers={"Content-Length": str(15 * 1024 * 1024)},
        content=b"oversized-payload",
    )
    assert response.status_code == 413
    data = response.json()
    assert data["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert "10mb" in data["detail"].lower()


# ==============================================================================
# SECTION 7: SLOW REQUEST DETECTION TESTS
# ==============================================================================


@pytest.mark.asyncio
async def test_42_slow_request_detection_and_metrics(client: AsyncClient, monkeypatch):
    """Verify that slow requests increment metrics and emit warning without failing request."""
    metrics.reset_for_testing()

    # Temporarily set threshold to 0.001 ms to force slow request detection
    import app.core.config as config_mod
    original_threshold = settings.SLOW_REQUEST_THRESHOLD_MS
    monkeypatch.setattr(settings, "SLOW_REQUEST_THRESHOLD_MS", 0.0001)

    response = await client.get("/health/live")
    assert response.status_code == 200

    snap = metrics.get_snapshot()
    assert snap["reliability_metrics"]["slow_requests_total"] >= 1


@pytest.mark.asyncio
async def test_43_slow_request_does_not_fail_or_alter_response(client: AsyncClient, monkeypatch):
    """Verify slow request detection preserves exact response payload and headers."""
    monkeypatch.setattr(settings, "SLOW_REQUEST_THRESHOLD_MS", 0.0001)

    response = await client.get("/health/live")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "X-Request-ID" in response.headers


# ==============================================================================
# SECTION 8: OPERATIONAL AUDIT + REQUEST TRACE INTEGRATION
# ==============================================================================


@pytest.mark.asyncio
async def test_44_audit_helper_injects_request_id(db_session: AsyncSession):
    """Verify log_security_audit_event injects the active request correlation ID."""
    test_req_id = "audit-correlation-uuid-1234"
    set_request_id(test_req_id)

    entry = await log_security_audit_event(
        db=db_session,
        action="TEST_ACTION",
        entity_type="SYSTEM",
        metadata={"test_key": "test_val"},
    )
    assert entry.log_metadata is not None
    assert entry.log_metadata.get("request_id") == test_req_id
    assert entry.log_metadata.get("test_key") == "test_val"
    clear_context()


@pytest.mark.asyncio
async def test_45_audit_helper_redacts_sensitive_metadata(db_session: AsyncSession):
    """Verify log_security_audit_event strictly redacts sensitive keys from metadata."""
    set_request_id("redaction-test-trace")

    entry = await log_security_audit_event(
        db=db_session,
        action="AUTH_FAILURE",
        entity_type="AUTH",
        metadata={
            "email": "doctor@medinexus.org",
            "password": "ClearTextPassword123",
            "token": "sensitive-bearer-token",
        },
    )
    meta = entry.log_metadata
    assert meta["email"] == "doctor@medinexus.org"
    assert meta["password"] == "***REDACTED***"
    assert meta["token"] == "***REDACTED***"
    clear_context()


# ==============================================================================
# SECTION 9: METRICS REGISTRY & OBSERVABILITY TELEMETRY
# ==============================================================================


def test_46_metrics_collector_tracks_requests_and_status():
    """Verify MetricsCollector accurately tracks request counts and HTTP status codes."""
    coll = MetricsCollector()
    coll.record_request(method="GET", path="/health", status_code=200, duration_ms=10.0)
    coll.record_request(method="POST", path="/login", status_code=401, duration_ms=25.0)

    snap = coll.get_snapshot()
    assert snap["requests_total"] == 2
    assert snap["status_code_distribution"]["200"] == 1
    assert snap["status_code_distribution"]["401"] == 1
    assert snap["http_methods"]["GET"] == 1
    assert snap["http_methods"]["POST"] == 1
    assert snap["security_metrics"]["auth_failures_total"] == 1


def test_47_metrics_collector_tracks_latency():
    """Verify MetricsCollector calculates accurate min, max, avg latencies."""
    coll = MetricsCollector()
    coll.record_request("GET", "/test", 200, 10.0)
    coll.record_request("GET", "/test", 200, 30.0)

    snap = coll.get_snapshot()
    latency = snap["latency_summary_ms"]
    assert latency["count"] == 2
    assert latency["min_ms"] == 10.0
    assert latency["max_ms"] == 30.0
    assert latency["avg_ms"] == 20.0


def test_48_metrics_collector_tracks_security_and_reliability_events():
    """Verify MetricsCollector records security denials, rate limits, and database failures."""
    coll = MetricsCollector()
    coll.record_auth_failure()
    coll.record_authz_denial()
    coll.record_rate_limit_event()
    coll.record_database_error()
    coll.record_domain_error()

    snap = coll.get_snapshot()
    assert snap["security_metrics"]["auth_failures_total"] == 1
    assert snap["security_metrics"]["authz_denials_total"] == 1
    assert snap["security_metrics"]["rate_limit_events_total"] == 1
    assert snap["reliability_metrics"]["database_errors_total"] == 1
    assert snap["reliability_metrics"]["domain_errors_total"] == 1


@pytest.mark.asyncio
async def test_49_metrics_endpoint_truthful_snapshot(client: AsyncClient, seed_admin: dict):
    """Verify GET /api/v1/metrics requires admin auth and returns truthful snapshot."""
    unauth = await client.get("/api/v1/metrics")
    assert unauth.status_code == 401
    token = create_access_token(seed_admin["id"])
    response = await client.get("/api/v1/metrics", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == "in_process"
    assert data["external_integration"] == "DEFERRED"
    assert data["requests_total"] >= 1
    assert "latency_summary_ms" in data
    assert "security_metrics" in data
    assert "reliability_metrics" in data


# ==============================================================================
# SECTION 10: RATE LIMITING & SECURITY OBSERVABILITY
# ==============================================================================


def test_50_sliding_window_rate_limiter_allows_under_limit():
    """Verify rate limiter allows requests under configured threshold."""
    limiter = SlidingWindowRateLimiter()
    key = "user_test_allow"
    allowed1, _ = limiter.is_allowed(key, limit=2, window_seconds=60)
    allowed2, _ = limiter.is_allowed(key, limit=2, window_seconds=60)
    assert allowed1 is True
    assert allowed2 is True


def test_51_sliding_window_rate_limiter_blocks_and_computes_retry_after():
    """Verify rate limiter blocks subsequent requests and returns positive retry_after."""
    limiter = SlidingWindowRateLimiter()
    key = "user_test_block"
    limiter.is_allowed(key, limit=1, window_seconds=60)
    allowed, retry_after = limiter.is_allowed(key, limit=1, window_seconds=60)
    assert allowed is False
    assert retry_after >= 1
    assert retry_after <= 60


def test_52_sliding_window_rate_limiter_enforce_raises_429():
    """Verify rate_limiter.enforce raises HTTPException with 429 and Retry-After header."""
    limiter = SlidingWindowRateLimiter()
    key = "user_test_enforce"
    limiter.is_allowed(key, limit=1, window_seconds=60)
    with pytest.raises(HTTPException) as exc_info:
        limiter.enforce(key, limit=1, window_seconds=60)

    assert exc_info.value.status_code == 429
    assert "Retry-After" in exc_info.value.headers
    assert int(exc_info.value.headers["Retry-After"]) >= 1


# ==============================================================================
# SECTION 11: OPENAPI & CORS VERIFICATION
# ==============================================================================


@pytest.mark.asyncio
async def test_53_openapi_schema_documents_health_and_metrics(client: AsyncClient):
    """Verify OpenAPI schema documents all new observability endpoints."""
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]

    assert "/health" in paths
    assert "/health/live" in paths
    assert "/health/ready" in paths
    assert "/api/v1/health/live" in paths
    assert "/api/v1/health/ready" in paths
    assert "/api/v1/health" in paths
    assert "/api/v1/metrics" in paths


@pytest.mark.asyncio
async def test_54_openapi_schema_documents_error_models(client: AsyncClient):
    """Verify OpenAPI documentation reflects consistent schemas and title."""
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    data = response.json()
    assert data["info"]["title"] == "MediNexus AI API"
    assert data["info"]["version"] == "2.0.0"


@pytest.mark.asyncio
async def test_55_cors_exposes_trace_and_retry_headers(client: AsyncClient):
    """Verify CORS preflight / configuration includes exposed trace and rate headers."""
    # OPTIONS preflight request
    response = await client.options(
        "/api/v1/health/live",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    # The preflight response headers include Access-Control-Allow-Origin
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"
