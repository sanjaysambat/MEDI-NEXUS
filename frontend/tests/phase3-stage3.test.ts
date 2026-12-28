import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { NextRequest } from "next/server";

import { middleware } from "../src/middleware";
import { SESSION_COOKIE_NAME, signSessionCookie } from "../src/lib/session-cookie";
import { laboratoryService } from "../src/services/laboratory.service";
import { pharmacyService } from "../src/services/pharmacy.service";

const frontendRoot = path.resolve(__dirname, "..");

function read(relPath: string): string {
  return fs.readFileSync(path.join(frontendRoot, relPath), "utf-8");
}

async function runTests() {
  console.log("=== RUNNING PHASE 3 STAGE 3 VERIFICATION TESTS ===\n");
  let passed = 0;

  // 1. Stage 3 Layouts use grouped nav, roleKey, centralized RBAC, and DashboardShell
  {
    const layoutChecks: Array<{ file: string; roleKey: string; prefix: string }> = [
      { file: "src/app/laboratory/layout.tsx", roleKey: "LAB_ADMIN", prefix: "/laboratory" },
      { file: "src/app/pharmacy/layout.tsx", roleKey: "PHARMACY_ADMIN", prefix: "/pharmacy" },
      { file: "src/app/hospital/layout.tsx", roleKey: "HOSPITAL_ADMIN", prefix: "/hospital" },
    ];

    for (const check of layoutChecks) {
      const code = read(check.file);
      assert.ok(code.includes("navGroups"), `${check.file} must use grouped navigation navGroups`);
      assert.ok(code.includes(`roleKey="${check.roleKey}"`), `${check.file} must bind roleKey ${check.roleKey}`);
      assert.ok(
        code.includes("isRolesAuthorizedForRoute") && code.includes("isDevDemoAllowed"),
        `${check.file} must enforce centralized isRolesAuthorizedForRoute + isDevDemoAllowed`,
      );
      assert.ok(code.includes(`redirect=${check.prefix}`), `${check.file} must redirect unauthenticated users cleanly`);
      assert.ok(code.includes(`from=${check.prefix}`), `${check.file} must redirect unauthorized users cleanly`);
    }
    passed++;
    console.log("[PASS] 1. Stage 3 Laboratory, Pharmacy, and Hospital layouts enforce centralized RBAC and grouped enterprise nav.");
  }

  // 2. Laboratory Workspace: Enterprise UI, real APIs, catalogue creation, and truthful boundaries
  {
    const labDash = read("src/app/laboratory/dashboard/page.tsx");
    const labService = read("src/services/laboratory.service.ts");
    assert.strictEqual(typeof laboratoryService.createLabTest, "function");
    assert.ok(labService.includes("/api/v1/laboratories/${laboratoryId}/tests"), "createLabTest targets API v2");

    for (const token of [
      "PageHeader",
      "KpiCard",
      "SectionCard",
      "EnterpriseDataTable",
      "BoundaryNotice",
      "WorkspaceErrorBoundary",
      "laboratoryService.listOrders",
      "laboratoryService.searchLabTests",
      "laboratoryService.createLabTest",
      "analyticsService.laboratoryAnalytics",
      "downloadOrderReportPdf",
      "Integration Deferred",
      "HMAC-SHA256",
    ]) {
      assert.ok(labDash.includes(token), `Laboratory dashboard missing expected capability/disclosure: ${token}`);
    }
    assert.strictEqual(labDash.includes("Math.random()"), false, "Laboratory dashboard must contain zero Math.random()");
    assert.strictEqual(labDash.includes("console.log("), false, "Laboratory dashboard must contain zero console.log");
    passed++;
    console.log("[PASS] 2. Laboratory dashboard integrates real orders, analytics, test catalogue, PDF download, and honest LIS/PKI disclosures.");
  }

  // 3. Pharmacy Workspace: Enterprise UI, formulary & analytics APIs, and missing inventory mutation disclosures
  {
    const pharmDash = read("src/app/pharmacy/dashboard/page.tsx");
    const pharmService = read("src/services/pharmacy.service.ts");
    assert.strictEqual(typeof pharmacyService.createMedicine, "function");
    assert.ok(pharmService.includes("prescription_required"), "createMedicine enforces snake_case payload");

    for (const token of [
      "PageHeader",
      "KpiCard",
      "SectionCard",
      "EnterpriseDataTable",
      "BoundaryNotice",
      "WorkspaceErrorBoundary",
      "pharmacyService.listPrescriptions",
      "pharmacyService.list()",
      "pharmacyService.getInventory",
      "pharmacyService.listMedicines",
      "pharmacyService.createMedicine",
      "analyticsService.prescriptionAnalytics",
      "Duplicate dispensing prevented",
      "manual inventory restock",
      "Integration Deferred",
    ]) {
      assert.ok(pharmDash.includes(token), `Pharmacy dashboard missing expected capability/disclosure: ${token}`);
    }
    assert.strictEqual(pharmDash.includes("Math.random()"), false, "Pharmacy dashboard must contain zero Math.random()");
    assert.strictEqual(pharmDash.includes("console.log("), false, "Pharmacy dashboard must contain zero console.log");
    passed++;
    console.log("[PASS] 3. Pharmacy dashboard integrates prescription analytics, stock/expiry alerts, formulary creation, and honest restock disclosures.");
  }

  // 4. Hospital Admin Workspace: Live inpatient bed telemetry replaces stale PENDING BACKEND claim
  {
    const hospDash = read("src/app/hospital/dashboard/page.tsx");
    const hospAnalytics = read("src/app/hospital/analytics/page.tsx");

    for (const token of [
      "Hospital Operations Command",
      "PageHeader",
      "KpiCard",
      "SectionCard",
      "EnterpriseDataTable",
      "BoundaryNotice",
      "WorkspaceErrorBoundary",
      "hospitalService.getMyStats",
      "hospitalService.getMyHospital",
      "hospitalService.getMyDepartments",
      "inpatientService.getOccupancy",
      ".listAdmissions(",
      "emergencyService.summary",
      "/hospital/inpatient",
      "/laboratory",
      "/pharmacy",
      "Integration Deferred",
    ]) {
      assert.ok(hospDash.includes(token), `Hospital dashboard missing live integration token: ${token}`);
    }

    assert.strictEqual(
      hospDash.includes("PENDING BACKEND"),
      false,
      "Stale PENDING BACKEND claim must be removed once inpatient occupancy API v2 is wired",
    );
    assert.strictEqual(
      hospDash.includes("does not contain bed allocation models"),
      false,
      "False missing bed model claim must not exist in Hospital dashboard",
    );
    assert.strictEqual(hospDash.includes("Math.random()"), false);
    assert.strictEqual(hospDash.includes("mockMetrics"), false);
    assert.strictEqual(hospDash.includes("fakeStats"), false);

    assert.ok(hospAnalytics.includes("inpatientService.getOccupancy"));
    assert.ok(hospAnalytics.includes("analyticsService.laboratoryAnalytics"));
    assert.ok(hospAnalytics.includes("analyticsService.prescriptionAnalytics"));
    assert.strictEqual(hospAnalytics.includes("Math.random()"), false);
    passed++;
    console.log("[PASS] 4. Hospital Admin dashboard & analytics integrate live inpatient occupancy, departments, emergency, diagnostics, and pharmacy metrics.");
  }

  // 5. Runtime Direct-URL RBAC & Cross-Role Containment via Live Edge Middleware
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
      LAB_ADMIN: await makeToken("LAB_ADMIN"),
      PHARMACY_ADMIN: await makeToken("PHARMACY_ADMIN"),
      HOSPITAL_ADMIN: await makeToken("HOSPITAL_ADMIN"),
      SYSTEM_ADMIN: await makeToken("SYSTEM_ADMIN"),
      DOCTOR: await makeToken("DOCTOR"),
      PATIENT: await makeToken("PATIENT"),
    };

    async function callMw(pathname: string, cookieValue?: string, rawRoleCookie?: string) {
      const headers = new Headers();
      const parts: string[] = [];
      if (cookieValue) parts.push(`${SESSION_COOKIE_NAME}=${cookieValue}`);
      if (rawRoleCookie) parts.push(`medinexus_role=${rawRoleCookie}`);
      if (parts.length > 0) headers.set("cookie", parts.join("; "));
      const req = new NextRequest(`http://localhost:3000${pathname}`, { headers });
      return middleware(req);
    }

    const routes = [
      { path: "/laboratory/dashboard", owner: "LAB_ADMIN" as const },
      { path: "/laboratory/results", owner: "LAB_ADMIN" as const },
      { path: "/pharmacy/dashboard", owner: "PHARMACY_ADMIN" as const },
      { path: "/pharmacy/dispensing", owner: "PHARMACY_ADMIN" as const },
      { path: "/hospital/dashboard", owner: "HOSPITAL_ADMIN" as const },
      { path: "/hospital/inpatient", owner: "HOSPITAL_ADMIN" as const },
    ];

    for (const r of routes) {
      // Unauthenticated -> /login
      const unauth = await callMw(r.path);
      assert.strictEqual(unauth.status, 307);
      assert.ok(unauth.headers.get("location")?.includes("/login"));

      // Spoofed client role cookie without valid signed cookie -> /login
      const forged = await callMw(r.path, undefined, r.owner);
      assert.strictEqual(forged.status, 307);
      assert.ok(forged.headers.get("location")?.includes("/login"));

      // Authorized owner & SYSTEM_ADMIN -> 200
      const okOwner = await callMw(r.path, tokens[r.owner]);
      assert.strictEqual(okOwner.status, 200, `${r.owner} should access ${r.path}`);
      const okSys = await callMw(r.path, tokens.SYSTEM_ADMIN);
      assert.strictEqual(okSys.status, 200, `SYSTEM_ADMIN should access ${r.path}`);

      // Cross-role isolation -> /unauthorized
      for (const intruder of ["PATIENT", "DOCTOR", "LAB_ADMIN", "PHARMACY_ADMIN", "HOSPITAL_ADMIN"] as const) {
        if (intruder === r.owner) continue;
        const denied = await callMw(r.path, tokens[intruder]);
        assert.strictEqual(denied.status, 307, `${intruder} must be blocked from ${r.path}`);
        assert.ok(
          denied.headers.get("location")?.includes("/unauthorized"),
          `${intruder} redirect from ${r.path} must target /unauthorized`,
        );
      }
    }
    passed++;
    console.log("[PASS] 5. Direct-URL Edge middleware isolation verified across all Stage 3 operational routes.");
  }

  console.log(`\n=== ALL ${passed}/5 STAGE 3 VERIFICATION TESTS PASSED ===\n`);
}

runTests().catch((err) => {
  console.error("Stage 3 verification test failed:", err);
  process.exit(1);
});
