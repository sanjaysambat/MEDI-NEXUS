# Runbook 01 – Production Deployment Preparation

**Scope:** Pre-flight verification before deploying `medinexus-api-v2` and `medinexus-frontend` to a provisioned production environment.

## 1. Explicit Approval Gate
Do not execute any deployment, DNS change, or database migration without written change-control approval from Platform Engineering and Clinical Operations owners.

## 2. External Infrastructure Verification
Confirm all required targets are provisioned and reachable inside the private VPC:
1. Managed PostgreSQL 18.x primary + PITR enabled (`sslmode=verify-full` / `DB_SSL_MODE=verify-full` + CA bundle).
2. Redis 7 cluster (1 primary, 2 replicas, 3 Sentinels with quorum `2`, TLS on `6380`/`26379`).
3. Container images built from immutable Git commit SHA (`backend/api_v2/Dockerfile` and `frontend/Dockerfile`), non-root `UID 1001`, passing Trivy HIGH/CRITICAL CVE checks.
4. DNS `A`/`AAAA`/`CNAME` records and TLS 1.2/1.3 certificates mounted on Nginx/ingress.
5. KMS / Secrets Manager secret paths populated with zero placeholder strings.

## 3. Configuration & Secret Pre-Flight
Verify injected runtime settings match `backend/api_v2/.env.production.example` and `frontend/.env.production.example`:
- Backend: `ENVIRONMENT=production`, `DEBUG=False`, `QA_UNIFIED_AUTH_ENABLED=False`, `RATE_LIMIT_BACKEND=redis`, `RATE_LIMIT_FAIL_CLOSED=True`, `ENABLE_HSTS=True`, `IS_HTTPS=True`, `DB_SSL_MODE=verify-full`.
- Frontend: `APP_ENV=production`, `DISABLE_DEV_DEMO=true`, `ENABLE_STAGING_QA_ACCESS=false`, `NEXT_PUBLIC_STAGING_QA_ACCESS=false`.
- Confirm `AUTH_SESSION_SECRET` matches identically between `frontend` and `backend/api_v2`, and `JWT_REFRESH_SECRET != JWT_SECRET`.

## 4. Dry-Run Smoke Verification
1. Verify `Settings.validate_production_readiness()` succeeds at startup without errors.
2. Confirm `/openapi.json`, `/docs`, and `/redoc` return `HTTP 404` under `ENVIRONMENT=production`.
3. Confirm `/health/live` and `/health/ready` return `HTTP 200` before shifting ingress traffic.
