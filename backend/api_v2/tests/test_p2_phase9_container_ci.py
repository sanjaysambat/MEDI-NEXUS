"""P2 Phase 9 Security Tests - SEC-C5 & SEC-C6: Container Dependencies & CI/CD Security."""

from pathlib import Path

from scripts.generate_sbom import generate_cyclonedx_sbom, parse_requirements

API_V2_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = API_V2_DIR.parent.parent


def test_sec_c5_required_runtime_packages_in_requirements_and_sbom():
    """requirements.txt and requirements-prod.txt both pin pgvector, cryptography, and redis."""
    prod_pkgs = {p["base_name"]: p["version_spec"] for p in parse_requirements(API_V2_DIR / "requirements-prod.txt")}
    dev_lines = [line.strip().lower() for line in (API_V2_DIR / "requirements.txt").read_text(encoding="utf-8").splitlines() if line.strip() and not line.strip().startswith("#")]
    for req_pkg in ("cryptography", "redis", "pgvector", "fastapi", "sqlalchemy", "asyncpg"):
        assert req_pkg in prod_pkgs, f"{req_pkg} missing from requirements-prod.txt"
        assert any(l.startswith(req_pkg) for l in dev_lines), f"{req_pkg} missing from requirements.txt"

    sbom = generate_cyclonedx_sbom()
    names = {c["name"].lower() for c in sbom["components"]}
    assert {"cryptography", "redis", "pgvector"}.issubset(names)


def test_sec_c5_runtime_imports_available():
    """Verify critical container runtime packages import cleanly in active interpreter."""
    import cryptography  # noqa: F401
    import pgvector  # noqa: F401
    import redis  # noqa: F401


def test_sec_c6_ci_release_and_compose_include_prod_secrets_redis_and_frontend_ci():
    """CI/CD workflows and docker-compose.production.yml satisfy fail-closed production & frontend gates."""
    ci_text = (REPO_ROOT / ".github" / "workflows" / "api-v2-ci.yml").read_text(encoding="utf-8")
    rel_text = (REPO_ROOT / ".github" / "workflows" / "api-v2-release.yml").read_text(encoding="utf-8")
    compose_text = (API_V2_DIR / "docker-compose.production.yml").read_text(encoding="utf-8")

    for doc_name, txt in (("ci", ci_text), ("release", rel_text)):
        assert "AUTH_SESSION_SECRET=" in txt, f"{doc_name} missing AUTH_SESSION_SECRET"
        assert "MEDICAL_DOCUMENT_ENCRYPTION_KEY=" in txt, f"{doc_name} missing MEDICAL_DOCUMENT_ENCRYPTION_KEY"
        assert "RATE_LIMIT_BACKEND=redis" in txt, f"{doc_name} missing RATE_LIMIT_BACKEND=redis"
        assert "REDIS_URL=" in txt, f"{doc_name} missing REDIS_URL"
        assert '!= "404"' in txt or '= "404"' in txt, f"{doc_name} must assert /openapi.json returns 404 in prod"
        assert "QA_UNIFIED_AUTH_ENABLED=False" in txt

    assert "frontend-ci:" in ci_text
    assert "npx tsc --noEmit" in ci_text
    assert "npm run build" in ci_text

    assert "redis:" in compose_text
    assert "AUTH_SESSION_SECRET" in compose_text
    assert "MEDICAL_DOCUMENT_ENCRYPTION_KEY" in compose_text
    assert "RATE_LIMIT_BACKEND=" in compose_text
    assert "REDIS_URL=" in compose_text
