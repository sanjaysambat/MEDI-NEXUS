# MEDINEXUS AI — PHASE 1 REPORT
## Authentication, Role Identity & Secure Dashboard Routing

**Phase:** Phase 1 Only (Authentication, Cookie/Session Security & Role-Based Routing)  
**PostgreSQL Alembic Revision Verified:** `0011_reference_catalogs_and_provenance`

---

## 1. Files Modified / Added

### Backend (`backend/api_v2/`)
- Modified: `backend/api_v2/app/schemas/auth.py` — added `LogoutRequest` (`refresh_token`, `revoke_all`) and included primary `role: Role` in `UserMeResponse`.
- Modified: `backend/api_v2/app/services/auth.py` — added `AuthService.logout()` to revoke presented refresh tokens (and optionally all user refresh sessions).
- Modified: `backend/api_v2/app/api/v1/auth.py` — added `POST /api/v1/auth/logout` and updated `GET /api/v1/auth/me` to return primary `role` alongside `roles`.
- Modified: `backend/api_v2/app/models/user.py` — added `lazy="selectin"` on `UserRoleAssociation.role` so `user.roles_list` loads cleanly in async queries without raising `MissingGreenlet`.
- Modified: `backend/api_v2/tests/test_auth.py` — added `test_18_logout_revokes_refresh_token`, `test_19_auth_me_returns_primary_role_and_multi_roles`, and `test_20_demo_token_rejected_by_backend`.

### Frontend (`frontend/`)
- Added: `frontend/src/lib/session-cookie.ts` — Web Crypto HMAC-SHA256 `HttpOnly` cookie signing & verification (`signSessionCookie`, `verifySessionCookie`, `isDevDemoAllowed`).
- Added: `frontend/src/app/api/auth/session/route.ts` — server-side `GET`/`POST`/`DELETE` session handler verifying JWTs directly with FastAPI `/api/v1/auth/me` and revoking refresh tokens via `/api/v1/auth/logout`.
- Added: `frontend/src/app/api/auth/demo-session/route.ts` — isolated development-only preview cookie issuer (`403 Forbidden` whenever `NODE_ENV === "production"`).
- Modified: `frontend/src/constants/roles.ts` — added `FRONTEND_ONLY_ROLES`, `isCanonicalBackendRole`, `sanitizeRedirectPath`, `isRolesAuthorizedForRoute`, `resolveAuthorizedDashboardRoute`, `/emergency/admin` & `/consultation` route protections, and fail-closed `resolveDashboardRoute` (`UNAUTHORIZED_ROUTE` for unknown roles).
- Modified: `frontend/src/middleware.ts` — switched from trusting client-writable `medinexus_role` / `medinexus_token` cookies to verifying the HMAC-signed `HttpOnly` `medinexus_session` cookie, supporting multi-role checks, and rejecting demo cookies in production.
- Modified: `frontend/src/store/auth-store.ts` — added `roles?: string[]` and `isDemo?: boolean` to `AuthUser`, stopped writing mutable `medinexus_role` / `medinexus_token` cookies via `document.cookie`, and blocked production rehydration of demo sessions.
- Modified: `frontend/src/services/auth.service.ts` — preserved authoritative `role` and `roles[]` from `/auth/me`, synced server-verified `HttpOnly` session cookies on login/refresh, implemented `logoutUser` + `logoutAndClearSession`, and removed unused `mockLogin`.
- Modified: `frontend/src/lib/api.ts` — synchronized `HttpOnly` cookies on token refresh and purged them on refresh failure.
- Modified: `frontend/src/app/(auth)/login/page.tsx` — sanitized `?redirect=` against open redirects (`//evil.example`, backslashes, external schemes), verified route authorization before post-login redirect, isolated dev demo panel behind `isDevDemoAllowed()` + `/api/auth/demo-session`, and avoided UI redesign.
- Modified: `frontend/src/app/patient/layout.tsx`, `doctor/layout.tsx`, `admin/layout.tsx`, `employee/layout.tsx`, `hr/layout.tsx`, `paramedic/layout.tsx`, `quality/layout.tsx`, `unauthorized/page.tsx`, `components/layout/navbar.tsx` — enforced multi-role checks (`isRolesAuthorizedForRoute`) and backend/HttpOnly session revocation (`logoutAndClearSession`).
- Modified: `frontend/.env.example` — documented `AUTH_SESSION_SECRET` and `DISABLE_DEV_DEMO`.
- Added: `frontend/tests/phase1-auth-security.test.ts` — security boundary, open-redirect, HMAC verification, demo isolation, and middleware enforcement tests.

---

## 2. Authentication Corrections
- **Backend `/auth/logout` Implemented:** `frontend/src/services/auth.service.ts` previously called `POST /api/v1/auth/logout` against a nonexistent API v2 endpoint. `backend/api_v2/app/api/v1/auth.py` now implements `POST /api/v1/auth/logout`, revoking `RefreshToken` rows in SQLAlchemy.
- **Authoritative Multi-Role Identity Preserved:** `GET /api/v1/auth/me` now emits primary `role` alongside `roles[]` (`User.roles_list`), fixing `MissingGreenlet` when loading `UserRoleAssociation.role` asynchronously. `auth.service.ts` extracts canonical backend roles without truncating to `roles[0]` or silently falling back to `PATIENT`.
- **Argon2id & Minimal JWT Preserved:** Existing Argon2id password hashing, account lockout, refresh rotation reuse detection, and minimal technical JWT claims (`sub`, `type`, `jti`, `iat`, `exp` — zero PHI/clinical keys) remain intact.

---

## 3. Cookie and Session Security
- **Eliminated Client-Writable Role Cookie Trust:** `auth-store.ts` no longer writes `medinexus_role` or `medinexus_token` via `document.cookie`, and actively expires any stale legacy client cookies.
- **Server-Verified `HttpOnly` Session Cookies:** `/api/auth/session` (`POST`) receives only `{ accessToken, refreshToken }` from the client, calls FastAPI `GET /api/v1/auth/me` server-to-server to obtain authoritative identity/roles, and sets `HttpOnly`, `SameSite=Lax`, HMAC-SHA256-signed `medinexus_session` plus `HttpOnly` `medinexus_token` and `/api/auth`-scoped `medinexus_refresh_token`.
- **Edge Middleware Cryptographic Verification:** `frontend/src/middleware.ts` verifies HMAC signature, expiration, canonical role membership (or dev-only demo allowance), and route RBAC before rendering any protected page. Forged `medinexus_role` / `medinexus_token` cookies or tampered signatures fail closed to `/login`.

---

## 4. Role-Resolution Architecture
- **Source of Truth:** Database `users.role` and `user_roles` (`User.roles_list`) via FastAPI `GET /api/v1/auth/me` -> server-side `/api/auth/session` -> Edge `middleware.ts`.
- **Canonical Backend Roles (`AUTH_ROLES`, unchanged 7 DB roles):** `PATIENT`, `DOCTOR`, `HOSPITAL_ADMIN`, `LAB_ADMIN`, `PHARMACY_ADMIN`, `INSURANCE_AGENT`, `SYSTEM_ADMIN`.
- **Multi-Role Support:** Both backend `require_roles()` and frontend `isRolesAuthorizedForRoute()` / `resolveAuthorizedDashboardRoute()` evaluate all backend-verified roles in `roles[]` rather than discarding secondary roles.
- **Fail-Closed Unknown Roles:** `resolveDashboardRoute()` returns `/login` when unauthenticated/blank and `/unauthorized` (`UNAUTHORIZED_ROUTE`) for unknown/unsupported roles. Real non-demo logins reject sessions without a canonical backend `AUTH_ROLES` match.

---

## 5. Role-to-Dashboard Mapping
| Authoritative Role (`AUTH_ROLES`) | Destination Dashboard | Status |
| :--- | :--- | :--- |
| `PATIENT` | `/patient` | Backend-authenticated & Middleware-enforced |
| `DOCTOR` | `/doctor` | Backend-authenticated & Middleware-enforced |
| `HOSPITAL_ADMIN` | `/hospital` | Backend-authenticated & Middleware-enforced |
| `LAB_ADMIN` | `/laboratory` | Backend-authenticated & Middleware-enforced |
| `PHARMACY_ADMIN` | `/pharmacy` | Backend-authenticated & Middleware-enforced |
| `INSURANCE_AGENT` | `/insurance` | Backend-authenticated & Middleware-enforced |
| `SYSTEM_ADMIN` | `/admin` | Backend-authenticated & Middleware-enforced |

Added Edge Middleware protection coverage for previously unprotected `/emergency/admin` (`HOSPITAL_ADMIN`, `SYSTEM_ADMIN`) and `/consultation` (`PATIENT`, `DOCTOR`).

---

## 6. Demo Access Isolation
- Development demo access is gated behind `isDevDemoAllowed()` (`process.env.NODE_ENV !== "production"` and `process.env.DISABLE_DEV_DEMO !== "true"`).
- `POST /api/auth/demo-session` strictly returns `403 Forbidden` in production and marks cookies `isDemo: true` with zero backend JWT access (`medinexus_token` cleared).
- `verifySessionCookie()` in `middleware.ts` rejects any `isDemo: true` cookie in production (`allowDemo: false`).
- `backend/api_v2` `get_current_user` rejects `Bearer dev-demo-*` tokens with `401 Unauthorized` (`test_20_demo_token_rejected_by_backend`), ensuring demo mode can never read or modify real patient/clinical records.

---

## 7. API Contract Changes
- **Added `POST /api/v1/auth/logout`** (`LogoutRequest { refresh_token?: str, revoke_all?: bool }` -> `MessageResponse`).
- **Extended `GET /api/v1/auth/me`** (`UserMeResponse` now returns `role` alongside existing `id`, `email`, `full_name`, `roles`, `is_active`, `email_verified`, `phone`).
- **Added Next.js same-origin session endpoints:** `GET|POST|DELETE /api/auth/session` and `POST /api/auth/demo-session`.
- **Open Redirect Prevention on Login:** `sanitizeRedirectPath()` blocks protocol-relative URLs (`//evil.example`), backslashes, and schemes (`http:`, `javascript:`), and cross-checks authorization before honoring `?redirect=`.

---

## 8. Security Tests
- `frontend/tests/phase1-auth-security.test.ts` — **6/6 suites passed**:
  1. Open redirect blocking (`//evil.example`, `///evil.example/login`, `/\evil.example`, `https://evil.example/phish`, `javascript:alert(1)`).
  2. Fail-closed unknown role & unbacked frontend-only role routing (`resolveDashboardRoute`, `resolveAuthorizedDashboardRoute`).
  3. Multi-role RBAC & `/emergency/admin` + `/consultation/*` protection.
  4. HMAC signature validation, tamper rejection, expiration rejection, and production `isDemo` blocking.
  5. Edge Middleware rejection of forged `medinexus_token` / `medinexus_role` client cookies, cross-role redirect to `/unauthorized`, and valid role pass-through.
  6. Verified presence of `/api/auth/session`, `/api/auth/demo-session`, and removal of JS-written `medinexus_role` cookie.
- `backend/api_v2/tests/test_auth.py` — **Tests 01–20 passed** (including `test_18_logout_revokes_refresh_token`, `test_19_auth_me_returns_primary_role_and_multi_roles`, `test_20_demo_token_rejected_by_backend`).

---

## 9. Regression Test Results
- **Backend (`backend\.venv\Scripts\python.exe -m pytest tests/test_auth.py tests/test_profile_registration.py tests/test_main.py tests/test_consents.py`):** **103 passed in 75.48s** (0 failed).
- **Frontend Regression Suites (`npx tsx`):**
  - `tests/security-boundary-routing.test.ts`: **13/13 passed**
  - `tests/role-routing.test.ts`: **34/34 assertions passed**
  - `tests/auth-reference-style-visual.test.ts`: **7/7 passed**
  - *Observed pre-existing baseline failure:* `tests/root-route-login-redirect.test.ts` fails at line 66 because existing `frontend/src/app/page.tsx` renders `<MediNexusLoadingScreen durationMs={2000} />` (not modified in Phase 1 per UI non-redesign restriction) rather than calling `router.replace(LOGIN_ROUTE)` inline inside `page.tsx`.

---

## 10. TypeScript, ESLint and Build Results
- `npx tsc --noEmit`: **Passed (0 errors)**
- `npm run lint` (`next lint`): **Passed (✔ No ESLint warnings or errors)**
- `npm run build` (`next build`): **Passed (173/173 routes built, `ƒ Middleware 36.5 kB`, `ƒ /api/auth/session`, `ƒ /api/auth/demo-session`)**

---

## 11. PostgreSQL Revision
Verified via `backend\.venv312\Scripts\python.exe -m alembic current`:
`0011_reference_catalogs_and_provenance` (no migrations created or executed).

---

## 12. Frontend-Only Roles Still Blocked on Real Backend Authentication
No database roles were added in Phase 1. Consequently, the following frontend workspaces **cannot authenticate with a distinct database role via `/api/v1/auth/login`** until a future approved database-role phase expands `Role` (`models/user.py`) and backend RBAC guards:
- `NURSE` (`/nurse/*`) — `"NURSE"` exists only as a raw string in `vitals.py`, not in `Role` enum (`user.py`).
- `PARAMEDIC` (`/paramedic/*`) — no `PARAMEDIC` value in `Role` enum.
- `RADIOLOGIST` (`/radiology/*`) — no `RADIOLOGIST` value in `Role` enum (`imaging.py` allows `DOCTOR` and `SYSTEM_ADMIN`).
- `HR_ADMIN` (`/hr/*`) — no `HR_ADMIN` value in `Role` enum and no backend `/hr` API.
- `QUALITY_ADMIN` (`/quality/*`) — no `QUALITY_ADMIN` value in `Role` enum and no backend `/quality` API.
- *(Workspaces `GOVERNMENT` and `EMPLOYEE` currently reuse canonical `SYSTEM_ADMIN` and `DOCTOR`/authenticated-staff identities rather than distinct DB roles.)*

---

## 13. Remaining Risks
1. **Production `AUTH_SESSION_SECRET` Environment Configuration:** `session-cookie.ts` intentionally fails closed (`verifySessionCookie` returns `null`) in `NODE_ENV === "production"` if neither `AUTH_SESSION_SECRET` nor `SESSION_SECRET` (`>= 16` chars) is set in the Next.js server environment. Deployment manifests must provide `AUTH_SESSION_SECRET` before starting production Next.js servers.
2. **Legacy `backend/.venv312` `pgproto` Smart App Control Block:** On this Windows host, Windows Smart App Control (`VerifiedAndReputablePolicyState = 1`) blocks `pgproto` inside `backend/.venv312` `asyncpg` when importing PostgreSQL dialect; `backend/.venv\Scripts\python.exe` (Python 3.14.4) runs all pytest suites cleanly without DLL blocks.
3. **In-App Layout Consistency (Out of Phase 1 Scope):** Other route trees (`/pharmacy`, `/laboratory`, `/hospital`, `/insurance`, `/government`, `/radiology`, `/nurse`, `/emergency`) still keep client-side `useAuthStore` fallback redirects alongside Edge Middleware enforcement; Phase 1 did not redesign dashboards or add Super Admin IAM role-management endpoints (planned for subsequent phases).
