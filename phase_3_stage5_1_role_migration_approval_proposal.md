# MediNexus AI — Phase 3 Stage 5.1 Role Migration `0016` Approval Proposal
**Status:** **REVIEW-ONLY PROPOSAL — NOT CREATED OR EXECUTED**  
**Verified PostgreSQL Baseline:** `0011_reference_catalogs_and_provenance` (`ALEMBIC_EXIT=0`; staged migrations `0012`–`0015` exist on disk unapplied)

---

## 1. Current Role & Provisioning Inspection

- **Authoritative Database `Role` Enum** ([user.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/models/user.py#L17-L26)):
  `PATIENT`, `DOCTOR`, `HOSPITAL_ADMIN`, `LAB_ADMIN`, `PHARMACY_ADMIN`, `INSURANCE_AGENT`, `SYSTEM_ADMIN` (`7` canonical roles stored in string-backed `Enum(Role, native_enum=False, length=30)` and indexed in `roles` table).
- **Public Registration Guardrails** ([schemas/auth.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/schemas/auth.py#L18-L44)):
  `PUBLIC_REGISTRATION_ROLES = {Role.PATIENT, Role.DOCTOR}`. Self-registration for privileged clinical/admin/enterprise roles is strictly rejected (`400 Bad Request` / `422`), requiring administrator provisioning (which itself awaits `/api/v1/admin/users` CRUD endpoints).
- **Frontend & Edge Runtime** ([roles.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/constants/roles.ts#L22-L28), [session-cookie.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/lib/session-cookie.ts#L164-L171)):
  `FRONTEND_ONLY_ROLES` (`NURSE`, `RADIOLOGIST`, `PARAMEDIC`, `HR_ADMIN`, `QUALITY_ADMIN`) are **strictly blocked** whenever `NODE_ENV === "production"` (`isDevDemoAllowed() === false`), failing closed in `verifySessionCookie` and `isRolesAuthorizedForRoute`.

---

## 2. Role-by-Role `0016` Promotion & Backend Alignment Specification

| Candidate Role | Required Migration `0016` DB Change | Required Backend Router / Service Permission Changes | Tenant / Facility Isolation & Clinical Boundaries |
|---|---|---|---|
| **`NURSE`** | Seed `NURSE` in `roles` catalog table + add `NURSE = "NURSE"` to `Role` enum (`user.py`) | Keep `vitals.py` (`CLINICAL_STAFF_ROLES` already permits `"NURSE"`); update `inpatient.py` read/triage policies **only** alongside dedicated MAR/Nursing Shift Handover schemas. **Never** grant prescription authoring (`prescriptions.py`) or `imaging.review_study`. | Must be facility-scoped (`hospital_id` / ward assignment) rather than platform-wide patient lookup. |
| **`PARAMEDIC`** | Seed `PARAMEDIC` in `roles` catalog + add `PARAMEDIC = "PARAMEDIC"` to `Role` enum | Update `emergency_field.py` (`FIELD_CLINICIAN_ROLES` already recognizes `"PARAMEDIC"`) to use `Role.PARAMEDIC.value`; ensure prerequisite migration **`0015_paramedic_field_triage_and_handovers.py`** is applied first. Preserve anti-self-acknowledgement lock (`HOSPITAL_RECEIVING_ROLES` only ack SBAR handovers). | Scoped strictly to own created field assessments/handovers + receiving hospital dispatch; PHI lookup requires active 15-min audited `EmergencyAccessGrant` (break-glass). |
| **`RADIOLOGIST`** | Seed `RADIOLOGIST` in `roles` catalog + add `RADIOLOGIST = "RADIOLOGIST"` to `Role` enum | **Must fix incomplete policy:** [imaging.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/api/v1/imaging.py#L258) (`review_imaging_study`) and `ImagingService._is_doctor` (`imaging.py:617`) currently admit only `Role.DOCTOR` and `Role.SYSTEM_ADMIN`. Add `Role.RADIOLOGIST` and study-assignment verification. | Restrict study access to assigned facility/diagnostic orders; keep imaging ML disabled until validated clinical PACS/AI exists. |
| **`HR_ADMIN`** | Seed `HR_ADMIN` in `roles` catalog + add `HR_ADMIN = "HR_ADMIN"` to `Role` enum | Build dedicated `/api/v1/hr/*` domain tables (Staffing, Credentials, Departments, Nursing rosters) — without this, `HR_ADMIN` only accesses public doctor/hospital directories. Explicitly **exclude** patient EHR, vitals, labs, Rx, and claims. | Organization/hospital-scoped administrative oversight; zero unmasked clinical PHI access. |
| **`QUALITY_ADMIN`** | Seed `QUALITY_ADMIN` in `roles` catalog + add `QUALITY_ADMIN = "QUALITY_ADMIN"` to `Role` enum | Build dedicated `/api/v1/quality/*` persistence (Clinical Audits, Safety Incidents, CAPA, Infection Control) + scoped read-only analytics access. | Read-only de-identified audit & safety alert metrics; zero arbitrary patient EHR chart writes or prescribing. |

---

## 3. Separate Governance Investigation: `EMPLOYEE` and `GOVERNMENT`

- **`EMPLOYEE`:** **Does NOT need a dedicated `Role` enum value in `0016`.** `/employee/*` is designed as a cross-workforce self-service portal (`roles.ts:75-90`) authorized for all non-`PATIENT` workforce roles (`DOCTOR`, `HOSPITAL_ADMIN`, `LAB_ADMIN`, `PHARMACY_ADMIN`, `INSURANCE_AGENT`, `SYSTEM_ADMIN`, and future `0016` specialist roles) via ID-less self-owned endpoints (`/auth/me`, `/doctors/me`, `/notifications`). Standalone ESS features (attendance, leave, payslips) are `Backend Missing`, not blocked on an `EMPLOYEE` enum value.
- **`GOVERNMENT`:** **Not production-ready as a distinct ministry-user role.** Currently `/government/dashboard`, `/admin`, `/reports` are overloaded onto **`SYSTEM_ADMIN`**, while public catalog/eligibility pages allow **`PATIENT`**. Do **not** auto-promote `GOVERNMENT` in `0016`; if external government officials need non-platform-admin access later, add an explicit **`GOVERNMENT_OFFICER`** role restricted exclusively to aggregate/de-identified `/analytics/*` + `/government/*` catalog endpoints (zero user-admin or PHI privileges).

---

## 4. Compatibility, Rollback, Risks & Testing Plan

- **Prerequisite Gate:** Apply and verify approved migrations **`0012`–`0015`** sequentially before creating `0016`.
- **Idempotency & Existing-User Compatibility:** Because `users.role` and `roles.name` use `VARCHAR(30)` (`native_enum=False`) in SQLAlchemy, `0016` only inserts new catalog rows (`INSERT INTO roles ... ON CONFLICT (name) DO NOTHING`). All existing 7-role users, JWTs, and `user_roles` links remain 100% intact. Keep `PUBLIC_REGISTRATION_ROLES` locked to `{PATIENT, DOCTOR}` so new privileged roles require `SYSTEM_ADMIN` provisioning via `/api/v1/admin/users`.
- **Rollback Strategy (`downgrade`):** Refuse or reassign/deactivate any `users` / `user_roles` rows holding the 5 added roles, delete those rows from `roles`, and revert the enum/dependency additions atomically.
- **Residual Risks:** Privilege creep (`NURSE`/`HR_ADMIN`/`QUALITY_ADMIN` inadvertently reading full patient EHR or hospital-wide unlinked patients) and missing facility-scoping FKs (`hospital_id`) on non-doctor staff profiles.
- **Testing Strategy Pre-Merge:** Add positive/negative `pytest` RBAC & cross-hospital IDOR matrices for every promoted role, plus Edge `middleware(NextRequest)` assertions under `allowDemo=false` (`NODE_ENV=production`).
