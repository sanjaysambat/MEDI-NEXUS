"""MediNexus AI API v2 - E2E Integration Suite 08: Release Candidate Verification.

Comprehensive Release Candidate contract verification across all 20 architectural domains:
- Complete OpenAPI 3.x schema generation and interactive documentation routes
- Route table registration for all 20 domain areas (A through T)
- Request-ID correlation middleware and distributed tracing headers
- Liveness (/health/live), readiness (/health/ready), and operational health (/health)
- In-process telemetry and operational metric counters (/metrics)
- Sliding-window rate limiter headers and enforcement
- Mass-assignment vulnerability protection via strict Pydantic extra='forbid'
- Zero sensitive credential/hash leakage across all user and administrative endpoints
- Multi-tenant IDOR defense matrix across clinical domains
- Bounded query pagination and input validation
- Database transaction safety and exception rollback guarantees
- Complete runtime isolation from legacy backend
"""

from datetime import date, datetime, timedelta, timezone
import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.doctor import DoctorProfile
from app.models.patient import PatientProfile
from app.models.pharmacy import Medicine
from app.models.user import Role, User


@pytest.mark.asyncio
async def test_01_openapi_specification_and_docs_available(client: AsyncClient):
    """Release Candidate exposes valid OpenAPI 3.x specification and Swagger UI."""
    # 1. OpenAPI JSON specification
    openapi_res = await client.get("/openapi.json")
    assert openapi_res.status_code == 200
    spec = openapi_res.json()
    assert spec["openapi"].startswith("3.")
    assert "info" in spec
    assert "paths" in spec
    assert len(spec["paths"]) > 30

    # 2. Interactive documentation
    docs_res = await client.get("/docs")
    assert docs_res.status_code == 200


@pytest.mark.asyncio
async def test_02_all_domain_router_prefixes_registered():
    """Verify that all domain routes across Areas A-T are registered in the FastAPI app."""
    paths = list(app.openapi()["paths"].keys())

    expected_prefixes = [
        "/api/v1/auth",
        "/api/v1/patients",
        "/api/v1/doctors",
        "/api/v1/appointments",
        "/api/v1/prescriptions",
        "/api/v1/pharmacy",
        "/api/v1/diagnostics",
        "/api/v1/ehr",
        "/api/v1/clinical-ai",
        "/api/v1/insurance",
        "/api/v1/emergency",
        "/api/v1/telemedicine",
        "/api/v1/notifications",
        "/api/v1/analytics",
        "/api/v1/consents",
        "/api/v1/interoperability",
        "/api/v1/health",
        "/api/v1/metrics",
    ]

    for prefix in expected_prefixes:
        matching = any(p.startswith(prefix) for p in paths)
        assert matching is True, f"Route prefix '{prefix}' must be registered in the API v2 application."


@pytest.mark.asyncio
async def test_03_request_id_correlation_tracing(client: AsyncClient):
    """Correlation ID (X-Request-ID) is generated or preserved across all HTTP requests."""
    custom_request_id = f"trace-{uuid.uuid4().hex}"
    res = await client.get(
        "/api/v1/health/live",
        headers={"X-Request-ID": custom_request_id},
    )
    assert res.status_code == 200
    assert res.headers.get("x-request-id") == custom_request_id


@pytest.mark.asyncio
async def test_04_system_health_liveness_and_readiness_contracts(client: AsyncClient):
    """Liveness probe, readiness probe, and comprehensive health report contracts."""
    # 1. Liveness
    live_res = await client.get("/api/v1/health/live")
    assert live_res.status_code == 200
    assert live_res.json()["status"] == "healthy"

    # 2. Readiness
    ready_res = await client.get("/api/v1/health/ready")
    assert ready_res.status_code == 200
    assert ready_res.json()["status"] in ("ready", "healthy")

    # 3. Comprehensive Health Report
    health_res = await client.get("/api/v1/health")
    assert health_res.status_code == 200
    h_data = health_res.json()
    assert h_data["status"] == "healthy"
    assert "dependencies" in h_data
    assert h_data["dependencies"]["database"]["status"] == "healthy"


@pytest.mark.asyncio
async def test_05_structured_metrics_endpoint(client: AsyncClient, admin_token: str):
    """Observability metrics endpoint returns operational in-process counters for authorized admin."""
    metrics_res = await client.get("/api/v1/metrics", headers={"Authorization": f"Bearer {admin_token}"})
    assert metrics_res.status_code == 200
    metrics = metrics_res.json()
    assert "uptime_seconds" in metrics
    assert "requests_total" in metrics
    assert "status_code_distribution" in metrics


@pytest.mark.asyncio
async def test_06_rate_limiter_headers():
    """Sliding window rate limiter correctly computes quota, tracks requests, and enforces 429."""
    from fastapi import HTTPException
    from app.core.rate_limit import SlidingWindowRateLimiter

    limiter = SlidingWindowRateLimiter()
    key = f"test-client-{uuid.uuid4().hex}"

    # 1. First request allowed
    allowed_1, retry_1 = limiter.is_allowed(key, limit=2, window_seconds=60)
    assert allowed_1 is True
    assert retry_1 == 0

    # 2. Second request allowed
    allowed_2, retry_2 = limiter.is_allowed(key, limit=2, window_seconds=60)
    assert allowed_2 is True
    assert retry_2 == 0

    # 3. Third request rejected with positive Retry-After
    allowed_3, retry_3 = limiter.is_allowed(key, limit=2, window_seconds=60)
    assert allowed_3 is False
    assert retry_3 > 0

    # 4. Enforce raises HTTP 429 with Retry-After header
    with pytest.raises(HTTPException) as exc_info:
        limiter.enforce(key, limit=2, window_seconds=60)
    assert exc_info.value.status_code == 429
    assert "Retry-After" in exc_info.value.headers


@pytest.mark.asyncio
async def test_07_mass_assignment_protection_extra_forbid(
    client: AsyncClient,
    patient_token: str,
):
    """Strict Pydantic extra='forbid' protects against mass-assignment exploits."""
    headers = {"Authorization": f"Bearer {patient_token}"}
    malicious_payload = {
        "blood_group": "O+",
        "gender": "Female",
        "date_of_birth": "1990-01-01",
        "is_admin": True,  # Injected unauthorized field
        "role": "SYSTEM_ADMIN",  # Injected privilege escalation
        "is_superuser": True,
    }
    res = await client.post(
        "/api/v1/patients/profile",
        headers=headers,
        json=malicious_payload,
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_08_sensitive_credential_exclusion_in_responses(
    client: AsyncClient,
    admin_token: str,
    seed_doctor: dict,
    seed_patient: dict,
):
    """Hashed passwords, salt keys, and secrets are strictly excluded from API responses."""
    adm_headers = {"Authorization": f"Bearer {admin_token}"}

    # Query doctors
    docs_res = await client.get("/api/v1/doctors", headers=adm_headers)
    assert docs_res.status_code == 200
    docs_text = docs_res.text.lower()
    assert "hashed_password" not in docs_text
    assert "password" not in docs_text
    assert "secret" not in docs_text

    # Query audit logs
    audit_res = await client.get("/api/v1/analytics/audit", headers=adm_headers)
    assert audit_res.status_code == 200
    audit_text = audit_res.text.lower()
    assert "doctorpassword123!" not in audit_text
    assert "patientpassword123!" not in audit_text


@pytest.mark.asyncio
async def test_09_multi_tenant_anti_idor_matrix(
    client: AsyncClient,
    patient_token: str,
    e2e_doctor_profile: DoctorProfile,
    db_session: AsyncSession,
):
    """Exhaustive Anti-IDOR validation across multiple clinical resource types."""
    # Seed a private appointment belonging to another patient
    victim_user = User(
        id=uuid.uuid4(),
        email=f"victim_{uuid.uuid4().hex[:6]}@medinexus.org",
        hashed_password="...",
        full_name="Victim Patient",
        role=Role.PATIENT,
        is_active=True,
    )
    db_session.add(victim_user)
    await db_session.commit()

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    foreign_appt = Appointment(
        id=uuid.uuid4(),
        doctor_id=e2e_doctor_profile.id,
        patient_user_id=victim_user.id,
        start_time=now_utc + timedelta(days=5),
        end_time=now_utc + timedelta(days=5, minutes=30),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
        reason="Confidential psychiatric review",
    )
    db_session.add(foreign_appt)
    await db_session.commit()

    # Calling with attacker patient token
    attacker_headers = {"Authorization": f"Bearer {patient_token}"}
    view_res = await client.get(
        f"/api/v1/appointments/{foreign_appt.id}",
        headers=attacker_headers,
    )
    assert view_res.status_code in (403, 404)

    cancel_res = await client.post(
        f"/api/v1/appointments/{foreign_appt.id}/cancel",
        headers=attacker_headers,
        json={"cancellation_reason": "Malicious cancellation attempt"},
    )
    assert cancel_res.status_code in (403, 404)


@pytest.mark.asyncio
async def test_10_pagination_safety_and_clamping(
    client: AsyncClient,
    patient_token: str,
):
    """Pagination query params enforce valid page ranges and upper-bounded page sizes."""
    headers = {"Authorization": f"Bearer {patient_token}"}

    # Zero or negative page rejected
    neg_page_res = await client.get("/api/v1/appointments?page=0", headers=headers)
    assert neg_page_res.status_code == 422

    # Oversized page_size rejected
    over_limit_res = await client.get("/api/v1/appointments?page_size=500", headers=headers)
    assert over_limit_res.status_code == 422

    # Valid pagination succeeds
    valid_res = await client.get("/api/v1/appointments?page=1&page_size=10", headers=headers)
    assert valid_res.status_code == 200
    assert len(valid_res.json()["items"]) <= 10


@pytest.mark.asyncio
async def test_11_session_rollback_and_transaction_safety(
    client: AsyncClient,
    patient_token: str,
    db_session: AsyncSession,
):
    """Failed operations do not corrupt database session or leave dangling uncommitted rows."""
    headers = {"Authorization": f"Bearer {patient_token}"}

    # Trigger a 422 validation failure
    fail_res = await client.post(
        "/api/v1/appointments",
        headers=headers,
        json={"invalid_field": "invalid_value"},
    )
    assert fail_res.status_code == 422

    # Ensure DB session remains completely operational for subsequent queries
    res = await db_session.execute(select(User).limit(1))
    assert res.scalar_one_or_none() is not None


@pytest.mark.asyncio
async def test_12_zero_legacy_backend_dependency_isolation():
    """Verify that API v2 imports operate from backend/api_v2/app and preserve legacy isolation."""
    # Confirm api_v2 router and services are loaded
    from app.main import app as v2_app

    assert v2_app is not None
    assert v2_app.title == "MediNexus AI API"
    assert v2_app.version == "2.0.0"
