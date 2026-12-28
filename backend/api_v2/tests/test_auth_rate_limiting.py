"""MediNexus AI API v2 - SlidingWindowRateLimiter Auth Integration Tests."""

import uuid

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limiter
from app.core.security import hash_password
from app.models.user import Role, User


@pytest.mark.asyncio
async def test_login_rate_limit_preserves_legit_users_and_blocks_flood(
    client: AsyncClient, db_session: AsyncSession
):
    pw = "StrongPassword#123"
    email = f"rl_user_{uuid.uuid4().hex[:6]}@medinexus.org"
    user = User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password(pw),
        full_name="Rate Limit Test User",
        role=Role.PATIENT,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()

    # 1. Repeated legitimate logins clear the per-account sliding window and succeed
    for _ in range(12):
        res = await client.post("/api/v1/auth/login", json={"email": email, "password": pw})
        assert res.status_code == 200, res.text

    # 2. Failed attempts increment lockout (5 failed attempts -> 423 ACCOUNT_LOCKED)
    for _ in range(5):
        bad = await client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPassword#1"})
        assert bad.status_code == 401

    locked = await client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert locked.status_code == 423

    # 3. Continued rapid spray hits sliding window 429 with Retry-After header
    other_email = f"spray_{uuid.uuid4().hex[:6]}@medinexus.org"
    for i in range(10):
        spray = await client.post(
            "/api/v1/auth/login", json={"email": other_email, "password": "WrongPassword#1"}
        )
        assert spray.status_code == 401

    throttled = await client.post(
        "/api/v1/auth/login", json={"email": other_email, "password": "WrongPassword#1"}
    )
    assert throttled.status_code == 429
    assert int(throttled.headers.get("Retry-After", "0")) >= 1

    # 4. Duplicate X-Request-ID is not double counted inside active request window
    req_id = f"req-{uuid.uuid4().hex}"
    assert rate_limiter.is_allowed("dedup-test-key", limit=1, window_seconds=60, dedup_token=req_id) == (True, 0)
    # Same request ID must not burn an extra slot
    assert rate_limiter.is_allowed("dedup-test-key", limit=1, window_seconds=60, dedup_token=req_id) == (True, 0)
    # Different request ID exceeds limit=1
    allowed, retry = rate_limiter.is_allowed("dedup-test-key", limit=1, window_seconds=60, dedup_token="req-other")
    assert allowed is False and retry >= 1

    # 5. Cooldown / reset restores access cleanly
    rate_limiter.clear(f"auth:login:acct:127.0.0.1:{other_email}")
    rate_limiter.clear("auth:login:acct:testclient:" + other_email)
    rate_limiter.clear("auth:login:acct:unknown:" + other_email)
    rate_limiter.clear("auth:login:ip:127.0.0.1")
    rate_limiter.clear("auth:login:ip:testclient")
    rate_limiter.clear("auth:login:ip:unknown")
    recovered = await client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPassword#1"})
    # No longer 429; hits account lockout check (423)
    assert recovered.status_code == 423


@pytest.mark.asyncio
async def test_register_rate_limit_and_recovery(client: AsyncClient):
    for i in range(15):
        res = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"reg_burst_{i}_{uuid.uuid4().hex[:6]}@medinexus.org",
                "password": "ValidPassword#123",
                "full_name": f"Burst User {i}",
                "role": "PATIENT",
            },
        )
        assert res.status_code == 201, res.text

    throttled = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"reg_burst_over_{uuid.uuid4().hex[:6]}@medinexus.org",
            "password": "ValidPassword#123",
            "full_name": "Burst Over",
            "role": "PATIENT",
        },
    )
    assert throttled.status_code == 429
    assert int(throttled.headers.get("Retry-After", "0")) >= 1

    rate_limiter.reset()
    recovered = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"reg_recovered_{uuid.uuid4().hex[:6]}@medinexus.org",
            "password": "ValidPassword#123",
            "full_name": "Recovered User",
            "role": "PATIENT",
        },
    )
    assert recovered.status_code == 201
