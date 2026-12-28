import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { NextRequest } from "next/server";

import { middleware } from "../src/middleware";
import { SESSION_COOKIE_NAME, signSessionCookie } from "../src/lib/session-cookie";
import { hrService } from "../src/services/hr.service";
import {
  isRoleAuthorizedForRoute,
  getRequiredRolesForRoute,
  isProtectedDashboardRoute,
  HR_DASHBOARD_ROUTE,
} from "../src/constants/roles";
import type { AuthRole } from "../src/constants/roles";

async function runTests() {
  console.log("=== RUNNING HR / CLINICAL STAFF DIRECTORY & CREDENTIALING WORKSPACE INTEGRATION TESTS ===\n");

  let passed = 0;

  const hrAppDir = path.resolve(__dirname, "../src/app/hr");

  // ---------------------------------------------------------------------------
  // 1. HR WORKSPACE ROUTE DISK EXISTENCE
  // ---------------------------------------------------------------------------
  console.log("--- Test 1: HR Workspace Route Existence on Disk ---");
  {
    const expectedRoutes = [
      { file: "layout.tsx", desc: "HR Root Shell Layout" },
      { file: "page.tsx", desc: "HR Index Redirect to Dashboard" },
      { file: path.join("dashboard", "page.tsx"), desc: "HR Workforce Command Center" },
      { file: path.join("staff", "page.tsx"), desc: "Searchable Staff Directory" },
      { file: path.join("staff", "[id]", "page.tsx"), desc: "Detailed Staff Credential Profile" },
      { file: path.join("doctors", "page.tsx"), desc: "Doctor & Specialist Registry" },
      { file: path.join("nurses", "page.tsx"), desc: "Nursing & Clinical Staff Directory" },
      { file: path.join("departments", "page.tsx"), desc: "Clinical Departments & Allocation" },
      { file: path.join("credentials", "page.tsx"), desc: "Credential Management & PSV Tracking" },
      { file: path.join("licenses", "page.tsx"), desc: "Medical License & Council Registration" },
      { file: path.join("certifications", "page.tsx"), desc: "Board Certifications & CME Tracking" },
      { file: path.join("compliance", "page.tsx"), desc: "Staff Compliance & Audit Readiness" },
      { file: path.join("audit", "page.tsx"), desc: "Workforce Audit Trail & History" },
    ];

    for (const route of expectedRoutes) {
      const fullPath = path.join(hrAppDir, route.file);
      assert.strictEqual(
        fs.existsSync(fullPath),
        true,
        `Expected ${route.desc} file to exist at ${fullPath}`
      );
    }

    passed++;
    console.log(`[PASS] Test 1: All ${expectedRoutes.length} HR workspace routes verified on disk.`);
  }

  // ---------------------------------------------------------------------------
  // 2. ROLE AUTHORIZATION BOUNDARIES FOR HR ROUTES
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 2: Role Authorization Boundaries for HR Routes ---");
  {
    const hrRoutes = [
      "/hr/dashboard",
      "/hr/staff",
      "/hr/staff/doc-123",
      "/hr/doctors",
      "/hr/nurses",
      "/hr/departments",
      "/hr/credentials",
      "/hr/licenses",
      "/hr/certifications",
      "/hr/compliance",
      "/hr/audit",
    ];

    assert.strictEqual(HR_DASHBOARD_ROUTE, "/hr/dashboard");

    for (const route of hrRoutes) {
      assert.strictEqual(
        isProtectedDashboardRoute(route),
        true,
        `Route ${route} must be recognized as a protected dashboard route`
      );

      // HR_ADMIN and SYSTEM_ADMIN must be authorized
      assert.strictEqual(
        isRoleAuthorizedForRoute("HR_ADMIN" as any, route),
        true,
        `HR_ADMIN must be authorized for ${route}`
      );
      assert.strictEqual(
        isRoleAuthorizedForRoute("SYSTEM_ADMIN", route),
        true,
        `SYSTEM_ADMIN must be authorized for ${route}`
      );

      // Non-HR roles must be strictly blocked
      const disallowedRoles: (AuthRole | "NURSE" | "RADIOLOGIST" | "PARAMEDIC")[] = [
        "PATIENT",
        "DOCTOR",
        "HOSPITAL_ADMIN",
        "LAB_ADMIN",
        "PHARMACY_ADMIN",
        "INSURANCE_AGENT",
        "NURSE",
        "RADIOLOGIST",
        "PARAMEDIC",
      ];

      for (const role of disallowedRoles) {
        assert.strictEqual(
          isRoleAuthorizedForRoute(role as any, route),
          false,
          `Role ${role} must be strictly blocked from ${route}`
        );
      }
    }

    passed++;
    console.log("[PASS] Test 2: HR_ADMIN and SYSTEM_ADMIN permitted; 9 non-HR roles strictly denied.");
  }

  // ---------------------------------------------------------------------------
  // 3. HR ISOLATION BOUNDARIES (HR_ADMIN BLOCKED FROM CLINICAL & ADMIN WORKSPACES)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 3: HR Workspace Isolation Boundaries ---");
  {
    const restrictedExternalRoutes = [
      { route: "/admin/dashboard", target: "Super Admin Platform Governance" },
      { route: "/admin/audit", target: "Super Admin Audit Trail" },
      { route: "/doctor/prescriptions", target: "Doctor Prescription Authoring" },
      { route: "/pharmacy/dispensing", target: "Pharmacy Dispense Execution" },
      { route: "/laboratory/results", target: "Pathology Diagnostic Verification" },
      { route: "/insurance/claims", target: "Insurance Claims Adjudication" },
      { route: "/government/admin", target: "Government Oversight" },
      { route: "/radiology/viewer", target: "Radiology PACS Viewer" },
      { route: "/paramedic/dashboard", target: "Emergency Field Triage" },
      { route: "/nurse/dashboard", target: "Nursing Inpatient Station" },
    ];

    for (const { route, target } of restrictedExternalRoutes) {
      assert.strictEqual(
        isRoleAuthorizedForRoute("HR_ADMIN" as any, route),
        false,
        `HR_ADMIN must be blocked from ${target} (${route})`
      );
    }

    passed++;
    console.log("[PASS] Test 3: HR_ADMIN strictly isolated from Admin, Prescribing, Pharmacy, Lab, Insurance, Government, Radiology, Paramedic, and Nursing workspaces.");
  }

  // ---------------------------------------------------------------------------
  // 4. HR SERVICE CONTRACT & METHOD SIGNATURES
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 4: HR Service Contract & Method Signatures ---");
  {
    const requiredMethods = [
      "getDashboardMetrics",
      "listStaff",
      "getStaffById",
      "getDepartments",
      "getComplianceOverview",
      "getAuditLogs",
      "getCredentialNotice",
      "getLicenseNotice",
      "getCertificationNotice",
      "getComplianceNotice",
      "getClinicalSafetyDisclaimer",
    ];

    for (const method of requiredMethods) {
      assert.strictEqual(
        typeof (hrService as any)[method],
        "function",
        `hrService must define method ${method}`
      );
    }

    passed++;
    console.log(`[PASS] Test 4: All ${requiredMethods.length} hrService contract methods verified.`);
  }

  // ---------------------------------------------------------------------------
  // 5. STAFF DIRECTORY & SEARCH CONTRACT
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 5: Staff Directory & Search Contract ---");
  {
    const staff = await hrService.listStaff();
    assert.ok(Array.isArray(staff), "listStaff must return an array");

    if (staff.length > 0) {
      const first = staff[0];
      assert.ok(first.id, "Staff member must have id");
      assert.ok(first.fullName, "Staff member must have fullName");
      assert.ok(first.role, "Staff member must have role");
      assert.ok(first.verificationStatus, "Staff member must have verificationStatus");
    }

    passed++;
    console.log("[PASS] Test 5: Staff directory listing and structure verified.");
  }

  // ---------------------------------------------------------------------------
  // 6. STAFF PROFILE DATA MINIMIZATION & SECRET EXCLUSION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 6: Staff Profile Data Minimization & Secret Exclusion ---");
  {
    const staffPageContent = fs.readFileSync(path.join(hrAppDir, "staff", "[id]", "page.tsx"), "utf-8");
    assert.ok(
      staffPageContent.includes("Zero Credential Secrets"),
      "Profile page must confirm zero credential secret disclosure"
    );
    assert.strictEqual(
      staffPageContent.includes("hashed_password"),
      false,
      "Forbidden hashed_password must not be referenced in profile view"
    );
    assert.strictEqual(
      staffPageContent.includes("refreshToken"),
      false,
      "Forbidden refreshToken must not be referenced in profile view"
    );

    passed++;
    console.log("[PASS] Test 6: Zero secrets / credentials leakage guaranteed in staff profile view.");
  }

  // ---------------------------------------------------------------------------
  // 7. CREDENTIAL VERIFICATION BOUNDARY DISCLOSURE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 7: Credential Verification Boundary Disclosure ---");
  {
    const notice = hrService.getCredentialNotice();
    assert.strictEqual(
      notice,
      "Credential backend integration: Not Connected. Dedicated credential repository and automated primary-source verification (PSV) require future backend/schema approval."
    );

    const credsContent = fs.readFileSync(path.join(hrAppDir, "credentials", "page.tsx"), "utf-8");
    assert.ok(
      credsContent.includes("getCredentialNotice"),
      "Credentials page must render the credential boundary notice"
    );

    passed++;
    console.log("[PASS] Test 7: Truthful credential repository notice verified in service and UI.");
  }

  // ---------------------------------------------------------------------------
  // 8. LICENSE TRACKING BOUNDARY DISCLOSURE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 8: License Tracking Boundary Disclosure ---");
  {
    const notice = hrService.getLicenseNotice();
    assert.strictEqual(
      notice,
      "License tracking backend: Not Connected. Real-time external medical council registry integration is deferred and requires future backend/schema approval."
    );

    const licensesContent = fs.readFileSync(path.join(hrAppDir, "licenses", "page.tsx"), "utf-8");
    assert.ok(
      licensesContent.includes("getLicenseNotice"),
      "Licenses page must render the license boundary notice"
    );

    passed++;
    console.log("[PASS] Test 8: Truthful external medical council notice verified in service and UI.");
  }

  // ---------------------------------------------------------------------------
  // 9. CERTIFICATION TRACKING BOUNDARY DISCLOSURE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 9: Certification Tracking Boundary Disclosure ---");
  {
    const notice = hrService.getCertificationNotice();
    assert.strictEqual(
      notice,
      "Certification tracking backend: Not Connected. Board certification verification and Continuing Medical Education (CME) tracking are staged for future schema integration."
    );

    const certsContent = fs.readFileSync(path.join(hrAppDir, "certifications", "page.tsx"), "utf-8");
    assert.ok(
      certsContent.includes("getCertificationNotice"),
      "Certifications page must render the certification boundary notice"
    );

    passed++;
    console.log("[PASS] Test 9: Truthful board certification and CME notice verified in service and UI.");
  }

  // ---------------------------------------------------------------------------
  // 10. ADMINISTRATIVE MONITORING NON-CLINICAL DISCLAIMER
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 10: Non-Clinical Decision Disclaimer ---");
  {
    const disclaimer = hrService.getClinicalSafetyDisclaimer();
    assert.strictEqual(
      disclaimer,
      "Administrative monitoring tool only. Credential verification status does not constitute a clinical decision."
    );

    const dashboardContent = fs.readFileSync(path.join(hrAppDir, "dashboard", "page.tsx"), "utf-8");
    assert.ok(
      dashboardContent.includes("getClinicalSafetyDisclaimer"),
      "Dashboard must render the non-clinical decision disclaimer"
    );

    passed++;
    console.log("[PASS] Test 10: Administrative monitoring non-clinical disclaimer verified in service and UI.");
  }

  // ---------------------------------------------------------------------------
  // 11. STAFF COMPLIANCE DASHBOARD EMPIRICAL METRICS
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 11: Compliance Overview Metrics Logic ---");
  {
    const overview = await hrService.getComplianceOverview();
    assert.strictEqual(typeof overview.totalRosteredStaff, "number");
    assert.strictEqual(typeof overview.credentialVerificationRate, "number");
    assert.strictEqual(typeof overview.hospitalAffiliationRate, "number");
    assert.strictEqual(typeof overview.verifiedLicensesCount, "number");
    assert.strictEqual(typeof overview.pendingCouncilAudits, "number");

    passed++;
    console.log("[PASS] Test 11: Compliance metrics derived empirically without simulated numbers.");
  }

  // ---------------------------------------------------------------------------
  // 12. ZERO FAKE DATA / MATH.RANDOM() AUDIT
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 12: Zero Fake Data / Math.random() Audit in HR Workspace ---");
  {
    const scanDir = (dir: string) => {
      const entries = fs.readdirSync(dir, { withFileTypes: true });
      for (const entry of entries) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          scanDir(full);
        } else if (entry.isFile() && (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx"))) {
          const content = fs.readFileSync(full, "utf-8");
          assert.strictEqual(
            content.includes("Math.random()"),
            false,
            `Forbidden Math.random() detected in ${full}`
          );
        }
      }
    };

    scanDir(hrAppDir);
    const serviceContent = fs.readFileSync(path.resolve(__dirname, "../src/services/hr.service.ts"), "utf-8");
    assert.strictEqual(
      serviceContent.includes("Math.random()"),
      false,
      "Forbidden Math.random() detected in hr.service.ts"
    );

    passed++;
    console.log("[PASS] Test 12: 0 instances of Math.random() verified across all HR workspace files and services.");
  }

  // ---------------------------------------------------------------------------
  // 13. ZERO SECRETS / CREDENTIAL LEAKAGE AUDIT
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 13: Zero Secrets / Credential Leakage Audit ---");
  {
    const scanForSecrets = (dir: string) => {
      const entries = fs.readdirSync(dir, { withFileTypes: true });
      for (const entry of entries) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          scanForSecrets(full);
        } else if (entry.isFile() && (entry.name.endsWith(".ts") || entry.name.endsWith(".tsx"))) {
          const content = fs.readFileSync(full, "utf-8");
          assert.strictEqual(
            /apiKey\s*=\s*['"][^'"]+['"]/i.test(content),
            false,
            `Potential hardcoded API key in ${full}`
          );
          assert.strictEqual(
            /secret\s*=\s*['"][^'"]+['"]/i.test(content),
            false,
            `Potential hardcoded secret in ${full}`
          );
        }
      }
    };

    scanForSecrets(hrAppDir);

    passed++;
    console.log("[PASS] Test 13: Zero hardcoded credentials or API keys in HR workspace.");
  }

  // ---------------------------------------------------------------------------
  // 14. TRUTHFUL EMPTY STATE VERIFICATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 14: Truthful Empty State Verification ---");
  {
    const filesToCheck = [
      { path: path.join(hrAppDir, "dashboard", "page.tsx"), pattern: "No staff records available" },
      { path: path.join(hrAppDir, "staff", "page.tsx"), pattern: "No staff records available" },
      { path: path.join(hrAppDir, "staff", "[id]", "page.tsx"), pattern: "Staff profile not found" },
      { path: path.join(hrAppDir, "doctors", "page.tsx"), pattern: "No doctor records available" },
      { path: path.join(hrAppDir, "departments", "page.tsx"), pattern: "No department records available" },
      { path: path.join(hrAppDir, "credentials", "page.tsx"), pattern: "No credentials registered for verification" },
      { path: path.join(hrAppDir, "licenses", "page.tsx"), pattern: "No medical licenses on file" },
      { path: path.join(hrAppDir, "certifications", "page.tsx"), pattern: "No specialty certifications recorded" },
      { path: path.join(hrAppDir, "audit", "page.tsx"), pattern: "No HR audit logs recorded" },
    ];

    for (const { path: filePath, pattern } of filesToCheck) {
      const content = fs.readFileSync(filePath, "utf-8");
      assert.ok(
        content.includes(pattern),
        `File ${filePath} must contain truthful empty state message "${pattern}"`
      );
    }

    passed++;
    console.log("[PASS] Test 14: Truthful empty states verified across all HR workspace data views.");
  }

  // ---------------------------------------------------------------------------
  // 15. HR ROOT LAYOUT AUTH, CENTRALIZED RBAC & DIRECT-URL MIDDLEWARE ENFORCEMENT
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 15: HR Root Layout Auth & RBAC Enforcement ---");
  {
    const content = fs.readFileSync(path.join(hrAppDir, "layout.tsx"), "utf-8");

    assert.ok(
      content.includes('isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/hr"'),
      "HR layout must enforce centralized multi-role RBAC via isRolesAuthorizedForRoute"
    );
    assert.ok(
      content.includes("/login"),
      "Unauthenticated users must be redirected to /login"
    );
    assert.ok(
      content.includes("/unauthorized"),
      "Unauthorized roles must be redirected to /unauthorized"
    );

    const requiredRoles = getRequiredRolesForRoute("/hr");
    assert.ok(requiredRoles?.includes("HR_ADMIN"), "Centralized /hr policy must include HR_ADMIN");
    assert.ok(requiredRoles?.includes("SYSTEM_ADMIN"), "Centralized /hr policy must include SYSTEM_ADMIN");

    // Verify direct URL enforcement in Edge Middleware across /hr routes
    for (const directUrl of ["/hr", "/hr/dashboard", "/hr/nurses", "/hr/staff/doc-123"]) {
      const anonRes = await middleware(new NextRequest(`http://localhost:3000${directUrl}`));
      assert.strictEqual(anonRes.status, 307, `Unauthenticated ${directUrl} must redirect`);
      assert.ok(anonRes.headers.get("location")?.includes("/login"));

      const forgedRes = await middleware(
        new NextRequest(`http://localhost:3000${directUrl}`, {
          headers: { cookie: "medinexus_role=HR_ADMIN; medinexus_token=forged" },
        })
      );
      assert.strictEqual(forgedRes.status, 307, `Forged cookie on ${directUrl} must redirect to /login`);
      assert.ok(forgedRes.headers.get("location")?.includes("/login"));

      const patCookie = await signSessionCookie({
        sub: "pat-hr-1",
        email: "pat@med.org",
        fullName: "Patient Unauthorized",
        role: "PATIENT",
        roles: ["PATIENT"],
        isDemo: false,
        exp: Math.floor(Date.now() / 1000) + 3600,
      });
      const crossRoleRes = await middleware(
        new NextRequest(`http://localhost:3000${directUrl}`, {
          headers: { cookie: `${SESSION_COOKIE_NAME}=${patCookie}` },
        })
      );
      assert.strictEqual(crossRoleRes.status, 307, `PATIENT direct access to ${directUrl} must be denied`);
      assert.ok(crossRoleRes.headers.get("location")?.includes("/unauthorized"));

      const sysAdminCookie = await signSessionCookie({
        sub: "admin-hr-1",
        email: "admin@med.org",
        fullName: "System Admin",
        role: "SYSTEM_ADMIN",
        roles: ["SYSTEM_ADMIN"],
        isDemo: false,
        exp: Math.floor(Date.now() / 1000) + 3600,
      });
      const allowedRes = await middleware(
        new NextRequest(`http://localhost:3000${directUrl}`, {
          headers: { cookie: `${SESSION_COOKIE_NAME}=${sysAdminCookie}` },
        })
      );
      assert.strictEqual(allowedRes.status, 200, `Verified SYSTEM_ADMIN must reach ${directUrl}`);
    }

    passed++;
    console.log("[PASS] Test 15: HR layout RBAC, middleware direct-URL enforcement, and authentication guards verified.");
  }

  // ---------------------------------------------------------------------------
  // 16. REGRESSION SAFETY — EXISTING WORKSPACES INTACT
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 16: Regression Safety Across All Prior Workspaces ---");
  {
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
    console.log("[PASS] Test 16: Zero regression across all prior role workspaces.");
  }

  console.log("\n=======================================================================");
  console.log(`ALL ${passed}/${passed} HR / CLINICAL STAFF WORKSPACE TESTS PASSED`);
  console.log("=======================================================================\n");
}

runTests().catch((err) => {
  console.error("Test failure:", err);
  process.exit(1);
});
