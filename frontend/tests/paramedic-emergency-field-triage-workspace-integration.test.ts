import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { NextRequest } from "next/server";

import { middleware } from "../src/middleware";
import { SESSION_COOKIE_NAME, signSessionCookie } from "../src/lib/session-cookie";
import { paramedicService } from "../src/services/paramedic.service";
import {
  isRoleAuthorizedForRoute,
  getRequiredRolesForRoute,
  isProtectedDashboardRoute,
  PARAMEDIC_DASHBOARD_ROUTE,
} from "../src/constants/roles";
import type { AuthRole } from "../src/constants/roles";

async function runTests() {
  console.log("=== RUNNING EMERGENCY / PARAMEDIC MOBILE FIELD TRIAGE INTEGRATION TESTS ===\n");

  let passed = 0;

  const paramedicAppDir = path.resolve(__dirname, "../src/app/paramedic");

  // ---------------------------------------------------------------------------
  // 1. PARAMEDIC WORKSPACE ROUTE DISK EXISTENCE
  // ---------------------------------------------------------------------------
  console.log("--- Test 1: Paramedic Workspace Route Existence on Disk ---");
  {
    const expectedRoutes = [
      { file: "layout.tsx", desc: "Paramedic Root Mobile Shell Layout" },
      { file: "page.tsx", desc: "Paramedic Index Redirect to Dashboard" },
      { file: path.join("dashboard", "page.tsx"), desc: "Field Incident Command Center" },
      { file: path.join("incidents", "page.tsx"), desc: "Active Incidents & Dispatch Stream" },
      { file: path.join("patients", "page.tsx"), desc: "Emergency Patient & Break-Glass Profile" },
      { file: path.join("triage", "page.tsx"), desc: "Rapid Field Triage & ESI Classification" },
      { file: path.join("hospitals", "page.tsx"), desc: "Receiving Hospitals Directory" },
      { file: path.join("ambulances", "page.tsx"), desc: "Ambulance Fleet Status" },
      { file: path.join("handover", "page.tsx"), desc: "SBAR Pre-Hospital ED Handover" },
      { file: path.join("history", "page.tsx"), desc: "Emergency Field Access Audit Log" },
    ];

    for (const route of expectedRoutes) {
      const fullPath = path.join(paramedicAppDir, route.file);
      assert.strictEqual(
        fs.existsSync(fullPath),
        true,
        `Expected ${route.desc} file to exist at ${fullPath}`
      );
    }

    passed++;
    console.log(`[PASS] Test 1: All ${expectedRoutes.length} Paramedic workspace routes verified on disk.`);
  }

  // ---------------------------------------------------------------------------
  // 2. ROLE AUTHORIZATION BOUNDARIES FOR PARAMEDIC ROUTES
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 2: Role Authorization Boundaries for Paramedic Routes ---");
  {
    const paramedicRoutes = [
      "/paramedic/dashboard",
      "/paramedic/incidents",
      "/paramedic/patients",
      "/paramedic/triage",
      "/paramedic/hospitals",
      "/paramedic/ambulances",
      "/paramedic/handover",
      "/paramedic/history",
    ];

    assert.strictEqual(PARAMEDIC_DASHBOARD_ROUTE, "/paramedic/dashboard");

    for (const route of paramedicRoutes) {
      assert.strictEqual(
        isProtectedDashboardRoute(route),
        true,
        `Route ${route} must be recognized as a protected dashboard route`
      );

      // PARAMEDIC and SYSTEM_ADMIN must be authorized
      assert.strictEqual(
        isRoleAuthorizedForRoute("PARAMEDIC" as any, route),
        true,
        `PARAMEDIC must be authorized for ${route}`
      );
      assert.strictEqual(
        isRoleAuthorizedForRoute("SYSTEM_ADMIN", route),
        true,
        `SYSTEM_ADMIN must be authorized for ${route}`
      );

      // Non-paramedic roles must be strictly blocked
      const disallowedRoles: (AuthRole | "NURSE" | "RADIOLOGIST")[] = [
        "PATIENT",
        "DOCTOR",
        "HOSPITAL_ADMIN",
        "LAB_ADMIN",
        "PHARMACY_ADMIN",
        "INSURANCE_AGENT",
        "NURSE",
        "RADIOLOGIST",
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
    console.log("[PASS] Test 2: PARAMEDIC and SYSTEM_ADMIN permitted; 8 non-paramedic roles strictly denied.");
  }

  // ---------------------------------------------------------------------------
  // 3. PARAMEDIC ISOLATION BOUNDARIES (PARAMEDIC BLOCKED FROM OTHER WORKSPACES)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 3: Paramedic Workspace Isolation Boundaries ---");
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
      { route: "/nurse/dashboard", target: "Nursing Station" },
    ];

    for (const { route, target } of restrictedExternalRoutes) {
      assert.strictEqual(
        isRoleAuthorizedForRoute("PARAMEDIC" as any, route),
        false,
        `PARAMEDIC must be blocked from ${target} (${route})`
      );
    }

    passed++;
    console.log("[PASS] Test 3: PARAMEDIC strictly isolated from Admin, Prescribing, Pharmacy, Pathology, Insurance, Government, Radiology, and Nursing workspaces.");
  }

  // ---------------------------------------------------------------------------
  // 4. PARAMEDIC SERVICE CONTRACT & METHOD SIGNATURES
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 4: Paramedic Service Contract & Method Signatures ---");
  {
    const requiredMethods = [
      "getSummary",
      "evaluateFieldVitals",
      "lookupEmergencyPatient",
      "requestBreakGlass",
      "getEmergencyAccessProfile",
      "getClinicalAlerts",
      "getDestinationHospitals",
      "getAmbulanceUnits",
      "getAmbulanceGpsNotice",
      "getHospitalCapacityNotice",
      "createFieldAssessment",
      "listFieldAssessments",
      "getFieldAssessment",
      "updateFieldAssessment",
      "reassessFieldTriage",
      "recordFieldVitals",
      "getFieldVitals",
      "submitFieldAssessment",
      "createHandover",
      "listHandovers",
      "listIncomingHospitalHandovers",
      "getHandover",
      "updateHandoverDraft",
      "submitHandover",
      "acknowledgeHandover",
      "rejectHandover",
      "getPatientFieldRecords",
    ];

    for (const method of requiredMethods) {
      assert.strictEqual(
        typeof (paramedicService as any)[method],
        "function",
        `paramedicService must define method ${method}`
      );
    }

    passed++;
    console.log(`[PASS] Test 4: All ${requiredMethods.length} paramedicService contract methods verified.`);
  }

  // ---------------------------------------------------------------------------
  // 5. FIELD VITALS EVALUATION LOGIC
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 5: Field Vitals Evaluation Logic ---");
  {
    // Normal vitals test
    const normal = paramedicService.evaluateFieldVitals({
      heartRate: 75,
      systolicBp: 120,
      diastolicBp: 80,
      oxygenSaturation: 98,
      respiratoryRate: 16,
      gcsScore: 15,
      bloodGlucoseMgDl: 100,
    });
    assert.strictEqual(normal.isCritical, false);
    assert.strictEqual(normal.flags.length, 0);

    // Shock / Hypotension test
    const shock = paramedicService.evaluateFieldVitals({ systolicBp: 85 });
    assert.strictEqual(shock.isCritical, true);
    assert.ok(shock.flags.some((f) => f.includes("Hypotension / Shock Warning")));

    // Hypertensive crisis test
    const htn = paramedicService.evaluateFieldVitals({ systolicBp: 195 });
    assert.strictEqual(htn.isCritical, true);
    assert.ok(htn.flags.some((f) => f.includes("Severe Hypertensive Crisis")));

    // Critical Tachycardia test
    const tachy = paramedicService.evaluateFieldVitals({ heartRate: 145 });
    assert.strictEqual(tachy.isCritical, true);
    assert.ok(tachy.flags.some((f) => f.includes("Critical Tachycardia")));

    // Severe Bradycardia test
    const brady = paramedicService.evaluateFieldVitals({ heartRate: 42 });
    assert.strictEqual(brady.isCritical, true);
    assert.ok(brady.flags.some((f) => f.includes("Severe Bradycardia")));

    // Severe Hypoxia test
    const hypoxia = paramedicService.evaluateFieldVitals({ oxygenSaturation: 88 });
    assert.strictEqual(hypoxia.isCritical, true);
    assert.ok(hypoxia.flags.some((f) => f.includes("Severe Hypoxia")));

    // Tachypnea test
    const tachypnea = paramedicService.evaluateFieldVitals({ respiratoryRate: 34 });
    assert.strictEqual(tachypnea.isCritical, true);
    assert.ok(tachypnea.flags.some((f) => f.includes("Severe Tachypnea")));

    // Severe Traumatic Brain Impairment test
    const severeTbi = paramedicService.evaluateFieldVitals({ gcsScore: 6 });
    assert.strictEqual(severeTbi.isCritical, true);
    assert.ok(severeTbi.flags.some((f) => f.includes("Severe Traumatic Brain Impairment")));

    // Severe Hypoglycemia test
    const lowSugar = paramedicService.evaluateFieldVitals({ bloodGlucoseMgDl: 48 });
    assert.strictEqual(lowSugar.isCritical, true);
    assert.ok(lowSugar.flags.some((f) => f.includes("Severe Hypoglycemia")));

    // Severe Hyperglycemia test
    const highSugar = paramedicService.evaluateFieldVitals({ bloodGlucoseMgDl: 340 });
    assert.strictEqual(highSugar.isCritical, true);
    assert.ok(highSugar.flags.some((f) => f.includes("Severe Hyperglycemia")));

    passed++;
    console.log("[PASS] Test 5: Field vitals evaluation logic verified against shock, hypoxia, coma, and metabolic thresholds.");
  }

  // ---------------------------------------------------------------------------
  // 6. BREAK-GLASS EMERGENCY ACCESS FLOW AND COMPLIANCE DISCLOSURE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 6: Break-Glass Emergency Access Flow & Compliance ---");
  {
    const patientsPageContent = fs.readFileSync(path.join(paramedicAppDir, "patients", "page.tsx"), "utf-8");
    assert.ok(patientsPageContent.includes("Emergency Break-Glass Authorization"));
    assert.ok(patientsPageContent.includes("Clinical justification is required"));
    assert.ok(patientsPageContent.includes("HIPAA §164.512(j) & DPDP §9(2)"));
    assert.ok(patientsPageContent.includes("paramedicService.lookupEmergencyPatient"));
    assert.ok(patientsPageContent.includes("paramedicService.requestBreakGlass"));

    passed++;
    console.log("[PASS] Test 6: Break-glass authorization, mandatory justification, and regulatory disclosures verified.");
  }

  // ---------------------------------------------------------------------------
  // 7. ESI TRIAGE LEVEL CLASSIFICATION & PRIMARY ASSESSMENT SURVEY
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 7: ESI Triage & Primary Survey Verification ---");
  {
    const triageContent = fs.readFileSync(path.join(paramedicAppDir, "triage", "page.tsx"), "utf-8");
    assert.ok(triageContent.includes("ESI 1 — Resuscitation"));
    assert.ok(triageContent.includes("ESI 2 — Emergent"));
    assert.ok(triageContent.includes("ESI 3 — Urgent"));
    assert.ok(triageContent.includes("ESI 4 — Less Urgent"));
    assert.ok(triageContent.includes("ESI 5 — Non-Urgent"));

    // Primary survey elements
    assert.ok(triageContent.includes("Airway Status"));
    assert.ok(triageContent.includes("Breathing / Ventilation"));
    assert.ok(triageContent.includes("Circulation & Pulses"));
    assert.ok(triageContent.includes("Consciousness (AVPU)"));
    assert.ok(triageContent.includes("Hemorrhage & Trauma"));

    passed++;
    console.log("[PASS] Test 7: ESI 1–5 triage scale and ABCDE primary survey components verified.");
  }

  // ---------------------------------------------------------------------------
  // 8. SBAR HANDOVER STRUCTURE AND LOCAL VS TRANSMITTED DISTINCTION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 8: SBAR Handover Structure and State Distinction ---");
  {
    const handoverContent = fs.readFileSync(path.join(paramedicAppDir, "handover", "page.tsx"), "utf-8");
    assert.ok(handoverContent.includes("SITUATION"));
    assert.ok(handoverContent.includes("BACKGROUND"));
    assert.ok(handoverContent.includes("ASSESSMENT"));
    assert.ok(handoverContent.includes("RECOMMENDATION"));
    assert.ok(handoverContent.includes("DRAFT (NOT SUBMITTED)"));
    assert.ok(handoverContent.includes("SUBMITTED TO RECEIVING ED"));
    assert.ok(handoverContent.includes("ACKNOWLEDGED BY RECEIVING ED"));
    assert.ok(handoverContent.includes("REJECTED / CLARIFICATION REQUESTED"));
    assert.strictEqual(handoverContent.includes("TRANSMITTED_SERVER"), false, "Must not use legacy client-only TRANSMITTED_SERVER status");

    const hospitalEmergencyContent = fs.readFileSync(
      path.resolve(__dirname, "../src/app/hospital/emergency/page.tsx"),
      "utf-8"
    );
    assert.ok(hospitalEmergencyContent.includes("listIncomingHospitalHandovers"));
    assert.ok(hospitalEmergencyContent.includes("acknowledgeHandover"));
    assert.ok(hospitalEmergencyContent.includes("rejectHandover"));

    const doctorModalContent = fs.readFileSync(
      path.resolve(__dirname, "../src/components/doctor/patient-workspace-modal.tsx"),
      "utf-8"
    );
    assert.ok(doctorModalContent.includes("getPatientFieldRecords"));

    passed++;
    console.log("[PASS] Test 8: Persistent SBAR structure, lifecycle statuses, Hospital ED acknowledgement & Doctor visibility verified.");
  }

  // ---------------------------------------------------------------------------
  // 9. ZERO FAKE DATA / MATH.RANDOM() AUDIT
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 9: Zero Fake Data / Math.random() Audit in Paramedic Workspace ---");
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

    scanDir(paramedicAppDir);
    const serviceContent = fs.readFileSync(path.resolve(__dirname, "../src/services/paramedic.service.ts"), "utf-8");
    assert.strictEqual(
      serviceContent.includes("Math.random()"),
      false,
      "Forbidden Math.random() detected in paramedic.service.ts"
    );

    passed++;
    console.log("[PASS] Test 9: 0 instances of Math.random() verified across all paramedic workspace files and services.");
  }

  // ---------------------------------------------------------------------------
  // 10. ZERO SECRETS / CREDENTIAL LEAKAGE AUDIT
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 10: Zero Secrets / Credential Leakage Audit ---");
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

    scanForSecrets(paramedicAppDir);

    passed++;
    console.log("[PASS] Test 10: Zero hardcoded credentials or API keys in paramedic workspace.");
  }

  // ---------------------------------------------------------------------------
  // 11. TRUTHFUL CAD / 108 DISPATCH BOUNDARY NOTICE VERIFICATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 11: Truthful CAD / 108 Dispatch Boundary Notice ---");
  {
    const ambulancesContent = fs.readFileSync(path.join(paramedicAppDir, "ambulances", "page.tsx"), "utf-8");
    assert.ok(
      ambulancesContent.includes("CAD / 108 automated dispatch integration is not connected"),
      "Ambulances page must state CAD / 108 automated dispatch is not connected"
    );

    passed++;
    console.log("[PASS] Test 11: Truthful CAD / 108 dispatch boundary notice verified in ambulances page.");
  }

  // ---------------------------------------------------------------------------
  // 12. TRUTHFUL LIVE AMBULANCE GPS NOT CONNECTED NOTICE VERIFICATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 12: Truthful Live Ambulance GPS Boundary Notice ---");
  {
    const notice = paramedicService.getAmbulanceGpsNotice();
    assert.strictEqual(
      notice,
      "Live ambulance GPS: Not Connected. Unit location is based on assigned station and crew-reported dispatch status."
    );

    const ambulancesContent = fs.readFileSync(path.join(paramedicAppDir, "ambulances", "page.tsx"), "utf-8");
    assert.ok(
      ambulancesContent.includes("getAmbulanceGpsNotice"),
      "Ambulances page must render the live GPS boundary notice"
    );

    passed++;
    console.log("[PASS] Test 12: Truthful live GPS boundary notice verified in service and UI.");
  }

  // ---------------------------------------------------------------------------
  // 13. TRUTHFUL HOSPITAL CAPACITY NOT CONNECTED NOTICE VERIFICATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 13: Truthful Hospital Capacity Boundary Notice ---");
  {
    const notice = paramedicService.getHospitalCapacityNotice();
    assert.strictEqual(
      notice,
      "Real-time capacity: Not Connected. Hospital emergency capability is verified from accredited facility directory."
    );

    const hospitalsContent = fs.readFileSync(path.join(paramedicAppDir, "hospitals", "page.tsx"), "utf-8");
    assert.ok(
      hospitalsContent.includes("getHospitalCapacityNotice"),
      "Hospitals page must render the capacity boundary notice"
    );

    passed++;
    console.log("[PASS] Test 13: Truthful hospital capacity notice verified in service and UI.");
  }

  // ---------------------------------------------------------------------------
  // 14. CLINICAL AI SAFETY NON-AUTONOMOUS DISCLAIMER VERIFICATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 14: Clinical AI Non-Autonomous Disclaimer Verification ---");
  {
    const mandatoryDisclaimer =
      "Clinical decision support only. Final clinical decisions remain with qualified emergency professionals.";

    const pagesWithAiDisclaimer = [
      path.join(paramedicAppDir, "dashboard", "page.tsx"),
      path.join(paramedicAppDir, "triage", "page.tsx"),
    ];

    for (const file of pagesWithAiDisclaimer) {
      const content = fs.readFileSync(file, "utf-8");
      assert.ok(
        content.includes(mandatoryDisclaimer),
        `Mandatory AI safety disclaimer must exist in ${file}`
      );
    }

    passed++;
    console.log("[PASS] Test 14: Clinical AI operates strictly as non-autonomous decision support with mandatory disclaimers.");
  }

  // ---------------------------------------------------------------------------
  // 15. TRUTHFUL EMPTY STATE VERIFICATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 15: Truthful Empty State Verification ---");
  {
    const filesToCheck = [
      { path: path.join(paramedicAppDir, "dashboard", "page.tsx"), pattern: "No active emergency incident" },
      { path: path.join(paramedicAppDir, "incidents", "page.tsx"), pattern: "No active emergency incident" },
      { path: path.join(paramedicAppDir, "patients", "page.tsx"), pattern: "No emergency patient selected" },
      { path: path.join(paramedicAppDir, "hospitals", "page.tsx"), pattern: "No emergency facilities found" },
      { path: path.join(paramedicAppDir, "ambulances", "page.tsx"), pattern: "No ambulance units found" },
      { path: path.join(paramedicAppDir, "history", "page.tsx"), pattern: "No emergency field access grants or encounters recorded" },
    ];

    for (const { path: filePath, pattern } of filesToCheck) {
      const content = fs.readFileSync(filePath, "utf-8");
      assert.ok(
        content.includes(pattern),
        `File ${filePath} must contain truthful empty state message "${pattern}"`
      );
    }

    passed++;
    console.log("[PASS] Test 15: Truthful empty states verified across all paramedic workspace data views.");
  }

  // ---------------------------------------------------------------------------
  // 16. PARAMEDIC ROOT LAYOUT AUTH, CENTRALIZED RBAC & DIRECT-URL MIDDLEWARE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 16: Paramedic Root Layout Auth & RBAC Enforcement ---");
  {
    const content = fs.readFileSync(path.join(paramedicAppDir, "layout.tsx"), "utf-8");

    assert.ok(
      content.includes('isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/paramedic"'),
      "Paramedic layout must enforce centralized multi-role RBAC via isRolesAuthorizedForRoute"
    );
    assert.ok(
      content.includes("/login"),
      "Unauthenticated users must be redirected to /login"
    );
    assert.ok(
      content.includes("/unauthorized"),
      "Unauthorized roles must be redirected to /unauthorized"
    );

    const requiredRoles = getRequiredRolesForRoute("/paramedic");
    assert.ok(requiredRoles?.includes("PARAMEDIC"), "Centralized /paramedic policy must include PARAMEDIC");
    assert.ok(requiredRoles?.includes("SYSTEM_ADMIN"), "Centralized /paramedic policy must include SYSTEM_ADMIN");

    for (const directUrl of ["/paramedic", "/paramedic/dashboard", "/paramedic/triage", "/paramedic/handover"]) {
      const anonRes = await middleware(new NextRequest(`http://localhost:3000${directUrl}`));
      assert.strictEqual(anonRes.status, 307);
      assert.ok(anonRes.headers.get("location")?.includes("/login"));

      const patCookie = await signSessionCookie({
        sub: "pat-p-1",
        email: "pat@med.org",
        fullName: "Patient CrossRole",
        role: "PATIENT",
        roles: ["PATIENT"],
        isDemo: false,
        exp: Math.floor(Date.now() / 1000) + 3600,
      });
      const crossRes = await middleware(
        new NextRequest(`http://localhost:3000${directUrl}`, {
          headers: { cookie: `${SESSION_COOKIE_NAME}=${patCookie}` },
        })
      );
      assert.strictEqual(crossRes.status, 307);
      assert.ok(crossRes.headers.get("location")?.includes("/unauthorized"));

      const adminCookie = await signSessionCookie({
        sub: "adm-p-1",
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
    console.log("[PASS] Test 16: Paramedic layout RBAC, middleware direct-URL protection, and authentication guards verified.");
  }

  console.log("\n=======================================================================");
  console.log(`ALL ${passed}/${passed} EMERGENCY / PARAMEDIC WORKSPACE TESTS PASSED`);
  console.log("=======================================================================\n");
}

runTests().catch((err) => {
  console.error("Test failure:", err);
  process.exit(1);
});
