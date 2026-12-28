"""MediNexus AI API v2 - Step 21 CI/CD Hardening & Release Automation Verification Suite.

Validates the hardened CI pipeline stages, release workflow, SBOM generation, immutable tagging
policies, production deployment platform contracts, rollback procedures, and secret policies
without altering the PostgreSQL schema or touching the legacy backend.
"""

import json
from pathlib import Path

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.main import app
from scripts.generate_sbom import (
    PROHIBITED_PACKAGES,
    extract_base_image,
    generate_cyclonedx_sbom,
    parse_requirements,
)

API_V2_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = API_V2_DIR.parent.parent


def test_01_ci_pipeline_stages_structure():
    """Verify api-v2-ci.yml contains all five mandated stages (Stages A through E)."""
    ci_path = REPO_ROOT / ".github" / "workflows" / "api-v2-ci.yml"
    assert ci_path.exists(), ".github/workflows/api-v2-ci.yml must exist"

    content = ci_path.read_text(encoding="utf-8")

    # Stage A: Static validation & safety
    assert "stage-a-static-and-safety" in content
    assert "compileall" in content
    assert "DEBUG=False" in content

    # Stage B: Regression suite
    assert "test-api-v2" in content
    assert "pytest tests -q" in content

    # Stage C: Security & SBOM
    assert "stage-c-security-and-sbom" in content
    assert "generate_sbom.py" in content
    assert "USER appuser" in content

    # Stages D & E: Docker build & container smoke test
    assert "docker-packaging-and-healthcheck" in content
    assert "docker build" in content
    assert "curl -s -f http://localhost:8000/health/live" in content
    assert "docker stop -t 15" in content


def test_02_ci_immutable_tagging_policy():
    """Verify that CI tags the production container with the immutable Git commit SHA."""
    ci_path = REPO_ROOT / ".github" / "workflows" / "api-v2-ci.yml"
    content = ci_path.read_text(encoding="utf-8")

    assert "github.sha" in content, "Must use ${{ github.sha }} for immutable container tagging"
    assert "medinexus-api-v2:${{ github.sha }}" in content


def test_03_release_workflow_structure_and_registry_guard():
    """Verify api-v2-release.yml supports manual/tag dispatch and guards registry publication."""
    release_path = REPO_ROOT / ".github" / "workflows" / "api-v2-release.yml"
    assert release_path.exists(), ".github/workflows/api-v2-release.yml must exist"

    content = release_path.read_text(encoding="utf-8")

    # Triggers
    assert "workflow_dispatch:" in content
    assert "release_tag:" in content
    assert "dry_run:" in content

    # Safe publishing guard (Must NOT publish unless registry is explicitly configured)
    assert "REGISTRY_URL" in content or "inputs.dry_run == false" in content
    assert "release-manifest.json" in content


def test_04_sbom_generation_and_schema_validation():
    """Verify that generate_sbom generates a valid CycloneDX 1.5 JSON SBOM without test dependencies."""
    sbom_path = API_V2_DIR / "sbom-api-v2.json"
    sbom = generate_cyclonedx_sbom(sbom_path)

    assert sbom["bomFormat"] == "CycloneDX"
    assert sbom["specVersion"] == "1.5"
    assert "metadata" in sbom
    assert sbom["metadata"]["component"]["name"] == "medinexus-api-v2"
    assert sbom["metadata"]["component"]["properties"][0]["value"] == "python:3.12-slim"

    components = sbom["components"]
    assert len(components) >= 10, "Must catalog all production dependencies"

    # Verify no prohibited test or development libraries are in components
    for comp in components:
        pkg_name = comp["name"].lower()
        for prohibited in PROHIBITED_PACKAGES:
            assert prohibited not in pkg_name, f"Prohibited test package '{prohibited}' found in SBOM component '{pkg_name}'"


def test_05_prohibited_test_dependencies_exclusion():
    """Verify that prohibited test packages cannot be parsed into production requirements."""
    test_temp_req = API_V2_DIR / "temp_invalid_req.txt"
    try:
        test_temp_req.write_text("pytest>=8.0.0\nfastapi>=0.115.0\n", encoding="utf-8")
        with pytest.raises(ValueError, match="Prohibited development/test dependency"):
            parse_requirements(test_temp_req)
    finally:
        if test_temp_req.exists():
            test_temp_req.unlink()


def test_06_runtime_dependency_hygiene():
    """Verify requirements-prod.txt contains only valid, lower-bounded production dependencies."""
    prod_req = API_V2_DIR / "requirements-prod.txt"
    assert prod_req.exists()

    packages = parse_requirements(prod_req)
    pkg_names = {p["base_name"] for p in packages}

    # Core required production packages
    expected_core = {
        "fastapi",
        "uvicorn",
        "sqlalchemy",
        "asyncpg",
        "alembic",
        "pydantic",
        "pydantic-settings",
        "pyjwt",
        "argon2-cffi",
        "httpx",
    }
    for exp in expected_core:
        assert exp in pkg_names or any(exp in p for p in pkg_names), f"Missing core package {exp}"

    # Verify test packages are not present
    for bad in ["pytest", "pytest-asyncio", "aiosqlite"]:
        assert bad not in pkg_names, f"Test package {bad} should not be in requirements-prod.txt"


def test_07_secret_management_policy_and_zero_tracked_secrets():
    """Verify that no real .env files or hardcoded production secrets exist in api_v2."""
    assert not (API_V2_DIR / ".env").exists(), "Live .env must not exist in api_v2"
    assert not (API_V2_DIR / ".env.production").exists(), "Live .env.production must not exist in api_v2"

    example_prod = API_V2_DIR / ".env.production.example"
    assert example_prod.exists()
    content = example_prod.read_text(encoding="utf-8")

    # Safe defaults
    assert "ENVIRONMENT=production" in content
    assert "DEBUG=False" in content
    assert "<GENERATE" in content or "POSTGRES_PASSWORD=<SECURE_DATABASE_PASSWORD>" in content


def test_08_deployment_contract_and_scope_boundary_declarations():
    """Verify DEPLOYMENT.md contains the exact required safety and scope declarations."""
    deploy_doc = API_V2_DIR / "DEPLOYMENT.md"
    assert deploy_doc.exists()

    content = deploy_doc.read_text(encoding="utf-8")

    # Exact verbatim requirement from Step 21 specification
    expected_statement = "Deployment automation is prepared, but no production infrastructure or live deployment is performed in Step 21."
    assert expected_statement in content, "Must include exact Step 21 scope boundary statement"

    # Database immutability requirement
    expected_db_statement = "API v2 containerization does not modify the PostgreSQL schema and does not execute Alembic migrations automatically."
    assert expected_db_statement in content, "Must include exact database immutability disclaimer"

    # Platform contract details
    assert "8000" in content
    assert "appuser" in content
    assert "UID 1001" in content or "UID: 1001" in content
    assert "SIGTERM" in content


def test_09_rollback_strategy_documentation_completeness():
    """Verify DEPLOYMENT.md documents decoupling application rollback from database schema operations."""
    deploy_doc = API_V2_DIR / "DEPLOYMENT.md"
    content = deploy_doc.read_text(encoding="utf-8")

    assert "Rollback" in content
    assert "immutable" in content.lower()
    assert "decoupled" in content.lower() or "separate" in content.lower()


@pytest.mark.asyncio
async def test_10_container_liveness_and_readiness_contracts(client: AsyncClient, db_session: AsyncSession):
    """Verify that liveness operates independently while readiness verifies database connectivity."""
    # 1. Process Liveness: Must return 200 without DB requirement
    live_res = await client.get("/health/live")
    assert live_res.status_code == 200
    live_json = live_res.json()
    assert live_json["status"] == "healthy"
    assert live_json["service"] == "medinexus-api-v2"

    # 2. Application Readiness: Under healthy test DB, must return 200 connected
    ready_res = await client.get("/health/ready")
    assert ready_res.status_code == 200
    ready_json = ready_res.json()
    assert ready_json["status"] == "healthy"
    assert ready_json["database"] == "connected"
