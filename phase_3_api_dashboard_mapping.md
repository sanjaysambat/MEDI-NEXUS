# MediNexus AI — Phase 3 API-to-Dashboard Mapping

Documents every widget implemented/transformed in Stage 1 and Stage 2, its backend API v2 contract, RBAC authority, and state handling.

---

## Stage 1: Shared Shell Widget (`DashboardShell`)

| Widget | Frontend Service Method | Backend API v2 Endpoint | Response Shape | Required Role | Loading / Empty / Error / Refresh |
|---|---|---|---|---|---|
| Notification Center Popover | `notificationService.list()`, `markAsRead(id)`, `markAllAsRead()` | `GET /api/v1/notifications`, `PUT /api/v1/notifications/{id}/read`, `PUT /api/v1/notifications/read-all` | `NotificationListResponse` (`items[]`) | Any authenticated non-demo user (`get_current_user`) | `"Checking notifications..."` / `"No recent notifications on file."` / Silent graceful fallback when offline |
| Workspace Switcher | Local RBAC resolver (`isRolesAuthorizedForRoute`) | Backed by server-verified `medinexus_session` cookie (`/api/auth/session` + `/api/v1/auth/me`) | `{ role, roles[], isDemo }` | Multi-role authorized users only (`authorizedWorkspaces.length > 1`) | Instant memory evaluation; zero forbidden workspaces ever listed |

---

## Stage 2 Workspace 1: Patient (`/patient/dashboard`)

| Widget | Service Call | Backend Endpoint | Response Shape | Role | Loading / Empty / Error / Refresh |
|---|---|---|---|---|---|
| Active Inpatient Banner | `inpatientService.listAdmissions()` | `GET /api/v1/inpatient/admissions` | `InpatientAdmissionData[]` | `PATIENT` (self-filtered) | Conditional banner rendered only when `ADMITTED` / `TRANSFERRED`; 60s `staleTime` |
| Upcoming Visits KPI & List | `appointmentService.list()` | `GET /api/v1/appointments/patient` | `AppointmentDetail[]` | `PATIENT` | Pulse skeleton / `<EmptyState>` + Book CTA / `<ErrorState onRetry>` / 60s cache + manual Refresh |
| Latest BP & Vitals KPI | `usePatientProfile()` + `vitalsService.getLatestVitals(id)` | `GET /api/v1/patients/profile`, `GET /api/v1/vitals/patient/{id}/latest` | `PatientVital \| null` | `PATIENT` | Skeleton / `"No vitals record"` -> `"No vitals recorded"` / 60s cache |
| Lab & Medical Reports | `laboratoryService.listReports()`, `medicalRecordService.list()` | `GET /api/v1/diagnostics/reports`, `GET /api/v1/medical-records` | `DiagnosticReport[]`, `MedicalRecord[]` | `PATIENT` | Skeleton / `<EmptyState>` / Graceful error fallback / 60s cache |
| Active Prescriptions | `pharmacyService.listPrescriptions()` | `GET /api/v1/prescriptions` | `Prescription[]` | `PATIENT` | Skeleton / `"No active prescriptions on file."` / 60s cache |
| Read-Only Digital Twin | `digitalTwinService.summary()` | `GET /api/v1/digital-twin/patient/me/summary` | `{ success, data: DigitalTwinSummary }` | `PATIENT` only (`403` others) | Skeleton / `"No statistical risk summary available yet."` (`INSUFFICIENT_DATA` when 0 records) |
| Care Timeline | `ehrService.getTimeline({ limit: 6 })` | `GET /api/v1/ehr/timeline` | `TimelineEvent[]` | `PATIENT` | Skeleton / `"No timeline events recorded yet."` / 60s cache |

---

## Stage 2 Workspace 2: Doctor (`/doctor/dashboard`, `/doctor/patients`, `/doctor/worklist`)

| Widget | Service Call | Backend Endpoint | Response Shape | Role | Loading / Empty / Error / Refresh |
|---|---|---|---|---|---|
| Practice Header & Verification | `doctorService.getOwnProfile()` | `GET /api/v1/doctors/profile` | `DoctorProfile` | `DOCTOR` | 60s `staleTime`; fallback `"Practitioner Clinical Cockpit"` |
| Today's Queue Table + Confirm / Check-In Actions | `appointmentService.listDoctorAppointments()`, `updateStatus()`, `checkIn()` | `GET /api/v1/appointments/doctor`, `PATCH /api/v1/appointments/{id}`, `POST /api/v1/appointments/{id}/check-in` | `AppointmentDetail[]` | `DOCTOR` (assigned appointments only; cross-doctor `404`) | Table skeletons / `"No consultations scheduled for today's queue."` / `<ErrorState>` + `invalidateQueries` |
| Practice Volume Chart | Client aggregation over `appointmentService.listDoctorAppointments()` | `GET /api/v1/appointments/doctor` | `{ name, patients }[]` | `DOCTOR` | Honest `"No consultation history available yet"` when 0 rows; zero fake data |
| Inpatient Cohort Panel | `inpatientService.listAdmissions()` | `GET /api/v1/inpatient/admissions` | `InpatientAdmissionData[]` | `DOCTOR` | Skeleton / `"No inpatient admissions assigned"` / 60s `staleTime` |
| AI Review Inbox | `medicalAIService.pendingReviews()` | `GET /api/v1/medical-ai/reviews/pending` | `PendingMedicalReview[]` | `DOCTOR`, `SYSTEM_ADMIN` | Skeleton / `"No extracted medical documents awaiting physician sign-off."` |
| Patient Directory (`/doctor/patients`) | `patientService.list()`, `vitalsService.getLatestVitals()`, `ehrService.getTimeline()` | `GET /api/v1/patients`, `GET /api/v1/vitals/patient/{id}/latest`, `GET /api/v1/ehr/timeline` | `PatientListResponse` | `DOCTOR` (care-relationship scoped) | Table skeletons / `"No patients linked to your clinical roster yet"` / `<ErrorState onRetry>` |
| Clinical Worklist (`/doctor/worklist`) | `laboratoryService.listOrders()`, `appointmentService.listDoctorAppointments()`, `medicalAIService.pendingReviews()` | `GET /api/v1/diagnostics/orders`, `GET /api/v1/appointments/doctor`, `GET /api/v1/medical-ai/reviews/pending` | `LabOrder[]`, `AppointmentDetail[]`, `PendingMedicalReview[]` | `DOCTOR` | 30s `staleTime`; filterable table + retry |

---

## Stage 2 Workspace 3: Nurse (`/nurse/dashboard`)

| Widget | Service Call | Backend Endpoint | Response Shape | Role | Loading / Empty / Error / Refresh |
|---|---|---|---|---|---|
| Ward Bed Census | `hospitalService.list()`, `inpatientService.listWards()`, `inpatientService.listAdmissions()` | `GET /api/v1/hospitals`, `GET /api/v1/inpatient/wards`, `GET /api/v1/inpatient/admissions` | `Hospital[]`, `WardData[]`, `InpatientAdmissionData[]` | Authenticated user (`NURSE` DB login blocked until `0016`) | Loading indicator / Empty wards notice / Safe `Promise.allSettled` degradation |
| Shift Care Tasks Table | `nurseService.deriveShiftTasks(appts, labs)` | `GET /api/v1/appointments`, `GET /api/v1/diagnostics/orders` | `NursingTask[]` (derived) | `SYSTEM_ADMIN` (dev) / Authorized staff | Table skeletons / `"No pending shift intake or specimen tasks"` |
| Vitals Intake (`/nurse/vitals`) | `vitalsService.recordVitals()` | `POST /api/v1/vitals` | `VitalsResponse` | `CLINICAL_STAFF_ROLES` (`DOCTOR`, `HOSPITAL_ADMIN`, `SYSTEM_ADMIN`, `"NURSE"`) | Preserves screening evaluation & server error reporting |
| MAR / Care Notes / Handover | None (Backend Missing) | *Missing* | N/A | N/A | Marked unavailable via explicit `BoundaryNotice` |

---

## Stage 2 Workspace 4: Paramedic (`/paramedic/dashboard`)

| Widget | Service Call | Backend Endpoint | Response Shape | Role | Loading / Empty / Error / Refresh |
|---|---|---|---|---|---|
| Field Assessments Queue | `paramedicService.listFieldAssessments()` | `GET /api/v1/emergency/field-assessments` | `FieldAssessmentRecord[]` | `FIELD_CLINICIAN_ROLES` (`PARAMEDIC` blocked in DB until `0016`) | Skeleton / `"No active emergency incident"` |
| SBAR Handover Status | `paramedicService.listHandovers()` | `GET /api/v1/emergency/handovers` | `PersistedHospitalHandover[]` | `FIELD_CLINICIAN_ROLES` | Loading / `"No SBAR hospital handovers submitted yet."` |
| Active Break-Glass Grants | `emergencyService.listGrants()` | `GET /api/v1/emergency/access` | `EmergencyGrant[]` | Authenticated clinician/admin | Counts active grants (`active === true`) |
| Receiving ED Hospitals & Ambulances | `emergencyService.hospitals()`, `emergencyService.ambulances()` | `GET /api/v1/emergency/hospitals`, `GET /api/v1/emergency/ambulances` | `EmergencyHospital[]`, `AmbulanceResource[]` | Authenticated user | `"No emergency facilities found."`; GPS & Bed Capacity notices always shown |

---

## Stage 2 Workspace 5: Radiologist (`/radiology/dashboard`)

| Widget | Service Call | Backend Endpoint | Response Shape | Role | Loading / Empty / Error / Refresh |
|---|---|---|---|---|---|
| Imaging Workload KPIs & Worklist | `radiologyService.getDashboardMetrics()`, `radiologyService.listStudies()` | `GET /api/v1/imaging/studies` | `ImagingStudy[]` | `DOCTOR`, `SYSTEM_ADMIN` (`RADIOLOGIST` blocked until `0016` + `imaging.py` update) | Table skeleton / `"No imaging studies available."` / `catch` safe empty reset |
| Modality Distribution | Client aggregation over `listStudies()` | `GET /api/v1/imaging/studies` | `modalityBreakdown` map | `DOCTOR`, `SYSTEM_ADMIN` | Deterministic integer counts per modality |
| PACS / AI Screening Boundaries | `radiologyService.getPacsIntegrationStatus()` | Client/backend `imaging` capabilities | `PacsBridgeStatus` | N/A | Displays PACS unavailable + `review_study` `Role.DOCTOR` & non-autonomous AI disclosures |

---

## Stage 3 Workspace 6: Laboratory (`/laboratory/dashboard`)

| Widget | Service Call | Backend Endpoint | Response Shape | Role | Loading / Empty / Error / Refresh |
|---|---|---|---|---|---|
| Lab Workload KPIs & Breakdown | `analyticsService.laboratoryAnalytics()`, `laboratoryService.listOrders()` | `GET /api/v1/analytics/laboratory`, `GET /api/v1/diagnostics/orders` | `LaboratoryAnalytics`, `LabOrder[]` | `LAB_ADMIN`, `SYSTEM_ADMIN` | Pulse skeletons / Zero-safe counts / Safe `.catch(() => null)` analytics fallback |
| Diagnostic Orders `EnterpriseDataTable` + Workbench | `laboratoryService.listOrders()`, `updateOrderStatus()`, `enterResults()`, `downloadOrderReportPdf()`, `getOrderReportMetadata()` | `GET /api/v1/diagnostics/orders`, `PATCH .../status`, `PUT .../results`, `GET .../report`, `GET .../report/pdf` | `LabOrder[]`, `LabReportMetadata`, PDF `Blob` | `LAB_ADMIN`, `SYSTEM_ADMIN` (`LAB_ADMIN` strictly enforced in `layout.tsx`) | Table skeletons / `"No laboratory orders found"` / `<ErrorState onRetry>` + `invalidateQueries` |
| Diagnostic Test Catalogue & Facility Creator | `laboratoryService.searchLabTests()`, `laboratoryService.list()`, `laboratoryService.createLabTest()` | `GET /api/v1/laboratories/tests`, `GET /api/v1/laboratories`, `POST /api/v1/laboratories/{id}/tests` | `LabTest[]`, `Laboratory[]`, `LabTest` | `LAB_ADMIN`, `SYSTEM_ADMIN` | Search filter, inline validation, safe query invalidation |
| External LIS / PKI / Reagent Boundaries | Client capability disclosures | N/A | Static truthful `BoundaryNotice` | N/A | Discloses deferred HL7/ASTM LIS bridge, HMAC-SHA256 seal vs hardware PKI, missing reagent tables |

---

## Stage 3 Workspace 7: Pharmacy (`/pharmacy/dashboard`)

| Widget | Service Call | Backend Endpoint | Response Shape | Role | Loading / Empty / Error / Refresh |
|---|---|---|---|---|---|
| Dispensary KPIs & Stock/Expiry Alerts | `analyticsService.prescriptionAnalytics()`, `pharmacyService.listPrescriptions()`, `pharmacyService.getInventory()` | `GET /api/v1/analytics/prescriptions`, `GET /api/v1/prescriptions`, `GET /api/v1/pharmacy/{id}/inventory` | `PrescriptionAnalytics`, `Prescription[]`, `PharmacyInventory[]` | `PHARMACY_ADMIN`, `SYSTEM_ADMIN` | Skeletons / Deterministic `<= 5` units & `<= 30d` expiry calculation / Graceful fallback |
| Cryptographic Token / QR Verify | `pharmacyService.verifyToken(token)` | `POST /api/v1/pharmacy/prescriptions/verify-token` | `Prescription` | `PHARMACY_ADMIN`, `SYSTEM_ADMIN` | Loading button / Inline token error / Auto-opens verified Rx workbench |
| Prescriptions Queue `EnterpriseDataTable` + Dispense Station | `pharmacyService.listPrescriptions()`, `pharmacyService.list()`, `dispensePrescription()`, `updatePrescriptionStatus()` | `GET /api/v1/prescriptions`, `GET /api/v1/pharmacy`, `POST .../dispense`, `PATCH .../status` | `Prescription[]`, `Pharmacy[]`, `Prescription` | `PHARMACY_ADMIN`, `SYSTEM_ADMIN` | Skeleton / `"No prescriptions found"` / Retry + duplicate-dispensing lock |
| Shared Medicine Formulary & Add Drug | `pharmacyService.listMedicines()`, `pharmacyService.createMedicine()` | `GET /api/v1/pharmacy/medicines`, `POST /api/v1/pharmacy/medicines` | `Medicine[]`, `Medicine` | `PHARMACY_ADMIN`, `SYSTEM_ADMIN` | Searchable formulary table / `"No medications in formulary"` / Mutation invalidation |
| Manual Restock & POS/e-Rx Boundaries | Client backend-parity disclosures | *Missing stock mutation endpoints* | `BoundaryNotice` | N/A | Explicitly discloses read-only inventory API & deferred Surescripts/NCPDP/POS |

---

## Stage 3 Workspace 8: Hospital Admin (`/hospital/dashboard`, `/hospital/analytics`)

| Widget | Service Call | Backend Endpoint | Response Shape | Role | Loading / Empty / Error / Refresh |
|---|---|---|---|---|---|
| Facility Profile & Operational KPIs | `hospitalService.getMyHospital()`, `hospitalService.getMyStats()` | `GET /api/v1/hospitals/me`, `GET /api/v1/hospitals/me/stats` | `HospitalDetail`, `HospitalStats` | `HOSPITAL_ADMIN`, `SYSTEM_ADMIN` | Skeletons / Fallback titles / Manual refresh |
| Live Inpatient Occupancy & Admissions | `inpatientService.getOccupancy(hospitalId)`, `inpatientService.listAdmissions()` | `GET /api/v1/inpatient/occupancy`, `GET /api/v1/inpatient/admissions` | `HospitalOccupancyData`, `InpatientAdmissionData[]` | `HOSPITAL_ADMIN`, `SYSTEM_ADMIN` | Skeleton / `"UNCONFIGURED"` `0/0` when 0 wards exist; zero fake beds |
| Emergency Readiness & Diagnostics/Pharmacy Bridge | `emergencyService.summary()`, `laboratoryService.listOrders()`, `pharmacyService.listPrescriptions()` | `GET /api/v1/emergency/summary`, `GET /api/v1/diagnostics/orders`, `GET /api/v1/prescriptions` | `EmergencySummary`, `LabOrder[]`, `Prescription[]` | `HOSPITAL_ADMIN`, `SYSTEM_ADMIN` | Zero-safe counters + direct portal cross-links |
| Clinical Departments `EnterpriseDataTable` | `hospitalService.getMyDepartments()` | `GET /api/v1/hospitals/me/departments` | `HospitalDepartment[]` | `HOSPITAL_ADMIN`, `SYSTEM_ADMIN` | Searchable unit list / `"No departments configured"` |
| Hospital Analytics (`/hospital/analytics`) | `authApi("/api/v1/analytics/appointments")`, `/analytics/summary`, `/analytics/emergency`, `analyticsService.laboratoryAnalytics()`, `prescriptionAnalytics()`, `inpatientService.getOccupancy()` | `GET /api/v1/analytics/*`, `GET /api/v1/inpatient/occupancy` | Aggregate analytics DTOs | `HOSPITAL_ADMIN`, `SYSTEM_ADMIN` | Skeletons / Honest empty chart placeholder / Deterministic bars |
