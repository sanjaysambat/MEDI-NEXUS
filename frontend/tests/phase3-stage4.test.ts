import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { NextRequest } from "next/server";

import { middleware } from "../src/middleware";
import { SESSION_COOKIE_NAME, signSessionCookie } from "../src/lib/session-cookie";

const frontendRoot = path.resolve(__dirname, "..");

function read(relPath: string): string {
  return fs.readFileSync(path.join(frontendRoot, relPath), "utf-8");
}

async function runTests() {
  console.log("=== RUNNING PHASE 3 STAGE 4 VERIFICATION TESTS ===\n");
  let passed = 0;

  // 1. All 6 Stage 4 layouts enforce centralized RBAC, navGroups, roleKey, and light enterprise shell
  {
    const layouts: Array<{ file: string; roleKey: string; disallowedPattern?: string }> = [
      { file: "src/app/hr/layout.tsx", roleKey: "HR_ADMIN" },
      { file: "src/app/employee/layout.tsx", roleKey: "EMPLOYEE" },
      { file: "src/app/insurance/layout.tsx", roleKey: "INSURANCE_AGENT", disallowedPattern: "HOSPITAL_ADMIN" },
      { file: "src/app/government/layout.tsx", roleKey: "GOVERNMENT" },
      { file: "src/app/quality/layout.tsx", roleKey: "QUALITY_ADMIN" },
      { file: "src/app/admin/layout.tsx", roleKey: "SYSTEM_ADMIN" },
    ];

    for (const l of layouts) {
      const code = read(l.file);
      assert.ok(code.includes("navGroups"), `${l.file} must use grouped navGroups`);
      assert.ok(code.includes(l.roleKey), `${l.file} must bind roleKey ${l.roleKey}`);
      assert.ok(code.includes('variant="light"'), `${l.file} must use light Stage 1 DashboardShell`);
      assert.ok(
        code.includes("isRolesAuthorizedForRoute") && code.includes("isDevDemoAllowed"),
        `${l.file} must enforce centralized isRolesAuthorizedForRoute + isDevDemoAllowed`,
      );
      if (l.disallowedPattern) {
        assert.strictEqual(
          code.includes(l.disallowedPattern),
          false,
          `${l.file} must not hardcode unauthorized role ${l.disallowedPattern}`,
        );
      }
    }
    passed++;
    console.log("[PASS] 1. All 6 Stage 4 layouts enforce centralized RBAC, grouped navGroups, roleKey accents, and light shell.");
  }

  // 2. All 6 Stage 4 dashboards adopt enterprise primitives cleanly with zero mock random telemetry
  {
    const dashboards = [
      {
        file: "src/app/hr/dashboard/page.tsx",
        requiredTokens: [
          "hrService.getDashboardMetrics",
          "hrService.listStaff",
          "Backend Missing",
          "Integration Deferred",
        ],
      },
      {
        file: "src/app/employee/dashboard/page.tsx",
        requiredTokens: [
          "employeeService.getMyProfile",
          "employeeService.getMyEmployment",
          "employeeService.getMyNotifications",
          "Backend Missing",
        ],
      },
      {
        file: "src/app/insurance/dashboard/page.tsx",
        requiredTokens: [
          "Insurance Command Dashboard",
          "insuranceService.summary",
          "analyticsService.insuranceAnalytics",
          "Automated Fraud/Risk Scoring:",
          "Clearinghouse Settlement:",
          "Not Connected",
        ],
      },
      {
        file: "src/app/government/dashboard/page.tsx",
        requiredTokens: [
          "Government Healthcare Dashboard",
          "governmentService.schemes",
          "governmentService.hospitals",
          "governmentService.resources",
          "Aadhaar / PM-JAY / DigiLocker",
          "Backend Missing",
        ],
      },
      {
        file: "src/app/quality/dashboard/page.tsx",
        requiredTokens: [
          "qualityService.getDashboardMetrics",
          "qualityService.listClinicalAudits",
          "readiness tracking",
          "Backend Missing",
          "Integration Deferred",
        ],
      },
      {
        file: "src/app/admin/dashboard/page.tsx",
        requiredTokens: [
          "Super Admin Command Center",
          "Platform Governance Dashboard",
          "adminService.getSystemSummary",
          "adminService.getSystemHealth",
          "adminService.getAuditLogs",
          "Backend Missing",
          "Not Connected",
        ],
      },
    ];

    const sharedPrimitives = [
      "PageHeader",
      "KpiCard",
      "SectionCard",
      "EnterpriseDataTable",
      "BoundaryNotice",
      "WorkspaceErrorBoundary",
      "StatusPill",
    ];

    for (const d of dashboards) {
      const code = read(d.file);
      for (const p of sharedPrimitives) {
        assert.ok(code.includes(p), `${d.file} must reuse enterprise primitive ${p}`);
      }
      for (const token of d.requiredTokens) {
        assert.ok(code.includes(token), `${d.file} missing required token/disclosure: ${token}`);
      }
      assert.strictEqual(code.includes("Math.random()"), false, `${d.file} must not use Math.random()`);
      assert.strictEqual(code.includes("console.log("), false, `${d.file} must not leave console.log`);
    }
    passed++;
    console.log("[PASS] 2. All 6 Stage 4 dashboards reuse Stage 1 enterprise primitives and real API v2 bindings honestly.");
  }

  // 3. Live Edge Middleware Direct-URL Isolation across Stage 4 Routes
  {
    const now = Math.floor(Date.now() / 1000);
    const makeToken = (role: string, isDemo = false) =>
      signSessionCookie({
        sub: `u-${role.toLowerCase()}`,
        email: `${role.toLowerCase()}@med.org`,
        fullName: `${role} User`,
        role,
        roles: [role],
        isDemo,
        exp: now + 3600,
      });

    const tokens = {
      PATIENT: await makeToken("PATIENT"),
      DOCTOR: await makeToken("DOCTOR"),
      HOSPITAL_ADMIN: await makeToken("HOSPITAL_ADMIN"),
      INSURANCE_AGENT: await makeToken("INSURANCE_AGENT"),
      SYSTEM_ADMIN: await makeToken("SYSTEM_ADMIN"),
      HR_DEMO: await makeToken("HR_ADMIN", true),
      QUALITY_NON_DEMO: await makeToken("QUALITY_ADMIN", false),
    };

    async function callMw(pathname: string, cookieValue?: string, forgedRole?: string) {
      const headers = new Headers();
      const parts: string[] = [];
      if (cookieValue) parts.push(`${SESSION_COOKIE_NAME}=${cookieValue}`);
      if (forgedRole) parts.push(`medinexus_role=${forgedRole}`);
      if (parts.length > 0) headers.set("cookie", parts.join("; "));
      const req = new NextRequest(`http://localhost:3000${pathname}`, { headers });
      return middleware(req);
    }

    const restrictedRoutes = [
      "/hr/dashboard",
      "/quality/dashboard",
      "/admin/dashboard",
      "/admin/users",
      "/insurance/dashboard",
      "/government/dashboard",
      "/government/admin",
    ];

    // Unauthenticated and forged role cookies denied
    for (const route of restrictedRoutes) {
      const unauth = await callMw(route);
      assert.strictEqual(unauth.status, 307);
      assert.ok(unauth.headers.get("location")?.includes("/login"));

      const forged = await callMw(route, undefined, "SYSTEM_ADMIN");
      assert.strictEqual(forged.status, 307);
      assert.ok(forged.headers.get("location")?.includes("/login"));

      const patientDenied = await callMw(route, tokens.PATIENT);
      assert.strictEqual(patientDenied.status, 307, `PATIENT blocked on ${route}`);
      assert.ok(patientDenied.headers.get("location")?.includes("/unauthorized"));
    }

    // Employee routes allow canonical workforce roles, block PATIENT
    assert.strictEqual((await callMw("/employee/dashboard", tokens.DOCTOR)).status, 200);
    assert.strictEqual((await callMw("/employee/dashboard", tokens.INSURANCE_AGENT)).status, 200);
    assert.strictEqual((await callMw("/employee/dashboard", tokens.SYSTEM_ADMIN)).status, 200);
    const patientEmpDenied = await callMw("/employee/dashboard", tokens.PATIENT);
    assert.strictEqual(patientEmpDenied.status, 307);
    assert.ok(patientEmpDenied.headers.get("location")?.includes("/unauthorized"));

    // Insurance agent allowed on /insurance/dashboard and /insurance/claims, Hospital Admin blocked
    assert.strictEqual((await callMw("/insurance/dashboard", tokens.INSURANCE_AGENT)).status, 200);
    assert.strictEqual((await callMw("/insurance/claims", tokens.INSURANCE_AGENT)).status, 200);
    const hospInsDenied = await callMw("/insurance/dashboard", tokens.HOSPITAL_ADMIN);
    assert.strictEqual(hospInsDenied.status, 307);
    assert.ok(hospInsDenied.headers.get("location")?.includes("/unauthorized"));

    // Government hub allows PATIENT & SYSTEM_ADMIN, but /government/dashboard only allows SYSTEM_ADMIN
    assert.strictEqual((await callMw("/government", tokens.PATIENT)).status, 200);
    assert.strictEqual((await callMw("/government/dashboard", tokens.SYSTEM_ADMIN)).status, 200);
    assert.strictEqual((await callMw("/government/dashboard", tokens.INSURANCE_AGENT)).status, 307);

    // Non-canonical QUALITY_ADMIN without demo flag is rejected at session verification -> /login
    const nonDemoQuality = await callMw("/quality/dashboard", tokens.QUALITY_NON_DEMO);
    assert.strictEqual(nonDemoQuality.status, 307);
    assert.ok(nonDemoQuality.headers.get("location")?.includes("/login"));

    // SYSTEM_ADMIN admitted to /hr, /quality, /admin, /insurance, /government
    for (const r of restrictedRoutes) {
      assert.strictEqual((await callMw(r, tokens.SYSTEM_ADMIN)).status, 200, `SYSTEM_ADMIN allowed on ${r}`);
    }

    passed++;
    console.log("[PASS] 3. Direct-URL Edge middleware enforces strict Stage 4 cross-role and non-canonical boundaries.");
  }

  console.log(`\n=== ALL ${passed}/3 STAGE 4 VERIFICATION TESTS PASSED ===\n`);
}

runTests().catch((err) => {
  console.error("Stage 4 verification test failed:", err);
  process.exit(1);
});
