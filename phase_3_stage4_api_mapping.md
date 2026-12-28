# MediNexus AI — Phase 3 Stage 4 API Mapping Report
**Backend API:** FastAPI API v2 (`http://127.0.0.1:8000`)  
**PostgreSQL Alembic Revision:** `0011_reference_catalogs_and_provenance` (schema untouched)

---

## 1. Live Stage 4 Frontend-to-API v2 Bindings

| Workspace | Frontend Service Method | Backend API v2 Endpoint | Backend RBAC (`require_roles` / Scoping) | Verified Behavioral Note |
|---|---|---|---|---|
| **HR Admin** | `hrService.getDashboardMetrics()` / `hrService.listStaff()` | `GET /api/v1/doctors`, `GET /api/v1/hospitals`, `GET /api/v1/analytics/summary` | Doctors & Hospitals public read; summary gated to `SYSTEM_ADMIN` | Gracefully falls back when summary returns `401`/`403`; live practitioner records load (`4` rows verified in QA). |
| **Employee** | `employeeService.getMyProfile()`, `getMyEmployment()`, `getMyNotifications()` | `GET /api/v1/auth/me`, `GET /api/v1/doctors/me`, `GET /api/v1/hospitals`, `GET /api/v1/notifications`, `POST /api/v1/auth/change-password` | Authenticated self-owned scope (`PATIENT` blocked on `/employee` UI & routes) | Strictly session-scoped; zero arbitrary `/employee/[id]` lookup endpoints. |
| **Insurance** | `insuranceService.summary()`, `.claims()`, `.preauthorizations()`, `.policies()`, `.providers()`, `analyticsService.insuranceAnalytics()` | `GET /api/v1/insurance/summary`, `/claims`, `/pre-authorizations`, `/policies`, `/providers`, `GET /api/v1/analytics/insurance` | Scoped to `INSURANCE_AGENT` (provider-filtered), `SYSTEM_ADMIN`, or resource-owner `PATIENT` | Claims adjudication & prior-auth queues render directly in paginated `EnterpriseDataTable` components. |
| **Government** | `governmentService.schemes()`, `.hospitals()`, `.resources()`, `analyticsService.systemSummary()` | `GET /api/v1/government/schemes`, `/hospitals`, `/resources`, `POST /api/v1/government/eligibility-check`, `GET /api/v1/analytics/summary` | Schemes/Hospitals/Resources public read (`include_inactive=true` requires `SYSTEM_ADMIN` JWT); summary requires `SYSTEM_ADMIN` | Fixed in Stage 4 QA: `includeInactive` now only enabled for non-demo `SYSTEM_ADMIN` JWT sessions, eliminating 403 and rendering `AB PM-JAY` & `TN CMCHIS` cleanly on `/government/dashboard`. |
| **Quality** | `qualityService.getDashboardMetrics()`, `qualityService.listClinicalAudits()` | `GET /api/v1/analytics/audit`, `GET /api/v1/analytics/summary` | `SYSTEM_ADMIN` (backend); `QUALITY_ADMIN` uses dev preview until migration `0016+` | Combines empirical system audit & clinical AI alert telemetry with explicit readiness tracking boundary. |
| **Super Admin** | `adminService.getSystemSummary()`, `.getSystemHealth()`, `.getAuditLogs({ limit: 25 })` | `GET /api/v1/analytics/summary`, `/api/v1/analytics/system-health`, `/api/v1/analytics/audit` | `SYSTEM_ADMIN` strictly enforced by backend dependencies | Live audit stream bound to `EnterpriseDataTable`; handles `401` cleanly under unbacked demo tokens. |

---

## 2. Backend Capability Gaps Verified & Documented in UI

No unapproved endpoints or fake backend routes were added in Stage 4. Each missing capability is explicitly surfaced in the corresponding portal:

- **Missing `/api/v1/hr/*` domain** (Recruitment, Onboarding, Shift Rosters, Attendance, Leave, Payroll, Nurse directory table, `Role.HR_ADMIN`).
- **Missing `/api/v1/employee/*` HRMS self-service endpoints** (Payslips, Time-tracking, Leave balances/approvals).
- **Missing External Clearinghouse / Payment & Fraud Scoring APIs** under `/api/v1/insurance/*`.
- **Missing Government Beneficiary Enrollment, Applications CRUD, Epidemiological Surveillance, and External Aadhaar/PM-JAY/DigiLocker Verification APIs**.
- **Missing `/api/v1/quality/*` domain** (Persisted clinical audits, safety incidents, root-cause investigations, CAPA remediation records, infection control surveillance, `Role.QUALITY_ADMIN`).
- **Missing `/api/v1/admin/users` CRUD mutation endpoints** (create/edit/suspend users via admin panel) & live Prometheus/OTel/108 CAD external feeds.
