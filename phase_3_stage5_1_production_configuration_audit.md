# MediNexus AI — Phase 3 Stage 5.1 Production Configuration & Security Audit
**Audit Mode:** Strictly Read-Only (Zero secret values printed; config files & code audited directly)

---

## 1. Environment Configuration & Secret Management Audit

Verified presence and placeholder state across `.env` files alongside [config.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/core/config.py) & [session-cookie.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/lib/session-cookie.ts):

| Area | Audited State | Risk / Finding |
|---|---|---|
| **Env File Loading (`backend/api_v2/.env`)** | **`backend/api_v2/.env` is MISSING**; `backend/.env` exists with `JWT_SECRET`, `JWT_REFRESH_SECRET`, `DATABASE_URL`, `CORS_ORIGINS` set, **plus duplicate `DB_PASSWORD` lines & mismatches (`APP_ENV` vs `ENVIRONMENT`, `DB_NAME` vs `POSTGRES_DB`)** | **HIGH:** `config.py` defaults to `API_V2_DIR / ".env"` (`backend/api_v2/.env`). If `uvicorn` starts without `--env-file ..\.env` or OS env vars, `Settings` silently uses weak built-in `change-me-in-production...` `JWT_SECRET` / `JWT_REFRESH_SECRET`! Must set `ENVIRONMENT=production` and inject real secrets directly in `api_v2` env. |
| **Frontend Session Signing (`AUTH_SESSION_SECRET`)** | `frontend/.env.local` sets ONLY `NEXT_PUBLIC_API_URL` (`AUTH_SESSION_SECRET` / `SESSION_SECRET` omitted) | **PRODUCTION BLOCKER (Expected Fail-Closed):** `session-cookie.ts:42-45` intentionally refuses fallback in `NODE_ENV=production` (`getSigningSecret()` returns `null` if `< 16 chars`). Must provision `AUTH_SESSION_SECRET` (`>= 32` random bytes) before starting `next start` in production. |
| **Document Vault Key (`MEDICAL_DOCUMENT_ENCRYPTION_KEY`)** | Missing from `backend/.env` & `backend/api_v2/.env` | **HIGH:** Must provision dedicated Fernet/AES vault encryption key via env secret manager for production deployments. |
| **HttpOnly, SameSite, Secure Cookies** | Verified in [session/route.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/app/api/auth/session/route.ts#L19-L27) | `httpOnly: true`, `sameSite: "lax"`, `secure: process.env.NODE_ENV === "production"`, `medinexus_role` actively purged (`maxAge: 0`), `REFRESH_TOKEN_COOKIE_NAME` scoped strictly to `path: "/api/auth"`. Demo endpoint `/api/auth/demo-session` returns `403` when `NODE_ENV=production` or `DISABLE_DEV_DEMO=true`. |
| **Session Expiration & Refresh Revocation** | Verified in [config.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/core/config.py#L64-L67) & [auth.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/api/v1/auth.py#L66-L97) | Access JWT `15m`, Refresh JWT `7d` with SHA-256 `jti_hash` rotation, single-use revocation, lockout (`MAX_FAILED_LOGINS=5`, `LOCKOUT_MINUTES=15`), Argon2id hashing + dummy-hash timing equalization (`verify_dummy`). |
| **CORS & Allowed Origins** | `config.py:46-49` defaults to `localhost:3000` / `127.0.0.1:3000`; `main.py:57-64` enables `allow_credentials=True` | **MEDIUM:** `main.py` sets `allow_methods=["*"]`, `allow_headers=["*"]`; restrict `CORS_ORIGINS` strictly to production HTTPS frontend origins and narrow headers/methods for prod hardening. |

---

## 2. Runtime Security, Database, Logging & Observability Audit

| Pillar | Implementation Verified | Audit Result |
|---|---|---|
| **Next.js Edge Middleware & Session Validation** | [middleware.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/middleware.ts) + `/api/auth/session` | Server-to-server `GET /api/v1/auth/me` verification on cookie creation, HMAC-SHA256 verification on every protected route, fail-closed `sanitizeRedirectPath`, zero trust in client role cookies. |
| **FastAPI Authentication & RBAC** | [dependencies.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/core/dependencies.py) | Validates JWT `sub` + `type="access"`, verifies `deleted_at is None` and `is_active == True`, enforces `require_roles()` + record-level IDOR ownership filters. |
| **Database Connection & Pool** | [db/session.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/db/session.py) | Async SQLAlchemy 2.0 + `asyncpg` with `pool_pre_ping=True`, `expire_on_commit=False`, and automatic rollback in `get_db()` (`except Exception: await session.rollback()`). Explicit `pool_size`/`max_overflow`/`pool_recycle` defaults rely on SQLAlchemy defaults (`5`/`10`). |
| **PHI-Safe Logging & Exception Handling** | [logging.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/core/logging.py) & [errors.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/core/errors.py) | Deterministic JSON logging with `redact_sensitive_data()` redacting passwords, tokens, bearer headers, MRN, SSN, CVV; normalized `ErrorEnvelope` (`code`, `message`, `request_id`) prevents SQL/stack-trace leakage. `CorrelationIdMiddleware`, `RequestTimingMiddleware`, `SecurityHeadersMiddleware` (`nosniff`, `DENY`, `Referrer-Policy`, `8KB` header & `10MB` body caps) active. |
| **Health, Readiness & Background Tasks** | [main.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/main.py), [health.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/api/v1/health.py) | `/health/live`, `/health/ready` (`503` on DB failure), `/health`, in-process `/metrics`; local dev servers stopped cleanly; no long-lived background worker daemon/Celery process required for core API v2 (AI image jobs record explicit status cleanly in DB). |

---

## 3. Dependency Vulnerabilities & AI / Digital Twin Safety Boundaries

1. **Frontend Dependencies (`npm audit --omit=dev` -> `NPM_AUDIT_EXIT=1`):**
   - Reported **3 vulnerabilities (`2 high, 1 critical`)**:
     - `next` (`<=16.3.0-preview.10`, **Critical** — Image Optimization SVG RCE / App Router Server Actions DoS / Edge HttpOnly header disclosure advisories; fix available via `npm audit fix` upgrade to patched Next 15/16 release)
     - `postcss` (`<=8.5.22`, **High** — transitive via `next`)
     - `zod` (`<4.6.6`, **High** — memory exhaustion on oversized constrained collections; fix requires major upgrade `zod@4.6.7`)
   - **Action Required:** Upgrade Next.js to a patched release (`npm audit fix`) and evaluate `zod` mitigation before production cutover.
2. **Backend Dependencies (`pip list --outdated`):** Local environment includes `fastapi 0.143.0`, `cryptography 50.0.2`, `httpx 0.28.1`, `alembic 1.20.0`, `argon2-cffi-bindings 26.1.0` (live PyPI check offline/skipped for vulnerability feed; schedule CI `pip-audit` in build pipeline).
3. **AI & Digital Twin Hardening Verification:**
   - **Local Ollama Runtime:** Enforced loopback-only (`http://127.0.0.1:11434`, `AI_PROVIDER="ollama"`). Direct host probe during Stage 5.1 confirmed `OLLAMA_UP=false`; `AIAssistantService.get_provider_status()` safely returns unavailable diagnostics with zero cloud API fallback and zero fabricated completions.
   - **Imaging ML State:** `MEDICAL_IMAGING_PROVIDER="disabled"`, `imaging_model_configured=False`, `ocr_engine_configured=False`.
   - **Advisory-Only AI & Digital Twin Boundaries:** `ClinicalAIService` outputs advisory-only results (`STANDARD_CLINICAL_DISCLAIMER`), requires verified clinician authority for Rx/orders, and `DigitalTwinService` enforces `Role.PATIENT` exclusive (`403` others), read-only execution (`DIGITAL_TWIN_DISCLAIMER` + `SCENARIO_DISCLAIMER`), and `INSUFFICIENT_DATA` fallback on empty records.
