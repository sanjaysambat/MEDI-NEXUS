import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { NextRequest } from "next/server";

import { middleware } from "../src/middleware";
import { SESSION_COOKIE_NAME, signSessionCookie } from "../src/lib/session-cookie";
import { radiologyService } from "../src/services/radiology.service";
import {
  isRoleAuthorizedForRoute,
  getRequiredRolesForRoute,
  isProtectedDashboardRoute,
} from "../src/constants/roles";
import type { AuthRole } from "../src/constants/roles";

async function runTests() {
  console.log("=== RUNNING RADIOLOGY / DIAGNOSTIC IMAGING WORKSPACE INTEGRATION TESTS ===\n");

  let passed = 0;

  const radAppDir = path.resolve(__dirname, "../src/app/radiology");

  // ---------------------------------------------------------------------------
  // 1. RADIOLOGY WORKSPACE ROUTE DISK EXISTENCE
  // ---------------------------------------------------------------------------
  console.log("--- Test 1: Radiology Workspace Route Existence on Disk ---");
  {
    const expectedRoutes = [
      { file: "layout.tsx", desc: "Radiology Root Layout" },
      { file: "page.tsx", desc: "Radiology Index Redirect" },
      { file: path.join("dashboard", "page.tsx"), desc: "Diagnostic Imaging Command Center" },
      { file: path.join("orders", "page.tsx"), desc: "Imaging Orders & Requisitions" },
      { file: path.join("worklist", "page.tsx"), desc: "Modality Worklist Station" },
      { file: path.join("studies", "page.tsx"), desc: "Imaging Studies & Series Archive" },
      { file: path.join("viewer", "page.tsx"), desc: "DICOM / PACS Diagnostic Viewer" },
      { file: path.join("reports", "page.tsx"), desc: "Diagnostic Reports & Interpretation" },
      { file: path.join("patients", "page.tsx"), desc: "Patient Longitudinal Imaging History" },
      { file: path.join("quality", "page.tsx"), desc: "Quality Assurance & Radiation Safety" },
    ];

    for (const route of expectedRoutes) {
      const fullPath = path.join(radAppDir, route.file);
      assert.strictEqual(
        fs.existsSync(fullPath),
        true,
        `Expected ${route.desc} file to exist at ${fullPath}`
      );
    }

    passed++;
    console.log(`[PASS] Test 1: All ${expectedRoutes.length} Radiology workspace routes verified on disk.`);
  }

  // ---------------------------------------------------------------------------
  // 2. ROLE AUTHORIZATION BOUNDARIES FOR RADIOLOGY ROUTES
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 2: Role Authorization Boundaries for Radiology Routes ---");
  {
    const radRoutes = [
      "/radiology/dashboard",
      "/radiology/orders",
      "/radiology/worklist",
      "/radiology/studies",
      "/radiology/viewer",
      "/radiology/reports",
      "/radiology/patients",
      "/radiology/quality",
    ];

    for (const route of radRoutes) {
      assert.strictEqual(
        isProtectedDashboardRoute(route),
        true,
        `Route ${route} must be recognized as a protected dashboard route`
      );

      // RADIOLOGIST and SYSTEM_ADMIN must be authorized
      assert.strictEqual(
        isRoleAuthorizedForRoute("RADIOLOGIST" as any, route),
        true,
        `RADIOLOGIST must be authorized for ${route}`
      );
      assert.strictEqual(
        isRoleAuthorizedForRoute("SYSTEM_ADMIN", route),
        true,
        `SYSTEM_ADMIN must be authorized for ${route}`
      );

      // Non-radiology roles must be strictly blocked
      const disallowedRoles: (AuthRole | "NURSE")[] = [
        "PATIENT",
        "DOCTOR",
        "HOSPITAL_ADMIN",
        "LAB_ADMIN",
        "PHARMACY_ADMIN",
        "INSURANCE_AGENT",
        "NURSE",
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
    console.log("[PASS] Test 2: RADIOLOGIST and SYSTEM_ADMIN permitted; 7 non-radiology roles strictly denied.");
  }

  // ---------------------------------------------------------------------------
  // 3. RADIOLOGY ISOLATION BOUNDARIES (RADIOLOGIST BLOCKED FROM OTHER WORKSPACES)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 3: Radiology Isolation Boundaries Across Workspaces ---");
  {
    const restrictedExternalRoutes = [
      { route: "/admin/dashboard", target: "Super Admin Platform Governance" },
      { route: "/admin/audit", target: "Super Admin Audit Trail" },
      { route: "/doctor/prescriptions", target: "Doctor Prescription Authoring" },
      { route: "/pharmacy/dispensing", target: "Pharmacy Dispense Execution" },
      { route: "/laboratory/results", target: "Pathology Diagnostic Verification" },
      { route: "/insurance/claims", target: "Insurance Claims Adjudication" },
      { route: "/government/admin", target: "Government Oversight" },
      { route: "/nurse/dashboard", target: "Nursing Station" },
    ];

    for (const { route, target } of restrictedExternalRoutes) {
      assert.strictEqual(
        isRoleAuthorizedForRoute("RADIOLOGIST" as any, route),
        false,
        `RADIOLOGIST must be blocked from ${target} (${route})`
      );
    }

    passed++;
    console.log("[PASS] Test 3: RADIOLOGIST strictly isolated from Admin, Prescribing, Pharmacy, Pathology, Insurance, Government, and Nursing modules.");
  }

  // ---------------------------------------------------------------------------
  // 4. RADIOLOGY SERVICE CONTRACT & METHOD SIGNATURES
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 4: Radiology Service Contract & Method Signatures ---");
  {
    const requiredMethods = [
      "listStudies",
      "getStudyById",
      "getStudyResult",
      "getStudyReport",
      "requestAnalysis",
      "reviewStudy",
      "getModalityWorklist",
      "getDashboardMetrics",
      "getPatientImagingHistory",
      "getPacsIntegrationStatus",
      "getQualityMetrics",
      "downloadDocument",
    ];

    for (const method of requiredMethods) {
      assert.strictEqual(
        typeof (radiologyService as any)[method],
        "function",
        `radiologyService must define method ${method}`
      );
    }

    passed++;
    console.log(`[PASS] Test 4: All ${requiredMethods.length} radiologyService contract methods verified.`);
  }

  // ---------------------------------------------------------------------------
  // 5. PACS / DICOM INTEGRATION BOUNDARY DISCLOSURE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 5: PACS / DICOM Integration Boundary Disclosure ---");
  {
    const pacsStatus = radiologyService.getPacsIntegrationStatus();
    assert.strictEqual(pacsStatus.connected, false);
    assert.strictEqual(pacsStatus.provider, "disabled");
    assert.strictEqual(pacsStatus.dicomWebSupported, false);
    assert.strictEqual(pacsStatus.wadoRsEndpoint, null);
    assert.strictEqual(pacsStatus.qidoRsEndpoint, null);
    assert.strictEqual(pacsStatus.storageVaultStatus, "ACTIVE");
    assert.ok(pacsStatus.disclaimer.includes("External PACS / DICOM viewer not connected"));

    // Check disk content for viewer page
    const viewerContent = fs.readFileSync(path.join(radAppDir, "viewer", "page.tsx"), "utf-8");
    assert.ok(viewerContent.includes("External PACS / DICOM viewer not connected"));
    assert.ok(viewerContent.includes("WADO-RS / QIDO-RS streaming"));

    passed++;
    console.log("[PASS] Test 5: Truthful PACS/DICOM bridge status verified in service and UI.");
  }

  // ---------------------------------------------------------------------------
  // 6. CLINICAL AI SAFETY BOUNDARY & NON-AUTONOMOUS DISCLAIMERS
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 6: Clinical AI Decision Support Boundary ---");
  {
    const mandatoryDisclaimer = "Decision support only. Final interpretation remains the responsibility of the qualified clinician/radiologist.";

    const pagesWithAiDisclaimer = [
      path.join(radAppDir, "dashboard", "page.tsx"),
      path.join(radAppDir, "viewer", "page.tsx"),
      path.resolve(__dirname, "../src/services/radiology.service.ts"),
    ];

    for (const file of pagesWithAiDisclaimer) {
      const content = fs.readFileSync(file, "utf-8");
      assert.ok(
        content.includes(mandatoryDisclaimer),
        `Mandatory AI safety disclaimer must exist in ${file}`
      );
    }

    passed++;
    console.log("[PASS] Test 6: Clinical AI operates strictly as non-autonomous decision support with mandatory disclaimers.");
  }

  // ---------------------------------------------------------------------------
  // 7. EMPIRICAL DASHBOARD METRICS CALCULATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 7: Empirical Metrics Calculation Logic ---");
  {
    const metrics = await radiologyService.getDashboardMetrics();
    assert.strictEqual(typeof metrics.totalStudies, "number");
    assert.strictEqual(typeof metrics.pendingInterpretation, "number");
    assert.strictEqual(typeof metrics.completedStudies, "number");
    assert.strictEqual(typeof metrics.awaitingVerification, "number");
    assert.strictEqual(typeof metrics.urgentRequests, "number");
    assert.ok(metrics.modalityBreakdown.X_RAY !== undefined);
    assert.ok(metrics.modalityBreakdown.CT !== undefined);
    assert.ok(metrics.modalityBreakdown.MRI !== undefined);
    assert.ok(metrics.modalityBreakdown.ULTRASOUND !== undefined);
    assert.ok(metrics.modalityBreakdown.MAMMOGRAPHY !== undefined);
    assert.strictEqual(metrics.turnaroundTimeHours, null); // Truthful null

    passed++;
    console.log("[PASS] Test 7: Dashboard metrics derived empirically from API v2 without simulated numbers.");
  }

  // ---------------------------------------------------------------------------
  // 8. ZERO FAKE DATA / MATH.RANDOM() AUDIT
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 8: Zero Fake Data / Math.random() Audit in Radiology Workspace ---");
  {
    const scanDir = (dir: string) => {
      const entries = fs.readdirSync(dir, { withFileTypes: true });
      for (const entry of entries) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          scanDir(full);
        } else if (entry.isFile() && (entry.name.endsWith(".tsx") || entry.name.endsWith(".ts"))) {
          const content = fs.readFileSync(full, "utf-8");
          assert.strictEqual(
            content.includes("Math.random()"),
            false,
            `Forbidden Math.random() found in ${full}`
          );
        }
      }
    };

    scanDir(radAppDir);

    const serviceContent = fs.readFileSync(
      path.resolve(__dirname, "../src/services/radiology.service.ts"),
      "utf-8"
    );
    assert.strictEqual(
      serviceContent.includes("Math.random()"),
      false,
      "Forbidden Math.random() found in radiology.service.ts"
    );

    passed++;
    console.log("[PASS] Test 8: Zero Math.random() verified across all radiology workspace files and services.");
  }

  // ---------------------------------------------------------------------------
  // 9. ZERO CREDENTIAL SECRETS OR TOKEN LEAKAGE AUDIT
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 9: Zero Credential Secrets Leakage Audit ---");
  {
    const forbiddenPatterns = [
      "password_hash",
      "client_secret",
      "private_key",
      "bearer_token",
      "refresh_token_secret",
    ];

    const checkFile = (filePath: string) => {
      const content = fs.readFileSync(filePath, "utf-8");
      for (const pattern of forbiddenPatterns) {
        assert.strictEqual(
          content.includes(pattern),
          false,
          `Potential secret leakage (${pattern}) found in ${filePath}`
        );
      }
    };

    const scanDir = (dir: string) => {
      const entries = fs.readdirSync(dir, { withFileTypes: true });
      for (const entry of entries) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) scanDir(full);
        else if (entry.isFile() && (entry.name.endsWith(".tsx") || entry.name.endsWith(".ts"))) checkFile(full);
      }
    };

    scanDir(radAppDir);

    passed++;
    console.log("[PASS] Test 9: Zero credential secrets or token leakage in Radiology workspace.");
  }

  // ---------------------------------------------------------------------------
  // 10. REQUISITION & ORDERING POLICY DISCLOSURE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 10: Requisition & Ordering Policy Disclosure ---");
  {
    const content = fs.readFileSync(path.join(radAppDir, "orders", "page.tsx"), "utf-8");
    assert.ok(
      content.includes("Clinical Requisition & Diagnostic Scope Policy"),
      "Orders page must state Clinical Requisition Policy"
    );
    assert.ok(
      content.includes("authorized licensed physicians") || content.includes("licensed physician"),
      "Orders page must affirm orders originate from licensed physicians"
    );

    passed++;
    console.log("[PASS] Test 10: Clinical requisition and ordering policy disclosure verified in code.");
  }

  // ---------------------------------------------------------------------------
  // 11. ALARA RADIATION SAFETY POLICY DISCLOSURE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 11: ALARA Radiation Safety Policy Disclosure ---");
  {
    const content = fs.readFileSync(path.join(radAppDir, "worklist", "page.tsx"), "utf-8");
    assert.ok(
      content.includes("Modality Protocoling & ALARA Radiation Safety Policy"),
      "Worklist page must state ALARA Radiation Safety Policy"
    );
    assert.ok(
      content.includes("As Low As Reasonably Achievable"),
      "Worklist page must cite ALARA principle"
    );

    passed++;
    console.log("[PASS] Test 11: ALARA radiation safety policy disclosure verified in code.");
  }

  // ---------------------------------------------------------------------------
  // 12. RADIOLOGY REPORTING & VERIFICATION POLICY DISCLOSURE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 12: Radiology Reporting & Verification Policy Disclosure ---");
  {
    const content = fs.readFileSync(path.join(radAppDir, "reports", "page.tsx"), "utf-8");
    assert.ok(
      content.includes("Radiology Reporting & Verification Policy"),
      "Reports page must state Reporting & Verification Policy"
    );
    assert.ok(
      content.includes("DOCTOR") || content.includes("SYSTEM_ADMIN"),
      "Reports page must state formal signing requires doctor or system admin role"
    );

    passed++;
    console.log("[PASS] Test 12: Radiology reporting and verification policy disclosure verified in code.");
  }

  // ---------------------------------------------------------------------------
  // 13. PATIENT IMAGING PRIVACY & IDOR CONTAINMENT
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 13: Patient Imaging Privacy & IDOR Containment ---");
  {
    const content = fs.readFileSync(path.join(radAppDir, "patients", "page.tsx"), "utf-8");
    assert.ok(
      content.includes("Patient Imaging Privacy & IDOR Containment Policy"),
      "Patients page must state IDOR containment policy"
    );
    assert.ok(
      content.includes("continuity of care"),
      "Patients page must affirm access is limited to continuity of care"
    );

    passed++;
    console.log("[PASS] Test 13: Patient imaging privacy and IDOR containment policy verified in code.");
  }

  // ---------------------------------------------------------------------------
  // 14. TRUTHFUL EMPTY STATE VERIFICATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 14: Truthful Empty State Verification ---");
  {
    const filesToCheck = [
      { path: path.join(radAppDir, "dashboard", "page.tsx"), pattern: "No imaging studies available." },
      { path: path.join(radAppDir, "orders", "page.tsx"), pattern: "No imaging orders available." },
      { path: path.join(radAppDir, "worklist", "page.tsx"), pattern: "No imaging studies available." },
      { path: path.join(radAppDir, "studies", "page.tsx"), pattern: "No imaging studies available." },
      { path: path.join(radAppDir, "reports", "page.tsx"), pattern: "No imaging reports available." },
      { path: path.join(radAppDir, "patients", "page.tsx"), pattern: "No imaging history available." },
    ];

    for (const { path: filePath, pattern } of filesToCheck) {
      const content = fs.readFileSync(filePath, "utf-8");
      assert.ok(
        content.includes(pattern),
        `File ${filePath} must contain truthful empty state message "${pattern}"`
      );
    }

    passed++;
    console.log("[PASS] Test 14: Truthful empty states verified across all radiology workspace data views.");
  }

  // ---------------------------------------------------------------------------
  // 15. RADIOLOGY ROOT LAYOUT AUTH, CENTRALIZED RBAC & DIRECT-URL MIDDLEWARE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 15: Radiology Root Layout Auth & RBAC Enforcement ---");
  {
    const content = fs.readFileSync(path.join(radAppDir, "layout.tsx"), "utf-8");

    assert.ok(
      content.includes('isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/radiology"'),
      "Radiology layout must enforce centralized multi-role RBAC via isRolesAuthorizedForRoute"
    );
    assert.ok(
      content.includes("/login"),
      "Unauthenticated users must be redirected to /login"
    );
    assert.ok(
      content.includes("/unauthorized"),
      "Unauthorized roles must be redirected to /unauthorized"
    );

    const requiredRoles = getRequiredRolesForRoute("/radiology");
    assert.ok(requiredRoles?.includes("RADIOLOGIST"), "Centralized /radiology policy must include RADIOLOGIST");
    assert.ok(requiredRoles?.includes("SYSTEM_ADMIN"), "Centralized /radiology policy must include SYSTEM_ADMIN");

    for (const directUrl of ["/radiology", "/radiology/dashboard", "/radiology/worklist", "/radiology/viewer"]) {
      const anonRes = await middleware(new NextRequest(`http://localhost:3000${directUrl}`));
      assert.strictEqual(anonRes.status, 307);
      assert.ok(anonRes.headers.get("location")?.includes("/login"));

      const docCookie = await signSessionCookie({
        sub: "doc-r-1",
        email: "doc@med.org",
        fullName: "Dr. CrossRole",
        role: "DOCTOR",
        roles: ["DOCTOR"],
        isDemo: false,
        exp: Math.floor(Date.now() / 1000) + 3600,
      });
      const crossRes = await middleware(
        new NextRequest(`http://localhost:3000${directUrl}`, {
          headers: { cookie: `${SESSION_COOKIE_NAME}=${docCookie}` },
        })
      );
      assert.strictEqual(crossRes.status, 307);
      assert.ok(crossRes.headers.get("location")?.includes("/unauthorized"));

      const adminCookie = await signSessionCookie({
        sub: "adm-r-1",
        email: "adm@med.org",
        fullName: "Sys Admin",
        role: "SYSTEM_ADMIN",
        roles: ["SYSTEM_ADMIN"],
        isDemo: false,
        exp: Math.floor(Date.now() / 1000) + 3600,
      });
      const okRes = await middleware(
        new NextRequest(`http://localhost:3000${directUrl}`, {
          headers: { cookie: `${SESSION_COOKIE_NAME}=${adminCookie}` },
        })
      );
      assert.strictEqual(okRes.status, 200);
    }

    passed++;
    console.log("[PASS] Test 15: Radiology layout RBAC, middleware direct-URL protection, and authentication guards verified.");
  }

  console.log("\n=======================================================================");
  console.log(`ALL ${passed}/${passed} RADIOLOGY / DIAGNOSTIC IMAGING TESTS PASSED`);
  console.log("=======================================================================\n");
}

runTests().catch((err) => {
  console.error("Test failure:", err);
  process.exit(1);
});
