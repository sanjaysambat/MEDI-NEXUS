# MediNexus AI — Phase 3 Stage 5 Remaining Blockers & Priority Triage
**PostgreSQL Revision Verified:** `0011_reference_catalogs_and_provenance` (`ALEMBIC_EXIT=0`)  
**Regression Baseline:** `873/873` backend pytest passed (`EXIT=0`) · `31/34` frontend suites passed (`3` legacy test drifts) · `tsc`/`lint`/`build` exited `0`

---

## 1. Production Blockers (Must Resolve Before Production Cutover)

1. **Unapplied Staged Alembic Migrations on Target PostgreSQL (`0012`–`0015`):**
   - Local PostgreSQL remains at `0011_reference_catalogs_and_provenance`, leaving `0012_inpatient_wards_beds_and_admissions.py`, `0013_dedicated_patient_vitals_time_series.py`, `0014_hospital_calendar_exceptions.py`, and `0015_paramedic_field_triage_and_handovers.py` unexecuted.
   - **Impact:** Live API requests for Inpatient wards/beds/admissions, dedicated time-series Vitals, Hospital closure exceptions, and Paramedic field assessments/handovers fail or degrade to empty/unconfigured against live PG until applied.
2. **Missing Database Roles & Migration `0016` Approval (`NURSE`, `PARAMEDIC`, `RADIOLOGIST`, `HR_ADMIN`, `QUALITY_ADMIN`):**
   - These 5 roles are excluded from `Role` in `user.py` and intentionally fail closed when `NODE_ENV=production` (`allowDemo: false`).
   - **Impact:** Specialist/org staff cannot log in with dedicated credentials unless mapped to `SYSTEM_ADMIN` / `DOCTOR`, pending formal approval and execution of migration `0016` (see proposal in [phase_3_stage5_security_and_rbac_report.md](file:///C:/Users/sanju/.gemini/antigravity/brain/56fe7cd5-d4bf-43d7-a380-722bc2ff9a1f/phase_3_stage5_security_and_rbac_report.md)).
3. **Production Cryptographic & Vault Environment Provisioning:**
   - Default development placeholders in `config.py` / `session-cookie.ts` (`JWT_SECRET`, `JWT_REFRESH_SECRET`, `AUTH_SESSION_SECRET`, `MEDICAL_DOCUMENT_ENCRYPTION_KEY`) MUST be injected from a secure secrets manager (`AUTH_SESSION_SECRET` is enforced as fatal if missing in `production` mode).

---

## 2. High Priority (Functional Completeness & Stage 5 QA Completion)

1. **Stage 5 Live Browser QA Pending for Workspaces 1–5 (`Patient`, `Doctor`, `Nurse`, `Paramedic`, `Radiologist`):**
   - Workspaces 6–14 passed live Chromium QA across all 4 breakpoints in Stages 3.1 & 4; Stage 5 browser re-check across Workspaces 1–5 (including the Stage 5 `"Latest Vitals Observation"` card restored in [doctor/dashboard/page.tsx](file:///C:/Users/sanju/Documents/medinexus-ai(2)/medinexus-ai(1)/medinexus-ai/medinexus-ai/frontend/src/app/doctor/dashboard/page.tsx)) was blocked by `"flash"` quota (`RESOURCE_EXHAUSTED 429`). Must run live Chromium verification once quota resets or with explicit approval of an alternate model.
2. **Missing Backend Persistence for Operational Sub-Modules (`Backend Missing`):**
   - **HR & Employee HRMS:** Recruitment, Onboarding, Attendance, Shift Scheduling, Leave balances/approvals, Payroll, and Nurse directory table.
   - **Clinical Quality:** Persisted clinical audit programs, safety incident reports, CAPA workflows, infection surveillance tables.
   - **Super Admin IAM CRUD:** No `/api/v1/admin/users` create/edit/role-assignment/suspend endpoints.
   - **Pharmacy & Nursing:** Manual inventory restock/batch adjustment endpoints in `pharmacy.py`; inpatient MAR & nursing shift handover tables.
3. **Radiology & Nursing Backend Permission Gaps (Post-`0016`):**
   - `imaging.py` (`review_imaging_study`) strictly requires `Role.DOCTOR` / `SYSTEM_ADMIN` (blocking `RADIOLOGIST` sign-off even after `0016` until updated).
   - `inpatient.py` excludes `NURSE` from ward/bed/admission operations.

---

## 3. Medium Priority (Test Drift & Runtime Availability)

1. **Three Pre-Existing Legacy Frontend Test Baseline Failures (Unchanged per Rules):**
   - `tests/nurse-clinical-staff-workspace-integration.test.ts` (Test 7, line 329): still asserts pre-Task-21 in-memory string `"DOCTOR or SYSTEM_ADMIN role"` & `"shift memory"` even though `nurseService.recordVitalsSafe` now uses `POST /api/v1/vitals` (`Tests 1–6` pass).
   - `tests/patient-secondary-modules-integration.test.ts` (Test 10, line 107): still asserts removed legacy modal text `"Formal laboratory PDF report generation is finalized directly by..."`, superseded by real sealed PDF downloads in Task 23 (`Tests 1–9` pass).
   - `tests/cross-workspace-system-validation.test.ts` (Test 25, line 589): checks superseded filename `ai-copilot-routing-and-client.test.ts`, replaced by `ai-assistant-ollama-rag.test.ts` in Task 26 (`Tests 1–24` pass).
   - **Action:** Recommend scheduled test-maintenance cleanup in a dedicated test-alignment pass (explicitly left untouched in Stage 5 per rule).
2. **Local Ollama Runtime Currently Offline (`127.0.0.1:11434`):**
   - Probed during Stage 5 (`OLLAMA_UP=false`). AI Assistant degrades safely (`ollama_unavailable`) without synthetic answers, but requires running `ollama serve` with `llama3.2:3b` and `nomic-embed-text:latest` pulled on the host for live local RAG chat.
3. **Inpatient `datetime.utcnow()` & Starlette `HTTP_422` Deprecation Warnings:**
   - 8 benign deprecation warnings observed during full `pytest` run (`inpatient.py:61`, `diagnostics.py:354`, `imaging.py:266`, `medical_ai.py:159`).

---

## 4. Low Priority

1. **Duplicate Patient Alias Routes:** `/patient/medical-ai` and `/patient/xray-analysis` remain route aliases alongside `/patient/medical-records` / `/patient/assistant`; can be consolidated optionally without breaking links.
2. **Government `GOVERNMENT_OFFICER` Standalone Role:** Overloaded cleanly onto `SYSTEM_ADMIN` today; split only if non-platform-admin ministry officers require isolated portal access.

---

## 5. Deferred External Integrations (Truthfully Isolated & Disclosed)

- **PACS / DICOMweb (`WADO-RS`, Orthanc)** & Pixel MPR rendering (`/radiology/*`)
- **Automated OCR & X-Ray ML Screening Inference** (`MEDICAL_IMAGING_PROVIDER = "disabled"`)
- **HL7 / ASTM Laboratory Bench Analyzer Bridges** & Hardware X.509 PKI Signing (`/laboratory/*`)
- **External e-Prescribing (Surescripts / NCPDP)** & Pharmacy POS Billing (`/pharmacy/*`)
- **Live 108 Ambulance CAD / GPS AVL Telemetry** & Hospital ERP Billing (`/paramedic/*`, `/hospital/*`)
- **External TPA Payment Clearinghouse Settlement** & Automated AI Fraud/Risk Scoring (`/insurance/*`)
- **Aadhaar / PM-JAY / DigiLocker APIs** & Live Epidemiological Outbreak Feeds (`/government/*`)
- **Production ABDM Gateway Credentials**, Live TURN Coturn Provisioning (`WEBRTC_TURN_VERIFIED=false` default), & External Prometheus/OpenTelemetry Collectors (`/admin/*`)
- **Continuous Wearable Telemetry Streams** (`DigitalTwinService` device stream notice)
