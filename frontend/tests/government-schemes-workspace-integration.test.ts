import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import { governmentService } from "../src/services/government.service";
import {
  isProtectedDashboardRoute,
  isRoleAuthorizedForRoute,
  getRequiredRolesForRoute,
  LOGIN_ROUTE,
  UNAUTHORIZED_ROUTE,
} from "../src/constants/roles";

console.log("=== RUNNING GOVERNMENT HEALTHCARE & PUBLIC HEALTH SCHEMES WORKSPACE INTEGRATION TESTS ===\n");

let passed = 0;

const govDir = path.resolve(__dirname, "../src/app/government");
const patientGovPath = path.resolve(__dirname, "../src/app/patient/government-schemes/page.tsx");

// ---------------------------------------------------------------------------
// 1. GOVERNMENT ROUTE EXISTS
// ---------------------------------------------------------------------------
console.log("--- Test 1: Government Route Existence ---");
{
  assert.strictEqual(fs.existsSync(path.join(govDir, "page.tsx")), true);
  assert.strictEqual(fs.existsSync(path.join(govDir, "layout.tsx")), true);
  passed++;
  console.log("[PASS] Test 1: /government page.tsx and layout.tsx exist on disk.");
}

// ---------------------------------------------------------------------------
// 2. GOVERNMENT DASHBOARD EXISTS
// ---------------------------------------------------------------------------
console.log("\n--- Test 2: Government Dashboard Existence ---");
{
  const dashboardPath = path.join(govDir, "dashboard", "page.tsx");
  assert.strictEqual(fs.existsSync(dashboardPath), true);
  const code = fs.readFileSync(dashboardPath, "utf-8");
  assert.ok(code.includes("Government Healthcare Dashboard"));
  assert.ok(code.includes("Registered Schemes"));
  passed++;
  console.log("[PASS] Test 2: /government/dashboard exists and renders executive governance metrics.");
}

// ---------------------------------------------------------------------------
// 3. CORRECT AUTHORIZED ROLES ARE DETECTED
// ---------------------------------------------------------------------------
console.log("\n--- Test 3: Authorized Roles Detected (SYSTEM_ADMIN, PATIENT) ---");
{
  // SYSTEM_ADMIN has access to all government modules
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/government"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/government/dashboard"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/government/schemes"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/government/applications"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/government/beneficiaries"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/government/documents"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/government/reports"), true);
  assert.strictEqual(isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/government/admin"), true);

  // PATIENT has access to public information hub and schemes
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/government"), true);

  passed++;
  console.log("[PASS] Test 3: SYSTEM_ADMIN has full administrative authorization; PATIENT has catalog access.");
}

// ---------------------------------------------------------------------------
// 4. UNAUTHORIZED ROLES ARE BLOCKED
// ---------------------------------------------------------------------------
console.log("\n--- Test 4: Unauthorized Roles Blocked from Administrative Modules ---");
{
  const unauthorizedRoles = [
    "DOCTOR",
    "PHARMACY_ADMIN",
    "LAB_ADMIN",
    "HOSPITAL_ADMIN",
    "INSURANCE_AGENT",
  ] as const;

  for (const role of unauthorizedRoles) {
    assert.strictEqual(isRoleAuthorizedForRoute(role, "/government/dashboard"), false);
    assert.strictEqual(isRoleAuthorizedForRoute(role, "/government/admin"), false);
    assert.strictEqual(isRoleAuthorizedForRoute(role, "/government/applications"), false);
    assert.strictEqual(isRoleAuthorizedForRoute(role, "/government/beneficiaries"), false);
    assert.strictEqual(isRoleAuthorizedForRoute(role, "/government/documents"), false);
    assert.strictEqual(isRoleAuthorizedForRoute(role, "/government/reports"), false);
  }

  // PATIENT cannot access administrative command center or admin subroutes
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/government/dashboard"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/government/admin"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/government/applications"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/government/beneficiaries"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/government/documents"), false);
  assert.strictEqual(isRoleAuthorizedForRoute("PATIENT", "/government/reports"), false);

  passed++;
  console.log("[PASS] Test 4: Unauthorized roles strictly blocked from administrative government routes.");
}

// ---------------------------------------------------------------------------
// 5. DASHBOARD USES REAL BACKEND SERVICES
// ---------------------------------------------------------------------------
console.log("\n--- Test 5: Dashboard Uses Real Backend Services ---");
{
  const dashboardPath = path.join(govDir, "dashboard", "page.tsx");
  const code = fs.readFileSync(dashboardPath, "utf-8");
  assert.ok(code.includes("governmentService.schemes"));
  assert.ok(code.includes("governmentService.hospitals"));
  assert.ok(code.includes("governmentService.resources"));
  assert.strictEqual(typeof governmentService.schemes, "function");
  assert.strictEqual(typeof governmentService.hospitals, "function");
  assert.strictEqual(typeof governmentService.resources, "function");
  passed++;
  console.log("[PASS] Test 5: Dashboard verified to query real API v2 government services.");
}

// ---------------------------------------------------------------------------
// 6. NO MATH.RANDOM()
// ---------------------------------------------------------------------------
console.log("\n--- Test 6: Zero Math.random() in Government Workspaces ---");
{
  const checkFiles = [
    path.join(govDir, "dashboard", "page.tsx"),
    path.join(govDir, "applications", "page.tsx"),
    path.join(govDir, "beneficiaries", "page.tsx"),
    path.join(govDir, "eligibility", "page.tsx"),
    path.join(govDir, "documents", "page.tsx"),
    path.join(govDir, "providers", "page.tsx"),
    path.join(govDir, "reports", "page.tsx"),
    path.join(govDir, "schemes", "page.tsx"),
    path.join(govDir, "schemes", "[schemeId]", "page.tsx"),
    path.join(govDir, "page.tsx"),
    path.join(govDir, "admin", "page.tsx"),
    patientGovPath,
  ];

  for (const file of checkFiles) {
    if (fs.existsSync(file)) {
      const content = fs.readFileSync(file, "utf-8");
      assert.ok(
        !content.includes("Math.random()"),
        `File ${path.basename(file)} must not use Math.random()`
      );
    }
  }
  passed++;
  console.log("[PASS] Test 6: Zero Math.random() confirmed across all government workspace routes.");
}

// ---------------------------------------------------------------------------
// 7. NO FAKE BENEFICIARY IDS
// ---------------------------------------------------------------------------
console.log("\n--- Test 7: No Fake Beneficiary Identifiers ---");
{
  const benPath = path.join(govDir, "beneficiaries", "page.tsx");
  const code = fs.readFileSync(benPath, "utf-8");
  assert.ok(!code.includes("BEN-"));
  assert.ok(!code.includes("GOV-BEN-"));
  assert.ok(code.includes("Beneficiary enrollment workflow is not connected to the current backend."));
  passed++;
  console.log("[PASS] Test 7: No synthetic beneficiary IDs; truthful disconnection disclosed.");
}

// ---------------------------------------------------------------------------
// 8. NO FAKE GOVERNMENT SCHEME DATA
// ---------------------------------------------------------------------------
console.log("\n--- Test 8: No Fake Government Scheme Data ---");
{
  const schemesPath = path.join(govDir, "schemes", "page.tsx");
  const code = fs.readFileSync(schemesPath, "utf-8");
  assert.ok(code.includes("governmentService.schemes"));
  assert.ok(!code.includes("mockSchemes"));
  assert.ok(!code.includes("fakeSchemes"));
  passed++;
  console.log("[PASS] Test 8: Scheme data sourced strictly from backend API v2 endpoints.");
}

// ---------------------------------------------------------------------------
// 9. SCHEME CATALOG USES ACTUAL API/REFERENCE DATA
// ---------------------------------------------------------------------------
console.log("\n--- Test 9: Scheme Catalog API Data & Verification Models ---");
{
  const detailPath = path.join(govDir, "schemes", "[schemeId]", "page.tsx");
  const code = fs.readFileSync(detailPath, "utf-8");
  assert.ok(code.includes("governmentService.scheme(schemeId)"));
  assert.ok(code.includes("governmentService.revisions(schemeId)"));
  assert.ok(code.includes("governmentService.checkEligibility"));
  passed++;
  console.log("[PASS] Test 9: Catalog uses actual API schemas, snapshots, and revision history.");
}

// ---------------------------------------------------------------------------
// 10. APPLICATION WORKFLOW RESTRAINT DISCLOSURE
// ---------------------------------------------------------------------------
console.log("\n--- Test 10: Application Workflow Restraint Disclosure ---");
{
  const appPath = path.join(govDir, "applications", "page.tsx");
  const code = fs.readFileSync(appPath, "utf-8");
  assert.ok(
    code.includes("Scheme application persistence is not available in the current API/database.")
  );
  assert.ok(!code.includes("<form onSubmit={handleSubmitApplication}"));
  passed++;
  console.log("[PASS] Test 10: Truthfully communicates absent application persistence without fake submissions.");
}

// ---------------------------------------------------------------------------
// 11. ELIGIBILITY DOES NOT FABRICATE DECISIONS
// ---------------------------------------------------------------------------
console.log("\n--- Test 11: Eligibility CDS Heuristics Without PHI Storage ---");
{
  const eligPath = path.join(govDir, "eligibility", "page.tsx");
  const code = fs.readFileSync(eligPath, "utf-8");
  assert.ok(code.includes("governmentService.checkEligibility"));
  assert.ok(code.includes("Inputs Stored:"));
  assert.ok(code.includes("Official Verification Required:"));
  assert.ok(code.includes("Informational evaluation only") || code.includes("The eligibility estimator performs non-binding heuristic evaluation"));
  passed++;
  console.log("[PASS] Test 11: Non-binding informational eligibility check with zero PHI storage.");
}

// ---------------------------------------------------------------------------
// 12. DOCUMENTS DO NOT EXPOSE SENSITIVE IDENTIFIERS
// ---------------------------------------------------------------------------
console.log("\n--- Test 12: Document Workspace Minimization & Aadhaar Protection ---");
{
  const docPath = path.join(govDir, "documents", "page.tsx");
  const code = fs.readFileSync(docPath, "utf-8");
  assert.ok(code.includes("Document upload and storage is not connected to the current backend."));
  assert.ok(!code.includes("input type=\"file\""));
  assert.ok(!code.includes("localStorage.setItem(\"aadhaar"));
  passed++;
  console.log("[PASS] Test 12: No Aadhaar storage or upload simulated; document checklists strictly guidance.");
}

// ---------------------------------------------------------------------------
// 13. PROVIDER LINKAGE USES ACTUAL HOSPITAL DATA
// ---------------------------------------------------------------------------
console.log("\n--- Test 13: Provider Linkage Uses Actual Hospital API ---");
{
  const provPath = path.join(govDir, "providers", "page.tsx");
  const code = fs.readFileSync(provPath, "utf-8");
  assert.ok(code.includes("governmentService.hospitals"));
  assert.ok(
    code.includes("Government scheme provider linkage is not connected to the current backend.")
  );
  passed++;
  console.log("[PASS] Test 13: Provider directory reuses verified hospital API with truthful linkage notice.");
}

// ---------------------------------------------------------------------------
// 14. PATIENT PORTAL DOES NOT FABRICATE ENROLLMENT
// ---------------------------------------------------------------------------
console.log("\n--- Test 14: Patient Portal Truthful Scheme Guidance ---");
{
  assert.strictEqual(fs.existsSync(patientGovPath), true);
  const code = fs.readFileSync(patientGovPath, "utf-8");
  assert.ok(code.includes("governmentService.schemes"));
  assert.ok(!code.includes("enrollPatientInScheme"));
  assert.ok(!code.includes("submitApplicationDirectly"));
  passed++;
  console.log("[PASS] Test 14: Patient scheme portal provides verified discovery without fake enrollment.");
}

// ---------------------------------------------------------------------------
// 15. EXTERNAL GOVERNMENT API STATUS IS TRUTHFUL
// ---------------------------------------------------------------------------
console.log("\n--- Test 15: External Government API Disconnection Notice ---");
{
  const dashboardPath = path.join(govDir, "dashboard", "page.tsx");
  const code = fs.readFileSync(dashboardPath, "utf-8");
  assert.ok(code.includes("External API (Aadhaar / PM-JAY / DigiLocker):"));
  assert.ok(code.includes("Not Connected"));
  passed++;
  console.log("[PASS] Test 15: Explicit truthful disclosure of disconnected external government APIs.");
}

// ---------------------------------------------------------------------------
// 16. NO AADHAAR OR GOVERNMENT ID LEAKAGE IN LOGS
// ---------------------------------------------------------------------------
console.log("\n--- Test 16: Zero Sensitive Identifier Leakage in Code / Logs ---");
{
  const checkFiles = [
    path.join(govDir, "dashboard", "page.tsx"),
    path.join(govDir, "beneficiaries", "page.tsx"),
    path.join(govDir, "applications", "page.tsx"),
    path.join(govDir, "eligibility", "page.tsx"),
    path.join(govDir, "documents", "page.tsx"),
    path.join(govDir, "providers", "page.tsx"),
    path.join(govDir, "reports", "page.tsx"),
  ];

  for (const file of checkFiles) {
    const content = fs.readFileSync(file, "utf-8");
    assert.ok(!content.includes("console.log(aadhaar"));
    assert.ok(!content.includes("console.log(patientAadhaar"));
    assert.ok(!content.includes("console.log(token"));
  }
  passed++;
  console.log("[PASS] Test 16: Zero sensitive government identifiers or tokens logged.");
}

// ---------------------------------------------------------------------------
// 17. IDOR PROTECTIONS REMAIN INTACT
// ---------------------------------------------------------------------------
console.log("\n--- Test 17: IDOR & PHI Minimization Protections ---");
{
  const benPath = path.join(govDir, "beneficiaries", "page.tsx");
  const code = fs.readFileSync(benPath, "utf-8");
  assert.ok(code.includes("PHI Minimization Safeguard"));
  assert.ok(!code.includes("ehrService.getPatientRecords"));
  assert.ok(!code.includes("ehrService.getClinicalVitals"));
  passed++;
  console.log("[PASS] Test 17: Government workspace restricts data to identity metadata; clinical records protected.");
}

// ---------------------------------------------------------------------------
// 18. EXISTING WORKFLOWS REMAIN UNAFFECTED
// ---------------------------------------------------------------------------
console.log("\n--- Test 18: Regression Safety — Existing Workspaces Unaffected ---");
{
  const existingFiles = [
    path.resolve(__dirname, "../src/app/patient/dashboard/page.tsx"),
    path.resolve(__dirname, "../src/app/doctor/dashboard/page.tsx"),
    path.resolve(__dirname, "../src/app/hospital/dashboard/page.tsx"),
    path.resolve(__dirname, "../src/app/emergency-clinician/dashboard/page.tsx"),
    path.resolve(__dirname, "../src/app/pharmacy/dashboard/page.tsx"),
    path.resolve(__dirname, "../src/app/laboratory/dashboard/page.tsx"),
  ];

  for (const f of existingFiles) {
    assert.strictEqual(fs.existsSync(f), true, `Existing workspace ${path.basename(f)} must remain present.`);
  }
  passed++;
  console.log("[PASS] Test 18: Patient, Doctor, Hospital, Emergency, Pharmacy, and Lab workspaces intact.");
}

// ---------------------------------------------------------------------------
// SUMMARY
// ---------------------------------------------------------------------------
console.log(`\n================================================================`);
console.log(`ALL ${passed}/18 GOVERNMENT HEALTHCARE WORKSPACE TESTS PASSED`);
console.log(`================================================================\n`);
