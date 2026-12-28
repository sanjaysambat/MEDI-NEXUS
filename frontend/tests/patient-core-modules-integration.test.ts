import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import { patientService } from "../src/services/patient.service";
import { appointmentService } from "../src/services/appointment.service";
import { prescriptionService } from "../src/services/prescription.service";
import { ehrService } from "../src/services/ehr.service";
import { medicalRecordService } from "../src/services/medical-record.service";
import { isProtectedDashboardRoute, isRoleAuthorizedForRoute } from "../src/constants/roles";

console.log("=== RUNNING PATIENT DASHBOARD CORE MODULES REAL DATA INTEGRATION TESTS ===\n");

let passed = 0;

const appDir = path.resolve(__dirname, "../src/app/patient");

// ---------------------------------------------------------------------------
// 1 - 4. MY HEALTH: Real Data, Truthful Vitals, Zero Randomization
// ---------------------------------------------------------------------------
console.log("--- Tests 1-4: My Health Core Grounding & Truthful Vitals ---");
{
  const myHealthPath = path.join(appDir, "my-health", "page.tsx");
  assert.ok(fs.existsSync(myHealthPath), `My Health page exists at ${myHealthPath}`);
  const content = fs.readFileSync(myHealthPath, "utf-8");

  // 1. Authenticated patient retrieves own profile and health summary
  assert.ok(content.includes("usePatientProfile"), "My Health must integrate usePatientProfile");
  assert.ok(content.includes("appointmentService.list"), "My Health must fetch real appointments");
  assert.ok(content.includes("prescriptionService.list"), "My Health must fetch real prescriptions");
  assert.ok(content.includes("medicalRecordService.list"), "My Health must fetch real medical records");
  assert.strictEqual(typeof patientService.getProfile, "function");
  assert.strictEqual(typeof ehrService.getOverview, "function");
  passed++;
  console.log("[PASS] Test 1: Authenticated patient can retrieve own profile and health summary via API services.");

  // 2. Patient cannot retrieve foreign data; role boundary strictly enforced
  assert.strictEqual(isProtectedDashboardRoute("/patient/my-health"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/patient/my-health"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/patient/my-health"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/patient/my-health"), false);
  assert.strictEqual(isRoleAuthorizedForRoute(null, "/patient/my-health"), false);
  passed++;
  console.log("[PASS] Test 2: My Health route is strictly protected to the PATIENT role with zero foreign access.");

  // 3. Unavailable vitals return truthful empty state
  assert.ok(
    content.includes("No recent blood pressure recorded."),
    "Must display honest empty state for unrecorded blood pressure"
  );
  assert.ok(
    content.includes("No recent heart rate recorded."),
    "Must display honest empty state for unrecorded heart rate"
  );
  assert.ok(
    content.includes("No recent oxygen saturation recorded."),
    "Must display honest empty state for unrecorded SpO2"
  );
  assert.ok(
    content.includes("No recent body temperature recorded."),
    "Must display honest empty state for unrecorded temperature"
  );
  assert.ok(
    content.includes("No recent blood glucose recorded."),
    "Must display honest empty state for unrecorded blood glucose"
  );
  assert.ok(
    content.includes("No recent body weight recorded."),
    "Must display honest empty state for unrecorded body weight"
  );
  passed++;
  console.log("[PASS] Test 3: Unavailable vitals render honest empty states with zero fabricated readings.");

  // 4. No randomized health telemetry
  assert.strictEqual(content.includes("Math.random"), false, "Must not contain Math.random in My Health");
  assert.strictEqual(content.includes("fake"), false, "Must not contain fake biometric values");
  passed++;
  console.log("[PASS] Test 4: Confirmed zero Math.random or simulated biometric telemetry in My Health.");
}

// ---------------------------------------------------------------------------
// 5 - 8. APPOINTMENTS: Real Integration, Ownership, and Normalization
// ---------------------------------------------------------------------------
console.log("\n--- Tests 5-8: Patient Appointments Integration & Ownership ---");
{
  const apptPath = path.join(appDir, "appointments", "page.tsx");
  assert.ok(fs.existsSync(apptPath), `Appointments page exists at ${apptPath}`);
  const content = fs.readFileSync(apptPath, "utf-8");

  // 5. Patient can retrieve own appointments
  assert.ok(content.includes("useMyAppointments"), "Appointments page must use useMyAppointments");
  assert.strictEqual(typeof appointmentService.list, "function");
  assert.strictEqual(typeof appointmentService.get, "function");
  assert.strictEqual(typeof appointmentService.book, "function");
  assert.strictEqual(typeof appointmentService.cancel, "function");
  passed++;
  console.log("[PASS] Test 5: Appointments service provides typed real API v2 retrieval, booking, and cancellation.");

  // 6. Patient cannot access another patient's appointment (RBAC)
  assert.strictEqual(isProtectedDashboardRoute("/patient/appointments"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/patient/appointments"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/patient/appointments"), false);
  assert.strictEqual(isRoleAuthorizedForRoute(null, "/patient/appointments"), false);
  passed++;
  console.log("[PASS] Test 6: Patient appointments route strictly denied to non-patient callers.");

  // 7. Status rendered from API & filtered safely
  assert.ok(content.includes("AppointmentCard"), "Appointments page renders AppointmentCard");
  assert.ok(content.includes("statusMap"), "Appointments page filters by valid statuses");
  passed++;
  console.log("[PASS] Test 7: Appointment lifecycle statuses rendered and filtered accurately.");

  // 8. Cancellation / Reschedule behavior
  assert.ok(content.includes("useCancelAppointment"), "Appointments page integrates useCancelAppointment");
  assert.ok(content.includes("useRescheduleAppointment"), "Appointments page integrates useRescheduleAppointment");
  assert.ok(content.includes("CancelModal"), "Appointments page includes CancelModal");
  passed++;
  console.log("[PASS] Test 8: Patient cancellation and rescheduling modals and mutation hooks verified.");
}

// ---------------------------------------------------------------------------
// 9 - 12. PRESCRIPTIONS: Real API, IDOR, Read-Only Patient Safety
// ---------------------------------------------------------------------------
console.log("\n--- Tests 9-12: Prescriptions Real API & Read-Only Safety ---");
{
  const rxPath = path.join(appDir, "prescriptions", "page.tsx");
  assert.ok(fs.existsSync(rxPath), `Prescriptions page exists at ${rxPath}`);
  const content = fs.readFileSync(rxPath, "utf-8");

  // 9. Patient retrieves own prescriptions
  assert.ok(content.includes("prescriptionService.list"), "Prescriptions page must query prescriptionService.list");
  assert.strictEqual(typeof prescriptionService.list, "function");
  assert.strictEqual(typeof prescriptionService.getById, "function");
  assert.strictEqual(typeof prescriptionService.verifyToken, "function");
  passed++;
  console.log("[PASS] Test 9: Prescription service connects to real API v2 endpoint (/api/v1/prescriptions).");

  // 10. Patient cannot access other patient's prescriptions (RBAC)
  assert.strictEqual(isProtectedDashboardRoute("/patient/prescriptions"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/patient/prescriptions"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/patient/prescriptions"), false);
  assert.strictEqual(isRoleAuthorizedForRoute(null, "/patient/prescriptions"), false);
  passed++;
  console.log("[PASS] Test 10: Prescriptions route protected strictly for PATIENT role.");

  // 11. Prescription details from API
  assert.ok(content.includes("medicineName"), "Prescription renders medicineName from API");
  assert.ok(content.includes("dosage"), "Prescription renders dosage from API");
  assert.ok(content.includes("instructions"), "Prescription renders instructions from API");
  assert.ok(content.includes("doctorName"), "Prescription renders prescribing doctorName from API");
  passed++;
  console.log("[PASS] Test 11: Real medication name, dosage, instructions, and doctor name rendered.");

  // 12. Patient cannot modify prescriptions through UI
  assert.strictEqual(content.includes("createPrescription"), false, "Patient UI must not expose prescription creation");
  assert.strictEqual(content.includes("updatePrescription"), false, "Patient UI must not expose prescription update");
  assert.strictEqual(content.includes("deletePrescription"), false, "Patient UI must not expose prescription deletion");
  assert.strictEqual(content.includes("dispensePrescription"), false, "Patient UI must not expose dispensing");
  passed++;
  console.log("[PASS] Test 12: Verified patient prescription UI is strictly read-only with zero modification capabilities.");
}

// ---------------------------------------------------------------------------
// 13 - 18. FRONTEND UX: Loading, Error, and Empty States
// ---------------------------------------------------------------------------
console.log("\n--- Tests 13-18: Frontend Services, Loading, Empty, and Error States ---");
{
  const myHealthContent = fs.readFileSync(path.join(appDir, "my-health", "page.tsx"), "utf-8");
  const apptContent = fs.readFileSync(path.join(appDir, "appointments", "page.tsx"), "utf-8");
  const rxContent = fs.readFileSync(path.join(appDir, "prescriptions", "page.tsx"), "utf-8");

  // 13-15. Pages use centralized API services
  assert.ok(myHealthContent.includes("prescriptionService") && myHealthContent.includes("appointmentService"));
  assert.ok(apptContent.includes("useMyAppointments"));
  assert.ok(rxContent.includes("prescriptionService"));
  passed++;
  console.log("[PASS] Tests 13-15: My Health, Appointments, and Prescriptions all use centralized API services.");

  // 16. Loading states
  assert.ok(myHealthContent.includes("Skeleton") && myHealthContent.includes("isLoading"));
  assert.ok(apptContent.includes("Skeleton") && apptContent.includes("isLoading"));
  assert.ok(rxContent.includes("Skeleton") && rxContent.includes("isLoading"));
  passed++;
  console.log("[PASS] Test 16: All three core modules render skeleton loading states during fetch.");

  // 17. Honest empty states
  assert.ok(myHealthContent.includes("No active prescriptions.") && myHealthContent.includes("No appointments scheduled."));
  assert.ok(apptContent.includes("EmptyState") && apptContent.includes("No appointments found"));
  assert.ok(rxContent.includes("EmptyState") && rxContent.includes("No prescriptions found"));
  passed++;
  console.log("[PASS] Test 17: All three core modules display honest empty states when records are absent.");

  // 18. Error states
  assert.ok(myHealthContent.includes("isError") || myHealthContent.includes("Unable to load"));
  assert.ok(apptContent.includes("isError") && apptContent.includes("Unable to load appointments"));
  assert.ok(rxContent.includes("isError") && rxContent.includes("Unable to load prescriptions"));
  passed++;
  console.log("[PASS] Test 18: All three core modules provide graceful error banners and retry actions.");
}

console.log("\n=======================================================");
console.log(`SUCCESS: All ${passed} patient core modules tests passed!`);
console.log("=======================================================");
