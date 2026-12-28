# Runbook 07 – Service Outage Recovery

**Scope:** Recovering from full/partial unavailability across Next.js frontend, FastAPI `api_v2`, PostgreSQL, or Redis.

## 1. Health Endpoint Triage Tree
1. **`GET /login` (frontend) unreachable or HTTP 502:**
   - Check reverse proxy upstream (`medinexus_frontend:3000`) and container liveness (`HEALTHCHECK`).
   - Confirm `INTERNAL_API_URL` reaches `api_v2:8000` cleanly inside container network.
2. **`GET /health/live` passes, `GET /health/ready` returns `HTTP 503`:**
   - PostgreSQL connectivity or pool saturation issue (`DB_POOL_SIZE=10`, `DB_MAX_OVERFLOW=10`, `DB_POOL_TIMEOUT=30`).
   - Inspect PostgreSQL `pg_stat_activity` for blocked locks, connection limits, or TLS cert expiry.
3. **Only `/api/v1/auth/*` endpoints return `HTTP 503`:**
   - Redis 7 cluster / Sentinel unreachable under `RATE_LIMIT_FAIL_CLOSED=True` -> execute Runbook 04.
4. **Document upload/download failing (`HTTP 500`/`403`):**
   - Confirm `MEDICAL_DOCUMENT_STORAGE_PATH` mount permissions, free disk space, and valid `MEDICAL_DOCUMENT_ENCRYPTION_KEY`.

## 2. Recovery Verification Before Clearing Incident
1. `/health/live` -> `HTTP 200` (`healthy`)
2. `/health/ready` -> `HTTP 200` (`database: healthy`)
3. Frontend `/login` -> `HTTP 200` with strict `Content-Security-Policy` nonce header
4. Authenticated user login -> BFF session cookie set (`HttpOnly`, `Secure`, `SameSite=Lax`) -> authorized dashboard data load -> clean logout.
