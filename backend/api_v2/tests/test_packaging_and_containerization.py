"""MediNexus AI API v2 - Step 20 Packaging & Containerization Verification Suite.

Tests and validates production release packaging, containerization, environment configuration,
entrypoint behavior, CI workflow, and deployment readiness without altering the PostgreSQL
schema or modifying the legacy backend.
"""

from pathlib import Path
import re

from httpx import AsyncClient
import pytest

from app.core.config import Settings
from app.main import app

API_V2_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = API_V2_DIR.parent.parent


def test_01_dockerfile_structure_and_security_contracts():
    """Verify production Dockerfile adheres to all multi-stage, non-root and security rules."""
    dockerfile_path = API_V2_DIR / "Dockerfile"
    assert dockerfile_path.exists(), "backend/api_v2/Dockerfile must exist"

    content = dockerfile_path.read_text(encoding="utf-8")

    # Multi-stage build
    assert "FROM python:3.12-slim AS builder" in content, "Must use python:3.12-slim builder"
    assert "FROM python:3.12-slim AS runtime" in content, "Must use python:3.12-slim runtime"

    # Non-root user setup
    assert "useradd" in content and "appuser" in content, "Must create dedicated non-root user appuser"
    assert "USER appuser" in content, "Must switch to non-root appuser in runtime stage"
    assert "1001" in content, "Must specify explicit UID/GID for predictable permissions"

    # Working directory & PYTHONPATH
    assert "WORKDIR /app" in content, "Must set working directory to /app"
    assert "ENV PYTHONPATH=/app" in content, "Must configure PYTHONPATH=/app"

    # Port & Healthcheck
    assert "EXPOSE 8000" in content, "Must expose port 8000"
    assert "HEALTHCHECK" in content, "Must define container HEALTHCHECK"
    assert "/health/live" in content, "HEALTHCHECK must probe process liveness endpoint"

    # Entrypoint & Command
    assert 'ENTRYPOINT ["/app/docker-entrypoint.sh"]' in content
    assert 'CMD ["uvicorn", "app.main:app"' in content, "Must use exec-form CMD for signal handling"

    # Anti-credential leak verification
    prohibited_secrets = ["password=", "secret=", "token=", "jwt_key=", "api_key="]
    for secret_pattern in prohibited_secrets:
        matches = re.findall(rf"(?i){secret_pattern}[a-zA-Z0-9_\-]+", content)
        assert len(matches) == 0, f"Dockerfile must not contain embedded secrets: {matches}"


def test_02_dockerignore_rules():
    """Verify .dockerignore excludes sensitive files, virtualenvs, caches, and test artifacts."""
    dockerignore_path = API_V2_DIR / ".dockerignore"
    assert dockerignore_path.exists(), "backend/api_v2/.dockerignore must exist"

    content = dockerignore_path.read_text(encoding="utf-8")

    required_exclusions = [
        ".git",
        "__pycache__",
        ".venv",
        ".pytest_cache",
        ".env",
        "tests/",
        "*.db",
    ]
    for pattern in required_exclusions:
        assert pattern in content, f".dockerignore must exclude {pattern}"

    # Verify exceptions are preserved for examples
    assert "!.env.example" in content or "!.env.production.example" in content


def test_03_production_env_example_safety():
    """Verify .env.production.example contains only placeholders and production-safe defaults."""
    env_prod_path = API_V2_DIR / ".env.production.example"
    assert env_prod_path.exists(), "backend/api_v2/.env.production.example must exist"

    content = env_prod_path.read_text(encoding="utf-8")

    # Production application defaults
    assert "ENVIRONMENT=production" in content, "Must default to ENVIRONMENT=production"
    assert "DEBUG=False" in content, "Must default to DEBUG=False in production template"

    # Required variable placeholders
    required_keys = [
        "JWT_SECRET",
        "JWT_REFRESH_SECRET",
        "DATABASE_URL",
        "CORS_ORIGINS",
        "POSTGRES_SERVER",
        "HOST",
        "PORT",
    ]
    for key in required_keys:
        assert key in content, f".env.production.example must document {key}"

    # Ensure no real passwords or production keys are present in template
    assert "change-me" not in content.lower() or "<GENERATE" in content


def test_04_docker_compose_production_safety():
    """Verify docker-compose.production.yml maintains network isolation and avoids clashing."""
    compose_path = API_V2_DIR / "docker-compose.production.yml"
    assert compose_path.exists(), "docker-compose.production.yml must exist"

    content = compose_path.read_text(encoding="utf-8")

    # API service assertions
    assert "api_v2:" in content, "Must define api_v2 service"
    assert "image: medinexus-api-v2:2.0.0-rc1" in content
    assert "healthcheck:" in content, "Must configure container healthcheck"

    # Port mapping safety
    assert "${PORT:-8000}:8000" in content

    # DB sandbox isolation (if included, must avoid host port 5432)
    if "db_sandbox:" in content:
        assert "5433:5432" in content, "Local sandbox DB must map to 5433 to avoid clashing with host Postgres"


def test_05_docker_entrypoint_script():
    """Verify docker-entrypoint.sh has proper signal passing and production pre-flight checks."""
    entrypoint_path = API_V2_DIR / "docker-entrypoint.sh"
    assert entrypoint_path.exists(), "docker-entrypoint.sh must exist"

    content = entrypoint_path.read_text(encoding="utf-8")

    assert "#!/bin/sh" in content
    assert "set -e" in content
    assert 'exec "$@"' in content, "Must use exec to forward OS signals to Uvicorn process"
    assert "ENVIRONMENT" in content


def test_06_deployment_documentation_and_safety_disclaimers():
    """Verify DEPLOYMENT.md contains the required non-negotiable safety declarations."""
    deploy_doc = API_V2_DIR / "DEPLOYMENT.md"
    assert deploy_doc.exists(), "DEPLOYMENT.md must exist"

    content = deploy_doc.read_text(encoding="utf-8")

    # Required verbatim safety rule from Step 20 specification
    expected_statement = "API v2 containerization does not modify the PostgreSQL schema and does not execute Alembic migrations automatically."
    assert expected_statement in content, "Must include exact database immutability disclaimer"

    assert "backend/app" in content, "Must document legacy backend isolation"
    assert "RC-1" in content, "Must document Release Candidate RC-1 status"
    assert "/health/live" in content and "/health/ready" in content, "Must document orchestrator probes"


def test_07_github_actions_ci_workflow():
    """Verify CI workflow validates tests, Docker build, and health check."""
    ci_path = REPO_ROOT / ".github" / "workflows" / "api-v2-ci.yml"
    assert ci_path.exists(), ".github/workflows/api-v2-ci.yml must exist"

    content = ci_path.read_text(encoding="utf-8")

    assert "backend/api_v2/**" in content, "CI must trigger on api_v2 changes"
    assert "test-api-v2" in content, "Must define testing job"
    assert "docker-packaging-and-healthcheck" in content, "Must define docker packaging job"
    assert "/health/live" in content, "CI must test liveness probe"
    assert "appuser" in content, "CI must verify non-root execution"


def test_08_production_settings_configuration():
    """Verify Settings behaves safely with production overrides."""
    prod_settings = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        CORS_ORIGINS=["https://app.medinexus.health"],
        JWT_SECRET="secure-production-jwt-secret-min-32-chars-xyz",
        JWT_REFRESH_SECRET="secure-production-refresh-secret-min-32-chars-xyz",
        DATABASE_URL="postgresql://prod_user:secret@db.internal:5432/medinexus",
    )

    assert prod_settings.ENVIRONMENT == "production"
    assert prod_settings.DEBUG is False
    assert prod_settings.CORS_ORIGINS == ["https://app.medinexus.health"]
    assert prod_settings.effective_jwt_secret == "secure-production-jwt-secret-min-32-chars-xyz"
    # Auto driver normalization
    assert prod_settings.async_database_url.startswith("postgresql+asyncpg://")


@pytest.mark.asyncio
async def test_09_production_core_endpoints_contract(client: AsyncClient):
    """Verify that root, health, liveness, and OpenAPI contracts respond cleanly for container probes."""
    # 1. Root service status
    root_res = await client.get("/")
    assert root_res.status_code == 200
    root_data = root_res.json()
    assert root_data["message"] == "MediNexus AI API"
    assert root_data["status"] == "running"

    # 2. General health endpoint
    health_res = await client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "healthy"

    # 3. Process liveness probe (used by container HEALTHCHECK)
    live_res = await client.get("/health/live")
    assert live_res.status_code == 200
    live_data = live_res.json()
    assert live_data["status"] == "healthy"
    assert live_data["service"] == "medinexus-api-v2"

    # 4. OpenAPI JSON specification
    openapi_res = await client.get("/openapi.json")
    assert openapi_res.status_code == 200
    spec = openapi_res.json()
    assert spec["info"]["title"] == "MediNexus AI API"
    assert spec["info"]["version"] == "2.0.0"


@pytest.mark.asyncio
async def test_10_production_security_headers_and_correlation_headers(client: AsyncClient):
    """Verify container responses include standard security headers and correlation IDs."""
    res = await client.get("/health/live")
    assert res.status_code == 200

    # Correlation tracing
    assert "x-request-id" in res.headers
    assert len(res.headers["x-request-id"]) > 0

    # Security headers
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
