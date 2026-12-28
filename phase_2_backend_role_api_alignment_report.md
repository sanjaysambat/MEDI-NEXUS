# MediNexus AI — Phase 2 Report
## Backend Role Alignment & Frontend API Contract Corrections

**Date:** 2026-12-06  
**Active PostgreSQL Alembic Revision:** `0011_reference_catalogs_and_provenance` (verified unchanged)  
**Scope:** API v2 + Next.js Frontend Contract & RBAC Alignment (Zero DB schema modifications, Zero migrations executed)

---

## 1. Executive Summary

Phase 2 aligned the MediNexus AI API v2 backend authorization model, frontend service contracts, and database role reality without modifying the legacy backend (`backend/app/**`), executing Alembic migrations, redesigning UI layouts, or fabricating sample records.

Key outcomes:
1. **Verified Role Inventory & Gap Matrix** across all 7 database `Role` enum values (`PATIENT`, `DOCTOR`, `HOSPITAL_ADMIN`, `LAB_ADMIN`, `PHARMACY_ADMIN`, `INSURANCE_AGENT`, `SYSTEM_ADMIN`), 5 frontend-only roles (`NURSE`, `PARAMEDIC`, `RADIOLOGIST`, `HR_ADMIN`, `QUALITY_ADMIN`), and shared portals (`/employee`, `/government`).
2. **Prepared Governed DB Expansion Design Only (Stopped Before Migration):** Documented proposed Alembic migration `0016` design with rollback/compatibility rules without altering PostgreSQL `0011_reference_catalogs_and_provenance`.
3. **Closed All Non-Migration API v2 Contract Mismatches:**
   - Fixed stale `/api/v1/conversations*` paths in [telemedicine.service.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/services/telemedicine.service.ts#L196-L222) -> `/api/v1/telemedicine/conversations*`.
   - Replaced stale `/api/v1/schedule*` paths in [schedule.service.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/services/schedule.service.ts#L6-L52) with mounted `/api/v1/appointments/doctors/*` endpoints.
   - Implemented `POST /api/v1/appointments/{appointment_id}/check-in`, `POST /api/v1/appointments/{appointment_id}/complete`, and `PATCH /api/v1/appointments/{appointment_id}` in [appointments.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/api/v1/appointments.py#L288-L355) and [appointment.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/services/appointment.py#L989-L1178).
   - Implemented role-scoped `GET /api/v1/patients` in [patients.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/api/v1/patients.py#L96-L115) and [patient.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/services/patient.py#L151-L209).
   - Implemented read-only Digital Twin endpoints (`GET /api/v1/digital-twin/patient/me/summary`, `POST /api/v1/digital-twin/patient/me/scenarios`) in [digital_twin.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/api/v1/digital_twin.py#L1-L58) and [digital_twin.py service](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/services/digital_twin.py#L1-L216), mounted in [router.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/api/v1/router.py#L123-L127).
   - Removed hardcoded fake nurse rosters from [hr/nurses/page.tsx](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/app/hr/nurses/page.tsx#L1-L148) and removed fabricated `"100%"` / `"COMPLETED"` claims from [quality.service.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/services/quality.service.ts#L105-L240) and [quality/patient-safety/page.tsx](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/app/quality/patient-safety/page.tsx#L79-L94).

---

## 2. Complete Role Alignment Matrix

Source verification: [models/user.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/models/user.py#L17-L71), [schemas/auth.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/schemas/auth.py#L17-L44), [core/dependencies.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/core/dependencies.py#L75-L97), and [constants/roles.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/constants/roles.ts#L11-L175).

| Role / Concept | Exists in DB (`Role` enum)? | Backend Assignable? | Authenticated API Access? | Authorized Backend API Domains / Endpoints | Expected Dashboard Route | Status |
|---|---|---|---|---|---|---|
| `PATIENT` | Yes (`user.py`) | Yes (public self-signup via `PUBLIC_REGISTRATION_ROLES`) | Yes | `/patients/profile`, `/patients/me`, `/appointments*`, `/digital-twin/patient/me/*`, `/medical-records*`, `/prescriptions*`, `/telemedicine*`, `/imaging*`, `/insurance*`, `/consents*`, `/analytics/summary`, `/ai*` | `/patient` (`/patient/dashboard`) | **Complete** |
| `DOCTOR` | Yes (`user.py`) | Yes (public self-signup via `PUBLIC_REGISTRATION_ROLES`) | Yes | `/doctors/profile`, `/patients` (appointment/admission-scoped), `/patients/{id}`, `/appointments*` (`check-in`, `complete`, `PATCH`, exceptions), `/prescriptions*`, `/pharmacy*`, `/laboratory*`/`/diagnostics*`, `/telemedicine*`, `/imaging*` (`review`), `/inpatient*`, `/emergency*`, `/vitals*`, `/clinical-ai*` | `/doctor`, `/emergency-clinician`, `/consultation` | **Complete** |
| `HOSPITAL_ADMIN` | Yes (`user.py`) | Yes (admin-provisioned only; blocked from self-registration) | Yes | `/patients` (active directory), `/appointments/{id}/check-in` & `PATCH /{id}` (own hospital), `/appointments/hospitals/{id}/calendar-exceptions*`, `/hospitals*`, `/inpatient*` (wards, beds, admissions), `/emergency*`, `/vitals*`, `/laboratory*`, `/pharmacy*`, `/insurance*` | `/hospital`, `/emergency/admin` | **Complete** |
| `LAB_ADMIN` | Yes (`user.py`) | Yes (admin-provisioned only) | Yes | `/laboratories/*`, `/laboratory/*`, `/diagnostics/*` (order/result verification & signed lab PDFs); blocked `403` on `/patients` and `/digital-twin/*` | `/laboratory` (`/laboratory/dashboard`) | **Complete** |
| `PHARMACY_ADMIN` | Yes (`user.py`) | Yes (admin-provisioned only) | Yes | `/pharmacy/*` (inventory & dispensing), `/prescriptions*` (pharmacy read/dispense); blocked `403` on `/patients` and `/digital-twin/*` | `/pharmacy` (`/pharmacy/dashboard`) | **Complete** |
| `INSURANCE_AGENT` | Yes (`user.py`) | Yes (admin-provisioned only) | Yes | `/insurance/*` (policies, claim review/adjudication, pre-auth decisions); blocked `403` on `/patients` and `/digital-twin/*` | `/insurance` (`/insurance/agent`) | **Complete** |
| `SYSTEM_ADMIN` | Yes (`user.py`) | Yes (admin-provisioned only) | Yes | All platform operational routes: `/patients`, `/appointments/{id}/*`, `/inpatient*`, `/imaging*`, `/medical-ai*`, `/emergency*`, `/vitals*`, `/government/*` admin, `/analytics/*`, `/laboratory/*`, `/pharmacy/*`, `/insurance/*` | `/admin` (plus fallback in `/hr`, `/quality`, `/nurse`, `/paramedic`, `/radiology`, `/hospital`, `/laboratory`, `/pharmacy`, `/insurance/agent`, `/emergency-clinician`) | **Complete** |
| `NURSE` | **No** | No (`Enum(Role)` rejects `'NURSE'`) | **No standalone account** (checked as `"NURSE"` string inside `CLINICAL_STAFF_ROLES` in `vitals.py`, ignored in `inpatient.py`) | Vitals service anticipates `"NURSE"`, but `InpatientService` only permits `DOCTOR` / `HOSPITAL_ADMIN` / `SYSTEM_ADMIN` for ward/bed mutations and `GET /patients` excludes unmapped roles | `/nurse/dashboard` | **Blocked on DB Migration** |
| `PARAMEDIC` | **No** | No (`Enum(Role)` rejects `'PARAMEDIC'`) | **No standalone account** (`EmergencyFieldService` `FIELD_CLINICIAN_ROLES` includes `"PARAMEDIC"`) | Emergency field triage endpoints (`emergency.py` lines 435+) check `FIELD_CLINICIAN_ROLES` at service level (`DOCTOR`/`HOSPITAL_ADMIN`/`SYSTEM_ADMIN` work today; standalone paramedic accounts require DB enum expansion) | `/paramedic/dashboard` | **Blocked on DB Migration** |
| `RADIOLOGIST` | **No** | No (`Enum(Role)` rejects `'RADIOLOGIST'`) | **No** (`ImagingService.review_study` enforces `self._is_doctor()`) | Even after DB expansion, `ImagingService._is_doctor()` / `list_imaging_studies` / `review_study` only recognize `Role.DOCTOR` and `Role.SYSTEM_ADMIN` | `/radiology/dashboard` | **Blocked on DB Migration & Imaging RBAC** |
| `HR_ADMIN` | **No** | No (`Enum(Role)` rejects `'HR_ADMIN'`) | **No** | No dedicated `/api/v1/hr/*` endpoints or credentialing tables exist in API v2 (`hr.service.ts` uses read-only doctor/hospital endpoints) | `/hr/dashboard` | **Blocked on DB Migration & Backend HR Schema** |
| `QUALITY_ADMIN` | **No** | No (`Enum(Role)` rejects `'QUALITY_ADMIN'`) | **No** | No dedicated `/api/v1/quality/*` clinical audit or KPI tables exist in API v2 | `/quality/dashboard` | **Blocked on DB Migration & Backend Quality Schema** |
| Shared Portals (`/employee`, `/government`) | N/A (not standalone roles) | N/A | Authenticated roles | `/employee` is shared in `roles.ts` across all non-patient staff roles; `/government` scheme reads allow `get_optional_current_user` and mutations require `Role.SYSTEM_ADMIN` | `/employee/dashboard`, `/government` | **Partial (Portal-only)** |

---

## 3. Proposed Database Role-Expansion Migration Design (NOT Executed)

Per the strict Phase 2 rule, **no Alembic migrations were created or executed**, and PostgreSQL remains at `0011_reference_catalogs_and_provenance`.

### Schema Safety Inspection Findings
- In `backend/alembic/versions/0001_initial_schema.py` (line 23) and `backend/api_v2/app/models/user.py` (lines 38–42, 94–99), `users.role` and `roles.name` use `sa.Enum(..., native_enum=False, length=30)`.
- Compiling `User.__table__` with the PostgreSQL dialect produces `role VARCHAR(30) NOT NULL`, not a native PostgreSQL `ENUM` type (maximum length of proposed role `'QUALITY_ADMIN'` is 13 chars, fitting cleanly inside `VARCHAR(30)`).
- Existing migration chain on disk goes through `0015_paramedic_field_triage_and_handovers.py` (`revision = "0015_paramedic_field_triage_handovers"`).

### Proposed Future Revision: `0016_expand_role_catalog`
- **`down_revision`:** `"0015_paramedic_field_triage_handovers"` (after governed approval and execution of `0012`–`0015`).
- **`upgrade()`:**
  1. Insert catalog rows (idempotent `ON CONFLICT (name) DO NOTHING`) into `roles` for: `NURSE`, `PARAMEDIC`, `RADIOLOGIST`, `HR_ADMIN`, `QUALITY_ADMIN`.
  2. Expand Python `Role` enum in `backend/api_v2/app/models/user.py` (keeping `PUBLIC_REGISTRATION_ROLES = {Role.PATIENT, Role.DOCTOR}` so privileged staff accounts remain admin-provisioned).
  3. Update backend RBAC dependencies: `InpatientService`, `AppointmentsService` check-in (`NURSE`), `ImagingService` (`RADIOLOGIST` alongside `DOCTOR`), and create governed HR/Quality backend routers if approved.
  4. Zero impact on existing user rows (all existing `users.role` values remain valid `VARCHAR(30)` values).
- **`downgrade()`:**
  1. Abort / raise explicit `RuntimeError` if any rows in `users` or `user_roles` reference the 5 new roles (preventing silent orphaning of live accounts).
  2. Otherwise `DELETE FROM roles WHERE name IN ('NURSE', 'PARAMEDIC', 'RADIOLOGIST', 'HR_ADMIN', 'QUALITY_ADMIN')`.

---

## 4. Phase 2 Implemented Fixes

### Backend API v2
1. **Appointment Lifecycle Endpoints** (`check-in`, `complete`, `PATCH /{id}`)
   - [schemas/appointment.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/schemas/appointment.py#L211-L234): added `AppointmentStatusUpdateRequest` and `AppointmentCompleteRequest` (supporting `doctorNotes` / `doctor_notes` camelCase alias).
   - [services/appointment.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/services/appointment.py#L989-L1178): added `_load_authorized_appointment_for_clinical_action`, `check_in_appointment`, `complete_appointment`, and `update_appointment_status` with strict assigned-doctor/managing-hospital checks (IDOR returns `404`) and deterministic state transitions (`409 Conflict` on terminal/invalid states).
   - [api/v1/appointments.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/api/v1/appointments.py#L288-L355): exposed `POST /{appointment_id}/check-in`, `POST /{appointment_id}/complete`, and `PATCH /{appointment_id}`.
2. **Role-Scoped Patient Directory (`GET /api/v1/patients`)**
   - [schemas/patient.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/schemas/patient.py#L73-L80): added `PatientListResponse`.
   - [services/patient.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/services/patient.py#L151-L209): added `list_patients` enforcing `Role.DOCTOR` care-relationship scoping (`Appointment.doctor_id` or `InpatientAdmission.admitting_doctor_id`) and full active directory search/pagination for `Role.HOSPITAL_ADMIN` and `Role.SYSTEM_ADMIN`.
   - [api/v1/patients.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/api/v1/patients.py#L96-L115): mounted `GET ""` with `require_roles(Role.DOCTOR, Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)`.
3. **Read-Only Patient Digital Twin (`/api/v1/digital-twin/patient/me/*`)**
   - Created [schemas/digital_twin.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/schemas/digital_twin.py), [services/digital_twin.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/services/digital_twin.py), and [api/v1/digital_twin.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/api/v1/digital_twin.py), mounted at `/digital-twin` in [api/v1/router.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/app/api/v1/router.py#L123-L127).
   - Queries strictly existing `0001`–`0011` database tables (`AnalyticsService.get_summary()` + `LabResult`/`DiagnosticOrder` counts); avoids `patient_vitals` (`0013`), makes zero DB mutations, and returns `INSUFFICIENT_DATA` when no records exist.

### Frontend Service & UI Data Truthfulness Fixes
- [telemedicine.service.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/services/telemedicine.service.ts#L196-L222): updated conversation CRUD/messaging URLs to `/api/v1/telemedicine/conversations*`.
- [schedule.service.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/services/schedule.service.ts): remapped unused legacy `/api/v1/schedule*` URLs to mounted `/api/v1/appointments/doctors/*` routes.
- [hr/nurses/page.tsx](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/app/hr/nurses/page.tsx): removed hardcoded fake nurse roster (`Sister Priya Nair`, `Nurse Rajesh K.`, `Sister Deepa Menon`, `Nurse Anjali V.`); now loads configured wards via `hospitalService.list` + `inpatientService.listWards` and displays a truthful role/schema disclosure.
- [quality.service.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/services/quality.service.ts) & [quality/patient-safety/page.tsx](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/app/quality/patient-safety/page.tsx): replaced hardcoded `"100%"` metrics and `"COMPLETED"` audit claims with truthful `"Policy Enforced (Live Rate N/A)"` (`status: "REQUIRES_MONITORING"`) and `"PENDING_REVIEW"` baseline audit definitions.

---

## 5. Verification Results (Observed After Final Edits)

### Backend (`backend\.venv\Scripts\python.exe`)
- Command: `.\.venv\Scripts\python.exe -m pytest api_v2/tests/test_phase2_role_api_alignment.py api_v2/tests/test_auth.py api_v2/tests/test_appointments.py api_v2/tests/test_appointment_rescheduling.py api_v2/tests/test_patient.py api_v2/tests/test_doctor.py api_v2/tests/test_telemedicine.py api_v2/tests/test_inpatient.py api_v2/tests/test_step27_imaging.py -q`
- Result: **197 passed, 7 warnings in 102.50s** (including **6/6** in new [test_phase2_role_api_alignment.py](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/backend/api_v2/tests/test_phase2_role_api_alignment.py)).
- PostgreSQL Alembic check (`.\.venv312\Scripts\python.exe -m alembic current`): **`0011_reference_catalogs_and_provenance`**.

### Frontend (`frontend/`)
- `npx tsc --noEmit`: **Passed (0 errors)**
- `npm run lint`: **Passed (No ESLint warnings or errors)**
- `npm run build`: **Passed (173 routes built)**
- `npx tsx tests/phase2-api-contracts.test.ts`: **6/6 passed** ([phase2-api-contracts.test.ts](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/tests/phase2-api-contracts.test.ts))
- `npx tsx tests/phase1-auth-security.test.ts`: **6/6 passed**
- `npx tsx tests/auth-reference-style-visual.test.ts`: **7/7 passed**
- `npx tsx tests/role-routing.test.ts`: **34/34 assertions passed**
- `npx tsx tests/security-boundary-routing.test.ts`: **13/13 passed**

### Pre-Existing Legacy Frontend Test Failures Observed (Not Modified / Out of Phase 2 Scope)
1. `frontend/tests/root-route-login-redirect.test.ts` (line 66): asserts literal `"router.replace(LOGIN_ROUTE)"` inside `frontend/src/app/page.tsx`, whereas `page.tsx` renders `<MediNexusLoadingScreen durationMs={2000} />` (explicitly required by `auth-reference-style-visual.test.ts` lines 250–256, where navigation to `LOGIN_ROUTE` occurs after 2 seconds).
2. `frontend/tests/clinical-audit-regulatory-accreditation-workspace-integration.test.ts` (Test 18, line 548): asserts `quality/layout.tsx` directly contains `"QUALITY_ADMIN"`; fails because Phase 1 centralized route/role enforcement in Next.js middleware (`middleware.ts`) and shared shell guards rather than duplicating inline guards inside individual layout files.
3. `frontend/tests/hr-clinical-staff-directory-credentialing-workspace-integration.test.ts` (Test 15, line 430): asserts `hr/layout.tsx` directly verifies `"HR_ADMIN"`; fails for the same Phase 1 guard centralization reason.
