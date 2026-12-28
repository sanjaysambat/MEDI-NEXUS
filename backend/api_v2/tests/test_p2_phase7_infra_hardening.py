"""MediNexus AI API v2 - P2 Phase 7 Production Infrastructure Hardening Tests."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from starlette.requests import Request

from app.api.v1.auth import _extract_client_ip
from app.core.config import API_V2_DIR, Settings
from app.core.rate_limit import SlidingWindowRateLimiter

REPO_ROOT = API_V2_DIR.parent.parent


def test_01_production_requires_redis_and_rejects_memory_backend():
    """Production readiness fails closed when RATE_LIMIT_BACKEND is not redis or REDIS_URL is missing."""
    valid_fernet = Fernet.generate_key().decode("ascii")
    base = dict(
        _env_file=None,
        ENVIRONMENT="production",
        DEBUG=False,
        QA_UNIFIED_AUTH_ENABLED=False,
        JWT_SECRET="p2-phase7-test-jwt-secret-min-32-chars-alpha",
        JWT_REFRESH_SECRET="p2-phase7-test-refresh-secret-min-32-chars-beta",
        AUTH_SESSION_SECRET="p2-phase7-test-session-secret-min-32-chars-gamma",
        MEDICAL_DOCUMENT_ENCRYPTION_KEY=valid_fernet,
        RATE_LIMIT_BACKEND="redis",
        REDIS_URL="redis://localhost:6379/0",
    )
    Settings(**base).validate_production_readiness()

    with pytest.raises(RuntimeError, match="RATE_LIMIT_BACKEND must be 'redis'"):
        Settings(**{**base, "RATE_LIMIT_BACKEND": "memory"}).validate_production_readiness()

    with pytest.raises(RuntimeError, match="REDIS_URL is required"):
        Settings(**{**base, "REDIS_URL": ""}).validate_production_readiness()


def test_02_rate_limiter_never_falls_back_to_memory_when_prod_fail_closed(monkeypatch):
    """In production or RATE_LIMIT_FAIL_CLOSED, non-redis or unreachable Redis raises 503."""
    limiter = SlidingWindowRateLimiter()

    mem_prod = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        RATE_LIMIT_BACKEND="memory",
    )
    monkeypatch.setattr("app.core.rate_limit.get_settings", lambda: mem_prod)
    with pytest.raises(HTTPException) as exc1:
        limiter.enforce("auth:refresh:ip:1.2.3.4", limit=30, window_seconds=60)
    assert exc1.value.status_code == 503

    bad_redis_prod = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        RATE_LIMIT_BACKEND="redis",
        REDIS_URL="redis://127.0.0.1:16398/0",
    )
    monkeypatch.setattr("app.core.rate_limit.get_settings", lambda: bad_redis_prod)
    with pytest.raises(HTTPException) as exc2:
        limiter.enforce("auth:refresh:ip:1.2.3.4", limit=30, window_seconds=60)
    assert exc2.value.status_code == 503


def test_03_rate_limiter_clear_removes_redis_bucket(monkeypatch):
    """Successful login reset clears both in-memory and Redis sliding-window keys."""
    limiter = SlidingWindowRateLimiter()
    mock_redis = MagicMock()
    monkeypatch.setattr(limiter, "_get_redis_client", lambda: (mock_redis, True))

    limiter.clear("auth:login:acct:10.0.0.1:user@example.com")
    mock_redis.delete.assert_called_once_with("medinexus:rl:auth:login:acct:10.0.0.1:user@example.com")


def test_04_trusted_proxy_ip_extraction(monkeypatch):
    """X-Forwarded-For is honored strictly from configured trusted proxies."""
    cfg = Settings(_env_file=None, TRUSTED_PROXY_IPS=["10.20.0.5"])
    monkeypatch.setattr("app.api.v1.auth.get_settings", lambda: cfg)

    def _make_req(peer_ip: str, xff: str) -> Request:
        scope = {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/auth/refresh",
            "headers": [(b"x-forwarded-for", xff.encode("latin-1"))],
            "client": (peer_ip, 12345),
        }
        return Request(scope)

    assert _extract_client_ip(_make_req("10.20.0.5", "203.0.113.10, 10.20.0.5")) == "203.0.113.10"
    assert _extract_client_ip(_make_req("198.51.100.77", "203.0.113.10")) == "198.51.100.77"


def test_05_production_templates_and_proxy_conf_have_no_live_secrets():
    """Verify backend/frontend production templates and nginx config exist with safe placeholders."""
    be_tmpl = (API_V2_DIR / ".env.production.example").read_text(encoding="utf-8")
    for key in (
        "ENVIRONMENT=production",
        "DEBUG=False",
        "QA_UNIFIED_AUTH_ENABLED=False",
        "AUTH_SESSION_SECRET=<",
        "MEDICAL_DOCUMENT_ENCRYPTION_KEY=<",
        "RATE_LIMIT_BACKEND=redis",
        "RATE_LIMIT_FAIL_CLOSED=True",
        "ENABLE_HSTS=True",
    ):
        assert key in be_tmpl, f"Missing {key} in backend/api_v2/.env.production.example"
    assert ("REDIS_URL=redis://" in be_tmpl or "REDIS_URL=rediss://" in be_tmpl), "Missing REDIS_URL in backend/api_v2/.env.production.example"

    fe_tmpl = (REPO_ROOT / "frontend" / ".env.production.example").read_text(encoding="utf-8")
    for key in (
        "APP_ENV=production",
        "NEXT_PUBLIC_APP_ENV=production",
        "DISABLE_DEV_DEMO=true",
        "ENABLE_STAGING_QA_ACCESS=false",
        "NEXT_PUBLIC_STAGING_QA_ACCESS=false",
        "AUTH_SESSION_SECRET=<",
    ):
        assert key in fe_tmpl, f"Missing {key} in frontend/.env.production.example"

    nginx_tmpl = (API_V2_DIR / "nginx.production.conf.example").read_text(encoding="utf-8")
    for directive in (
        "return 301 https://$host$request_uri;",
        "ssl_protocols       TLSv1.2 TLSv1.3;",
        "Strict-Transport-Security",
        "X-Forwarded-Proto https;",
        "X-Content-Type-Options",
        "X-Frame-Options",
    ):
        assert directive in nginx_tmpl, f"Missing {directive} in nginx.production.conf.example"
