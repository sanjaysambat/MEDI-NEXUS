"""MediNexus AI API v2 - Foundation Tests.

Validates core endpoints, documentation routes, and settings configuration.
"""

from httpx import ASGITransport, AsyncClient
import pytest

from app.core.config import get_settings
from app.main import app


@pytest.fixture
async def async_client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client


@pytest.mark.asyncio
async def test_root_endpoint(async_client):
    """Verify GET / returns expected message, version, and running status."""
    response = await async_client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "message": "MediNexus AI API",
        "version": "2.0.0",
        "status": "running",
    }


@pytest.mark.asyncio
async def test_health_endpoint(async_client):
    """Verify GET /health returns status healthy."""
    response = await async_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
    }


@pytest.mark.asyncio
async def test_api_v1_root_endpoint(async_client):
    """Verify GET /api/v1/ returns expected active status."""
    response = await async_client.get("/api/v1/")
    assert response.status_code == 200
    assert response.json() == {
        "message": "MediNexus API v1",
        "status": "active",
    }


@pytest.mark.asyncio
async def test_swagger_documentation_endpoint(async_client):
    """Verify GET /docs serves interactive OpenAPI documentation."""
    response = await async_client.get("/docs")
    assert response.status_code == 200
    assert "swagger-ui" in response.text.lower() or "html" in response.headers.get("content-type", "")


@pytest.mark.asyncio
async def test_redoc_documentation_endpoint(async_client):
    """Verify GET /redoc serves ReDoc documentation."""
    response = await async_client.get("/redoc")
    assert response.status_code == 200
    assert "redoc" in response.text.lower() or "html" in response.headers.get("content-type", "")


@pytest.mark.asyncio
async def test_openapi_json_endpoint(async_client):
    """Verify GET /openapi.json returns valid OpenAPI 3 schema."""
    response = await async_client.get("/openapi.json")
    assert response.status_code == 200
    data = response.json()
    assert data["info"]["title"] == "MediNexus AI API"
    assert data["info"]["version"] == "2.0.0"
    assert "/health" in data["paths"]
    assert "/api/v1/" in data["paths"]
    assert "/api/v1/auth/register" in data["paths"]
    assert "/api/v1/auth/login" in data["paths"]
    assert "/api/v1/auth/me" in data["paths"]
    assert "/api/v1/auth/profile" in data["paths"]
    assert "/api/v1/auth/change-password" in data["paths"]
    assert "/api/v1/auth/refresh" in data["paths"]
    assert "/api/v1/auth/protected-test" in data["paths"]
    assert "/api/v1/patients/profile" in data["paths"]
    assert "/api/v1/patients/{patient_id}" in data["paths"]
    assert "/api/v1/doctors" in data["paths"]
    assert "/api/v1/doctors/profile" in data["paths"]
    assert "/api/v1/appointments" in data["paths"]
    assert "/api/v1/appointments/doctor" in data["paths"]
    assert "/api/v1/appointments/doctors/{doctor_id}/availability" in data["paths"]
    assert "/api/v1/appointments/{appointment_id}" in data["paths"]
    assert "/api/v1/appointments/{appointment_id}/cancel" in data["paths"]
    assert "/api/v1/prescriptions" in data["paths"]
    assert "/api/v1/prescriptions/{prescription_id}" in data["paths"]
    assert "/api/v1/prescriptions/verify-token" in data["paths"]
    assert "/api/v1/prescriptions/{prescription_id}/dispense" in data["paths"]
    assert "/api/v1/prescriptions/{prescription_id}/status" in data["paths"]
    assert "/api/v1/laboratories" in data["paths"]
    assert "/api/v1/diagnostics/orders" in data["paths"]
    assert "/api/v1/diagnostics/reports" in data["paths"]


def test_settings_database_url_generation():
    """Verify async database URL formatting."""
    settings = get_settings()
    url = settings.async_database_url
    assert url.startswith("postgresql+asyncpg://")
    assert "medinexus" in url
