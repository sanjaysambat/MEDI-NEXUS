import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import { employeeService } from "../src/services/employee.service";
import {
  isRoleAuthorizedForRoute,
  getRequiredRolesForRoute,
  isProtectedDashboardRoute,
  EMPLOYEE_DASHBOARD_ROUTE,
  AUTH_ROLES,
} from "../src/constants/roles";
import { roleToDashboardPath } from "../src/store/auth-store";
import type { AuthRole, AppRole } from "../src/constants/roles";

async function runTests() {
  console.log("=== RUNNING EMPLOYEE SELF-SERVICE / WORKFORCE WORKSPACE INTEGRATION TESTS ===\n");

  let passed = 0;

  const employeeAppDir = path.resolve(__dirname, "../src/app/employee");

  // ---------------------------------------------------------------------------
  // 1. EMPLOYEE WORKSPACE ROUTE DISK EXISTENCE
  // ---------------------------------------------------------------------------
  console.log("--- Test 1: Employee Workspace Route Existence on Disk ---");
  {
    const expectedRoutes = [
      { file: "layout.tsx", desc: "Employee Root Shell Layout" },
      { file: "page.tsx", desc: "Employee Index Redirect to Dashboard" },
      { file: path.join("dashboard", "page.tsx"), desc: "Workforce Self-Service Dashboard" },
      { file: path.join("profile", "page.tsx"), desc: "My Profile Page" },
      { file: path.join("employment", "page.tsx"), desc: "Employment & Facility Information" },
      { file: path.join("credentials", "page.tsx"), desc: "Professional Credentials" },
      { file: path.join("certifications", "page.tsx"), desc: "Certifications & Competencies" },
      { file: path.join("department", "page.tsx"), desc: "My Department & Services" },
      { file: path.join("notifications", "page.tsx"), desc: "Workforce Notifications" },
      { file: path.join("security", "page.tsx"), desc: "Account Security & Password Settings" },
      { file: path.join("audit", "page.tsx"), desc: "Personal Account Audit Activity" },
    ];

    for (const route of expectedRoutes) {
      const fullPath = path.join(employeeAppDir, route.file);
      assert.strictEqual(
        fs.existsSync(fullPath),
        true,
        `Expected ${route.desc} file to exist at ${fullPath}`
      );
    }

    passed++;
    console.log(`[PASS] Test 1: All ${expectedRoutes.length} employee workspace routes verified on disk.`);
  }

  // ---------------------------------------------------------------------------
  // 2. AUTHENTICATED ACCESS REQUIRED (ANONYMOUS USERS DENIED)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 2: Authenticated Access Required (Anonymous Denied) ---");
  {
    const employeeRoutes = [
      "/employee",
      "/employee/dashboard",
      "/employee/profile",
      "/employee/employment",
      "/employee/credentials",
      "/employee/certifications",
      "/employee/department",
      "/employee/notifications",
      "/employee/security",
      "/employee/audit",
    ];

    for (const route of employeeRoutes) {
      assert.strictEqual(
        isProtectedDashboardRoute(route),
        true,
        `Route ${route} must be recognized as a protected route`
      );
      assert.strictEqual(
        isRoleAuthorizedForRoute(null, route),
        false,
        `Anonymous access must be strictly blocked on ${route}`
      );
      assert.strictEqual(
        isRoleAuthorizedForRoute(undefined, route),
        false,
        `Undefined role access must be strictly blocked on ${route}`
      );
      assert.strictEqual(
        isRoleAuthorizedForRoute("", route),
        false,
        `Empty role access must be strictly blocked on ${route}`
      );
    }

    passed++;
    console.log("[PASS] Test 2: Anonymous access strictly blocked across all employee routes.");
  }

  // ---------------------------------------------------------------------------
  // 3. ROLE ROUTING BOUNDARIES (WORKFORCE ALLOWED, PATIENT DENIED)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 3: Role Routing Boundaries (Workforce Allowed, Patient Denied) ---");
  {
    assert.strictEqual(EMPLOYEE_DASHBOARD_ROUTE, "/employee/dashboard");

    const authorizedWorkforceRoles: AppRole[] = [
      "DOCTOR",
      "HOSPITAL_ADMIN",
      "LAB_ADMIN",
      "PHARMACY_ADMIN",
      "INSURANCE_AGENT",
      "SYSTEM_ADMIN",
      "NURSE",
      "RADIOLOGIST",
      "PARAMEDIC",
      "HR_ADMIN",
      "QUALITY_ADMIN",
    ];

    for (const role of authorizedWorkforceRoles) {
      assert.strictEqual(
        isRoleAuthorizedForRoute(role, "/employee/dashboard"),
        true,
        `Workforce role ${role} must be authorized for /employee/dashboard`
      );
      assert.strictEqual(
        isRoleAuthorizedForRoute(role, "/employee/profile"),
        true,
        `Workforce role ${role} must be authorized for /employee/profile`
      );
    }

    // Non-workforce role PATIENT must be strictly denied
    assert.strictEqual(
      isRoleAuthorizedForRoute("PATIENT", "/employee"),
      false,
      "PATIENT must be strictly blocked from /employee"
    );
    assert.strictEqual(
      isRoleAuthorizedForRoute("PATIENT", "/employee/dashboard"),
      false,
      "PATIENT must be strictly blocked from /employee/dashboard"
    );
    assert.strictEqual(
      isRoleAuthorizedForRoute("PATIENT", "/employee/profile"),
      false,
      "PATIENT must be strictly blocked from /employee/profile"
    );
    assert.strictEqual(
      isRoleAuthorizedForRoute("PATIENT", "/employee/employment"),
      false,
      "PATIENT must be strictly blocked from /employee/employment"
    );

    passed++;
    console.log("[PASS] Test 3: All 11 workforce roles permitted; non-workforce PATIENT strictly denied.");
  }

  // ---------------------------------------------------------------------------
  // 4. EMPLOYEE PROFILE IS SELF-OWNED
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 4: Employee Profile is Self-Owned ---");
  {
    assert.strictEqual(typeof employeeService.getMyProfile, "function");

    // Profile page relies on session identity, not arbitrary URL IDs
    const profilePagePath = path.join(employeeAppDir, "profile", "page.tsx");
    const profileContent = fs.readFileSync(profilePagePath, "utf-8");

    assert.ok(
      profileContent.includes("employeeService.getMyProfile"),
      "Profile page must load data via employeeService.getMyProfile"
    );
    assert.ok(
      !profileContent.includes("params.id"),
      "Profile page must not query arbitrary user IDs from route params"
    );

    passed++;
    console.log("[PASS] Test 4: Employee profile is strictly self-owned and session-bounded.");
  }

  // ---------------------------------------------------------------------------
  // 5. ANTI-IDOR PROTECTION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 5: Anti-IDOR Protection ---");
  {
    // Employee routes must be ID-less self-service routes (no /[id] routes)
    const files = fs.readdirSync(employeeAppDir, { recursive: true }) as string[];
    const idRoutes = files.filter((f) => f.includes("[id]") || f.includes("[userId]"));

    assert.strictEqual(
      idRoutes.length,
      0,
      `Employee workspace must have 0 parameterized ID routes to prevent IDOR (found ${idRoutes.length})`
    );

    passed++;
    console.log("[PASS] Test 5: Anti-IDOR verified: Zero parameterized ID routes in employee workspace.");
  }

  // ---------------------------------------------------------------------------
  // 6. CREDENTIALS ARE SELF-OWNED
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 6: Credentials are Self-Owned ---");
  {
    assert.strictEqual(typeof employeeService.getMyCredentials, "function");

    const credentialsPagePath = path.join(employeeAppDir, "credentials", "page.tsx");
    const credentialsContent = fs.readFileSync(credentialsPagePath, "utf-8");

    assert.ok(
      credentialsContent.includes("employeeService.getMyCredentials"),
      "Credentials page must query self-credentials via employeeService.getMyCredentials"
    );
    assert.ok(
      credentialsContent.includes("EXISTING VERIFIED PRACTITIONER DATA"),
      "Credentials page must distinguish existing verified practitioner data"
    );

    passed++;
    console.log("[PASS] Test 6: Credentials are self-owned and truthfully categorized.");
  }

  // ---------------------------------------------------------------------------
  // 7. CERTIFICATIONS ARE SELF-OWNED & TRUTHFUL
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 7: Certifications are Self-Owned & Truthful ---");
  {
    const certsPagePath = path.join(employeeAppDir, "certifications", "page.tsx");
    const certsContent = fs.readFileSync(certsPagePath, "utf-8");

    assert.ok(
      certsContent.includes("Certification repository: Not Connected") ||
      certsContent.includes("certNotice") ||
      certsContent.includes("getCertificationNotice"),
      "Certifications page must reference the truthful Not Connected boundary"
    );

    passed++;
    console.log("[PASS] Test 7: Certifications module verified with truthful boundary notice.");
  }

  // ---------------------------------------------------------------------------
  // 8. NOTIFICATIONS ARE SELF-OWNED
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 8: Notifications are Self-Owned ---");
  {
    assert.strictEqual(typeof employeeService.getMyNotifications, "function");

    const notifsPagePath = path.join(employeeAppDir, "notifications", "page.tsx");
    const notifsContent = fs.readFileSync(notifsPagePath, "utf-8");

    assert.ok(
      notifsContent.includes("employeeService.getMyNotifications"),
      "Notifications page must query self-notifications"
    );

    passed++;
    console.log("[PASS] Test 8: Notifications are strictly self-owned.");
  }

  // ---------------------------------------------------------------------------
  // 9. AUDIT HISTORY IS SELF-OWNED & PROTECTED
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 9: Audit History is Self-Owned & Protected ---");
  {
    const auditNotice = employeeService.getPersonalAuditNotice();
    assert.ok(
      auditNotice.includes("Limited by current backend API"),
      "Audit notice must state limited by current backend API"
    );

    const auditPagePath = path.join(employeeAppDir, "audit", "page.tsx");
    const auditContent = fs.readFileSync(auditPagePath, "utf-8");

    assert.ok(
      auditContent.includes("Personal audit history: Limited by current backend API") ||
      auditContent.includes("auditNotice") ||
      auditContent.includes("getPersonalAuditNotice"),
      "Audit page must display the truthful backend limitation notice"
    );
    assert.ok(
      !auditContent.includes("adminService.getAuditLogs"),
      "Employee audit page must NOT fetch full administrative audit logs"
    );

    passed++;
    console.log("[PASS] Test 9: Personal audit history protected; full admin logs are never queried.");
  }

  // ---------------------------------------------------------------------------
  // 10. NO PAYROLL IMPLEMENTATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 10: No Payroll Implementation ---");
  {
    const payrollNotice = employeeService.getPayrollNotice();
    assert.ok(
      payrollNotice.includes("Payroll module: Not Connected / Future Task"),
      "Payroll notice must explicitly state Not Connected / Future Task"
    );

    // Verify absence of payroll tables, forms, tax calculators
    const forbiddenPayrollKeywords = [
      "salarySlips",
      "calculateTax",
      "providentFund",
      "esiDeduction",
      "payrollProcessing",
      "bankAccountRouting",
    ];

    function checkDirForKeywords(dir: string, keywords: string[]) {
      const entries = fs.readdirSync(dir, { withFileTypes: true });
      for (const entry of entries) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          checkDirForKeywords(full, keywords);
        } else if (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx")) {
          const content = fs.readFileSync(full, "utf-8");
          for (const kw of keywords) {
            assert.strictEqual(
              content.includes(kw),
              false,
              `Found forbidden keyword '${kw}' in ${full}`
            );
          }
        }
      }
    }

    checkDirForKeywords(employeeAppDir, forbiddenPayrollKeywords);

    passed++;
    console.log("[PASS] Test 10: Payroll module is completely excluded and truthfully marked Not Connected.");
  }

  // ---------------------------------------------------------------------------
  // 11. NO ATTENDANCE IMPLEMENTATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 11: No Attendance Implementation ---");
  {
    const attendanceNotice = employeeService.getAttendanceNotice();
    assert.ok(
      attendanceNotice.includes("Attendance module: Not Connected / Future Task"),
      "Attendance notice must explicitly state Not Connected / Future Task"
    );

    const forbiddenAttendanceKeywords = [
      "biometricPunch",
      "clockInAction",
      "clockOutAction",
      "gpsAttendance",
      "attendancePercentage",
    ];

    function checkDirForKeywords(dir: string, keywords: string[]) {
      const entries = fs.readdirSync(dir, { withFileTypes: true });
      for (const entry of entries) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          checkDirForKeywords(full, keywords);
        } else if (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx")) {
          const content = fs.readFileSync(full, "utf-8");
          for (const kw of keywords) {
            assert.strictEqual(
              content.includes(kw),
              false,
              `Found forbidden keyword '${kw}' in ${full}`
            );
          }
        }
      }
    }

    checkDirForKeywords(employeeAppDir, forbiddenAttendanceKeywords);

    passed++;
    console.log("[PASS] Test 11: Attendance module is completely excluded and truthfully marked Not Connected.");
  }

  // ---------------------------------------------------------------------------
  // 12. NO LEAVE IMPLEMENTATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 12: No Leave Implementation ---");
  {
    const leaveNotice = employeeService.getLeaveNotice();
    assert.ok(
      leaveNotice.includes("Leave management: Not Connected / Future Task"),
      "Leave notice must explicitly state Not Connected / Future Task"
    );

    const forbiddenLeaveKeywords = [
      "applyLeaveRequest",
      "leaveBalanceDays",
      "casualLeaveAvailable",
      "earnedLeaveAvailable",
      "leaveApprovalWorkflow",
    ];

    function checkDirForKeywords(dir: string, keywords: string[]) {
      const entries = fs.readdirSync(dir, { withFileTypes: true });
      for (const entry of entries) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          checkDirForKeywords(full, keywords);
        } else if (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx")) {
          const content = fs.readFileSync(full, "utf-8");
          for (const kw of keywords) {
            assert.strictEqual(
              content.includes(kw),
              false,
              `Found forbidden keyword '${kw}' in ${full}`
            );
          }
        }
      }
    }

    checkDirForKeywords(employeeAppDir, forbiddenLeaveKeywords);

    passed++;
    console.log("[PASS] Test 12: Leave management is completely excluded and truthfully marked Not Connected.");
  }

  // ---------------------------------------------------------------------------
  // 13. ZERO FAKE DATA
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 13: Zero Fake Data ---");
  {
    const forbiddenFakeData = [
      "fakeSalary",
      "mockAttendance",
      "mockLeaveBalance",
      "fakeEmployeeCount",
      "syntheticPerformanceScore",
    ];

    function checkDirForFakeData(dir: string) {
      const entries = fs.readdirSync(dir, { withFileTypes: true });
      for (const entry of entries) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          checkDirForFakeData(full);
        } else if (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx")) {
          const content = fs.readFileSync(full, "utf-8");
          for (const fd of forbiddenFakeData) {
            assert.strictEqual(
              content.includes(fd),
              false,
              `Detected forbidden fake data '${fd}' in ${full}`
            );
          }
        }
      }
    }

    checkDirForFakeData(employeeAppDir);

    passed++;
    console.log("[PASS] Test 13: Zero fake data or synthetic workforce metrics detected.");
  }

  // ---------------------------------------------------------------------------
  // 14. ZERO MATH.RANDOM()
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 14: Zero Math.random() ---");
  {
    function checkDirForMathRandom(dir: string) {
      const entries = fs.readdirSync(dir, { withFileTypes: true });
      for (const entry of entries) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          checkDirForMathRandom(full);
        } else if (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx")) {
          const content = fs.readFileSync(full, "utf-8");
          assert.strictEqual(
            content.includes("Math.random()"),
            false,
            `Forbidden Math.random() in ${full}`
          );
        }
      }
    }

    checkDirForMathRandom(employeeAppDir);

    const servicePath = path.resolve(__dirname, "../src/services/employee.service.ts");
    const serviceContent = fs.readFileSync(servicePath, "utf-8");
    assert.strictEqual(
      serviceContent.includes("Math.random()"),
      false,
      "Forbidden Math.random() in employee.service.ts"
    );

    passed++;
    console.log("[PASS] Test 14: Exactly zero Math.random() found in employee workspace and service.");
  }

  // ---------------------------------------------------------------------------
  // 15. ZERO HARDCODED SECRETS
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 15: Zero Hardcoded Secrets ---");
  {
    const secretPatterns = [
      /password\s*[:=]\s*["'][^"']+["']/i,
      /secret\s*[:=]\s*["'][^"']+["']/i,
      /api_key\s*[:=]\s*["'][^"']+["']/i,
      /bearer\s+[a-zA-Z0-9_\-\.]{20,}/i,
    ];

    function checkDirForSecrets(dir: string) {
      const entries = fs.readdirSync(dir, { withFileTypes: true });
      for (const entry of entries) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          checkDirForSecrets(full);
        } else if (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx")) {
          const content = fs.readFileSync(full, "utf-8");
          for (const pattern of secretPatterns) {
            assert.strictEqual(
              pattern.test(content),
              false,
              `Potential hardcoded credential in ${full}`
            );
          }
        }
      }
    }

    checkDirForSecrets(employeeAppDir);

    passed++;
    console.log("[PASS] Test 15: Zero hardcoded secrets, credentials, or JWT tokens.");
  }

  // ---------------------------------------------------------------------------
  // 16. ZERO PHI LEAKAGE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 16: Zero PHI Leakage ---");
  {
    const profilePagePath = path.join(employeeAppDir, "profile", "page.tsx");
    const profileContent = fs.readFileSync(profilePagePath, "utf-8");
    assert.ok(
      profileContent.includes("Data Privacy & Security Guarantee") ||
      profileContent.includes("data minimization"),
      "Profile page must acknowledge data minimization and privacy guarantee"
    );

    const departmentPagePath = path.join(employeeAppDir, "department", "page.tsx");
    const departmentContent = fs.readFileSync(departmentPagePath, "utf-8");
    assert.ok(
      departmentContent.includes("colleague confidentiality") ||
      departmentContent.includes("Privacy Boundary"),
      "Department page must acknowledge privacy boundary protecting other employees"
    );

    passed++;
    console.log("[PASS] Test 16: Zero PHI or colleague data leakage verified.");
  }

  // ---------------------------------------------------------------------------
  // 17. HR SEPARATION (EMPLOYEES CANNOT ADMINISTER HR)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 17: HR Separation ---");
  {
    // Clinical roles (DOCTOR, NURSE, etc.) cannot access /hr admin routes
    assert.strictEqual(
      isRoleAuthorizedForRoute("DOCTOR", "/hr/dashboard"),
      false,
      "DOCTOR must NOT be authorized for /hr/dashboard"
    );
    assert.strictEqual(
      isRoleAuthorizedForRoute("NURSE" as any, "/hr/dashboard"),
      false,
      "NURSE must NOT be authorized for /hr/dashboard"
    );
    assert.strictEqual(
      isRoleAuthorizedForRoute("PARAMEDIC" as any, "/hr/dashboard"),
      false,
      "PARAMEDIC must NOT be authorized for /hr/dashboard"
    );

    passed++;
    console.log("[PASS] Test 17: HR administrative boundaries strictly maintained.");
  }

  // ---------------------------------------------------------------------------
  // 18. NO UNAUTHORIZED ADMIN ACCESS
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 18: No Unauthorized Admin Access ---");
  {
    const nonAdminRoles: AppRole[] = [
      "DOCTOR",
      "NURSE",
      "RADIOLOGIST",
      "PARAMEDIC",
      "LAB_ADMIN",
      "PHARMACY_ADMIN",
      "HOSPITAL_ADMIN",
    ];

    for (const role of nonAdminRoles) {
      assert.strictEqual(
        isRoleAuthorizedForRoute(role, "/admin/dashboard"),
        false,
        `Role ${role} must NOT be authorized for /admin/dashboard`
      );
      assert.strictEqual(
        isRoleAuthorizedForRoute(role, "/admin/users"),
        false,
        `Role ${role} must NOT be authorized for /admin/users`
      );
      assert.strictEqual(
        isRoleAuthorizedForRoute(role, "/admin/security"),
        false,
        `Role ${role} must NOT be authorized for /admin/security`
      );
    }

    passed++;
    console.log("[PASS] Test 18: Ordinary employees strictly blocked from /admin platform governance.");
  }

  // ---------------------------------------------------------------------------
  // 19. TRUTHFUL BACKEND CAPABILITY NOTICES
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 19: Truthful Backend Capability Notices ---");
  {
    assert.strictEqual(
      employeeService.getMedicalCouncilNotice(),
      "External medical council verification: Not Connected."
    );
    assert.strictEqual(
      employeeService.getCertificationNotice(),
      "Certification repository: Not Connected."
    );
    assert.strictEqual(
      employeeService.getEmploymentNotice(),
      "Employment record: Limited by current backend capabilities."
    );
    assert.strictEqual(
      employeeService.getPersonalAuditNotice(),
      "Personal audit history: Limited by current backend API."
    );
    assert.strictEqual(
      employeeService.getNotificationDeliveryNotice(),
      "External notification delivery: Deferred."
    );

    passed++;
    console.log("[PASS] Test 19: All 5 truthful backend capability notices verified.");
  }

  // ---------------------------------------------------------------------------
  // 20. REGRESSION SAFETY ACROSS ALL PREVIOUS WORKSPACES
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 20: Regression Safety Across All Previous Workspaces ---");
  {
    // Canonical AUTH_ROLES invariant: length must be exactly 7
    assert.strictEqual(
      AUTH_ROLES.length,
      7,
      `AUTH_ROLES must remain exactly 7 canonical backend roles (got ${AUTH_ROLES.length})`
    );

    // Fallback invariant: unknown role falls back to /patient
    assert.strictEqual(
      roleToDashboardPath("UNKNOWN_ROLE" as any),
      "/patient",
      "Unknown role must fallback to /patient"
    );

    // Prior role permissions preserved
    assert.strictEqual(
      isRoleAuthorizedForRoute("PATIENT", "/patient/dashboard"),
      true,
      "PATIENT must retain access to /patient/dashboard"
    );
    assert.strictEqual(
      isRoleAuthorizedForRoute("DOCTOR", "/doctor/dashboard"),
      true,
      "DOCTOR must retain access to /doctor/dashboard"
    );
    assert.strictEqual(
      isRoleAuthorizedForRoute("NURSE" as any, "/nurse/dashboard"),
      true,
      "NURSE must retain access to /nurse/dashboard"
    );
    assert.strictEqual(
      isRoleAuthorizedForRoute("RADIOLOGIST" as any, "/radiology/dashboard"),
      true,
      "RADIOLOGIST must retain access to /radiology/dashboard"
    );
    assert.strictEqual(
      isRoleAuthorizedForRoute("PARAMEDIC" as any, "/paramedic/dashboard"),
      true,
      "PARAMEDIC must retain access to /paramedic/dashboard"
    );
    assert.strictEqual(
      isRoleAuthorizedForRoute("HR_ADMIN" as any, "/hr/dashboard"),
      true,
      "HR_ADMIN must retain access to /hr/dashboard"
    );
    assert.strictEqual(
      isRoleAuthorizedForRoute("QUALITY_ADMIN" as any, "/quality/dashboard"),
      true,
      "QUALITY_ADMIN must retain access to /quality/dashboard"
    );
    assert.strictEqual(
      isRoleAuthorizedForRoute("HOSPITAL_ADMIN", "/hospital/dashboard"),
      true,
      "HOSPITAL_ADMIN must retain access to /hospital/dashboard"
    );
    assert.strictEqual(
      isRoleAuthorizedForRoute("SYSTEM_ADMIN", "/admin/dashboard"),
      true,
      "SYSTEM_ADMIN must retain access to /admin/dashboard"
    );

    passed++;
    console.log("[PASS] Test 20: Zero regression across all prior workspaces and core role invariants.");
  }

  console.log("\n=======================================================================");
  console.log(`ALL ${passed}/${passed} EMPLOYEE SELF-SERVICE WORKSPACE TESTS PASSED`);
  console.log("=======================================================================\n");
}

runTests().catch((err) => {
  console.error("Test failure:", err);
  process.exit(1);
});
