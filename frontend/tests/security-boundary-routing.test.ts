import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import {
  AUTH_ROLES,
  AuthRole,
  LOGIN_ROUTE,
  UNAUTHORIZED_ROUTE,
  ROLE_DEFAULT_DASHBOARD,
  DASHBOARD_ROUTE_PERMISSIONS,
  isProtectedDashboardRoute,
  getRequiredRolesForRoute,
  isRoleAuthorizedForRoute,
  getRoleDefaultDashboard,
} from "../src/constants/roles";
import { roleToDashboardPath, useAuthStore, syncAuthCookies } from "../src/store/auth-store";

console.log("=== RUNNING MEDINEXUS AI DASHBOARD SECURITY BOUNDARY & RBAC ROUTING TESTS ===\n");

let passed = 0;

// ---------------------------------------------------------------------------
// 1. Unauthenticated -> Login
// ---------------------------------------------------------------------------
console.log("--- Test 1: Unauthenticated User Handling ---");
{
  const unauthenticatedRole = null;
  assert.strictEqual(
    isRoleAuthorizedForRoute(unauthenticatedRole, "/patient"),
    false,
    "Unauthenticated user must be blocked from /patient"
  );
  assert.strictEqual(
    isRoleAuthorizedForRoute(unauthenticatedRole, "/doctor"),
    false,
    "Unauthenticated user must be blocked from /doctor"
  );
  assert.strictEqual(
    isRoleAuthorizedForRoute(unauthenticatedRole, "/admin"),
    false,
    "Unauthenticated user must be blocked from /admin"
  );
  assert.strictEqual(LOGIN_ROUTE, "/login", "LOGIN_ROUTE must be /login");
  passed++;
  console.log("[PASS] Test 1: Unauthenticated users are denied dashboard access and directed to login.");
}

// ---------------------------------------------------------------------------
// 2 - 8. Primary Role Destinations
// ---------------------------------------------------------------------------
console.log("\n--- Tests 2 - 8: Canonical Role Destinations ---");

const canonicalRoles: Array<{ role: AuthRole; expected: string }> = [
  { role: "PATIENT", expected: "/patient" },
  { role: "DOCTOR", expected: "/doctor" },
  { role: "HOSPITAL_ADMIN", expected: "/hospital" },
  { role: "LAB_ADMIN", expected: "/laboratory" },
  { role: "PHARMACY_ADMIN", expected: "/pharmacy" },
  { role: "INSURANCE_AGENT", expected: "/insurance" },
  { role: "SYSTEM_ADMIN", expected: "/admin" },
];

for (const { role, expected } of canonicalRoles) {
  const dest = getRoleDefaultDashboard(role);
  assert.strictEqual(dest, expected, `Role ${role} expected ${expected}, got ${dest}`);
  const storeDest = roleToDashboardPath(role);
  assert.strictEqual(storeDest, expected, `roleToDashboardPath for ${role} expected ${expected}, got ${storeDest}`);
  passed++;
  console.log(`[PASS] Role "${role}" correctly resolves to "${expected}"`);
}

// ---------------------------------------------------------------------------
// 9. Patient cannot access Doctor
// ---------------------------------------------------------------------------
console.log("\n--- Test 9: Patient Cannot Access Doctor Workspace ---");
{
  const patientRole = "PATIENT";
  const doctorAllowed = isRoleAuthorizedForRoute(patientRole, "/doctor");
  const doctorApptAllowed = isRoleAuthorizedForRoute(patientRole, "/doctor/appointments");
  assert.strictEqual(doctorAllowed, false, "Patient must not be authorized for /doctor");
  assert.strictEqual(doctorApptAllowed, false, "Patient must not be authorized for /doctor/appointments");
  passed++;
  console.log("[PASS] Test 9: Patient role is strictly denied access to /doctor and nested doctor routes.");
}

// ---------------------------------------------------------------------------
// 10. Doctor cannot access Admin
// ---------------------------------------------------------------------------
console.log("\n--- Test 10: Doctor Cannot Access Super Admin Portal ---");
{
  const doctorRole = "DOCTOR";
  const adminAllowed = isRoleAuthorizedForRoute(doctorRole, "/admin");
  const adminUsersAllowed = isRoleAuthorizedForRoute(doctorRole, "/admin/users");
  assert.strictEqual(adminAllowed, false, "Doctor must not be authorized for /admin");
  assert.strictEqual(adminUsersAllowed, false, "Doctor must not be authorized for /admin/users");
  passed++;
  console.log("[PASS] Test 10: Doctor role is strictly denied access to /admin and nested admin routes.");
}

// ---------------------------------------------------------------------------
// 11. Logout removes protected access
// ---------------------------------------------------------------------------
console.log("\n--- Test 11: Logout Removes Protected Access ---");
{
  // Simulate active session
  useAuthStore.getState().setSession({
    accessToken: "mock-access-token-xyz",
    refreshToken: "mock-refresh-token-xyz",
    tokenType: "bearer",
    user: {
      id: "u-123",
      email: "doctor@medinexus.health",
      fullName: "Dr. Alice",
      role: "DOCTOR",
      emailVerified: true,
    },
  });

  assert.ok(useAuthStore.getState().session !== null, "Session must be active");
  assert.strictEqual(useAuthStore.getState().session?.user.role, "DOCTOR");

  // Perform logout
  useAuthStore.getState().clearSession();

  assert.strictEqual(useAuthStore.getState().session, null, "Session must be null after logout");
  const postLogoutRole = useAuthStore.getState().session?.user?.role;
  assert.strictEqual(
    isRoleAuthorizedForRoute(postLogoutRole, "/doctor"),
    false,
    "Post-logout user must not be authorized for /doctor"
  );
  passed++;
  console.log("[PASS] Test 11: Logout completely purges session state and eliminates authorization.");
}

// ---------------------------------------------------------------------------
// 12. Protected nested routes remain protected
// ---------------------------------------------------------------------------
console.log("\n--- Test 12: Nested Route Protection Inheritance ---");
{
  const nestedRoutes = [
    { path: "/patient/dashboard", allowed: ["PATIENT"], denied: ["DOCTOR", "SYSTEM_ADMIN"] },
    { path: "/patient/my-health", allowed: ["PATIENT"], denied: ["HOSPITAL_ADMIN", "LAB_ADMIN"] },
    { path: "/patient/prescriptions", allowed: ["PATIENT"], denied: ["PHARMACY_ADMIN", "DOCTOR"] },
    { path: "/doctor/appointments", allowed: ["DOCTOR"], denied: ["PATIENT", "HOSPITAL_ADMIN"] },
    { path: "/doctor/schedule", allowed: ["DOCTOR"], denied: ["PATIENT", "LAB_ADMIN"] },
    { path: "/hospital/departments", allowed: ["HOSPITAL_ADMIN"], denied: ["DOCTOR", "PATIENT"] },
    { path: "/hospital/doctors", allowed: ["HOSPITAL_ADMIN"], denied: ["PATIENT"] },
    { path: "/laboratory/dashboard", allowed: ["LAB_ADMIN", "SYSTEM_ADMIN"], denied: ["PATIENT", "DOCTOR"] },
    { path: "/pharmacy/dashboard", allowed: ["PHARMACY_ADMIN", "SYSTEM_ADMIN"], denied: ["PATIENT", "DOCTOR"] },
    { path: "/admin/users", allowed: ["SYSTEM_ADMIN"], denied: ["DOCTOR", "HOSPITAL_ADMIN", "PATIENT"] },
    { path: "/admin/security", allowed: ["SYSTEM_ADMIN"], denied: ["LAB_ADMIN", "PHARMACY_ADMIN"] },
    { path: "/insurance/agent", allowed: ["INSURANCE_AGENT", "SYSTEM_ADMIN"], denied: ["PATIENT"] },
  ];

  for (const item of nestedRoutes) {
    assert.strictEqual(
      isProtectedDashboardRoute(item.path),
      true,
      `Path ${item.path} must be recognized as a protected dashboard route`
    );
    for (const role of item.allowed) {
      assert.strictEqual(
        isRoleAuthorizedForRoute(role, item.path),
        true,
        `Role ${role} should be allowed for ${item.path}`
      );
    }
    for (const role of item.denied) {
      assert.strictEqual(
        isRoleAuthorizedForRoute(role, item.path),
        false,
        `Role ${role} should be DENIED for ${item.path}`
      );
    }
  }
  passed++;
  console.log("[PASS] Test 12: All nested sub-routes inherit strict hierarchy protection.");
}

// ---------------------------------------------------------------------------
// 13. Disk verification of foundation pages
// ---------------------------------------------------------------------------
console.log("\n--- Test 13: Disk Verification of Core Security Pages ---");
{
  const appDir = path.resolve(__dirname, "../src/app");
  const criticalFiles = [
    "admin/page.tsx",
    "admin/layout.tsx",
    "admin/dashboard/page.tsx",
    "unauthorized/page.tsx",
    "patient/page.tsx",
    "doctor/page.tsx",
    "hospital/page.tsx",
    "laboratory/page.tsx",
    "laboratory/layout.tsx",
    "pharmacy/page.tsx",
    "pharmacy/layout.tsx",
    "insurance/page.tsx",
  ];

  for (const file of criticalFiles) {
    const fullPath = path.join(appDir, file);
    assert.ok(fs.existsSync(fullPath), `Critical file missing: ${fullPath}`);
    console.log(`[PASS] Verified file on disk: ${file}`);
  }
  passed++;
}

console.log(`\n=======================================================`);
console.log(`SUCCESS: All ${passed} security & routing test suites passed!`);
console.log(`=======================================================`);
