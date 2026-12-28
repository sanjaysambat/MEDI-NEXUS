# MediNexus AI — Phase 3 Stage 4 Role Feature Matrix
**Workspaces Covered:** `HR Admin`, `Employee Self-Service`, `Insurance Agent`, `Government Healthcare`, `Clinical Quality`, `Super Admin`

---

## 1. Access & Authority Classification

| Portal | Route Prefix | Backend DB Role (`Role` Enum) | Authorized Users | Frontend Preview Support (`isDevDemoAllowed`) |
|---|---|---|---|---|
| **HR Admin** | `/hr/*` | Pending (`0016+` migration deferred) | `SYSTEM_ADMIN` (+ dev preview `HR_ADMIN`) | Dev only |
| **Employee Self-Service** | `/employee/*` | All non-`PATIENT` workforce roles | `DOCTOR`, `HOSPITAL_ADMIN`, `LAB_ADMIN`, `PHARMACY_ADMIN`, `INSURANCE_AGENT`, `SYSTEM_ADMIN` (+ dev workforce preview roles) | Dev only |
| **Insurance Adjudication** | `/insurance/{dashboard,agent,claims,pre-authorizations,policies,providers,evidence,reports}` | `INSURANCE_AGENT`, `SYSTEM_ADMIN` | `INSURANCE_AGENT`, `SYSTEM_ADMIN` (`HOSPITAL_ADMIN` & `PATIENT` blocked) | Dev only |
| **Government Oversight** | `/government/{dashboard,admin,applications,beneficiaries,documents,reports}` | `SYSTEM_ADMIN` (`GOVERNMENT_OFFICER` not in DB enum) | `SYSTEM_ADMIN` (`PATIENT` limited to public `/government`, `/schemes`, `/hospitals`, `/providers`, `/eligibility`) | Dev only |
| **Clinical Quality** | `/quality/*` | Pending (`0016+` migration deferred) | `SYSTEM_ADMIN` (+ dev preview `QUALITY_ADMIN`) | Dev only |
| **Super Admin** | `/admin/*` | `SYSTEM_ADMIN` | `SYSTEM_ADMIN` exclusive | Dev only |

---

## 2. Capability Truthfulness Matrix (Real vs Derived vs Backend Missing / Deferred)

### 2.1 HR Admin (`/hr`)
| Capability / Workflow | Classification | Underlying Source / Disclosure |
|---|---|---|
| Active Clinical Staff Roster (`hrService.listStaff`) | **Real DB-Backed** | `GET /api/v1/doctors` (`search`, `specialty`, `hospitalName`, `registrationNumber`) |
| Physicians & Affiliated Hospitals / Departments Count | **Real DB-Backed** | `GET /api/v1/doctors` + `GET /api/v1/hospitals` |
| Staff Profile Inspection (`/hr/staff/[id]`) | **Real DB-Backed** | `GET /api/v1/doctors/{id}` (secrets & PII minimized) |
| Nursing Staff DB Table & Licenses/CME Expiry DB | **Backend Missing** | `0` nursing DB rows disclosed; expiry persistence requires schema migration |
| Recruitment, Onboarding, Attendance, Leave, Shift Rosters, Payroll | **Backend Missing** | Explicitly disclosed in `HRMS Capability & Backend Boundary Ledger` |
| Dedicated `HR_ADMIN` DB Enum Role | **Integration Deferred** | Requires future Alembic revision (`0016+`) |

### 2.2 Employee Self-Service (`/employee`)
| Capability / Workflow | Classification | Underlying Source / Disclosure |
|---|---|---|
| Self-Owned Account Profile & Security Info | **Real DB-Backed** | Session JWT (`/api/v1/auth/me`) + `/api/v1/doctors/me` for clinicians |
| Password Change (`/employee/security`) | **Real DB-Backed** | `POST /api/v1/auth/change-password` |
| Self-Owned Notifications Feed | **Real DB-Backed** | `GET /api/v1/notifications` (`unreadCount` live) |
| Employment / Department Context | **Real DB-Backed (Derived)** | Joined from authenticated practitioner record + `hospitalService` |
| Payslips, Attendance Logs, Leave Requests, HR Requests | **Backend Missing** | Preserved truthful `Not Connected / Future Task` boundaries; zero ID routes |

### 2.3 Insurance Agent (`/insurance`)
| Capability / Workflow | Classification | Underlying Source / Disclosure |
|---|---|---|
| Claims Adjudication Queue & Transitions | **Real DB-Backed** | `GET /api/v1/insurance/claims` & adjudication status endpoints |
| Prior Authorizations Review Queue | **Real DB-Backed** | `GET /api/v1/insurance/pre-authorizations` |
| Policies, Providers & Summary KPIs | **Real DB-Backed** | `/api/v1/insurance/{summary,policies,providers}` |
| Claims Volume & Status Analytics | **Real DB-Backed** | `GET /api/v1/analytics/insurance` |
| Automated Fraud / Risk Scoring | **Not Connected** | Explicitly labeled `Not Connected` on dashboard & analytics |
| External Payment / TPA Clearinghouse Settlement | **Not Connected** | Explicitly labeled `Not Connected` on dashboard & `/insurance/reports` |

### 2.4 Government Healthcare (`/government`)
| Capability / Workflow | Classification | Underlying Source / Disclosure |
|---|---|---|
| Official Health Schemes Catalog + Freshness Provenance | **Real DB-Backed** | `GET /api/v1/government/schemes` (shows `AB PM-JAY`, `TN CMCHIS`, `lastVerifiedAt`) |
| Public Hospitals & Health Resources / Helplines | **Real DB-Backed** | `/api/v1/government/hospitals` & `/api/v1/government/resources` |
| Stateless Eligibility Estimation Tool | **Real API (Non-Persisting)** | `POST /api/v1/government/eligibility-check` (`inputsStored: false`) |
| Non-PHI Platform Aggregate Metrics (`SYSTEM_ADMIN`) | **Real DB-Backed** | `GET /api/v1/analytics/summary` (gated to authenticated non-demo admin sessions) |
| Beneficiary Enrollment & Scheme Applications | **Backend Missing** | Explicitly labeled `Backend Missing` without synthetic `BEN-` records |
| Aadhaar / PM-JAY / DigiLocker & Outbreak Surveillance Feed | **Not Connected** | Explicitly labeled `Not Connected` / `Backend Missing` |

### 2.5 Clinical Quality & Accreditation (`/quality`)
| Capability / Workflow | Classification | Underlying Source / Disclosure |
|---|---|---|
| Audit Events & Clinical AI Safety Alert Counts | **Real Derived Telemetry** | `GET /api/v1/analytics/audit` + `GET /api/v1/analytics/summary` |
| Active Clinical Audit Programs List | **Derived Telemetry** | Synthesized from active system audit domains via `qualityService` |
| Persisted Audit DB, Incident Reporting, CAPA DB, Infection Surveillance | **Backend Missing** | Labeled `Backend Missing` without fake compliance scores |
| NABH / JCI / ISO Certification Status | **Integration Deferred** | Explicit non-certifying **"readiness tracking"** disclaimer |

### 2.6 Super Admin (`/admin`)
| Capability / Workflow | Classification | Underlying Source / Disclosure |
|---|---|---|
| Platform Aggregate KPIs (Users, Appts, Rx, Telemed, Claims, Alerts, Notifications) | **Real DB-Backed** | `GET /api/v1/analytics/summary` |
| Live Immutable Security & Entity WORM Audit Table | **Real DB-Backed** | `GET /api/v1/analytics/audit` (`EnterpriseDataTable` search + pagination) |
| Liveness, Readiness & DB Engine Status | **Real Backend Telemetry** | `GET /api/v1/analytics/system-health`, `/health/live`, `/health/ready` |
| Multi-Domain Operational Oversight & Consent / FHIR Analytics | **Real DB-Backed** | `/api/v1/analytics/*`, `/api/v1/consents/*`, `/api/v1/fhir/*` |
| IAM User Create / Edit / Delete CRUD (`/api/v1/admin/users`) | **Backend Missing** | Read-only directory governance with explicit boundary disclosure |
| Live Prometheus/OTel, ABDM Production Gateway, Live 108 GPS CAD | **Not Connected / Staged** | Disclosed cleanly in `External Infrastructure & Integration Boundaries` |
