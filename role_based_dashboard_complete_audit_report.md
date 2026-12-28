# MEDINEXUS AI — COMPLETE ROLE-BASED DASHBOARD AUDIT REPORT
**Inspection Mode:** Strict Read-Only Audit (Zero Code / Schema / DB Modifications)  
**Audit Date:** 2026-12-05  
**PostgreSQL Alembic Revision Verified:** `0011_reference_catalogs_and_provenance`

---

## Section 1 — Executive Summary

- **Overall Dashboard Condition:** **Structurally fragmented with severe backend-role mismatch across specialist/staff roles.** While core transactional clinical modules (`PATIENT`, `DOCTOR`, `HOSPITAL_ADMIN`, `LAB_ADMIN`, `PHARMACY_ADMIN`, `INSURANCE_AGENT`) have real React Query integrations wired to `backend/api_v2`, **5 frontend workspaces (`NURSE`, `PARAMEDIC`, `RADIOLOGIST`, `HR_ADMIN`, `QUALITY_ADMIN`) have NO corresponding database `Role` enum**, rely exclusively on **unverified `dev-demo-*` browser cookies (`medinexus_role`)** in Edge Middleware, and in several modules (`HR`, `Quality`, `Employee`, `Nurse` tasks) synthesize operational telemetry on the client or display hardcoded rosters.
- **Number of Roles Found:**
  - **7 Database `Role` enum values** in `backend/api_v2/app/models/user.py` (`PATIENT`, `DOCTOR`, `HOSPITAL_ADMIN`, `LAB_ADMIN`, `PHARMACY_ADMIN`, `INSURANCE_AGENT`, `SYSTEM_ADMIN`).
  - **12 Frontend `AppRole` literals** in `frontend/src/constants/roles.ts` (adds 5 frontend-only roles: `NURSE`, `RADIOLOGIST`, `PARAMEDIC`, `HR_ADMIN`, `QUALITY_ADMIN`, plus runtime aliases in `resolveDashboardRoute()` such as `CLINICAL_STAFF`, `EMS`, `EMPLOYEE`, `GOVERNMENT_OFFICER`, `AUDITOR`).
  - **13 Selectable Login Workspace Cards** (`WORKSPACE_OPTIONS` in `frontend/src/constants/workspaces.ts`) and **12 Quick Dev-Demo Role Buttons** (`DEV_DEMO_ROLES` in `frontend/src/app/(auth)/login/page.tsx`).
- **Number of Dashboard Route Trees Found:** **16 role/domain app directories** (`patient`, `doctor`, `nurse`, `paramedic`, `radiology`, `laboratory`, `pharmacy`, `hospital`, `hr`, `employee`, `insurance`, `government`, `quality`, `admin`, `emergency`, `emergency-clinician`) spanning **146+ route pages** (`171` total Next.js app routes including auth & dynamic pages).
- **Number of Dashboards Genuinely Role-Specific vs Generic / Synthesized:**
  - **7 Genuinely Role-Specific & Backend-Connected:** `PATIENT` (`/patient/dashboard`), `DOCTOR` (`/doctor/dashboard`), `LAB_ADMIN` (`/laboratory/dashboard`), `PHARMACY_ADMIN` (`/pharmacy/dashboard`), `HOSPITAL_ADMIN` (`/hospital/dashboard`), `INSURANCE_AGENT` (`/insurance/dashboard`), `SYSTEM_ADMIN` (`/admin/dashboard` — telemetry connected, governance subpages partially synthetic).
  - **5 Partially Connected / Frontend-Synthesized Specialists (Blocked on Backend `Role` Enum & Domain APIs):** `NURSE` (`/nurse/*`), `PARAMEDIC` (`/paramedic/*` — calls real `/emergency/field-assessments` & `/handovers` APIs built in Task 24, but backend auth uses `get_current_user` / `DOCTOR` / `HOSPITAL_ADMIN` / `SYSTEM_ADMIN`, lacking `Role.PARAMEDIC`), `RADIOLOGIST` (`/radiology/*` — calls `/imaging/studies` which requires `DOCTOR` or `SYSTEM_ADMIN`, failing for a `RADIOLOGIST` token/role), `GOVERNMENT` (`/government/dashboard` — overloaded onto `SYSTEM_ADMIN`), `EMERGENCY_CLINICIAN` (`/emergency-clinician/*` — sub-portal for `DOCTOR` & `SYSTEM_ADMIN`).
  - **3 Thin / Synthetic Aggregation Dashboards Lacking Dedicated Backend Subsystems:** `HR_ADMIN` (`/hr/*` — zero `/hr` endpoints; hardcodes nurse roster in `hr/nurses/page.tsx`), `QUALITY_ADMIN` (`/quality/*` — zero `/quality` endpoints; hardcodes audit list in `quality.service.ts`), `EMPLOYEE` (`/employee/*` — only `/auth/change-password`; fakes shift/employer data from `useAuthStore` + `doctorService`).
  - **Legacy Unused Generic Scaffold:** `frontend/src/components/dashboard/role-dashboard.tsx` + `frontend/src/mock-data/dashboards.ts` (`RoleDashboard` component with `Sample data shown` metrics across 7 roles) still exists in the codebase though no longer mounted on the main `*/dashboard/page.tsx` routes.
- **Major Problems:**
  1. **Security / Auth Bypass Risk:** Next.js Edge Middleware (`frontend/src/middleware.ts`) checks only cookie presence (`medinexus_token`) and plain client-writable cookie string (`medinexus_role`) without verifying JWT signatures or backend `/auth/me` claims; `DEV_DEMO_ROLES` on `/login` (`login/page.tsx:130-148`) creates fake `dev-demo-*` sessions directly in browser cookies/localStorage.
  2. **12 Frontend Service URLs Missing in API v2 (`404` / Silent Failures):** Including `POST /api/v1/auth/logout`, `GET /api/v1/patients`, `GET /api/v1/digital-twin/patient/me/*`, `/api/v1/schedule*`, `/api/v1/appointments/{id}/check-in|complete`, and `/api/v1/conversations*`.
  3. **Backend Role Mismatch for 5+ Specialist Workspaces:** `NURSE`, `PARAMEDIC`, `RADIOLOGIST`, `HR_ADMIN`, `QUALITY_ADMIN` cannot exist in `users.role` (`Enum(Role)` in PostgreSQL), and backend routers (`imaging.py`, `emergency.py`, `inpatient.py`, `laboratory.py`) reject or lack those role checks (`imaging.py` allows only `DOCTOR` and `SYSTEM_ADMIN`, blocking any `RADIOLOGIST`).
  4. **Workspace Role Conflation & Duplication:** `Government Officer` (`backendRole: SYSTEM_ADMIN`) and `Employee` (`backendRole: DOCTOR`) reuse unrelated canonical roles; `/insurance/layout.tsx` and `/government/layout.tsx` combine patient views with officer/admin views; `patient/medical-ai` and `patient/xray-analysis` render the exact same component (`PatientMedicalDocuments`).

---

## Section 2 — Actual Role Inventory

| Workspace / Role | Database `Role` Enum (`user.py`) | Backend-Authorized Roles (`api/v1/*.py`) | Frontend `AppRole` (`roles.ts`) | Dashboard Entry Route | Status Classification |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Patient** | `PATIENT` | `Role.PATIENT` | `PATIENT` | `/patient/dashboard` | **Real DB Role + Backend Enforced** |
| **Doctor** | `DOCTOR` | `Role.DOCTOR` | `DOCTOR` | `/doctor/dashboard` | **Real DB Role + Backend Enforced** |
| **Nurse / Clinical Staff** | *Not in `Role` enum* (`"NURSE"` raw string only in `vitals.py`) | `vitals.py` accepts `"NURSE"`; `inpatient.py`/`patients.py` exclude `"NURSE"` | `NURSE` (`CLINICAL_STAFF` alias) | `/nurse/dashboard` | **Frontend-Only Role / Partial Backend (`vitals.py`)** |
| **Paramedic / EMS** | *Not in `Role` enum* | `emergency.py` allows `HOSPITAL_ADMIN`, `SYSTEM_ADMIN`, `get_current_user` | `PARAMEDIC` (`EMS` alias) | `/paramedic/dashboard` | **Frontend-Only Role / Generic Auth Endpoints** |
| **Radiologist** | *Not in `Role` enum* | `imaging.py` / `medical_ai.py` allow ONLY `DOCTOR`, `SYSTEM_ADMIN` | `RADIOLOGIST` (`RADIOLOGY` alias) | `/radiology/dashboard` | **Frontend-Only Role / Blocked by Backend `imaging.py`** |
| **Laboratory Staff** | `LAB_ADMIN` | `Role.LAB_ADMIN` (`laboratory.py`, `diagnostics.py`) | `LAB_ADMIN` | `/laboratory/dashboard` | **Real DB Role + Backend Enforced** |
| **Pharmacist** | `PHARMACY_ADMIN` | `Role.PHARMACY_ADMIN` (`pharmacy.py`, `prescriptions.py`) | `PHARMACY_ADMIN` | `/pharmacy/dashboard` | **Real DB Role + Backend Enforced** |
| **Hospital Admin** | `HOSPITAL_ADMIN` | `Role.HOSPITAL_ADMIN` (`hospitals.py`, `inpatient.py`, `emergency.py`) | `HOSPITAL_ADMIN` | `/hospital/dashboard` | **Real DB Role + Backend Enforced** |
| **HR / Payroll Admin** | *Not in `Role` enum* | *None* (`0` HR endpoints in `api_v2`) | `HR_ADMIN` (`HR` alias) | `/hr/dashboard` | **Frontend-Only Role / Zero Dedicated Backend** |
| **Employee Self-Service** | *Not in DB* (`workspaces.ts` maps to `DOCTOR`) | `get_current_user` (`/auth/change-password`, `/notifications`) | *Shared across non-PATIENT roles* (`EMPLOYEE` alias) | `/employee/dashboard` | **Shared Multi-Role Route / Synthetic Profile** |
| **Insurance Officer** | `INSURANCE_AGENT` | `Role.INSURANCE_AGENT` (`insurance.py`) | `INSURANCE_AGENT` | `/insurance` / `/insurance/dashboard` | **Real DB Role + Backend Enforced** |
| **Government Officer** | *Not in `Role` enum* (`workspaces.ts` maps to `SYSTEM_ADMIN`) | `Role.SYSTEM_ADMIN` (`government.py` `/admin/*`) | *Mapped via `SYSTEM_ADMIN`* (`GOVERNMENT` alias) | `/government/dashboard` | **Overloaded onto `SYSTEM_ADMIN`** |
| **Clinical Quality / Audit** | *Not in `Role` enum* | *None* (calls `SYSTEM_ADMIN` `/analytics/audit`) | `QUALITY_ADMIN` (`AUDITOR` alias) | `/quality/dashboard` | **Frontend-Only Role / Zero Dedicated Backend** |
| **System Admin** | `SYSTEM_ADMIN` | `Role.SYSTEM_ADMIN` (across governance routers) | `SYSTEM_ADMIN` | `/admin/dashboard` | **Real DB Role + Backend Enforced** |
| **Emergency Clinician** | *Uses `DOCTOR` / `SYSTEM_ADMIN`* | `emergency.py` / `clinical_ai.py` (`DOCTOR`, `SYSTEM_ADMIN`) | `DOCTOR`, `SYSTEM_ADMIN` | `/emergency-clinician/dashboard` | **Sub-Workspace Route for Doctor/Admin** |
| **Public / Shared Emergency Finder** | *Optional Auth* | `emergency.py` public endpoints (`/hospitals`, `/ambulances`, `/blood-banks`) + break-glass | Unprotected in `DASHBOARD_ROUTE_PERMISSIONS` | `/emergency` & `/emergency/admin` | **Mixed Public + Admin Route (`emergency/admin` lacks middleware rule)** |

---

## Section 3 — Authentication and Signup Audit

### Audited Components
- **Login Page (`frontend/src/app/(auth)/login/page.tsx`):** Single shared login form (`POST /api/v1/auth/login` -> `GET /api/v1/auth/me`). Displays a 13-card `"Choose your workspace"` UI selector (`WORKSPACE_OPTIONS`) above the credential inputs, plus a hidden/toggleable `"Dev Demo Access"` matrix (`DEV_DEMO_ROLES`).
- **Signup Page (`frontend/src/app/(auth)/signup/page.tsx`):** Single shared signup form (`POST /api/v1/auth/register`). Validates `fullName`, `email`, optional `phone`, password (`>= 10` chars on frontend; backend enforces Argon2id hashing + strength checks in `validate_password_strength`), `confirmPassword`, and role selection restricted strictly to `"PATIENT" | "DOCTOR"`.
- **Backend Auth API (`backend/api_v2/app/api/v1/auth.py` & `app/services/auth.py`):**
  - `POST /api/v1/auth/register`: Authoritatively enforces `PUBLIC_REGISTRATION_ROLES = {Role.PATIENT, Role.DOCTOR}` in `RegisterRequest` (`schemas/auth.py:18-44`) AND in `AuthService.register()` (`services/auth.py:51-55`). Rejects duplicate emails with HTTP `409 Conflict` (`email.lower().strip()`). Forces `is_active=True`, `email_verified=False`.
  - `POST /api/v1/auth/login`: Constant-time timing mitigation (`verify_dummy`) on missing user, Argon2id `verify_password`, account lockout (`MAX_FAILED_LOGINS = 5`, `LOCKOUT_MINUTES = 15` -> `423 Locked`), active status guard, JWT access token + rotating `RefreshToken` (`jti_hash` stored in DB).
  - `POST /api/v1/auth/refresh`: Strict refresh token reuse detection (revokes all user tokens on reuse).
  - `GET /api/v1/auth/me`: Authoritatively returns `roles: current_user.roles_list` from database.

### Critical Security & Product Findings
1. **Individual Accounts & Duplicate Emails:** Properly supported and enforced on backend (`users.email` unique + `deleted_at IS NULL` check). Password hashes and PII are stripped from responses.
2. **Multiple Roles vs Single Role:** Backend `User` model (`models/user.py:56-71`) ALREADY supports multi-role (`primary User.role` + `UserRoleAssociation` via `user_roles` join table returning sorted `roles_list`), and backend `require_roles()` checks `set(current_user.roles_list) & allowed_set`. **However, the frontend (`auth.service.ts:98-102`) discards multi-role lists**, picking only `me.roles[0]` as `user.role`, and neither `/login` nor `middleware.ts` handles multi-role users! (Note: because `sorted(roles)` sorts alphabetically, if a user had `["ADMIN", "PATIENT"]`, `roles[0]` might resolve differently than `User.role`!).
3. **Administrator-Controlled Role Assignment Missing:** There is **no API endpoint in `backend/api_v2`** to assign roles (`HOSPITAL_ADMIN`, `LAB_ADMIN`, `PHARMACY_ADMIN`, `INSURANCE_AGENT`, `SYSTEM_ADMIN`), create staff accounts, activate/deactivate accounts, or unlock locked accounts. `admin/users/page.tsx` fabricates a display list from `session.user` + `doctorService.list()`.
4. **Workspace Card Misleads Users on Login:** Choosing `"Paramedic"` or `"Radiologist"` in `/login`'s `"Choose your workspace"` UI has **no effect** on backend routing for real accounts (because `login/page.tsx:115` routes via `resolveDashboardRoute(session.user?.role)`), which is good for integrity, **except**:
   - **Open Redirect Bug (`login/page.tsx:113`):** `redirectUrl && redirectUrl.startsWith("/")` accepts protocol-relative external URLs like `//attacker.example`!
   - **Dev-Demo Auth Bypass (`login/page.tsx:130-148`):** `handleDevDemoAccess` mints `accessToken: "dev-demo-..."` and writes `medinexus_role` cookie via JS (`syncAuthCookies` in `auth-store.ts`), letting anyone bypass Edge Middleware checks for any frontend role (`NURSE`, `PARAMEDIC`, `SYSTEM_ADMIN`, etc.) by editing cookies (`medinexus_token` + `medinexus_role` are NOT `httpOnly`, NOT signed, and never verified in `middleware.ts`!).
5. **Broken Logout Token Revocation:** `auth.service.ts:160` calls `POST /api/v1/auth/logout`, which **does not exist in `backend/api_v2/app/api/v1/auth.py`**. Refresh tokens remain valid on the server until expiry after client logout.

---

## Section 4 — Individual Dashboard Audit (All 14+ Workspaces)

### A. Patient (`/patient/*`) — **75% Backend Connected / Rich Workspace**
- **Route & Pages (`17` pages):** `/patient/dashboard`, `/my-health`, `/appointments`, `/medical-records`, `/prescriptions`, `/telemedicine`, `/assistant`, `/doctors`, `/hospitals`, `/insurance`, `/government-schemes`, `/emergency`, `/profile`, `/digital-twin`, `/medical-ai`, `/xray-analysis`.
- **Connected Features:** Appointments list, booking (`/find-doctor/[doctorId]/book`), rescheduling & cancellation (`appointment.service.ts`); vitals & health timeline (`vitals.service.ts`, `ehr.service.ts`); prescriptions (`prescription.service.ts`); lab reports & PDF downloads (`laboratory.service.ts`); AI documents OCR/download (`medical-ai.service.ts`); local Ollama AI assistant & consent toggle (`ai.service.ts`); WebRTC telemedicine (`telemedicine.service.ts`); emergency card & break-glass grants (`emergency.service.ts`); patient insurance view (`insurance.service.ts`).
- **Missing / Broken Features:**
  - `/patient/digital-twin` and `/patient/my-health` call `/api/v1/digital-twin/patient/me/scenarios` & `/summary` — **routes do not exist in `backend/api_v2`** (banner states *"not connected"*).
  - `/patient/appointments` booking modal uses `/find-doctor`, while `appointment.service.ts` still contains `/check-in` & `/complete` URLs absent from `api_v2`.
  - No dedicated **Notifications** page in Patient sidebar (notifications only via header bell / profile).
  - **Duplicate sub-routes:** `/patient/medical-ai/page.tsx` and `/patient/xray-analysis/page.tsx` are both 7-line wrappers rendering the exact same `<PatientMedicalDocuments />` component.

### B. Doctor (`/doctor/*`) — **85% Backend Connected / Strong Clinical Core**
- **Route & Pages (`8` pages):** `/doctor/dashboard`, `/appointments`, `/schedule`, `/telemedicine`, `/assistant`, `/medical-ai`, plus `/emergency-clinician/*`.
- **Connected Features:** Doctor KPIs (`analyticsService.doctorOverview`), appointment queue (`appointmentService.listDoctorAppointments`), clinical workspace modal inside `/doctor/appointments` (`PatientWorkspaceModal`: clinical notes, EHR timeline, e-prescriptions with `clinicalAiService.checkMedicationSafety`, lab ordering + verified PDF downloads, emergency access grants), leave/availability exceptions (`schedule.ts` / `appointments.py`), WebRTC telemedicine + clinical notes + EHR linking, medical AI review (`DoctorMedicalReview`), local Ollama `DOCTOR_CLINICAL_DRAFT`.
- **Missing / UX Gaps:**
  - **Sparse Sidebar (`doctor/layout.tsx`):** Only 6 nav links (`Dashboard`, `Appointments`, `Telemedicine`, `AI Assistant`, `Document Review`, `Schedule`). **Patients**, **Prescriptions**, **Lab Orders & Results**, **Diagnostic Imaging**, **Emergency Care (`/emergency-clinician`)**, **Notifications**, and **Professional Profile** have NO direct sidebar links (clinical actions are buried inside `PatientWorkspaceModal` under Appointments!).
  - `/doctor/dashboard` calls `vitalsService.getLatestVitals`, while `schedule.service.ts` exposes broken `/api/v1/schedule*` URLs (real page uses `appointmentService` `/appointments/doctors/{id}/exceptions`).

### C. Nurse / Clinical Staff (`/nurse/*`) — **30% Connected / Blocked by Permissions & Missing Nursing APIs**
- **Route & Pages (`11` pages):** `/nurse/dashboard`, `/vitals`, `/patients`, `/appointments`, `/medications`, `/tasks`, `/lab-results`, `/clinical-notes`, `/alerts`.
- **Connected Features:** Real physiological vitals recording & range evaluation (`vitalsService.recordVitals` on `/nurse/vitals`, backed by `vitals.py` where `"NURSE"` is permitted in `CLINICAL_STAFF_ROLES`), viewing lab orders (`laboratoryService`).
- **Blocked / Missing Features:**
  - **No DB `NURSE` Role:** `Role` enum in `user.py` omits `NURSE`; real users cannot hold this role in PostgreSQL.
  - **Broken Patient Directory (`nurse/patients`):** Calls `patientService.list()` -> `GET /api/v1/patients` which **does not exist in `api_v2`** (returns 404).
  - **Frontend-Only Simulated Tasks (`nurse/tasks/page.tsx`):** Derives tasks client-side from appointments/labs; completion toggles mutate local React `useState` only with zero persistence.
  - **Missing Nursing Workflows:** No Ward/Bed Nurse assignment endpoint (inpatient beds in `inpatient.py` restrict access to `DOCTOR`, `HOSPITAL_ADMIN`, `SYSTEM_ADMIN` — **blocking `NURSE`!**), no MAR (Medication Administration Record) persistence (`nurse/medications` is read-only/placeholder), no persisted nursing notes or shift handover workflow.

### D. Paramedic / Emergency Field Staff (`/paramedic/*`) — **70% Connected / Blocked by DB Role Enum**
- **Route & Pages (`9` pages):** `/paramedic/dashboard`, `/incidents`, `/patients`, `/triage`, `/handover`, `/hospitals`, `/ambulances`, `/history`.
- **Connected Features:** Full Task 24 persistence via `paramedic.service.ts` -> `backend/api_v2/app/api/v1/emergency.py`: field assessments (`/field-assessments`, ESI/ABCDE/AVPU/field vitals/reassessments), SBAR handovers (`/handovers`, submit/acknowledge/reject), break-glass grants (`/emergency/access`), hospital/ambulance directory.
- **Missing / Blocked Features:**
  - **No DB `PARAMEDIC` Role:** `user.py` omits `PARAMEDIC`; `emergency.py` field-assessment endpoints require only `get_current_user` (any authenticated role, including a `PATIENT` if middleware were bypassed, rather than an explicit `Role.PARAMEDIC`!), and `GET /api/v1/patients` lookup in `/paramedic/patients` fails (`404` missing endpoint).
  - **GPS / CAD / 108 Integration:** Explicitly documented as **NOT CONNECTED** (`getAmbulanceGpsNotice`, `ambulances/page.tsx`).

### E. Radiologist (`/radiology/*`) — **45% Connected / Blocked by Backend RBAC & No DICOM Pixel Renderer**
- **Route & Pages (`9` pages):** `/radiology/dashboard`, `/orders`, `/worklist`, `/studies`, `/viewer`, `/reports`, `/patients`, `/quality`.
- **Connected Features:** Studies list/detail/analyze/result/report/review (`radiology.service.ts` -> `/api/v1/imaging/studies*`, `/medical-ai/documents/{id}/download`).
- **Missing / Blocked Features:**
  - **Backend `403 Forbidden` for `RADIOLOGIST`:** `backend/api_v2/app/api/v1/imaging.py` and `medical_ai.py` authorize **only `Role.DOCTOR` and `Role.SYSTEM_ADMIN`**, while `Role.RADIOLOGIST` does not exist in `user.py`!
  - **Placeholder DICOM / PACS Viewer (`radiology/viewer/page.tsx`):** Displays metadata cards and triggers AI screening only (`getPacsIntegrationStatus()` reports `connected: false`, `dicomWebSupported: false`); **there is no actual DICOM pixel / WADO-RS / Cornerstone canvas viewer** or modality worklist (`orders`/`worklist` derive from generic uploaded `ImagingStudy` records).

### F. Laboratory (`/laboratory/*`) — **85% Backend Connected / Missing Equipment & Analytics UI**
- **Route & Pages (`5` pages):** `/laboratory/dashboard`, `/orders`, `/specimens`, `/results`.
- **Connected Features:** Real RBAC (`LAB_ADMIN`, `SYSTEM_ADMIN`, `HOSPITAL_ADMIN`), incoming diagnostic orders queue, specimen collection tracking (`/orders/{id}/specimen`), result entry (`PUT /orders/{id}/results`), publication & clinical verification (`/verify`), Task 23 integrity-sealed signed PDF report generation & download (`/orders/{id}/reports/finalize`, `/reports/{id}/pdf`, `/reports/{id}/verify`).
- **Missing Features:** No test-catalogue management UI on `/laboratory/*` (`GET /laboratories/tests` exists on backend but lacks a dedicated CRUD subpage), no `/laboratory/analytics` page (despite `/analytics/laboratory` backend endpoint existing!), and LIS/analyzer instrument status is unimplemented.

### G. Pharmacy (`/pharmacy/*`) — **80% Backend Connected / Lacks Stock Mutations, Expiry & Commerce**
- **Route & Pages (`5` pages):** `/pharmacy/dashboard`, `/prescriptions`, `/dispensing`, `/inventory`.
- **Connected Features:** Real RBAC (`PHARMACY_ADMIN`), digital prescription token verification (`/prescriptions/verify-token`), prescription dispensing (`/prescriptions/{id}/dispense`), status updates, medicine catalogue & read-only pharmacy inventory (`/pharmacy/{id}/inventory`).
- **Missing Features:** No inventory stock-adjustment / batch / expiry-date management UI or backend endpoints, no supplier/purchase-order workflow, no pharmacy billing/POS payment integration (correctly not fabricated).

### H. Hospital Admin (`/hospital/*`) — **85% Backend Connected / Strongest Admin Operations**
- **Route & Pages (`13` pages):** `/hospital/dashboard`, `/profile`, `/departments`, `/doctors`, `/appointments`, `/inpatient`, `/emergency`, `/ambulances`, `/blood-bank`, `/services`, `/analytics`, `/resources`.
- **Connected Features:** Facility stats, hospital profile & verification, department & service management, doctor scheduling & Task 22 hospital calendar exceptions (`/appointments/hospitals/{id}/calendar-exceptions`), Task 20 full ward/bed/admission/transfer/discharge management (`/inpatient/*`), emergency handover acknowledgement (`/emergency/handovers/{id}/acknowledge`), ambulance & blood bank CRUD.
- **Missing / Redundant Features:**
  - `/hospital/resources/page.tsx` is a 5-line alias directly re-exporting `../inpatient/page`.
  - `/hospital/analytics/page.tsx` notes simulated/incomplete facility trend charts; **no Staff/HR management** or Patient census subpage scoped cleanly to the hospital (beyond inpatient admissions).

### I. HR / Payroll Admin (`/hr/*`) — **0% Dedicated Backend / Hardcoded Nurse Roster**
- **Route & Pages (`12` pages):** `/hr/dashboard`, `/staff`, `/staff/[id]`, `/doctors`, `/nurses`, `/departments`, `/credentials`, `/licenses`, `/certifications`, `/compliance`, `/audit`.
- **Critical Findings:** **Zero `/hr/*` backend endpoints** and **zero `HR_ADMIN` DB role**. `hr.service.ts` aggregates `doctorService.list()` + `hospitalService.list()` + `adminService.getSystemSummary()`.
  - **`/hr/nurses/page.tsx` (Lines 18–47) contains hardcoded fake nursing staff rosters** (`"Sister Priya Nair, RN"`, `"Nurse Rajesh K."`, `"Sister Deepa Menon"`, `"Nurse Anjali V."`, fake headcounts `8, 6, 5, 4`).
  - Zero onboarding, zero license expiry dates, zero attendance, zero leave/payroll management.

### J. Employee Self-Service (`/employee/*`) — **5% Backend Connected / Custom Layout Wrapper**
- **Route & Pages (`10` pages):** `/employee/dashboard`, `/profile`, `/employment`, `/credentials`, `/certifications`, `/department`, `/notifications`, `/security`, `/audit`.
- **Critical Findings:**
  - Uses a completely custom dark sidebar (`ESS` Workforce Portal in `employee/layout.tsx`) instead of `DashboardShell`.
  - `employee.service.ts` calls ONLY `/api/v1/auth/change-password` and `notificationService`; profile, employment, department, and credentials are synthesized from `useAuthStore` + `doctorService.getOwnProfile()` (which fails if the user is not a `DOCTOR`), plus hardcoded shift hours (`09:00 - 17:00`). Attendance, Leave, and Payroll display *"Not Connected"* banners.

### K. Insurance / Claims (`/insurance/*`) — **80% Backend Connected / Mixed Patient-Agent Layout**
- **Route & Pages (`11` pages):** `/insurance`, `/dashboard`, `/claims`, `/claims/[claimId]`, `/pre-authorizations`, `/policies`, `/providers`, `/providers/[providerId]`, `/evidence`, `/reports`, `/agent`.
- **Connected Features:** Providers, policies, claims submission & status adjudication, prior-authorization workflow (`insurance.service.ts` -> `insurance.py`).
- **Missing / Architectural Issues:**
  - `/insurance/layout.tsx` switches nav dynamically between `INSURANCE_AGENT` and `PATIENT`, routing patients into `/insurance` root while `patient/insurance` already exists separately.
  - `/insurance/reports` uses client-side aggregation; external TPA / claim payment settlement / automated eligibility check APIs are not connected.

### L. Government Healthcare (`/government/*`) — **65% Connected / Overloaded onto `SYSTEM_ADMIN`**
- **Route & Pages (`12` pages):** `/government`, `/dashboard`, `/schemes`, `/schemes/[schemeId]`, `/hospitals`, `/providers`, `/eligibility`, `/beneficiaries`, `/applications`, `/documents`, `/reports`, `/admin`.
- **Connected Features:** Real verified schemes catalog, revisions, rule-based eligibility checker, public hospital directory, resource hotlines (`government.service.ts` -> `government.py`).
- **Missing / Architectural Issues:**
  - **No `GOVERNMENT_OFFICER` Role:** Administer schemes requires `Role.SYSTEM_ADMIN`.
  - `/government/applications`, `/documents`, `/beneficiaries` are **guidance-only / placeholder screens** (`"Scheme application persistence is not available"`, `beneficiaries` calls missing `GET /api/v1/patients`).

### M. Clinical Quality / Audit (`/quality/*`) — **0% Dedicated Backend / Hardcoded Audit Programs**
- **Route & Pages (`13` pages):** `/quality/dashboard`, `/audits`, `/audits/[id]`, `/patient-safety`, `/incidents`, `/infection-control`, `/quality-indicators`, `/evidence`, `/corrective-actions`, `/accreditation`, `/reports`, `/audit-trail`.
- **Critical Findings:** **Zero `/quality/*` backend endpoints** and **zero `QUALITY_ADMIN` DB role**. `quality.service.ts` calls `adminService.getAuditLogs()` (restricted to `SYSTEM_ADMIN`) + returns **hardcoded static arrays** (`AUD-2026-MED-01`, `AUD-2026-DOC-02`, 8 hardcoded KPIs). Incident reporting, infection control, CAPA persistence, and evidence storage do not exist. NABH/JCI screens are informational readiness templates only.

### N. Super Admin (`/admin/*`) — **50% Connected / Synthetic User Directory & Redirect Stubs**
- **Route & Pages (`23` pages):** `/admin/dashboard`, `/users`, `/roles`, `/hospitals`, `/doctors`, `/patients`, `/pharmacy`, `/laboratory`, `/insurance`, `/government`, `/emergency`, `/ai-governance`, `/consent`, `/audit`, `/notifications`, `/analytics`, `/interoperability`, `/settings`, `/system-health`, plus `/health` and `/security` redirects.
- **Connected Features:** `/analytics/*`, `/audit`, `/system-health`, `/ai/knowledge/documents`, `/interoperability`, `/hospitals`, `/government`, `/emergency`, `/pharmacy`, `/laboratory`, `/insurance` lists.
- **Critical Gaps:**
  - **`/admin/users/page.tsx` fabricates a user table** by combining `session.user` with `doctorService.list()` and generating synthetic email addresses (`${docName}@medinexus.org`), with **zero user CRUD or role assignment backend APIs**.
  - `/admin/patients` fails (`GET /api/v1/patients` missing); `/admin/roles` & `/admin/settings` are static read-only UI cards; `/admin/health` and `/admin/security` are 5-line redirect stubs.

### O. Emergency Standalone & Emergency Clinician (`/emergency/*` & `/emergency-clinician/*`)
- `/emergency` & `/emergency/admin`: Uses top `<Navbar>` instead of `DashboardShell`, **not protected in `DASHBOARD_ROUTE_PERMISSIONS`**!
- `/emergency-clinician/*`: Dedicated critical-care cockpit (`DOCTOR`, `SYSTEM_ADMIN`) integrating `emergencyService` + `clinicalAiService`.

---

## Section 5 — Dashboard Duplication Matrix

| Dashboard / File A | Dashboard / File B | Shared / Duplicated Element | Exact Problem Observed | Recommended Distinction |
| :--- | :--- | :--- | :--- | :--- |
| `/patient/medical-ai/page.tsx` | `/patient/xray-analysis/page.tsx` | Identical 7-line wrapper rendering `<PatientMedicalDocuments />` | Two separate navigation targets load the exact same upload/OCR document screen (`PatientMedicalDocuments`). | Consolidate into `/patient/medical-records` / `/patient/documents` or differentiate Imaging History from Lab/Document OCR. |
| `/hospital/resources/page.tsx` | `/hospital/inpatient/page.tsx` | 5-line re-export (`return <HospitalInpatientPage />`) | Duplicate route aliasing Wards/Beds/Admissions as "Hospital Resources". | Remove alias or replace with equipment/staff/supply resource allocation once implemented. |
| `/admin/government/page.tsx` | `/government/admin/page.tsx` | Both manage `governmentService` schemes & catalog verification | `SYSTEM_ADMIN` sees duplicate government scheme management across `/admin/government` and `/government/admin`. | Separate `GOVERNMENT_OFFICER` portal (`/government/*`) from Super Admin tenant governance (`/admin/*`). |
| `/admin/hospitals`, `/doctors`, `/pharmacy`, `/laboratory`, `/insurance`, `/emergency` | `/hospital/*`, `/pharmacy/*`, `/laboratory/*`, `/insurance/*`, `/emergency-clinician/*` | Cross-domain management views wrapping the same service calls | Super Admin (`/admin/*`) duplicates operational domain pages rather than providing cross-tenant onboarding, verification, and suspension controls. | Restrict `/admin/*` to tenant provisioning, credential verification, and platform observability; keep day-to-day workflows in domain portals. |
| `/hr/audit/page.tsx` | `/quality/audit-trail/page.tsx` & `/admin/audit/page.tsx` | All three call `adminService.getAuditLogs()` (`GET /api/v1/analytics/audit`) | Non-admin roles (`HR_ADMIN`, `QUALITY_ADMIN`) reuse Super Admin's system audit stream UI. | Scope `/hr` to workforce compliance logs and `/quality` to clinical safety audits once dedicated endpoints exist. |
| `/insurance/layout.tsx` & `/government/layout.tsx` | `/patient/insurance` & `/patient/government-schemes` | Dual-mode layouts embedding Patient nav alongside Officer/Admin nav | Patients can enter `/insurance` or `/government` layouts whose sidebars mix consumer views with officer URLs. | Keep Patients strictly inside `/patient/*` (`PatientLayout`); reserve `/insurance/*` and `/government/*` for authorized officers/admins. |
| `/components/dashboard/role-dashboard.tsx` | `frontend/src/mock-data/dashboards.ts` | Legacy 7-role identical metric+chart+table template | Dead code template displaying hardcoded `"Sample data shown"` figures (`CL-7712`, `LB-2041`, `Dr. Rao`). | Remove unused `role-dashboard.tsx` and `mock-data/dashboards.ts` to eliminate confusion. |
| `/nurse/dashboard` & `/nurse/patients` | `/doctor/dashboard` & `/admin/patients` | Generic appointment/patient-list table pattern | Nurse lacks ward-bed assignment view, MAR sheet, and handoff board; depends on missing `/api/v1/patients`. | Redesign Nurse UI around Ward/Bed census, timed vitals due queue, MAR administration, and shift handoff. |

---

## Section 6 — Role-Specific Navigation Blueprint

1. **PATIENT (`/patient`):** Health Overview, My Health & Vitals, Find Doctor & Book, Appointments, Telemedicine, Medical Records & Lab PDFs, Prescriptions, AI Health Assistant, Consent & Privacy, Insurance, Government Schemes, Emergency Card & SOS, Profile & Notifications.
2. **DOCTOR (`/doctor`):** Clinical Cockpit, Outpatient Queue (`/doctor/appointments`), Active Patient Chart / EHR (`/doctor/patients/[id]` — promote out of modal!), e-Prescriptions, Lab & Imaging Orders, Telemedicine Hub, Emergency Critical Care (`/emergency-clinician`), Schedule & Leave, Medical AI & Document Review, Clinical AI Assistant, Profile.
3. **NURSE (`/nurse`):** Shift Unit & Ward Overview, Ward & Bed Board (`/nurse/wards` — shared read/triage with inpatient), Vitals & EWS Recording (`/nurse/vitals`), Medication Administration (MAR), Nursing Care Tasks, Lab Specimen Readiness, Clinical Alerts, Nursing Notes & Shift Handover (`/nurse/handover`).
4. **PARAMEDIC (`/paramedic`):** Active Dispatch & Command, Field Incidents, Patient Identification & Break-Glass, Field Triage (ESI / ABCDE / AVPU + Vitals), SBAR Hospital Handover, Ambulance Unit Readiness, Nearby Receiving Hospitals, Handover History.
5. **RADIOLOGIST (`/radiology`):** Modality Worklist (STAT/Routine), Imaging Orders, Study & Series Viewer (DICOMweb / WADO-RS), Structured Radiology Reports & Verification, AI Screening Assist, Patient Prior Imaging, QA & Turnaround Metrics.
6. **LAB_ADMIN (`/laboratory`):** Lab Command Overview, Incoming Diagnostic Orders, Specimen Intake & Tracking, Result Entry & Critical Value Alerts, Signed PDF Report Verification & Downloads, Test Catalogue Management (`/laboratory/tests`), Lab Turnaround Analytics.
7. **PHARMACY_ADMIN (`/pharmacy`):** Dispensary Overview, Prescription Verification & Token Scan, Dispensing Station, Inventory & Batch/Expiry Tracking, Controlled & Low-Stock Alerts, Medicine Formulary Catalogue, Dispensing History.
8. **HOSPITAL_ADMIN (`/hospital`):** Facility Overview, Departments & Clinical Services, Doctors & Staff Credentialing, Appointments & Hospital Calendar Exceptions, Wards, Beds & Inpatient Admissions, Emergency Handover Reception, Ambulances & Blood Bank, Facility Analytics.
9. **HR_ADMIN (`/hr`):** Workforce Overview, Staff Onboarding & Directory, Professional Licenses & Expiry Alerts, Certifications & Training, Unit Scheduling & Leave Approvals, Payroll Export Readiness, Workforce Compliance Reports.
10. **EMPLOYEE (`/employee`):** My Shift & Overview, My Profile & Employment Contract, My Credentials & Licences, Leave Requests & Attendance, Payslips & Compensation Summary, Notifications, Account Security.
11. **INSURANCE_AGENT (`/insurance`):** Adjudication Dashboard, Incoming Claims Queue, Pre-Authorization Requests, Clinical Evidence Review, Policyholder & Coverage Lookup, Provider Network Directory, Eligibility Verification, Adjudication Reports.
12. **GOVERNMENT_OFFICER (`/government`):** Public Health Command, Welfare Schemes Catalog & Versioning, Beneficiary Applications Queue, Document Verification, Hospital Empanelment, Eligibility Rule Engine, Public Health Schemes Analytics.
13. **QUALITY_ADMIN (`/quality`):** Quality & Safety Command, Clinical Audits, Patient Safety & Adverse Incident Reporting, Infection Control Surveillance, CAPA Tracker, Quality Indicators (KPIs), Accreditation Evidence Vault, Audit Trail.
14. **SYSTEM_ADMIN (`/admin`):** Platform Command Center, User & Multi-Role IAM (`users` + `user_roles` CRUD), Tenant Provisioning (Hospitals, Labs, Pharmacies, Insurers), AI Governance & Ollama/pgvector Knowledge Approval, Consent Governance, System Security & Audit Logs, FHIR/ABDM Interoperability, Service Health & Feature Settings.

---

## Section 7 — Dashboard Functional Gap Matrix

| Role | Feature | Current Status | Missing Dependency | Recommended Action | Priority |
| :--- | :--- | :--- | :--- | :--- | :--- |
| All Auth Roles | Refresh token invalidation on Logout | **NOT CONNECTED** | `POST /api/v1/auth/logout` missing in `api_v2` `auth.py` | Implement `/auth/logout` to revoke active `RefreshToken` rows | **P0** |
| All Protected Routes | JWT & Role Edge Middleware verification | **IMPLEMENTED BUT PARTIAL** | `middleware.ts` trusts client-writable `medinexus_role` cookie; `dev-demo` bypass | Remove/env-gate `DEV_DEMO_ROLES`, use `httpOnly` signed session cookie or validate JWT signature & role in middleware | **P0** |
| System Admin | User directory, role assignment & lockout control | **FRONTEND ONLY** (`admin/users` fakes emails) | User management & `user_roles` CRUD router in `api_v2` | Add `/api/v1/admin/users` & role assignment endpoints (SYSTEM_ADMIN only) | **P0** |
| Nurse / Paramedic / Radiologist / HR / Quality | Real DB User Accounts & Backend RBAC | **NOT IMPLEMENTED** | Missing roles in `Role` enum (`models/user.py`) & Alembic enum/catalog | Add missing roles cleanly to DB `Role` enum & `roles` table via governed migration | **P0** |
| Radiologist | Imaging workspace access & verification | **BLOCKED BY PERMISSIONS** | `imaging.py` & `medical_ai.py` exclude `RADIOLOGIST` | Authorize `Role.RADIOLOGIST` alongside `DOCTOR` in `imaging.py` & `medical_ai.py` | **P0** |
| Nurse / Paramedic / Admin | Patient search/roster list (`GET /patients`) | **NOT CONNECTED** (`404`) | `patients.py` has no list/search endpoint | Add scope-restricted `GET /patients/search` (hospital/clinical staff only, no open dump) | **P1** |
| Nurse | Ward/Bed access & Inpatient care view | **BLOCKED BY PERMISSIONS** | `inpatient.py` restricts wards/beds/admissions to `DOCTOR`/`HOSPITAL_ADMIN`/`SYSTEM_ADMIN` | Grant `NURSE` read/vitals/transfer-request permissions in `inpatient.py` | **P1** |
| Nurse | MAR (Medication Administration) & Nursing Tasks / Handover | **FRONTEND ONLY** (`useState` only) | Nursing MAR, care task, & shift-handover tables/APIs | Design normalized nursing MAR & shift-handover endpoints and tables | **P1** |
| Doctor | Standalone Clinical Workspace routes (Rx, Labs, Notes) | **IMPLEMENTED BUT PARTIAL** | UI buried in `PatientWorkspaceModal`; missing `/doctor/prescriptions` & `/doctor/labs` routes; `schedule.service.ts` stale | Promote EHR/Rx/Lab into dedicated `/doctor/*` sidebar pages and remove broken `schedule.service.ts` | **P1** |
| Patient | Digital Twin health simulation | **NOT CONNECTED** (`404`) | Zero `/digital-twin` endpoints in `api_v2` | Implement backend deterministic risk-simulation engine or hide unbacked card | **P2** |
| Radiologist | DICOM pixel / WADO-RS / Cornerstone image viewer | **PLACEHOLDER** | PACS/DICOMweb server & cornerstone frontend viewer | Integrate Orthanc/DICOMweb bridge + Cornerstone3D viewer when PACS is provisioned | **P2** |
| Laboratory | Test catalogue CRUD & Lab Analytics page | **BACKEND ONLY** | `/laboratory/tests` & `/laboratory/analytics` frontend pages | Add dedicated Lab Test Catalogue and Analytics UI calling existing `/laboratories/tests` & `/analytics/laboratory` | **P1** |
| Pharmacy | Batch, Expiry Tracking & Stock Adjustments | **NOT IMPLEMENTED** | Stock mutation endpoints, batch/expiry columns on `pharmacy_inventory` | Add pharmacy inventory adjustment & batch/expiry tracking endpoints | **P1** |
| HR Admin | Staff onboarding, Licenses, Attendance, Leave, Payroll | **PLACEHOLDER** (hardcoded nurses in `hr/nurses`) | Dedicated HR tables & `/api/v1/hr/*` backend module | Remove hardcoded fake nurse rows immediately; add HR schema & endpoints in dedicated HR task | **P1** |
| Employee | Self-service profile, Leave & Payslip APIs | **FRONTEND ONLY** | Only `/auth/change-password` exists | Add `/api/v1/employee/me/*` profile/leave/payslip endpoints | **P2** |
| Quality Admin | Audits, Incidents, Infection Control & CAPA | **PLACEHOLDER** (static array in `quality.service.ts`) | Dedicated Quality/CAPA/Incident schema & `/api/v1/quality/*` router | Add persisted clinical quality & incident reporting module; remove static arrays | **P2** |
| Government Officer | Citizen Applications & Beneficiary Persistence | **PLACEHOLDER** (guidance-only notice) | Dedicated `Role.GOVERNMENT_OFFICER` + scheme application tables | Separate `GOVERNMENT_OFFICER` role and add application/document submission tables if scope approved | **P2** |
| Insurance | External TPA / Payment Settlement | **NOT CONNECTED** | External TPA gateway & billing integration | Keep marked `NOT CONNECTED` until payment/TPA integration | **P3** |

---

## Section 8 — Routing and Security Findings

1. **Client-Side Cookie RBAC Without Server Signature Validation (`frontend/src/middleware.ts` & `store/auth-store.ts`):** Edge Middleware authorizes `/patient`, `/doctor`, `/admin`, `/hospital`, `/nurse`, etc. solely from `medinexus_token` (truthy check) and `medinexus_role` (plain JS cookie). Any user or attacker in a browser can run `document.cookie="medinexus_role=SYSTEM_ADMIN; medinexus_token=dev-demo"` to render protected UI shells client-side. While real API calls are protected by backend JWT + `require_roles()`, pages that compute client data (`admin/roles`, `hr/nurses`, `quality/audits`) or render UI shells are exposed.
2. **Production Code Exposes `DEV_DEMO_ROLES` Bypass (`login/page.tsx:38-51, 130-148`):** Quick demo buttons bypass credential checks regardless of environment unless gated on `NODE_ENV === "development"` / build flag.
3. **Open Redirect Risk Post-Login (`login/page.tsx:113`):** `redirectUrl.startsWith("/")` does not exclude `//` (protocol-relative redirect like `//phishing.site`) or `/\`.
4. **Unprotected Standalone Routes (`middleware.ts` & `roles.ts`):** `/emergency` and `/emergency/admin` are NOT listed in `DASHBOARD_ROUTE_PERMISSIONS` (`constants/roles.ts:64-239`), so `emergency/admin` has zero middleware guard! `/consultation/[sessionId]` is also omitted from `DASHBOARD_ROUTE_PERMISSIONS`.
5. **Doctor Workspace Role Restriction Edge Case (`constants/roles.ts:121-123`):** `/doctor` allows strictly `["DOCTOR"]`, whereas `/patient` allows strictly `["PATIENT"]`. Cross-tenant backend isolation checks pass (`patient`, `doctor`, `pharmacy`, `laboratory`, `insurance`, `hospital` routers enforce IDOR checks), **except** several endpoints in `emergency.py` (`/field-assessments*`, `/handovers*`), `vitals.py` (`GET /patient/{id}`), and `telemedicine.py` (`get_current_user`) rely on service-layer authorization checks rather than explicit role decorators on the route signature (requiring careful IDOR auditing per handler).
6. **Frontend Multi-Role Truncation (`auth.service.ts:98-102`):** Takes `me.roles[0]` instead of preserving the full `roles[]` array, preventing legitimate dual-role switching (`DOCTOR` + `HOSPITAL_ADMIN`) while forcing arbitrary single-role behavior.
7. **Broken / Mismatched API URLs Caught via AST Inspection:**
   - `auth.service.ts` -> `/api/v1/auth/logout` (404)
   - `patient.service.ts` -> `GET /api/v1/patients` (404; causes `/nurse/patients`, `/admin/patients`, `/government/beneficiaries`, `/paramedic/patients` patient listings to fail)
   - `telemedicine.service.ts` -> `/api/v1/conversations*` (404; real routes live under `/api/v1/telemedicine/conversations*`!)
   - `appointment.service.ts` -> `/api/v1/appointments/{id}/check-in`, `/complete` (404)
   - `schedule.service.ts` -> `/api/v1/schedule*` (404; superseded by `/appointments/doctors/{id}/exceptions`)
   - `digital-twin.service.ts` -> `/api/v1/digital-twin/patient/me/*` (404)

---

## Section 9 — Backend/API Integration Matrix

| Role / Workspace | Frontend Pages | Frontend Service(s) | Backend Router(s) (`api_v2`) | Backend RBAC Guard | Database Table(s) | Persistence Classification |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Patient** | `/patient/*` (17 pages) | `patient`, `appointment`, `prescription`, `laboratory`, `medical-record`, `vitals`, `ehr`, `telemedicine`, `ai`, `medical-ai`, `insurance`, `government`, `emergency`, `digital-twin` | `patients`, `appointments`, `prescriptions`, `diagnostics`, `medical_records`, `vitals`, `ehr`, `telemedicine`, `ai_assistant`, `medical_ai`, `insurance`, `government`, `emergency`, `consents` | `Role.PATIENT` + self ownership | `patient_profiles`, `appointments`, `prescriptions`, `lab_*`, `medical_records`, `patient_vitals`, `telemedicine_*`, `ai_*`, `consents`, `insurance_*` | **IMPLEMENTED AND CONNECTED** *(except `digital-twin`: **NOT IMPLEMENTED**)* |
| **Doctor** | `/doctor/*`, `/emergency-clinician/*` | `doctor`, `appointment`, `prescription`, `laboratory`, `ehr`, `clinical-ai`, `telemedicine`, `medical-ai`, `ai`, `inpatient`, `vitals`, `emergency`, `schedule` | `doctors`, `appointments`, `prescriptions`, `diagnostics`, `ehr`, `clinical_ai`, `telemedicine`, `medical_ai`, `ai_assistant`, `inpatient`, `vitals`, `emergency` | `Role.DOCTOR` + appointment/hospital scoping | `doctor_profiles`, `doctor_schedules`, `appointments`, `prescriptions`, `lab_orders`, `analytics_alerts`, `telemedicine_*`, `inpatient_admissions`, `patient_vitals` | **IMPLEMENTED AND CONNECTED** *(legacy `schedule.service.ts`: **NOT CONNECTED**)* |
| **Nurse** | `/nurse/*` (11 pages) | `nurse`, `vitals`, `patient`, `ehr`, `laboratory`, `pharmacy` | `vitals` (write); `patient.list` (missing); `inpatient` (blocks Nurse) | `"NURSE"` in `vitals.py` only (missing from `Role` enum!) | `patient_vitals` only; no nursing MAR/tasks/handoff tables | **IMPLEMENTED BUT PARTIAL** *(Tasks **FRONTEND ONLY**, Patient list **404**, Beds **BLOCKED BY PERMISSIONS**)* |
| **Paramedic** | `/paramedic/*` (9 pages) | `paramedic`, `emergency`, `clinical-ai`, `patient` | `emergency` (`/field-assessments`, `/handovers`, `/access`) | `get_current_user` (missing `Role.PARAMEDIC` in `Role` enum!) | `emergency_field_assessments`, `emergency_triage_records`, `emergency_hospital_handovers`, `emergency_access_grants` | **IMPLEMENTED BUT PARTIAL** *(Missing DB role; GPS/CAD **NOT CONNECTED**)* |
| **Radiologist** | `/radiology/*` (9 pages) | `radiology` | `imaging`, `medical_ai` | `Role.DOCTOR`, `Role.SYSTEM_ADMIN` (**excludes `RADIOLOGIST`**) | `medical_image_studies`, `medical_documents`, `medical_ai_*` | **BLOCKED BY PERMISSIONS** *(DICOM PACS Viewer: **PLACEHOLDER**)* |
| **Laboratory** | `/laboratory/*` (5 pages) | `laboratory` | `laboratory`, `diagnostics`, `analytics` | `Role.LAB_ADMIN`, `Role.HOSPITAL_ADMIN`, `Role.SYSTEM_ADMIN` | `laboratories`, `lab_tests`, `lab_orders`, `lab_results`, `medical_reports` | **IMPLEMENTED AND CONNECTED** *(Analytics UI & LIS bridge: **NOT CONNECTED**)* |
| **Pharmacy** | `/pharmacy/*` (5 pages) | `pharmacy`, `prescription` | `pharmacy`, `prescriptions` | `Role.PHARMACY_ADMIN`, `Role.DOCTOR`, `Role.PATIENT`, `Role.HOSPITAL_ADMIN`, `Role.SYSTEM_ADMIN` | `pharmacies`, `medicines`, `pharmacy_inventory`, `prescriptions`, `prescription_items` | **IMPLEMENTED AND CONNECTED** *(Stock mutation/expiry/billing: **NOT IMPLEMENTED**)* |
| **Hospital Admin** | `/hospital/*` (13 pages) | `hospital`, `inpatient`, `appointment`, `emergency`, `laboratory`, `pharmacy`, `doctor` | `hospitals`, `inpatient`, `appointments`, `emergency`, `diagnostics`, `pharmacy` | `Role.HOSPITAL_ADMIN`, `Role.SYSTEM_ADMIN` | `hospital_profiles`, `hospital_departments`, `wards`, `beds`, `inpatient_admissions`, `hospital_calendar_exceptions`, `ambulance_services`, `blood_banks` | **IMPLEMENTED AND CONNECTED** |
| **HR Admin** | `/hr/*` (12 pages) | `hr`, `doctor`, `hospital`, `admin` | *None* (reuses `doctors`, `hospitals`, `analytics`) | Missing `Role.HR_ADMIN` | No HR/payroll/credential/leave tables | **PLACEHOLDER / FRONTEND ONLY** *(Hardcoded nurse list in `hr/nurses`)* |
| **Employee** | `/employee/*` (10 pages) | `employee`, `doctor`, `notification` | `auth` (`/change-password`), `notifications` | Any non-PATIENT session | `users`, `notifications` only | **FRONTEND ONLY** *(Synthesizes profile/employment from store)* |
| **Insurance** | `/insurance/*` (11 pages) | `insurance`, `hospital` | `insurance` | `Role.INSURANCE_AGENT`, `Role.PATIENT`, `Role.DOCTOR`, `Role.HOSPITAL_ADMIN`, `Role.SYSTEM_ADMIN` | `insurance_providers`, `insurance_policies`, `insurance_claims`, `insurance_pre_authorizations`, `insurance_workflow_events` | **IMPLEMENTED AND CONNECTED** *(External TPA / Payouts: **NOT CONNECTED**)* |
| **Government** | `/government/*` (12 pages) | `government`, `patient` | `government` | `Role.SYSTEM_ADMIN` for mutations; optional/public reads | `government_schemes`, `government_scheme_revisions`, `government_health_resources` | **IMPLEMENTED BUT PARTIAL** *(Applications/Beneficiaries: **PLACEHOLDER**; lacks dedicated DB role)* |
| **Quality** | `/quality/*` (13 pages) | `quality`, `admin` | *None* (reads `analytics/audit`) | Missing `Role.QUALITY_ADMIN` | No quality/CAPA/incident tables | **PLACEHOLDER / FRONTEND ONLY** *(Hardcoded `AUD-2026-*` array)* |
| **System Admin** | `/admin/*` (23 pages) | `admin`, `doctor`, `hospital`, `patient`, `pharmacy`, `laboratory`, `insurance`, `government`, `emergency` | `analytics`, `ai_assistant`, `interoperability`, `consents`, `health`, domain routers | `Role.SYSTEM_ADMIN` | `audit_logs`, `consents`, `ai_knowledge_*`, platform aggregates | **IMPLEMENTED BUT PARTIAL** *(`/admin/users` **PLACEHOLDER**; no IAM/Role assignment APIs)* |

---

## Section 10 — UI/UX Findings

1. **Workspace Identity vs Visual Similarity:** Most recent feature workspaces (`doctor`, `patient`, `hospital`, `pharmacy`, `laboratory`, `paramedic`) actually build **custom page layouts** rather than rendering `<RoleDashboard />`, **but**:
   - **Sidebar & Information Density Imbalance:** `/admin` exposes 19 sidebar items mixing infrastructure monitoring (`System Health`) with micro-domain management (`Pharmacy`, `Laboratory`). Conversely, `/doctor` exposes only 6 sidebar links, burying core daily workflows (prescribing, lab ordering, EHR notes) inside a modal (`PatientWorkspaceModal` at 1,464 lines!) on the Appointments page.
   - **Mixed Light/Dark Design Languages:** `/employee` (`slate-950` custom sidebar) and `/hr`, `/quality`, `/paramedic` mix dark/slate themes without sharing the centralized `<DashboardShell>` header notifications bell (`DashboardShell` lines 190–224), breaking notification access and mobile drawer consistency.
   - **Misleading Nav Links:** `/patient/medical-ai` & `/patient/xray-analysis` open identical screens; `/hospital/resources` silently renders `/hospital/inpatient`; `/admin/health` & `/admin/security` silently redirect; `/nurse/dashboard` & `/doctor/dashboard` surface overlapping outpatient appointment lists because Nurse has no inpatient ward board.
   - **Responsive & Accessibility:** `<DashboardShell>` handles responsive drawer + `aria-current="page"`, whereas custom layouts like `employee/layout.tsx` lack unified mobile drawer animation/ARIA consistency. Loading skeletons and `EmptyState`/`ErrorState` components exist and are well adopted across real React Query pages (`patient`, `doctor`, `hospital`, `laboratory`, `pharmacy`, `insurance`, `government`).

---

## Section 11 — Recommended Final Dashboard Architecture

Design **14 strictly separated workspace architectures** backed by real database roles and clean shared primitives (UI cards, tables, badges, charts ONLY — never shared mock dashboards):

1. **Patient Portal (`/patient`):** Personal health & vitals dashboard, direct specialist booking/rescheduling, outpatient & inpatient summary, consolidated Records & Signed Lab PDFs Vault (`/patient/records`), Prescriptions, Telemedicine, Local Ollama Health Assistant, Consent Center, Coverage & Schemes, Emergency Profile Card.
2. **Doctor Clinical Cockpit (`/doctor`):** Daily outpatient queue, **top-level Patient Chart / EHR (`/doctor/patients/[patientId]`)**, dedicated e-Prescription & Drug-Allergy Safety Check page, Lab & Radiology Ordering + Verification Inbox, Telemedicine Hub, Doctor Availability & Leave, Critical Care Escalation (`/emergency-clinician`), Local Ollama Clinical SBAR Drafts.
3. **Nurse Unit Station (`/nurse`):** Unit/Ward census & Bed Assignment Board (integrated with `inpatient`), Timed Vitals & EWS Due Queue, Medication Administration Record (MAR) timeline, Specimen Collection Readiness, Nursing Care Plans & Shift Handover SBAR.
4. **Paramedic EMS Console (`/paramedic`):** Mobile-first high-contrast dispatch command, Incident Intake, Break-Glass Emergency Lookup, Interactive ESI/ABCDE/AVPU + Field Vitals Flowsheet, Hospital Selection & SBAR Transmission, Ambulance Readiness & Handover Logs.
5. **Radiology & PACS Workstation (`/radiology`):** Modality Worklist (STAT/Urgent/Routine), Imaging Orders Intake, Study Viewer (with DICOMweb/WADO-RS canvas readiness), Structured Reporting & Final Verification, AI Triage Overlay Review, QA/Turnaround Analytics.
6. **Laboratory Operations (`/laboratory`):** Stat & Routine Orders Queue, Barcode/Specimen Intake Station, Instrument/Manual Result Entry + Delta/Critical Flags, Pathologist Result Verification & Integrity-Sealed PDF Release, Test Catalogue Manager, Turnaround Analytics.
7. **Pharmacy Dispensary (`/pharmacy`):** Token & e-Prescription Verification Queue, Clinical Interaction & Stock Check Dispense Station, Batch/Lot & 30/60/90-Day Expiry Inventory Tracker, Low-Stock Reorder Queue, Formulary Manager, Dispensing Ledger.
8. **Hospital Operations (`/hospital`):** Executive Facility Capacity KPIs, Bed & Ward Board (Occupancy / Transfers / Discharges), Department & Clinical Services Manager, Physician Roster & Hospital Calendar Leave Exceptions, Emergency Reception & Handover Acknowledgement, Ambulance & Blood Bank Operations.
9. **HR & Workforce Admin (`/hr`):** Staff Lifecycle & Onboarding, Verified Clinical Staff Directory (Doctors, Nurses, Paramedics, Allied Health), Licence & Registration Renewal Tracker, Certifications, Unit Scheduling & Leave Approvals, Payroll Export, Workforce Compliance.
10. **Employee Self-Service (`/employee`):** Strictly separated personal workspace accessible by all staff roles (`!= PATIENT`): Personal Profile & Shift Roster, My Licences & Continuing Ed, Attendance & Leave Requests, Payslips, Security & 2FA/Password, Personal Activity Log.
11. **Insurance Adjudication (`/insurance`):** Claims Adjudication Queue, Prior-Authorization Desk, Clinical Evidence & Lab/Discharge Packet Viewer, Policyholder & Eligibility Desk, Provider Network Contracting, Adjudication Turnaround Reports.
12. **Government Health Governance (`/government`):** Scheme Lifecycle & Versioning Admin, Beneficiary Application Intake & Verification Queue, Empaneled Public/Private Hospitals, Automated Rule Eligibility Engine, Scheme Utilization Reports *(completely decoupled from `/patient/government-schemes`)*.
13. **Clinical Quality & Safety (`/quality`):** Adverse Incident & Near-Miss Reporting, Infection Prevention Surveillance, Clinical Audit Checklists & Findings, CAPA Tracking Board, Patient Safety Indicators, Accreditation Evidence Binder *(explicitly labeled internal readiness)*.
14. **Super Admin Platform Governance (`/admin`):** Multi-Tenant Facility Onboarding, User Account Lifecycle & Multi-Role Assignment (`users` + `user_roles`), AI & Local Ollama / pgvector Knowledge Governance, Consent Compliance Overview, Immutable System Audit Stream, Infrastructure Health & Interoperability (FHIR/ABDM).

---

## Section 12 — Prioritized Implementation Roadmap

### Phase 1 — Critical Authentication, RBAC & Security Corrections (`P0`)
1. Expand backend `Role` enum (`user.py`) + database migration for `NURSE`, `PARAMEDIC`, `RADIOLOGIST`, `HR_ADMIN`, `QUALITY_ADMIN`, `GOVERNMENT_OFFICER` + seed `roles` table.
2. Implement `POST /api/v1/auth/logout` token revocation in `api_v2` `auth.py`.
3. Add Super Admin User & Multi-Role IAM endpoints (`/api/v1/admin/users`, role assignment, suspend/unlock) to replace synthetic `admin/users/page.tsx`.
4. Harden `middleware.ts` & `login/page.tsx`: replace JS-writable `medinexus_role` trust with signed/server-verified JWT checks, fix open redirect (`//`), strictly disable `DEV_DEMO_ROLES` outside explicit dev-only test harnesses, and store full `roles: string[]` in `auth-store.ts`.
5. Fix backend RBAC permissions: allow `RADIOLOGIST` on `imaging.py` & `medical_ai.py`; allow `NURSE` read/vitals/care access on `inpatient.py`; enforce `Role.PARAMEDIC` explicitly on `emergency.py` field workflows; add scoped `GET /api/v1/patients/search` for authorized clinicians.

### Phase 2 — Fix Broken API Contracts & Remove Fake Data (`P0–P1`)
6. Fix mismatched frontend service URLs (`telemedicine.service.ts` `/telemedicine/conversations*`, `appointment.service.ts`, remove dead `schedule.service.ts`).
7. **Immediately remove hardcoded fake nurse rosters** (`hr/nurses/page.tsx`), static quality audit arrays (`quality.service.ts`), and unused `role-dashboard.tsx` / `mock-data/dashboards.ts`.

### Phase 3 — Role-Specific Backend Domain Modules (`P1–P2`)
8. Build Nursing MAR, Shift Handover & Care Task persistence models + APIs.
9. Build Pharmacy Batch/Expiry/Stock-Adjustment models + APIs.
10. Build HR Workforce/Credentials/Leave/Attendance/Payroll models + APIs & Employee Self-Service `/me` endpoints.
11. Build Clinical Quality Audits/Incidents/CAPA models + APIs & Government Applications/Beneficiaries persistence (if scoped).
12. Build Digital Twin deterministic risk-scenario endpoints (or gate feature flag).

### Phase 4 — Role-Specific Dashboard UI/UX Redesign (`P1–P2`)
13. Refactor Doctor workspace: elevate Patient Chart, Rx authoring, and Lab ordering out of `PatientWorkspaceModal` into first-class `/doctor/*` sidebar routes.
14. Unify all role layouts onto `<DashboardShell>` (including `/employee`, `/emergency`, `/emergency-clinician`), decouple `/insurance` & `/government` from Patient nav, deduplicate `/patient/xray-analysis` & `/hospital/resources`, and add missing `/laboratory/tests` & `/laboratory/analytics` views.

### Phase 5 — Final Security & Regression Validation (`P0`)
15. Execute automated cross-role RBAC negative tests (`403` isolation matrix across all 14 roles), middleware JWT tamper tests, Playwright E2E role-login redirect flows, `tsc --noEmit`, `npm run lint`, and `npm run build`.

---

## Section 13 — Files That Would Need Modification (Future Implementation Only)

- **Backend Core & Auth:** `backend/api_v2/app/models/user.py`, `backend/api_v2/app/api/v1/auth.py`, `backend/api_v2/app/services/auth.py`, `backend/api_v2/app/schemas/auth.py`, new `backend/api_v2/app/api/v1/admin.py`, new Alembic migrations (`backend/alembic/versions/`).
- **Backend Domain RBAC & Missing APIs:** `backend/api_v2/app/api/v1/imaging.py`, `medical_ai.py`, `inpatient.py`, `vitals.py`, `emergency.py`, `patients.py`, `pharmacy.py`, `government.py`, `appointments.py`, `router.py`; plus new modules `nursing.py`, `hr.py`, `employee.py`, `quality.py`, `digital_twin.py`.
- **Frontend Auth, Middleware & Services:** `frontend/src/constants/roles.ts`, `frontend/src/constants/workspaces.ts`, `frontend/src/middleware.ts`, `frontend/src/store/auth-store.ts`, `frontend/src/services/auth.service.ts`, `frontend/src/app/(auth)/login/page.tsx`, `frontend/src/services/{patient,telemedicine,appointment,schedule,hr,employee,quality,nurse,radiology,admin}.service.ts`.
- **Frontend Workspaces & Layouts:** `frontend/src/app/{doctor,nurse,paramedic,radiology,laboratory,pharmacy,hospital,hr,employee,insurance,government,quality,admin,emergency,patient}/**`, plus cleanup of `frontend/src/components/dashboard/role-dashboard.tsx` & `frontend/src/mock-data/dashboards.ts`.

---

## Section 14 — Risks and Dependencies

- **Database Schema & Enum Expansion Risk:** PostgreSQL `users.role` and `roles.name` use `Enum(Role, native_enum=False, length=30)` with existing data at Alembic baseline `0011_reference_catalogs_and_provenance` (and unexecuted staged migrations `0012+`). Adding new domain subsystems (HR, Quality, Nursing MAR, Pharmacy batches) requires coordinated Alembic migrations and `roles` table seeding.
- **External Service Dependencies:** PACS/DICOMweb server (Orthanc/DCM4CHEE) for real diagnostic image rendering (`radiology/viewer`); LIS analyzer HL7/ASTM bridge (`laboratory`); 108/CAD GPS telemetry (`paramedic`); external TPA/payment gateways (`insurance`, `pharmacy`). Without these configured, UIs must remain transparently labeled `NOT CONNECTED`.
- **Backward-Compatibility Risk:** Changing `auth-store.ts` from single `role` to `roles: string[]` + switching from JS cookies to verified JWT middleware impacts all existing frontend tests (`role-routing.test.ts`, `security-boundary-routing.test.ts`, etc.).

---

## Section 15 — Final Read-Only Verification

- **No source files created or modified by this audit:** Confirmed (except creating this requested audit report `role_based_dashboard_complete_audit_report.md`).
- **No source files deleted or renamed:** Confirmed.
- **No Alembic migrations created or executed:** Confirmed (`backend\.venv312\Scripts\python.exe -m alembic current` verified unchanged at `0011_reference_catalogs_and_provenance`).
- **No PostgreSQL schema or rows modified:** Confirmed.
- **No environment variables changed:** Confirmed.
- **No dependencies installed or removed:** Confirmed.
- **No backend or frontend implementation changed during this audit:** Confirmed.
- *Note:* Background Task 26 test/build checks (`task-2428` and `task-2429`) that had been launched prior to receiving this audit request completed cleanly (`132 passed` backend tests and clean Next.js `lint` + `build`) without any post-request code edits. Live interactive browser manual login clicking was not executed in this read-only static inspection pass; routing, endpoint matching, and RBAC guards were audited directly via source inspection and Python AST router analysis.
