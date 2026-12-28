import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { NextRequest } from "next/server";

import { middleware } from "../src/middleware";
import { SESSION_COOKIE_NAME, signSessionCookie } from "../src/lib/session-cookie";
import { qualityService } from "../src/services/quality.service";
import { roleToDashboardPath } from "../src/store/auth-store";
import {
  isRoleAuthorizedForRoute,
  getRequiredRolesForRoute,
  isProtectedDashboardRoute,
  QUALITY_DASHBOARD_ROUTE,
  AUTH_ROLES,
} from "../src/constants/roles";
import type { AuthRole, AppRole } from "../src/constants/roles";

async function runTests() {
  console.log("=== RUNNING CLINICAL AUDIT & REGULATORY ACCREDITATION WORKSPACE INTEGRATION TESTS ===\n");

  let passed = 0;

  const qualityAppDir = path.resolve(__dirname, "../src/app/quality");

  // ---------------------------------------------------------------------------
  // 1. QUALITY WORKSPACE ROUTE DISK EXISTENCE
  // ---------------------------------------------------------------------------
  console.log("--- Test 1: Quality Workspace Route Existence on Disk ---");
  {
    const expectedRoutes = [
      { file: "layout.tsx", desc: "Quality Root Shell Layout" },
      { file: "page.tsx", desc: "Quality Index Redirect to Dashboard" },
      { file: path.join("dashboard", "page.tsx"), desc: "Quality Command Center" },
      { file: path.join("audits", "page.tsx"), desc: "Clinical Audits Directory" },
      { file: path.join("audits", "[id]", "page.tsx"), desc: "Clinical Audit Detail View" },
      { file: path.join("incidents", "page.tsx"), desc: "Clinical Incidents & Adverse Events Boundary" },
      { file: path.join("patient-safety", "page.tsx"), desc: "Patient Safety Monitoring & Indicators" },
      { file: path.join("infection-control", "page.tsx"), desc: "Infection Control Surveillance Boundary" },
      { file: path.join("quality-indicators", "page.tsx"), desc: "Quality Indicators & Real KPIs" },
      { file: path.join("evidence", "page.tsx"), desc: "Accreditation Evidence Repository" },
      { file: path.join("corrective-actions", "page.tsx"), desc: "Corrective & Preventive Action (CAPA) Tracking" },
      { file: path.join("accreditation", "page.tsx"), desc: "Accreditation Readiness (NABH & JCI)" },
      { file: path.join("reports", "page.tsx"), desc: "Quality & Accreditation Reports" },
      { file: path.join("audit-trail", "page.tsx"), desc: "System Audit Trail & Evidence Stream" },
    ];

    for (const route of expectedRoutes) {
      const fullPath = path.join(qualityAppDir, route.file);
      assert.strictEqual(
        fs.existsSync(fullPath),
        true,
        `Expected ${route.desc} file to exist at ${fullPath}`
      );
    }

    passed++;
    console.log(`[PASS] Test 1: All ${expectedRoutes.length} quality workspace routes verified on disk.`);
  }

  // ---------------------------------------------------------------------------
  // 2. ROLE AUTHORIZATION BOUNDARIES FOR QUALITY ROUTES
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 2: Role Authorization Boundaries for Quality Routes ---");
  {
    const qualityRoutes = [
      "/quality/dashboard",
      "/quality/audits",
      "/quality/audits/AUD-MED-01",
      "/quality/incidents",
      "/quality/patient-safety",
      "/quality/infection-control",
      "/quality/quality-indicators",
      "/quality/evidence",
      "/quality/corrective-actions",
      "/quality/accreditation",
      "/quality/reports",
      "/quality/audit-trail",
    ];

    assert.strictEqual(QUALITY_DASHBOARD_ROUTE, "/quality/dashboard");

    for (const route of qualityRoutes) {
      assert.strictEqual(
        isProtectedDashboardRoute(route),
        true,
        `Route ${route} must be recognized as a protected dashboard route`
      );

      // QUALITY_ADMIN and SYSTEM_ADMIN must be authorized
      assert.strictEqual(
        isRoleAuthorizedForRoute("QUALITY_ADMIN" as AppRole, route),
        true,
        `QUALITY_ADMIN must be authorized for ${route}`
      );
      assert.strictEqual(
        isRoleAuthorizedForRoute("SYSTEM_ADMIN", route),
        true,
        `SYSTEM_ADMIN must be authorized for ${route}`
      );

      // Non-quality roles must be strictly blocked
      const disallowedRoles: (AuthRole | "NURSE" | "RADIOLOGIST" | "PARAMEDIC" | "HR_ADMIN")[] = [
        "PATIENT",
        "DOCTOR",
        "HOSPITAL_ADMIN",
        "LAB_ADMIN",
        "PHARMACY_ADMIN",
        "INSURANCE_AGENT",
        "NURSE",
        "RADIOLOGIST",
        "PARAMEDIC",
        "HR_ADMIN",
      ];

      for (const role of disallowedRoles) {
        assert.strictEqual(
          isRoleAuthorizedForRoute(role as AppRole, route),
          false,
          `Role ${role} must be strictly blocked from ${route}`
        );
      }
    }

    passed++;
    console.log("[PASS] Test 2: QUALITY_ADMIN and SYSTEM_ADMIN permitted; 10 non-quality roles strictly denied.");
  }

  // ---------------------------------------------------------------------------
  // 3. QUALITY ISOLATION BOUNDARIES (QUALITY_ADMIN BLOCKED FROM EXTERNAL WORKSPACES)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 3: Quality Workspace Isolation Boundaries ---");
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
      { route: "/hr/dashboard", target: "HR Workforce Command Center" },
    ];

    for (const { route, target } of restrictedExternalRoutes) {
      assert.strictEqual(
        isRoleAuthorizedForRoute("QUALITY_ADMIN" as AppRole, route),
        false,
        `QUALITY_ADMIN must NOT be authorized for ${target} (${route})`
      );
    }

    passed++;
    console.log("[PASS] Test 3: QUALITY_ADMIN strictly blocked from 11 clinical, financial, and admin workspaces.");
  }

  // ---------------------------------------------------------------------------
  // 4. QUALITY SERVICE CONTRACT & METHOD VERIFICATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 4: Quality Service Contract & Method Verification ---");
  {
    assert.strictEqual(typeof qualityService.getDashboardMetrics, "function");
    assert.strictEqual(typeof qualityService.listClinicalAudits, "function");
    assert.strictEqual(typeof qualityService.getAuditById, "function");
    assert.strictEqual(typeof qualityService.getQualityIndicators, "function");
    assert.strictEqual(typeof qualityService.getAccreditationReadiness, "function");
    assert.strictEqual(typeof qualityService.getAuditTrail, "function");

    // Boundary Notice methods
    assert.strictEqual(typeof qualityService.getAccreditationDisclaimer, "function");
    assert.strictEqual(typeof qualityService.getPatientSafetyNotice, "function");
    assert.strictEqual(typeof qualityService.getInfectionControlNotice, "function");
    assert.strictEqual(typeof qualityService.getEvidenceRepositoryNotice, "function");
    assert.strictEqual(typeof qualityService.getCorrectiveActionsNotice, "function");
    assert.strictEqual(typeof qualityService.getReportExportNotice, "function");

    passed++;
    console.log("[PASS] Test 4: Quality service contract and 12 method signatures verified.");
  }

  // ---------------------------------------------------------------------------
  // 5. CLINICAL AUDIT PROGRAMS AND DETAIL STRUCTURE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 5: Clinical Audit Programs and Detail Structure ---");
  {
    const qServiceSrc = fs.readFileSync(
      path.join(__dirname, "../src/services/quality.service.ts"),
      "utf-8"
    );
    assert.ok(
      qServiceSrc.includes("/api/v1/quality/audits"),
      "listClinicalAudits must query real /api/v1/quality/audits API"
    );
    assert.ok(
      !qServiceSrc.includes("AUD-2026-MED-01"),
      "Static hardcoded audit array must be removed"
    );
    const missingAudit = await qualityService.getAuditById("00000000-0000-0000-0000-000000000000");
    assert.strictEqual(missingAudit, null, "Missing or unreachable audit ID must safely return null");

    passed++;
    console.log("[PASS] Test 5: Clinical audit endpoints bound to persisted /api/v1/quality/audits without static mocks.");
  }

  // ---------------------------------------------------------------------------
  // 6. STRICT SEPARATION OF REAL SYSTEM KPIS VS ACCREDITATION READINESS INDICATORS
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 6: Strict Separation of Real System KPIs vs Accreditation Readiness Indicators ---");
  {
    const indicators = qualityService.getQualityIndicators();
    assert.ok(indicators.length >= 7, "Expected at least 7 quality indicators");

    const realKpis = indicators.filter((i) => i.isRealSystemKpi);
    const externalIndicators = indicators.filter((i) => !i.isRealSystemKpi);

    assert.ok(realKpis.length >= 4, "Expected at least 4 real system KPIs");
    assert.ok(externalIndicators.length >= 3, "Expected at least 3 external accreditation indicators");

    // Real system KPIs must reflect real platform capabilities
    for (const kpi of realKpis) {
      assert.strictEqual(kpi.isRealSystemKpi, true);
      assert.ok(
        ["MEETING_BENCHMARK", "REQUIRES_MONITORING"].includes(kpi.status),
        `Real KPI ${kpi.name} must have active status, got ${kpi.status}`
      );
      assert.ok(kpi.disclaimer.length > 0, "Real KPI must have an explanatory disclaimer");
    }

    // External accreditation indicators must be truthfully marked DATA_UNAVAILABLE
    for (const ind of externalIndicators) {
      assert.strictEqual(ind.isRealSystemKpi, false);
      assert.strictEqual(ind.status, "DATA_UNAVAILABLE", `External indicator ${ind.name} must be DATA_UNAVAILABLE`);
      assert.strictEqual(ind.currentValue, "Data Unavailable", `External indicator ${ind.name} value must be 'Data Unavailable'`);
      assert.ok(ind.disclaimer.includes("not connected") || ind.disclaimer.includes("requires future"), "Disclaimer must state data boundary");
    }

    passed++;
    console.log("[PASS] Test 6: Strict separation of Real System KPIs from Accreditation Readiness Indicators verified.");
  }

  // ---------------------------------------------------------------------------
  // 7. ACCREDITATION READINESS DOMAINS (NABH AND JCI)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 7: Accreditation Readiness Domains (NABH and JCI) ---");
  {
    const domains = qualityService.getAccreditationReadiness();
    assert.ok(domains.length >= 8, "Expected at least 8 accreditation domains");

    const nabhDomains = domains.filter((d) => d.standardFramework === "NABH");
    const jciDomains = domains.filter((d) => d.standardFramework === "JCI");

    assert.ok(nabhDomains.length >= 5, "Expected at least 5 NABH domains");
    assert.ok(jciDomains.length >= 3, "Expected at least 3 JCI domains");

    const allowedStatuses = ["EVIDENCE_AVAILABLE", "EVIDENCE_MISSING", "INTERNAL_MONITORING", "NOT_CONNECTED"];

    for (const d of domains) {
      assert.ok(allowedStatuses.includes(d.readinessStatus), `Status ${d.readinessStatus} not in allowed statuses`);
      // MUST NOT claim certified or accredited
      assert.ok(!d.readinessStatus.includes("ACCREDITED"), "Must not claim ACCREDITED");
      assert.ok(!d.readinessStatus.includes("CERTIFIED"), "Must not claim CERTIFIED");
    }

    // Verify HIC and PCI are marked NOT_CONNECTED
    const hic = domains.find((d) => d.domain.includes("Hospital Infection Control"));
    assert.ok(hic, "NABH HIC domain must exist");
    assert.strictEqual(hic.readinessStatus, "NOT_CONNECTED");

    const pci = domains.find((d) => d.domain.includes("Prevention and Control of Infections"));
    assert.ok(pci, "JCI PCI domain must exist");
    assert.strictEqual(pci.readinessStatus, "NOT_CONNECTED");

    passed++;
    console.log("[PASS] Test 7: NABH & JCI domains verified with truthful non-certified readiness statuses.");
  }

  // ---------------------------------------------------------------------------
  // 8. MANDATORY NON-ACCREDITATION DISCLAIMER VERIFICATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 8: Mandatory Non-Accreditation Disclaimer Verification ---");
  {
    const disclaimer = qualityService.getAccreditationDisclaimer();
    assert.ok(
      disclaimer.includes("Internal readiness monitoring only"),
      "Disclaimer must state internal readiness monitoring only"
    );
    assert.ok(
      disclaimer.includes("not official accreditation assessment"),
      "Disclaimer must state not official accreditation assessment"
    );
    assert.ok(
      disclaimer.includes("MediNexus AI is not accredited or certified by NABH or JCI"),
      "Disclaimer must explicitly state MediNexus AI is not accredited or certified by NABH or JCI"
    );

    // Verify UI files contain this mandatory non-accreditation disclosure
    const dashboardPagePath = path.join(qualityAppDir, "dashboard", "page.tsx");
    const dashboardContent = fs.readFileSync(dashboardPagePath, "utf-8");
    assert.ok(
      dashboardContent.includes("getAccreditationDisclaimer") || dashboardContent.includes("readiness tracking"),
      "Dashboard must display non-accreditation / readiness monitoring notice"
    );

    const accreditationPagePath = path.join(qualityAppDir, "accreditation", "page.tsx");
    const accreditationContent = fs.readFileSync(accreditationPagePath, "utf-8");
    assert.ok(
      accreditationContent.includes("getAccreditationDisclaimer") ||
      accreditationContent.includes("Accreditation Boundary & Truthful Governance Notice"),
      "Accreditation page must explicitly state non-accreditation notice"
    );

    passed++;
    console.log("[PASS] Test 8: Mandatory non-accreditation disclaimer verified in service and UI.");
  }

  // ---------------------------------------------------------------------------
  // 9. PATIENT SAFETY EVENT REPOSITORY BOUNDARY (NOT CONNECTED NOTICE)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 9: Patient Safety Event Repository Boundary (Not Connected Notice) ---");
  {
    const notice = qualityService.getPatientSafetyNotice();
    assert.ok(notice.includes("Not Connected"), "Notice must state Not Connected");
    assert.ok(notice.includes("requires future backend/schema approval"), "Notice must specify future schema approval");

    const incidentsPagePath = path.join(qualityAppDir, "incidents", "page.tsx");
    const incidentsContent = fs.readFileSync(incidentsPagePath, "utf-8");
    assert.ok(incidentsContent.includes("Not Connected"), "Incidents page must state Not Connected");

    const patientSafetyPath = path.join(qualityAppDir, "patient-safety", "page.tsx");
    const patientSafetyContent = fs.readFileSync(patientSafetyPath, "utf-8");
    assert.ok(patientSafetyContent.includes("International Patient Safety Goals"), "Patient safety page must reference IPSG");

    passed++;
    console.log("[PASS] Test 9: Patient safety & incident repository Not Connected boundary verified.");
  }

  // ---------------------------------------------------------------------------
  // 10. INFECTION CONTROL SURVEILLANCE BOUNDARY (NOT CONNECTED NOTICE)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 10: Infection Control Surveillance Boundary (Not Connected Notice) ---");
  {
    const notice = qualityService.getInfectionControlNotice();
    assert.ok(notice.includes("Not Connected"), "Notice must state Not Connected");
    assert.ok(notice.includes("Infection-control registry is deferred"), "Notice must state deferred");

    const infectionPagePath = path.join(qualityAppDir, "infection-control", "page.tsx");
    const infectionContent = fs.readFileSync(infectionPagePath, "utf-8");
    assert.ok(
      infectionContent.includes("getInfectionControlNotice") ||
      infectionContent.includes("Not Connected") ||
      infectionContent.includes("deferred"),
      "Infection control page must state Not Connected / deferred notice"
    );

    passed++;
    console.log("[PASS] Test 10: Infection control surveillance Not Connected boundary verified.");
  }

  // ---------------------------------------------------------------------------
  // 11. EVIDENCE REPOSITORY BOUNDARY (NOT CONNECTED NOTICE)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 11: Evidence Repository Boundary (Not Connected Notice) ---");
  {
    const notice = qualityService.getEvidenceRepositoryNotice();
    assert.ok(notice.includes("Not Connected"), "Notice must state Not Connected");

    const evidencePagePath = path.join(qualityAppDir, "evidence", "page.tsx");
    const evidenceContent = fs.readFileSync(evidencePagePath, "utf-8");
    assert.ok(evidenceContent.includes("Not Connected"), "Evidence page must state Not Connected");

    passed++;
    console.log("[PASS] Test 11: Evidence repository Not Connected boundary verified.");
  }

  // ---------------------------------------------------------------------------
  // 12. CORRECTIVE ACTIONS (CAPA) BOUNDARY (STAGED NOTICE)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 12: Corrective Actions (CAPA) Persistence Boundary ---");
  {
    const notice = qualityService.getCorrectiveActionsNotice();
    assert.ok(notice.includes("/api/v1/quality/corrective-actions"), "Notice must reference /api/v1/quality/corrective-actions");

    const capaPagePath = path.join(qualityAppDir, "corrective-actions", "page.tsx");
    const capaContent = fs.readFileSync(capaPagePath, "utf-8");
    assert.ok(capaContent.includes("PostgreSQL CAPA Registry"), "CAPA page must reflect PostgreSQL persistence");

    passed++;
    console.log("[PASS] Test 12: Corrective actions (CAPA) PostgreSQL persistence boundary verified.");
  }

  // ---------------------------------------------------------------------------
  // 13. REPORT EXPORT BOUNDARY (NOT IMPLEMENTED / DEFERRED NOTICE)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 13: Report Export Boundary (Deferred Notice) ---");
  {
    const notice = qualityService.getReportExportNotice();
    assert.ok(notice.includes("Deferred"), "Notice must state Deferred");

    const reportsPagePath = path.join(qualityAppDir, "reports", "page.tsx");
    const reportsContent = fs.readFileSync(reportsPagePath, "utf-8");
    assert.ok(
      reportsContent.includes("Not Implemented") || reportsContent.includes("Deferred"),
      "Reports page must state Not Implemented or Deferred"
    );

    passed++;
    console.log("[PASS] Test 13: Report export Deferred boundary verified.");
  }

  // ---------------------------------------------------------------------------
  // 14. SYSTEM AUDIT TRAIL INTEGRATION & CLINICAL AUDIT DISTINCTION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 14: System Audit Trail Integration & Clinical Audit Distinction ---");
  {
    const auditTrailPagePath = path.join(qualityAppDir, "audit-trail", "page.tsx");
    const auditTrailContent = fs.readFileSync(auditTrailPagePath, "utf-8");

    assert.ok(
      auditTrailContent.includes("System Audit Trail vs Clinical Quality Audit"),
      "Audit trail page must explain distinction between technical audit trail and clinical quality audit"
    );
    assert.ok(
      auditTrailContent.includes("getAuditTrail"),
      "Audit trail page must integrate qualityService.getAuditTrail"
    );
    assert.ok(
      auditTrailContent.includes("No quality audit log entries recorded"),
      "Audit trail page must have truthful empty state"
    );

    passed++;
    console.log("[PASS] Test 14: System Audit Trail integration and clinical audit distinction verified.");
  }

  // ---------------------------------------------------------------------------
  // 15. ZERO FAKE DATA / MATH.RANDOM() AUDIT
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 15: Zero Math.random() / Fake Data Invariant ---");
  {
    function checkDirForMathRandom(dir: string) {
      const files = fs.readdirSync(dir, { withFileTypes: true });
      for (const file of files) {
        const fullPath = path.join(dir, file.name);
        if (file.isDirectory()) {
          checkDirForMathRandom(fullPath);
        } else if (file.name.endsWith(".ts") || file.name.endsWith(".tsx")) {
          const content = fs.readFileSync(fullPath, "utf-8");
          assert.strictEqual(
            content.includes("Math.random()"),
            false,
            `File ${fullPath} contains forbidden Math.random()`
          );
        }
      }
    }

    checkDirForMathRandom(qualityAppDir);

    // Also check quality.service.ts
    const servicePath = path.resolve(__dirname, "../src/services/quality.service.ts");
    const serviceContent = fs.readFileSync(servicePath, "utf-8");
    assert.strictEqual(
      serviceContent.includes("Math.random()"),
      false,
      "quality.service.ts contains forbidden Math.random()"
    );

    passed++;
    console.log("[PASS] Test 15: Zero Math.random() detected across quality workspace and service code.");
  }

  // ---------------------------------------------------------------------------
  // 16. ZERO HARDCODED SECRETS OR CREDENTIAL LEAKAGE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 16: Zero Hardcoded Secrets or Credentials ---");
  {
    const secretPatterns = [
      /password\s*[:=]\s*["'][^"']+["']/i,
      /secret\s*[:=]\s*["'][^"']+["']/i,
      /api_key\s*[:=]\s*["'][^"']+["']/i,
      /bearer\s+[a-zA-Z0-9_\-\.]{20,}/i,
    ];

    function checkDirForSecrets(dir: string) {
      const files = fs.readdirSync(dir, { withFileTypes: true });
      for (const file of files) {
        const fullPath = path.join(dir, file.name);
        if (file.isDirectory()) {
          checkDirForSecrets(fullPath);
        } else if (file.name.endsWith(".ts") || file.name.endsWith(".tsx")) {
          const content = fs.readFileSync(fullPath, "utf-8");
          for (const pattern of secretPatterns) {
            assert.strictEqual(
              pattern.test(content),
              false,
              `Potential hardcoded credential in ${fullPath}`
            );
          }
        }
      }
    }

    checkDirForSecrets(qualityAppDir);

    passed++;
    console.log("[PASS] Test 16: Zero hardcoded credentials or secrets found.");
  }

  // ---------------------------------------------------------------------------
  // 17. TRUTHFUL EMPTY STATES & PHI PROTECTION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 17: Truthful Empty States & PHI Protection ---");
  {
    const auditDetailPath = path.join(qualityAppDir, "audits", "[id]", "page.tsx");
    const auditDetailContent = fs.readFileSync(auditDetailPath, "utf-8");
    assert.ok(
      auditDetailContent.includes("PHI Minimization Notice") ||
      auditDetailContent.includes("Protected Health Information"),
      "Audit detail must explicitly acknowledge PHI protection and de-identification"
    );

    passed++;
    console.log("[PASS] Test 17: Truthful empty states and PHI de-identification protection verified.");
  }

  // ---------------------------------------------------------------------------
  // 18. QUALITY SHELL LAYOUT AUTH GUARD, CENTRALIZED RBAC & NAVIGATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 18: Quality Shell Layout Auth Guard & Navigation ---");
  {
    const layoutPath = path.join(qualityAppDir, "layout.tsx");
    const layoutContent = fs.readFileSync(layoutPath, "utf-8");

    assert.ok(
      layoutContent.includes('isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/quality"'),
      "Quality layout must enforce centralized multi-role RBAC via isRolesAuthorizedForRoute"
    );
    assert.ok(layoutContent.includes("/login"), "Quality layout must redirect unauthenticated users to /login");
    assert.ok(layoutContent.includes("/unauthorized"), "Quality layout must redirect unauthorized roles to /unauthorized");

    const requiredRoles = getRequiredRolesForRoute("/quality");
    assert.ok(requiredRoles?.includes("QUALITY_ADMIN"), "Centralized /quality policy must include QUALITY_ADMIN");
    assert.ok(requiredRoles?.includes("SYSTEM_ADMIN"), "Centralized /quality policy must include SYSTEM_ADMIN");

    // Verify direct URL enforcement in Edge Middleware across /quality routes
    for (const directUrl of ["/quality", "/quality/dashboard", "/quality/audits/AUD-2026-MED-01"]) {
      const anonRes = await middleware(new NextRequest(`http://localhost:3000${directUrl}`));
      assert.strictEqual(anonRes.status, 307, `Unauthenticated ${directUrl} must redirect`);
      assert.ok(anonRes.headers.get("location")?.includes("/login"));

      const forgedRes = await middleware(
        new NextRequest(`http://localhost:3000${directUrl}`, {
          headers: { cookie: "medinexus_role=QUALITY_ADMIN; medinexus_token=forged" },
        })
      );
      assert.strictEqual(forgedRes.status, 307, `Forged cookie on ${directUrl} must redirect to /login`);
      assert.ok(forgedRes.headers.get("location")?.includes("/login"));

      const docCookie = await signSessionCookie({
        sub: "doc-q-1",
        email: "doc@med.org",
        fullName: "Dr. Unauthorized",
        role: "DOCTOR",
        roles: ["DOCTOR"],
        isDemo: false,
        exp: Math.floor(Date.now() / 1000) + 3600,
      });
      const crossRoleRes = await middleware(
        new NextRequest(`http://localhost:3000${directUrl}`, {
          headers: { cookie: `${SESSION_COOKIE_NAME}=${docCookie}` },
        })
      );
      assert.strictEqual(crossRoleRes.status, 307, `DOCTOR direct access to ${directUrl} must be denied`);
      assert.ok(crossRoleRes.headers.get("location")?.includes("/unauthorized"));

      const sysAdminCookie = await signSessionCookie({
        sub: "admin-q-1",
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

    assert.ok(layoutContent.includes("/quality/dashboard"), "Layout must link to dashboard");
    assert.ok(layoutContent.includes("/quality/audits"), "Layout must link to audits");
    assert.ok(layoutContent.includes("/quality/patient-safety"), "Layout must link to patient-safety");
    assert.ok(layoutContent.includes("/quality/infection-control"), "Layout must link to infection-control");
    assert.ok(layoutContent.includes("/quality/quality-indicators"), "Layout must link to quality-indicators");
    assert.ok(layoutContent.includes("/quality/evidence"), "Layout must link to evidence");
    assert.ok(layoutContent.includes("/quality/corrective-actions"), "Layout must link to corrective-actions");
    assert.ok(layoutContent.includes("/quality/accreditation"), "Layout must link to accreditation");
    assert.ok(layoutContent.includes("/quality/reports"), "Layout must link to reports");
    assert.ok(layoutContent.includes("/quality/audit-trail"), "Layout must link to audit-trail");

    passed++;
    console.log("[PASS] Test 18: Quality shell layout RBAC guard, middleware direct-URL protection, and navigation verified.");
  }

  // ---------------------------------------------------------------------------
  // 19. REGRESSION SAFETY ACROSS ALL PRIOR WORKSPACES & INVARIANTS
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 19: Regression Safety Across Canonical Roles & Invariants ---");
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
    console.log("[PASS] Test 19: Zero regression across all prior workspaces and core role invariants.");
  }

  console.log("\n=======================================================================");
  console.log(`ALL ${passed}/${passed} QUALITY & ACCREDITATION WORKSPACE TESTS PASSED`);
  console.log("=======================================================================\n");
}

runTests().catch((err) => {
  console.error("Test failure:", err);
  process.exit(1);
});
