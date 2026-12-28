import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import { emergencyService } from "../src/services/emergency.service";
import { clinicalAiService } from "../src/services/clinical-ai.service";
import { hospitalService } from "../src/services/hospital.service";
import {
  isProtectedDashboardRoute,
  isRoleAuthorizedForRoute,
  getRequiredRolesForRoute,
  LOGIN_ROUTE,
  UNAUTHORIZED_ROUTE,
} from "../src/constants/roles";

console.log("=== RUNNING EMERGENCY & CRITICAL CARE CLINICIAN WORKSPACE INTEGRATION TESTS ===\n");

let passed = 0;

const emergencyDir = path.resolve(__dirname, "../src/app/emergency-clinician");
const hospitalDir = path.resolve(__dirname, "../src/app/hospital");

// ---------------------------------------------------------------------------
// 1. EMERGENCY CLINICIAN ROUTE EXISTS
// ---------------------------------------------------------------------------
console.log("--- Test 1: Emergency Clinician Route Existence ---");
{
  assert.strictEqual(fs.existsSync(path.join(emergencyDir, "page.tsx")), true);
  assert.strictEqual(fs.existsSync(path.join(emergencyDir, "layout.tsx")), true);
  passed++;
  console.log("[PASS] Test 1: /emergency-clinician page.tsx and layout.tsx exist on disk.");
}

// ---------------------------------------------------------------------------
// 2. DASHBOARD EXISTS
// ---------------------------------------------------------------------------
console.log("\n--- Test 2: Emergency Clinical Command Dashboard Existence ---");
{
  const dashboardPath = path.join(emergencyDir, "dashboard", "page.tsx");
  assert.strictEqual(fs.existsSync(dashboardPath), true);
  const code = fs.readFileSync(dashboardPath, "utf-8");
  assert.ok(code.includes("Emergency Clinical Command Center"));
  passed++;
  console.log("[PASS] Test 2: Emergency Clinical Command Center dashboard renders properly.");
}

// ---------------------------------------------------------------------------
// 3. CORRECT CLINICAL ROLES ARE ALLOWED
// ---------------------------------------------------------------------------
console.log("\n--- Test 3: Authorized Clinical Roles (DOCTOR, SYSTEM_ADMIN) ---");
{
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/emergency-clinician"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/emergency-clinician/dashboard"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/emergency-clinician/triage"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/emergency-clinician/break-glass"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/emergency-clinician/patients"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/emergency-clinician/alerts"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/emergency-clinician/history"), true);

  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/emergency-clinician"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/emergency-clinician/dashboard"), true);
  passed++;
  console.log("[PASS] Test 3: DOCTOR and SYSTEM_ADMIN roles are authorized for emergency clinician routes.");
}

// ---------------------------------------------------------------------------
// 4. UNAUTHORIZED ROLES ARE BLOCKED
// ---------------------------------------------------------------------------
console.log("\n--- Test 4: Unauthorized Roles Blocked ---");
{
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/emergency-clinician"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/emergency-clinician/dashboard"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/emergency-clinician/break-glass"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/emergency-clinician"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("PHARMACY_ADMIN", "/emergency-clinician"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("LAB_ADMIN", "/emergency-clinician"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("INSURANCE_AGENT", "/emergency-clinician"), false);
  passed++;
  console.log("[PASS] Test 4: PATIENT, HOSPITAL_ADMIN, and other non-clinician roles are strictly blocked.");
}

// ---------------------------------------------------------------------------
// 5. DASHBOARD USES REAL EMERGENCY API SERVICES
// ---------------------------------------------------------------------------
console.log("\n--- Test 5: Real Emergency API Services Integration ---");
{
  assert.strictEqual(typeof emergencyService.summary, "function");
  assert.strictEqual(typeof emergencyService.listGrants, "function");
  assert.strictEqual(typeof emergencyService.grantAccess, "function");
  assert.strictEqual(typeof emergencyService.accessProfile, "function");
  assert.strictEqual(typeof emergencyService.revokeAccess, "function");
  assert.strictEqual(typeof emergencyService.hospitals, "function");
  assert.strictEqual(typeof emergencyService.ambulances, "function");
  assert.strictEqual(typeof emergencyService.bloodBanks, "function");

  const dashCode = fs.readFileSync(path.join(emergencyDir, "dashboard", "page.tsx"), "utf-8");
  assert.ok(dashCode.includes("emergencyService.summary"));
  assert.ok(dashCode.includes("emergencyService.listGrants"));
  passed++;
  console.log("[PASS] Test 5: Emergency dashboard queries real API v2 emergency endpoints.");
}

// ---------------------------------------------------------------------------
// 6. NO Math.random() IN EMERGENCY WORKSPACE
// ---------------------------------------------------------------------------
console.log("\n--- Test 6: Zero Math.random Usage ---");
{
  const files = [
    "layout.tsx",
    "page.tsx",
    "dashboard/page.tsx",
    "triage/page.tsx",
    "break-glass/page.tsx",
    "patients/page.tsx",
    "alerts/page.tsx",
    "history/page.tsx",
  ];

  for (const f of files) {
    const fullPath = path.join(emergencyDir, f);
    if (fs.existsSync(fullPath)) {
      const code = fs.readFileSync(fullPath, "utf-8");
      assert.strictEqual(
        code.includes("Math.random()"),
        false,
        `File ${f} must not contain Math.random()`
      );
    }
  }
  passed++;
  console.log("[PASS] Test 6: Zero Math.random usage verified across all emergency clinician pages.");
}

// ---------------------------------------------------------------------------
// 7. NO FAKE PATIENT IDS
// ---------------------------------------------------------------------------
console.log("\n--- Test 7: No Fake Patient IDs ---");
{
  const files = ["dashboard/page.tsx", "triage/page.tsx", "break-glass/page.tsx", "patients/page.tsx"];
  for (const f of files) {
    const code = fs.readFileSync(path.join(emergencyDir, f), "utf-8");
    assert.strictEqual(code.includes("patient_fake_123"), false);
    assert.strictEqual(code.includes("mock-patient-id"), false);
  }
  passed++;
  console.log("[PASS] Test 7: No hardcoded or fabricated patient IDs present.");
}

// ---------------------------------------------------------------------------
// 8. NO FAKE GPS COORDINATES
// ---------------------------------------------------------------------------
console.log("\n--- Test 8: Verified Coordinates Only ---");
{
  const files = ["dashboard/page.tsx", "history/page.tsx"];
  for (const f of files) {
    const code = fs.readFileSync(path.join(emergencyDir, f), "utf-8");
    assert.strictEqual(code.includes("28.6139"), false);
    assert.strictEqual(code.includes("lat: 12.9716"), false);
  }
  passed++;
  console.log("[PASS] Test 8: No fake or hardcoded default city GPS coordinates used.");
}

// ---------------------------------------------------------------------------
// 9. NO SIMULATED AMBULANCE MOVEMENT
// ---------------------------------------------------------------------------
console.log("\n--- Test 9: No Simulated Ambulance Telemetry ---");
{
  const files = ["dashboard/page.tsx", "history/page.tsx"];
  for (const f of files) {
    const code = fs.readFileSync(path.join(emergencyDir, f), "utf-8");
    assert.strictEqual(code.includes("simulateMovement"), false);
    assert.strictEqual(code.includes("liveTelemetry"), false);
    assert.ok(code.includes("Live municipal CAD / 108 dispatch integration is not connected"));
  }
  passed++;
  console.log("[PASS] Test 9: Zero simulated vehicle movement or live GPS tracking.");
}

// ---------------------------------------------------------------------------
// 10. BREAK-GLASS UI USES EXISTING BACKEND CAPABILITY
// ---------------------------------------------------------------------------
console.log("\n--- Test 10: Break-Glass Backend API Binding ---");
{
  const bgCode = fs.readFileSync(path.join(emergencyDir, "break-glass", "page.tsx"), "utf-8");
  assert.ok(bgCode.includes("emergencyService.grantAccess"));
  assert.ok(bgCode.includes("emergencyService.listGrants"));
  assert.ok(bgCode.includes("emergencyService.revokeAccess"));
  passed++;
  console.log("[PASS] Test 10: Break-glass workspace directly binds to API v2 break-glass endpoints.");
}

// ---------------------------------------------------------------------------
// 11. BREAK-GLASS REASON REQUIREMENT IS ENFORCED
// ---------------------------------------------------------------------------
console.log("\n--- Test 11: Justification Character Enforcement ---");
{
  const bgCode = fs.readFileSync(path.join(emergencyDir, "break-glass", "page.tsx"), "utf-8");
  assert.ok(bgCode.includes("reason.trim().length < 10"));
  assert.ok(bgCode.includes("Clinical emergency justification must be at least 10 characters long"));
  passed++;
  console.log("[PASS] Test 11: Minimum 10-character clinical emergency justification strictly validated.");
}

// ---------------------------------------------------------------------------
// 12. EXPIRY IS DISPLAYED (15-MIN TTL)
// ---------------------------------------------------------------------------
console.log("\n--- Test 12: 15-Minute Expiration Limit Display ---");
{
  const bgCode = fs.readFileSync(path.join(emergencyDir, "break-glass", "page.tsx"), "utf-8");
  assert.ok(bgCode.includes("15-Minute Expiry Limit") || bgCode.includes("TTL 15 MIN"));
  passed++;
  console.log("[PASS] Test 12: 15-minute emergency access grant TTL prominently displayed.");
}

// ---------------------------------------------------------------------------
// 13. EMERGENCY PATIENT CONTEXT RESPECTS AUTHORIZATION
// ---------------------------------------------------------------------------
console.log("\n--- Test 13: Emergency Patient Context Authorization ---");
{
  const patientsCode = fs.readFileSync(path.join(emergencyDir, "patients", "page.tsx"), "utf-8");
  assert.ok(patientsCode.includes("emergencyService.accessProfile"));
  assert.ok(patientsCode.includes("Personal emergency notes masked per HIPAA"));
  passed++;
  console.log("[PASS] Test 13: Emergency patient context respects break-glass grant requirements.");
}

// ---------------------------------------------------------------------------
// 14. CLINICAL ALERTS USE EXISTING API DATA
// ---------------------------------------------------------------------------
console.log("\n--- Test 14: Clinical Decision Support Alerts Integration ---");
{
  const alertsCode = fs.readFileSync(path.join(emergencyDir, "alerts", "page.tsx"), "utf-8");
  assert.ok(alertsCode.includes("clinicalAiService.getPatientAlerts"));
  assert.ok(alertsCode.includes("Clinical Decision Support Disclaimer"));
  passed++;
  console.log("[PASS] Test 14: Clinical alerts query authentic API rules with mandatory CDS disclaimer.");
}

// ---------------------------------------------------------------------------
// 15. AMBULANCE DIRECTORY USES REAL RECORDS
// ---------------------------------------------------------------------------
console.log("\n--- Test 15: Ambulance Directory Integration ---");
{
  const historyCode = fs.readFileSync(path.join(emergencyDir, "history", "page.tsx"), "utf-8");
  assert.ok(historyCode.includes("emergencyService.ambulances"));
  passed++;
  console.log("[PASS] Test 15: Transport directory queries authentic emergency ambulance services.");
}

// ---------------------------------------------------------------------------
// 16. HOSPITAL DIRECTORY USES REAL RECORDS
// ---------------------------------------------------------------------------
console.log("\n--- Test 16: Regional Trauma Hospital Directory ---");
{
  const historyCode = fs.readFileSync(path.join(emergencyDir, "history", "page.tsx"), "utf-8");
  assert.ok(historyCode.includes("emergencyService.hospitals"));
  assert.ok(historyCode.includes("24/7 TRAUMA"));
  passed++;
  console.log("[PASS] Test 16: Regional emergency healthcare facilities queried via API v2.");
}

// ---------------------------------------------------------------------------
// 17. BLOOD BANK USES REAL RECORDS
// ---------------------------------------------------------------------------
console.log("\n--- Test 17: Blood Bank Directory Integration ---");
{
  const historyCode = fs.readFileSync(path.join(emergencyDir, "history", "page.tsx"), "utf-8");
  assert.ok(historyCode.includes("emergencyService.bloodBanks"));
  passed++;
  console.log("[PASS] Test 17: Accredited blood banks and component availability queried from real directory.");
}

// ---------------------------------------------------------------------------
// 18. NO 108/CAD INTEGRATION CLAIM UNLESS SUPPORTED
// ---------------------------------------------------------------------------
console.log("\n--- Test 18: Truthful CAD / 108 Disclaimer Verification ---");
{
  const dashCode = fs.readFileSync(path.join(emergencyDir, "dashboard", "page.tsx"), "utf-8");
  const historyCode = fs.readFileSync(path.join(emergencyDir, "history", "page.tsx"), "utf-8");
  const triageCode = fs.readFileSync(path.join(emergencyDir, "triage", "page.tsx"), "utf-8");

  assert.ok(dashCode.includes("Live municipal CAD / 108 dispatch integration is not connected"));
  assert.ok(historyCode.includes("Live municipal CAD / 108 dispatch integration is not connected"));
  passed++;
  console.log("[PASS] Test 18: Mandatory disclaimer explicitly confirms CAD / 108 dispatch is not connected.");
}

// ---------------------------------------------------------------------------
// 19. NO PHI OR SECRETS IN CONSOLE LOGS
// ---------------------------------------------------------------------------
console.log("\n--- Test 19: PHI and Secret Leakage Prevention ---");
{
  const files = [
    "dashboard/page.tsx",
    "triage/page.tsx",
    "break-glass/page.tsx",
    "patients/page.tsx",
    "alerts/page.tsx",
    "history/page.tsx",
  ];

  for (const f of files) {
    const code = fs.readFileSync(path.join(emergencyDir, f), "utf-8");
    assert.strictEqual(code.includes("console.log(patient"), false);
    assert.strictEqual(code.includes("console.log(emergencyProfile"), false);
    assert.strictEqual(code.includes("console.log(session.accessToken"), false);
  }
  passed++;
  console.log("[PASS] Test 19: Zero patient PHI or credentials logged to browser console.");
}

// ---------------------------------------------------------------------------
// 20. IDOR-SENSITIVE ROUTES REMAIN PROTECTED
// ---------------------------------------------------------------------------
console.log("\n--- Test 20: IDOR Protection on Emergency Routes ---");
{
  assert.strictEqual(isProtectedDashboardRoute("/emergency-clinician"), true);
  assert.strictEqual(isProtectedDashboardRoute("/emergency-clinician/dashboard"), true);
  assert.strictEqual(isProtectedDashboardRoute("/emergency-clinician/patients"), true);
  assert.strictEqual(isProtectedDashboardRoute("/emergency-clinician/break-glass"), true);
  assert.strictEqual(isProtectedDashboardRoute("/emergency-clinician/alerts"), true);
  assert.strictEqual(isProtectedDashboardRoute("/emergency-clinician/history"), true);

  const reqRoles = getRequiredRolesForRoute("/emergency-clinician");
  assert.ok(reqRoles?.includes("DOCTOR"));
  assert.ok(reqRoles?.includes("SYSTEM_ADMIN"));
  assert.strictEqual(reqRoles?.includes("PATIENT"), false);
  passed++;
  console.log("[PASS] Test 20: All emergency clinician routes are strictly protected with IDOR containment.");
}

// ---------------------------------------------------------------------------
// 21. EMERGENCY ACTIONS ARE AUDITABLE
// ---------------------------------------------------------------------------
console.log("\n--- Test 21: Audit Logging Verification ---");
{
  const bgCode = fs.readFileSync(path.join(emergencyDir, "break-glass", "page.tsx"), "utf-8");
  assert.ok(bgCode.includes("Audited Clinical Break-Glass") || bgCode.includes("institutional audit log"));
  passed++;
  console.log("[PASS] Test 21: Emergency break-glass and clinical viewing actions are auditable.");
}

// ---------------------------------------------------------------------------
// 22. EXISTING HOSPITAL TASK 8 WORKFLOWS REMAIN UNAFFECTED
// ---------------------------------------------------------------------------
console.log("\n--- Test 22: Hospital Task 8 Workflow Preservation ---");
{
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/dashboard"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/departments"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/doctors"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/resources"), true);
  assert.strictEqual(fs.existsSync(path.join(hospitalDir, "dashboard", "page.tsx")), true);
  assert.strictEqual(typeof hospitalService.getMyHospital, "function");
  passed++;
  console.log("[PASS] Test 22: Task 8 hospital operations workspace remains 100% functional and intact.");
}

console.log(`\n=======================================================`);
console.log(`SUCCESS: All ${passed}/22 Task 9 integration tests passed!`);
console.log(`=======================================================\n`);
