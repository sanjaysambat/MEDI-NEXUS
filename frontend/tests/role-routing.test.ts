import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { roleToDashboardPath } from "../src/store/auth-store";
import {
  isRoleAuthorizedForRoute,
  isProtectedDashboardRoute,
  getRequiredRolesForRoute,
  ROLE_DEFAULT_DASHBOARD,
} from "../src/constants/roles";

console.log("=== RUNNING CENTRAL ROLE ROUTING & ROUTE EXISTENCE TESTS ===");

const testCases: Array<{ role: string | undefined; expectedPath: string }> = [
  // Supported Primary Roles from AuthRole mapped to canonical portal entry points
  { role: "DOCTOR", expectedPath: "/doctor" },
  { role: "HOSPITAL_ADMIN", expectedPath: "/hospital" },
  { role: "INSURANCE_AGENT", expectedPath: "/insurance" },
  { role: "LAB_ADMIN", expectedPath: "/laboratory" },
  { role: "PHARMACY_ADMIN", expectedPath: "/pharmacy" },
  { role: "PATIENT", expectedPath: "/patient" },
  { role: "SYSTEM_ADMIN", expectedPath: "/admin" },

  // Case Insensitivity & Mixed Case
  { role: "doctor", expectedPath: "/doctor" },
  { role: "hospital_admin", expectedPath: "/hospital" },
  { role: "Hospital_Admin", expectedPath: "/hospital" },
  { role: "insurance_agent", expectedPath: "/insurance" },
  { role: "Insurance_Agent", expectedPath: "/insurance" },
  { role: "lab_admin", expectedPath: "/laboratory" },
  { role: "Lab_Admin", expectedPath: "/laboratory" },
  { role: "pharmacy_admin", expectedPath: "/pharmacy" },
  { role: "Pharmacy_Admin", expectedPath: "/pharmacy" },
  { role: "patient", expectedPath: "/patient" },
  { role: "Patient", expectedPath: "/patient" },
  { role: "system_admin", expectedPath: "/admin" },
  { role: "System_Admin", expectedPath: "/admin" },

  // Unknown, Invalid, and Boundary Roles -> Safe Fallback to /patient
  { role: undefined, expectedPath: "/patient" },
  { role: "", expectedPath: "/patient" },
  { role: "   ", expectedPath: "/patient" },
  { role: "UNKNOWN_ROLE", expectedPath: "/patient" },
  { role: "GUEST", expectedPath: "/patient" },
  { role: "NURSE", expectedPath: "/patient" },
  { role: "SUPERUSER", expectedPath: "/patient" },
];

let passed = 0;
for (const { role, expectedPath } of testCases) {
  const result = roleToDashboardPath(role);
  assert.strictEqual(
    result,
    expectedPath,
    `Failed for role "${role}": expected "${expectedPath}", got "${result}"`
  );
  passed++;
  console.log(`[PASS] roleToDashboardPath("${role}") === "${result}"`);
}

// Verify actual filesystem existence of all destination routes
console.log("\n=== VERIFYING DESTINATION ROUTE EXISTENCE ON DISK ===");
const appDir = path.resolve(__dirname, "../src/app");

const uniqueDestinations = Array.from(new Set(testCases.map((tc) => tc.expectedPath)));

for (const dest of uniqueDestinations) {
  const relativePagePath = path.join(appDir, dest.replace(/^\//, ""), "page.tsx");
  const exists = fs.existsSync(relativePagePath);
  assert.ok(
    exists,
    `Destination route "${dest}" does not exist on disk at "${relativePagePath}"`
  );
  passed++;
  console.log(`[PASS] Route "${dest}" verified on disk at: ${relativePagePath}`);
}

console.log(`\nAll ${passed} assertions passed successfully!`);
