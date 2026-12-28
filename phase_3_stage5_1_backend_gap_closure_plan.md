# MediNexus AI — Phase 3 Stage 5.1 Backend Gap Closure Plan
**Active PostgreSQL Revision:** `0011_reference_catalogs_and_provenance` (Schema untouched; 0 synthetic backends created)

---

## 1. Task 4 Feature Disposition Matrix

### Workspace 9 — HR Admin (`/hr/*`)
| Feature | Classification | Evidence & Underlying Implementation State |
|---|---|---|
| Staff Management (Doctors & Facility Units) | **Implemented and tested** *(UI read directory + `Role.SYSTEM_ADMIN` / `HR_ADMIN` preview)*; **Permission blocked** for standalone `HR_ADMIN` DB login | `hrService.listStaff()` reads real `GET /api/v1/doctors` & `GET /api/v1/hospitals`; dedicated Nursing staff table, nurse CRUD, and `Role.HR_ADMIN` do not exist (`0016+` required). |
| Recruitment (Requisitions, Candidates, Interviews) | **Backend missing** | Disclosed cleanly in `PENDING_HRMS_MODULES` ledger on `/hr/dashboard`; zero backend routers or tables exist. |
| Attendance (Time-punch, Shift Rosters) | **Backend missing** | Disclosed cleanly in `PENDING_HRMS_MODULES`; zero shift/attendance persistence endpoints exist. |
| Leave Management (Requests, Balances, Approvals) | **Backend missing** | Disclosed cleanly in `PENDING_HRMS_MODULES` (note `DOCTOR` appointment leave exceptions exist separately in `/doctor/schedule`). |
| Payroll (Salary Structures, Payslips, Tax/Deductions) | **Backend missing** | Disclosed cleanly in `PENDING_HRMS_MODULES`; zero payroll endpoints or schemas exist. |

### Workspace 10 — Employee Self-Service (`/employee/*`)
| Feature | Classification | Evidence & Underlying Implementation State |
|---|---|---|
| Personal Profile (+ Self Security & Notifications) | **Implemented and tested** | ID-less self-service backed by `/api/v1/auth/me`, `/api/v1/doctors/me`, `/api/v1/auth/change-password`, and `/api/v1/notifications`. |
| Attendance (Self Timecards / Schedules) | **Backend missing** | Disclosed cleanly via `employeeService.getAttendanceNotice()` (`"Attendance module: Not Connected / Future Task"`). |
| Leave Requests (Self Leave Balances & Requests) | **Backend missing** | Disclosed cleanly via `employeeService.getLeaveNotice()` (`"Leave management: Not Connected / Future Task"`). |
| Payroll Access (Self Payslips / Tax Forms) | **Backend missing** | Disclosed cleanly via `employeeService.getPayrollNotice()` (`"Payroll module: Not Connected / Future Task"`). |

### Workspace 13 — Clinical Quality (`/quality/*`)
| Feature | Classification | Evidence & Underlying Implementation State |
|---|---|---|
| Incident Reporting | **Backend missing** (+ **Permission blocked** for `QUALITY_ADMIN` DB login) | No persisted safety incident, severity triage, or RCA investigation endpoints exist (`Not Connected` notice on `/quality/incidents`). |
| CAPA Workflow | **Backend missing** | `pendingCorrectiveActionsCount` is truthfully `0`; CAPA remediation persistence requires future migration (`0016+`). |
| Audit Evidence | **Implemented but incompletely tested / Derived** *(for platform WORM audit stream & AI alerts)*; **Backend missing** *(for uploaded quality SOP/evidence artifacts)* | `qualityService.getDashboardMetrics()` derives metrics from real `GET /api/v1/analytics/audit` + `/analytics/summary`; dedicated evidence repository is `Backend missing`. |
| Accreditation Tracking (NABH / JCI) | **UI only / Integration deferred** | Displays readiness tracking matrices with explicit non-certifying `getAccreditationDisclaimer()`. |

### Workspace 14 — Super Admin (`/admin/*`)
| Feature | Classification | Evidence & Underlying Implementation State |
|---|---|---|
| User Administration (`/admin/users`) | **UI only / Backend missing** *(for CRUD)*; **Implemented and tested** *(for aggregate `total_users`/`active_users` & practitioner list read)* | Aggregates session user + doctor directory read-only; no `/api/v1/admin/users` create, edit, search-all-accounts, or delete endpoints exist (`Backend Missing` disclosed). |
| Role Assignment (`/admin/roles`) | **Backend missing** *(mutation API)*; **Implemented and tested** *(policy matrix UI + backend `UserRoleAssociation` model)* | Displays canonical roles & boundaries read-only; no `/api/v1/admin/users/{id}/roles` assignment endpoint exists yet. |
| Account Activation / Deactivation | **Backend missing** | `User.is_active` column & `get_current_user` inactive check exist in DB/auth, but no admin toggle endpoint exists to activate/deactivate users cleanly. |
| Audit Trail (`/admin/audit`, `/admin/dashboard`) | **Implemented and tested** | Real immutable WORM audit trail via `GET /api/v1/analytics/audit` (`AuditLog`), verified across UI filters and pytest `873/873`. |

*(Other Stage 5 verified cross-domain gaps: Pharmacy manual restock/batch adjustment endpoints = **Backend missing**; PACS/DICOMweb, HL7/ASTM LIS, 108 CAD/GPS, TPA Clearinghouse, Aadhaar/PM-JAY, Prometheus/OTel = **Integration deferred**.)*

---

## 2. Prioritized Backend Implementation Roadmap (Requiring Explicit Schema Approval)

1. **Priority 1 — Database Convergence (Staging Approval):** Apply already-written Alembic revisions **`0012`–`0015`** cleanly onto target PostgreSQL to unlock live Inpatient Wards/Beds/Admissions, Time-Series Vitals, Hospital Calendar Exceptions, and Paramedic Field Triage/Handovers.
2. **Priority 2 — Migration `0016` & IAM Administration (`SYSTEM_ADMIN` + Specialist Roles):**
   - Implement `GET/POST/PATCH /api/v1/admin/users` (user directory across all roles, `is_active` toggle, password reset trigger, and audited `user_roles` assignment excluding PHI).
   - Execute approved `0016` adding `NURSE`, `PARAMEDIC`, `RADIOLOGIST`, `HR_ADMIN`, `QUALITY_ADMIN`, and update `imaging.py` / `inpatient.py` `require_roles()` gates.
3. **Priority 3 — Pharmacy Inventory Mutations & Nursing Bedside Persistence:**
   - Add `POST /api/v1/pharmacy/{id}/inventory/adjust` (restock, batch, expiry tracking) and MAR / nursing shift handover models.
4. **Priority 4 — Enterprise HRMS & Clinical Quality Domain Routers:**
   - Build hospital-scoped `/api/v1/hr/*` + `/api/v1/employee/me/*` (staff contracts, leave requests, attendance logs, credential expiry tracking; payroll kept isolated behind verified accounting connectors).
   - Build `/api/v1/quality/*` (persisted clinical audits, safety incidents, CAPA action owners/deadlines, infection surveillance).
5. **Priority 5 — External Healthcare & Observability Connectors:** Configure local Ollama service supervision (`127.0.0.1:11434`), Turn/Coturn TLS media relay (`WEBRTC_TURN_VERIFIED=true`), OTel collector export, and sandboxed ABDM / PACS / LIS adapters.
