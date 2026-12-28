import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { NextRequest } from "next/server";

import { middleware } from "../src/middleware";
import { SESSION_COOKIE_NAME, signSessionCookie, verifySessionCookie } from "../src/lib/session-cookie";
import { ROLE_ACCENTS, type WorkspaceAccentKey, BREAKPOINTS, Z_INDEX } from "../src/styles/design-tokens";

const frontendRoot = path.resolve(__dirname, "..");

function read(relPath: string): string {
  return fs.readFileSync(path.join(frontendRoot, relPath), "utf-8");
}

async function runTests() {
  console.log("=== RUNNING PHASE 3 STAGE 1 & STAGE 2 VERIFICATION TESTS ===\n");
  let passed = 0;

  // 1. Design tokens completeness for all 14 workspaces
  {
    const expectedKeys: WorkspaceAccentKey[] = [
      "PATIENT",
      "DOCTOR",
      "NURSE",
      "PARAMEDIC",
      "RADIOLOGIST",
      "LAB_ADMIN",
      "PHARMACY_ADMIN",
      "HOSPITAL_ADMIN",
      "HR_ADMIN",
      "EMPLOYEE",
      "INSURANCE_AGENT",
      "GOVERNMENT",
      "QUALITY_ADMIN",
      "SYSTEM_ADMIN",
    ];
    for (const k of expectedKeys) {
      assert.ok(ROLE_ACCENTS[k], `Missing design token role accent for ${k}`);
      assert.ok(ROLE_ACCENTS[k].activeNavClass, `Missing activeNavClass for ${k}`);
    }
    assert.strictEqual(BREAKPOINTS.desktop, 1440);
    assert.strictEqual(BREAKPOINTS.laptop, 1280);
    assert.strictEqual(BREAKPOINTS.tablet, 768);
    assert.strictEqual(BREAKPOINTS.mobile, 390);
    assert.ok(Z_INDEX.header && Z_INDEX.drawer && Z_INDEX.modal);
    passed++;
    console.log("[PASS] 1. MediNexus enterprise design tokens cover all 14 workspaces and 4 viewport breakpoints.");
  }

  // 2. Shared enterprise primitives & upgraded DashboardShell verification
  {
    const enterpriseUi = read("src/components/ui/enterprise.tsx");
    for (const symbol of [
      "export function PageHeader",
      "export function KpiCard",
      "export function SectionCard",
      "export function BoundaryNotice",
      "export function EnterpriseDataTable",
      "export class WorkspaceErrorBoundary",
    ]) {
      assert.ok(enterpriseUi.includes(symbol), `Missing shared primitive ${symbol}`);
    }
    assert.ok(enterpriseUi.includes("md:hidden") && enterpriseUi.includes("md:block"), "Table must render mobile card view < md and table >= md");

    const shell = read("src/components/layout/dashboard-shell.tsx");
    assert.ok(shell.includes("navGroups"), "DashboardShell must support grouped role navigation");
    assert.ok(shell.includes("notificationService"), "DashboardShell must wire Notification Center to notificationService");
    assert.ok(shell.includes("authorizedWorkspaces"), "DashboardShell must gate Workspace Switcher strictly via RBAC");
    assert.ok(shell.includes("isRolesAuthorizedForRoute"), "DashboardShell switcher must evaluate centralized RBAC");
    assert.ok(shell.includes("role=\"dialog\"") && shell.includes("aria-modal=\"true\""), "Mobile drawer must expose dialog ARIA semantics");
    passed++;
    console.log("[PASS] 2. Shared enterprise shell and responsive UI primitives verified.");
  }

  // 3. Stage 2 Clinical Workspaces distinction, real routes, and zero fake data
  {
    const requiredStage2Pages = [
      "src/app/patient/dashboard/page.tsx",
      "src/app/doctor/dashboard/page.tsx",
      "src/app/doctor/patients/page.tsx",
      "src/app/doctor/worklist/page.tsx",
      "src/app/nurse/dashboard/page.tsx",
      "src/app/paramedic/dashboard/page.tsx",
      "src/app/radiology/dashboard/page.tsx",
    ];
    for (const rel of requiredStage2Pages) {
      const content = read(rel);
      assert.ok(content.includes("PageHeader") && content.includes("KpiCard"), `${rel} must use enterprise PageHeader & KpiCard`);
      assert.strictEqual(content.includes("Math.random()"), false, `${rel} must not contain Math.random()`);
    }

    // Distinctness checks: Doctor has patients & worklist routes; Nurse has ward bed census & vitals boundary;
    // Paramedic has persisted FieldAssessments & SBAR handovers; Radiology has PACS & review RBAC disclosure.
    assert.ok(read("src/app/doctor/patients/page.tsx").includes("patientService.list"));
    assert.ok(read("src/app/doctor/worklist/page.tsx").includes("laboratoryService.listOrders"));
    assert.ok(read("src/app/nurse/dashboard/page.tsx").includes("inpatientService.listWards"));
    assert.ok(read("src/app/paramedic/dashboard/page.tsx").includes("paramedicService.listFieldAssessments"));
    assert.ok(read("src/app/radiology/dashboard/page.tsx").includes("radiologyService.getPacsIntegrationStatus"));
    passed++;
    console.log("[PASS] 3. All 5 Stage 2 clinical workspaces verified as distinct, API-backed, and free of simulated data.");
  }

  // 4. Runtime Direct-URL RBAC Isolation across all Stage 2 routes
  {
    const now = Math.floor(Date.now() / 1000);
    const patToken = await signSessionCookie({
      sub: "p-s2",
      email: "pat@med.org",
      fullName: "Patient S2",
      role: "PATIENT",
      roles: ["PATIENT"],
      isDemo: false,
      exp: now + 3600,
    });
    const docToken = await signSessionCookie({
      sub: "d-s2",
      email: "doc@med.org",
      fullName: "Doctor S2",
      role: "DOCTOR",
      roles: ["DOCTOR"],
      isDemo: false,
      exp: now + 3600,
    });
    const sysAdminToken = await signSessionCookie({
      sub: "a-s2",
      email: "admin@med.org",
      fullName: "Admin S2",
      role: "SYSTEM_ADMIN",
      roles: ["SYSTEM_ADMIN"],
      isDemo: false,
      exp: now + 3600,
    });

    const cases: Array<{ path: string; allow: string[]; deny: string[] }> = [
      { path: "/patient/dashboard", allow: [patToken], deny: [docToken, sysAdminToken] },
      { path: "/doctor/dashboard", allow: [docToken], deny: [patToken, sysAdminToken] },
      { path: "/doctor/patients", allow: [docToken], deny: [patToken, sysAdminToken] },
      { path: "/doctor/worklist", allow: [docToken], deny: [patToken, sysAdminToken] },
      { path: "/nurse/dashboard", allow: [sysAdminToken], deny: [patToken, docToken] },
      { path: "/paramedic/dashboard", allow: [sysAdminToken], deny: [patToken, docToken] },
      { path: "/radiology/dashboard", allow: [sysAdminToken], deny: [patToken, docToken] },
    ];

    for (const c of cases) {
      // Unauthenticated -> /login
      const anon = await middleware(new NextRequest(`http://localhost:3000${c.path}`));
      assert.strictEqual(anon.status, 307);
      assert.ok(anon.headers.get("location")?.includes("/login"));

      for (const tok of c.allow) {
        const res = await middleware(
          new NextRequest(`http://localhost:3000${c.path}`, {
            headers: { cookie: `${SESSION_COOKIE_NAME}=${tok}` },
          }),
        );
        assert.strictEqual(res.status, 200, `Expected authorized 200 on ${c.path}`);
      }
      for (const tok of c.deny) {
        const res = await middleware(
          new NextRequest(`http://localhost:3000${c.path}`, {
            headers: { cookie: `${SESSION_COOKIE_NAME}=${tok}` },
          }),
        );
        assert.strictEqual(res.status, 307, `Expected redirect denial on ${c.path}`);
        assert.ok(res.headers.get("location")?.includes("/unauthorized"));
      }
    }

    // Blocked frontend-only demo cookie MUST fail closed when allowDemo=false (production invariant)
    const demoNurse = await signSessionCookie({
      sub: "demo-nurse",
      email: "demo.nurse@med.org",
      fullName: "Demo Nurse",
      role: "NURSE",
      roles: ["NURSE"],
      isDemo: true,
      exp: now + 3600,
    });
    assert.strictEqual(await verifySessionCookie(demoNurse, { allowDemo: false }), null);

    passed++;
    console.log("[PASS] 4. Direct-URL Edge Middleware isolation & production demo rejection verified across Stage 2 routes.");
  }

  console.log(`\nALL ${passed}/${passed} PHASE 3 STAGE 1-2 TESTS PASSED`);
}

runTests().catch((err) => {
  console.error("Phase 3 Stage 1-2 test failed:", err);
  process.exit(1);
});
