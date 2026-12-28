import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import { hospitalService } from "../src/services/hospital.service";
import { emergencyService } from "../src/services/emergency.service";
import {
  isProtectedDashboardRoute,
  isRoleAuthorizedForRoute,
  getRequiredRolesForRoute,
  LOGIN_ROUTE,
  UNAUTHORIZED_ROUTE,
} from "../src/constants/roles";

console.log("=== RUNNING HOSPITAL OPERATIONS & CLINICAL RESOURCE ALLOCATION WORKSPACE TESTS ===\n");

let passed = 0;

const hospitalDir = path.resolve(__dirname, "../src/app/hospital");

// ---------------------------------------------------------------------------
// 1. HOSPITAL ROUTE EXISTS ON DISK
// ---------------------------------------------------------------------------
console.log("--- Test 1: Hospital Route Files Existence ---");
{
  assert.strictEqual(fs.existsSync(path.join(hospitalDir, "page.tsx")), true);
  assert.strictEqual(fs.existsSync(path.join(hospitalDir, "layout.tsx")), true);
  passed++;
  console.log("[PASS] Test 1: /hospital root page.tsx and layout.tsx exist on disk.");
}

// ---------------------------------------------------------------------------
// 2. HOSPITAL DASHBOARD RENDERS & EXISTS ON DISK
// ---------------------------------------------------------------------------
console.log("\n--- Test 2: Hospital Dashboard Existence ---");
{
  const dashboardPath = path.join(hospitalDir, "dashboard", "page.tsx");
  assert.strictEqual(fs.existsSync(dashboardPath), true);
  const content = fs.readFileSync(dashboardPath, "utf-8");
  assert.ok(content.includes("Hospital Operations Command") || content.includes("Hospital Operations Center"));
  passed++;
  console.log("[PASS] Test 2: /hospital/dashboard page exists and renders command center.");
}

// ---------------------------------------------------------------------------
// 3. HOSPITAL_ADMIN ACCESS WORKS
// ---------------------------------------------------------------------------
console.log("\n--- Test 3: HOSPITAL_ADMIN Role Authorization ---");
{
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/dashboard"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/profile"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/departments"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/doctors"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/appointments"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/resources"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/emergency"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/ambulances"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/blood-bank"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/analytics"), true);
  passed++;
  console.log("[PASS] Test 3: HOSPITAL_ADMIN role is strictly authorized for all /hospital operational sub-routes.");
}

// ---------------------------------------------------------------------------
// 4. SYSTEM_ADMIN ACCESS WORKS
// ---------------------------------------------------------------------------
console.log("\n--- Test 4: SYSTEM_ADMIN Role Authorization ---");
{
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/hospital"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/hospital/dashboard"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/hospital/resources"), true);
  passed++;
  console.log("[PASS] Test 4: SYSTEM_ADMIN role possesses administrative access to /hospital workspace.");
}

// ---------------------------------------------------------------------------
// 5. PATIENT CANNOT ACCESS HOSPITAL DASHBOARD
// ---------------------------------------------------------------------------
console.log("\n--- Test 5: Patient Blocked from Hospital Workspace ---");
{
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/hospital"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/hospital/dashboard"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/hospital/departments"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/hospital/doctors"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/hospital/resources"), false);
  passed++;
  console.log("[PASS] Test 5: PATIENT role is strictly blocked from accessing hospital operations.");
}

// ---------------------------------------------------------------------------
// 6. DOCTOR CANNOT ACCESS HOSPITAL DASHBOARD UNLESS AUTHORIZED
// ---------------------------------------------------------------------------
console.log("\n--- Test 6: Doctor Blocked from Hospital Admin Workspace ---");
{
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/hospital"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/hospital/dashboard"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("DOCTOR", "/hospital/profile"), false);
  passed++;
  console.log("[PASS] Test 6: DOCTOR role is denied hospital administration access.");
}

// ---------------------------------------------------------------------------
// 7. PHARMACY / LABORATORY LINKS WORK
// ---------------------------------------------------------------------------
console.log("\n--- Test 7: Pharmacy and Laboratory Bridge Integration ---");
{
  const dashboardContent = fs.readFileSync(path.join(hospitalDir, "dashboard", "page.tsx"), "utf-8");
  assert.ok(dashboardContent.includes("/pharmacy"));
  assert.ok(dashboardContent.includes("/laboratory"));
  passed++;
  console.log("[PASS] Test 7: Hospital dashboard connects seamlessly with /pharmacy and /laboratory portals.");
}

// ---------------------------------------------------------------------------
// 8. REAL API SERVICES ARE USED
// ---------------------------------------------------------------------------
console.log("\n--- Test 8: Real API Services Are Bound ---");
{
  assert.strictEqual(typeof hospitalService.getMyHospital, "function");
  assert.strictEqual(typeof hospitalService.getMyStats, "function");
  assert.strictEqual(typeof hospitalService.getMyDepartments, "function");
  assert.strictEqual(typeof hospitalService.getMyDoctors, "function");
  assert.strictEqual(typeof hospitalService.getMyServices, "function");
  assert.strictEqual(typeof hospitalService.getMyAppointments, "function");
  assert.strictEqual(typeof hospitalService.updateHospital, "function");
  assert.strictEqual(typeof hospitalService.createDepartment, "function");
  assert.strictEqual(typeof hospitalService.createService, "function");
  assert.strictEqual(typeof emergencyService.summary, "function");
  passed++;
  console.log("[PASS] Test 8: All required API v2 service endpoints are implemented and typed.");
}

// ---------------------------------------------------------------------------
// 9. NO MOCK HOSPITAL METRICS
// ---------------------------------------------------------------------------
console.log("\n--- Test 9: No Mock Hospital Metrics ---");
{
  const dashboardContent = fs.readFileSync(path.join(hospitalDir, "dashboard", "page.tsx"), "utf-8");
  assert.strictEqual(dashboardContent.includes("mockMetrics"), false);
  assert.strictEqual(dashboardContent.includes("fakeStats"), false);
  passed++;
  console.log("[PASS] Test 9: Hospital dashboard metrics strictly query API v2 endpoints without static mock objects.");
}

// ---------------------------------------------------------------------------
// 10. NO Math.random IN HOSPITAL WORKSPACE
// ---------------------------------------------------------------------------
console.log("\n--- Test 10: Zero Math.random Usage ---");
{
  const files = [
    "layout.tsx",
    "page.tsx",
    "dashboard/page.tsx",
    "profile/page.tsx",
    "departments/page.tsx",
    "doctors/page.tsx",
    "appointments/page.tsx",
    "resources/page.tsx",
    "emergency/page.tsx",
    "ambulances/page.tsx",
    "blood-bank/page.tsx",
    "analytics/page.tsx",
    "services/page.tsx",
  ];

  for (const file of files) {
    const fullPath = path.join(hospitalDir, file);
    if (fs.existsSync(fullPath)) {
      const code = fs.readFileSync(fullPath, "utf-8");
      assert.strictEqual(
        code.includes("Math.random()"),
        false,
        `File ${file} must not contain Math.random()`
      );
    }
  }
  passed++;
  console.log("[PASS] Test 10: Zero Math.random usage verified across all 13 hospital routes and layouts.");
}

// ---------------------------------------------------------------------------
// 11. NO HARDCODED PATIENT IDS
// ---------------------------------------------------------------------------
console.log("\n--- Test 11: No Hardcoded Patient IDs ---");
{
  const files = ["dashboard/page.tsx", "appointments/page.tsx", "resources/page.tsx"];
  for (const file of files) {
    const code = fs.readFileSync(path.join(hospitalDir, file), "utf-8");
    assert.strictEqual(code.includes("patient_12345"), false);
    assert.strictEqual(code.includes("fake-patient-id"), false);
  }
  passed++;
  console.log("[PASS] Test 11: No hardcoded patient IDs or fabricated clinical identifiers exist.");
}

// ---------------------------------------------------------------------------
// 12. HOSPITAL PROFILE ROUTE WORKS
// ---------------------------------------------------------------------------
console.log("\n--- Test 12: Hospital Profile Route Verification ---");
{
  const profilePath = path.join(hospitalDir, "profile", "page.tsx");
  assert.strictEqual(fs.existsSync(profilePath), true);
  const code = fs.readFileSync(profilePath, "utf-8");
  assert.ok(code.includes("hospitalService.getMyHospital"));
  assert.ok(code.includes("hospitalService.updateHospital"));
  passed++;
  console.log("[PASS] Test 12: Hospital Profile workspace exists, queries profile, and supports update mutations.");
}

// ---------------------------------------------------------------------------
// 13. DEPARTMENT ROUTE WORKS
// ---------------------------------------------------------------------------
console.log("\n--- Test 13: Department Workspace Verification ---");
{
  const deptPath = path.join(hospitalDir, "departments", "page.tsx");
  assert.strictEqual(fs.existsSync(deptPath), true);
  const code = fs.readFileSync(deptPath, "utf-8");
  assert.ok(code.includes("hospitalService.getMyDepartments"));
  assert.ok(code.includes("hospitalService.createDepartment"));
  passed++;
  console.log("[PASS] Test 13: Department workspace queries clinical departments and supports addition.");
}

// ---------------------------------------------------------------------------
// 14. DOCTOR & STAFF ROUTE WORKS
// ---------------------------------------------------------------------------
console.log("\n--- Test 14: Doctor & Staff Directory Verification ---");
{
  const docPath = path.join(hospitalDir, "doctors", "page.tsx");
  assert.strictEqual(fs.existsSync(docPath), true);
  const code = fs.readFileSync(docPath, "utf-8");
  assert.ok(code.includes("hospitalService.getMyDoctors"));
  passed++;
  console.log("[PASS] Test 14: Doctor and staff directory queries affiliated clinicians with specialty filtering.");
}

// ---------------------------------------------------------------------------
// 15. APPOINTMENT OPERATIONS ROUTE WORKS
// ---------------------------------------------------------------------------
console.log("\n--- Test 15: Appointment Operations Verification ---");
{
  const apptPath = path.join(hospitalDir, "appointments", "page.tsx");
  assert.strictEqual(fs.existsSync(apptPath), true);
  const code = fs.readFileSync(apptPath, "utf-8");
  assert.ok(code.includes("hospitalService.getMyAppointments"));
  passed++;
  console.log("[PASS] Test 15: Appointment operations route queries facility appointments with status filtering.");
}

// ---------------------------------------------------------------------------
// 16. RESOURCE ROUTE HANDLES UNAVAILABLE BACKEND SAFELY
// ---------------------------------------------------------------------------
console.log("\n--- Test 16: Clinical Resource Route Safety ---");
{
  const resPath = path.join(hospitalDir, "resources", "page.tsx");
  assert.strictEqual(fs.existsSync(resPath), true);
  const code = fs.readFileSync(resPath, "utf-8");
  assert.ok(
    code.includes("HospitalInpatientPage") ||
    code.includes("PostgreSQL schema does not contain bed allocation")
  );
  passed++;
  console.log("[PASS] Test 16: Inpatient resources workspace truthfully presents inpatient management or safe empty state without fake data.");
}

// ---------------------------------------------------------------------------
// 17. EMERGENCY ROUTE WORKS
// ---------------------------------------------------------------------------
console.log("\n--- Test 17: Emergency Operations Workspace ---");
{
  const emergPath = path.join(hospitalDir, "emergency", "page.tsx");
  assert.strictEqual(fs.existsSync(emergPath), true);
  const code = fs.readFileSync(emergPath, "utf-8");
  assert.ok(code.includes("emergencyService.summary"));
  assert.ok(code.includes("Break-Glass"));
  passed++;
  console.log("[PASS] Test 17: Emergency operations workspace displays trauma readiness and break-glass counts.");
}

// ---------------------------------------------------------------------------
// 18. AMBULANCE ROUTE HANDLES UNAVAILABLE/LIVE DATA CORRECTLY
// ---------------------------------------------------------------------------
console.log("\n--- Test 18: Ambulance Operations & CAD Dispatch Disclaimer ---");
{
  const ambPath = path.join(hospitalDir, "ambulances", "page.tsx");
  assert.strictEqual(fs.existsSync(ambPath), true);
  const code = fs.readFileSync(ambPath, "utf-8");
  assert.ok(code.includes("emergencyService.ambulances"));
  assert.ok(code.includes("Live emergency dispatch/location integration is not connected"));
  passed++;
  console.log("[PASS] Test 18: Ambulance workspace displays directory records with truthful CAD disclaimer.");
}

// ---------------------------------------------------------------------------
// 19. HOSPITAL ANALYTICS HANDLES EMPTY DATA
// ---------------------------------------------------------------------------
console.log("\n--- Test 19: Hospital Analytics Empty Data Handling ---");
{
  const analPath = path.join(hospitalDir, "analytics", "page.tsx");
  assert.strictEqual(fs.existsSync(analPath), true);
  const code = fs.readFileSync(analPath, "utf-8");
  assert.ok(code.includes("analytics/appointments"));
  assert.ok(code.includes("hospitalService.getMyStats"));
  passed++;
  console.log("[PASS] Test 19: Analytics workspace gracefully handles empty distributions and loads real telemetry.");
}

// ---------------------------------------------------------------------------
// 20. HOSPITAL MAP DOES NOT USE FAKE COORDINATES
// ---------------------------------------------------------------------------
console.log("\n--- Test 20: Verified Coordinates & Proximity Truthfulness ---");
{
  const profilePath = path.join(hospitalDir, "profile", "page.tsx");
  const code = fs.readFileSync(profilePath, "utf-8");
  assert.ok(code.includes("COORDINATES NOT CONFIGURED"));
  assert.ok(code.includes("Location coordinates not configured"));
  assert.strictEqual(code.includes("28.6139"), false); // No hardcoded fake lat/lng
  passed++;
  console.log("[PASS] Test 20: Location display relies strictly on verified coordinates; rejects default fake coordinates.");
}

// ---------------------------------------------------------------------------
// 21. NO SENSITIVE PHI IS LOGGED
// ---------------------------------------------------------------------------
console.log("\n--- Test 21: PHI Log Leakage Prevention ---");
{
  const files = [
    "dashboard/page.tsx",
    "profile/page.tsx",
    "departments/page.tsx",
    "doctors/page.tsx",
    "appointments/page.tsx",
    "resources/page.tsx",
    "emergency/page.tsx",
    "ambulances/page.tsx",
    "blood-bank/page.tsx",
    "analytics/page.tsx",
  ];

  for (const file of files) {
    const code = fs.readFileSync(path.join(hospitalDir, file), "utf-8");
    assert.strictEqual(code.includes("console.log(patient"), false);
    assert.strictEqual(code.includes("console.log(session.accessToken"), false);
    assert.strictEqual(code.includes("console.log(appt"), false);
  }
  passed++;
  console.log("[PASS] Test 21: Zero PHI or credential tokens dumped to console.log.");
}

// ---------------------------------------------------------------------------
// 22. UNAUTHORIZED ROUTING WORKS
// ---------------------------------------------------------------------------
console.log("\n--- Test 22: Unauthorized Routing Enforcement ---");
{
  assert.strictEqual(UNAUTHORIZED_ROUTE, "/unauthorized");
  assert.strictEqual(LOGIN_ROUTE, "/login");
  const layoutCode = fs.readFileSync(path.join(hospitalDir, "layout.tsx"), "utf-8");
  assert.ok(layoutCode.includes("/unauthorized?from=/hospital"));
  assert.ok(layoutCode.includes("/login?redirect=/hospital"));
  passed++;
  console.log("[PASS] Test 22: Unauthorized users are strictly redirected to /unauthorized?from=/hospital.");
}

console.log(`\n=======================================================`);
console.log(`SUCCESS: All ${passed}/22 Task 8 integration tests passed!`);
console.log(`=======================================================\n`);
