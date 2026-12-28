import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { NextRequest } from "next/server";

import { middleware } from "../src/middleware";
import { SESSION_COOKIE_NAME, signSessionCookie } from "../src/lib/session-cookie";
import { nurseService } from "../src/services/nurse.service";
import {
  isRoleAuthorizedForRoute,
  getRequiredRolesForRoute,
  isProtectedDashboardRoute,
} from "../src/constants/roles";
import type { AuthRole } from "../src/constants/roles";

async function runTests() {
  console.log("=== RUNNING NURSE / CLINICAL STAFF WORKSPACE INTEGRATION TESTS ===\n");

  let passed = 0;

  const nurseAppDir = path.resolve(__dirname, "../src/app/nurse");

  // ---------------------------------------------------------------------------
  // 1. NURSE WORKSPACE ROUTE DISK EXISTENCE
  // ---------------------------------------------------------------------------
  console.log("--- Test 1: Nurse Workspace Route Existence on Disk ---");
  {
    const expectedRoutes = [
      { file: "layout.tsx", desc: "Nurse Root Layout" },
      { file: "page.tsx", desc: "Nurse Index Redirect" },
      { file: path.join("dashboard", "page.tsx"), desc: "Clinical Command Dashboard" },
      { file: path.join("patients", "page.tsx"), desc: "Assigned Patients Roster" },
      { file: path.join("appointments", "page.tsx"), desc: "Clinical Encounters Queue" },
      { file: path.join("vitals", "page.tsx"), desc: "Vital Signs Intake Station" },
      { file: path.join("medications", "page.tsx"), desc: "Medication Administration Tracking" },
      { file: path.join("lab-results", "page.tsx"), desc: "Laboratory Orders & Diagnostic Findings" },
      { file: path.join("clinical-notes", "page.tsx"), desc: "Longitudinal Clinical Notes & Timeline" },
      { file: path.join("tasks", "page.tsx"), desc: "Shift Care Tasks & Worklist" },
      { file: path.join("alerts", "page.tsx"), desc: "Clinical Safety Alerts & Decision Support" },
    ];

    for (const route of expectedRoutes) {
      const fullPath = path.join(nurseAppDir, route.file);
      assert.strictEqual(
        fs.existsSync(fullPath),
        true,
        `Expected ${route.desc} file to exist at ${fullPath}`
      );
    }

    passed++;
    console.log(`[PASS] Test 1: All ${expectedRoutes.length} Nurse workspace routes and layout verified on disk.`);
  }

  // ---------------------------------------------------------------------------
  // 2. ROLE AUTHORIZATION BOUNDARIES FOR NURSE ROUTES
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 2: Role Authorization Boundaries for Nurse Routes ---");
  {
    const nurseRoutes = [
      "/nurse/dashboard",
      "/nurse/patients",
      "/nurse/appointments",
      "/nurse/vitals",
      "/nurse/medications",
      "/nurse/lab-results",
      "/nurse/clinical-notes",
      "/nurse/tasks",
      "/nurse/alerts",
    ];

    for (const route of nurseRoutes) {
      // Protected dashboard route check
      assert.strictEqual(
        isProtectedDashboardRoute(route),
        true,
        `Route ${route} must be recognized as a protected dashboard route`
      );

      // NURSE and SYSTEM_ADMIN must be authorized
      assert.strictEqual(
        isRoleAuthorizedForRoute("NURSE" as any, route),
        true,
        `NURSE must be authorized for ${route}`
      );
      assert.strictEqual(
        isRoleAuthorizedForRoute("SYSTEM_ADMIN", route),
        true,
        `SYSTEM_ADMIN must be authorized for ${route}`
      );

      // Non-nurse roles must be strictly blocked
      const disallowedRoles: AuthRole[] = [
        "PATIENT",
        "DOCTOR",
        "HOSPITAL_ADMIN",
        "LAB_ADMIN",
        "PHARMACY_ADMIN",
        "INSURANCE_AGENT",
      ];

      for (const role of disallowedRoles) {
        assert.strictEqual(
          isRoleAuthorizedForRoute(role, route),
          false,
          `Role ${role} must be strictly blocked from ${route}`
        );
      }
    }

    passed++;
    console.log("[PASS] Test 2: NURSE and SYSTEM_ADMIN granted access; 6 non-nurse roles strictly denied.");
  }

  // ---------------------------------------------------------------------------
  // 3. NURSE ISOLATION BOUNDARIES (NURSE BLOCKED FROM OTHER WORKSPACES)
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 3: Nurse Isolation Boundaries Across Workspaces ---");
  {
    const restrictedExternalRoutes = [
      { route: "/admin/dashboard", target: "Super Admin Platform Governance" },
      { route: "/admin/audit", target: "Super Admin Audit Trail" },
      { route: "/doctor/prescriptions", target: "Doctor Prescription Authoring" },
      { route: "/pharmacy/dispensing", target: "Pharmacy Dispense Execution" },
      { route: "/laboratory/results", target: "Pathology Diagnostic Verification" },
      { route: "/insurance/claims", target: "Insurance Claims Adjudication" },
      { route: "/government/admin", target: "Government Oversight" },
    ];

    for (const { route, target } of restrictedExternalRoutes) {
      assert.strictEqual(
        isRoleAuthorizedForRoute("NURSE" as any, route),
        false,
        `NURSE must be blocked from ${target} (${route})`
      );
    }

    passed++;
    console.log("[PASS] Test 3: NURSE strictly blocked from Admin, Doctor Prescribing, Pharmacy Dispensing, Laboratory Verification, Insurance, and Government modules.");
  }

  // ---------------------------------------------------------------------------
  // 4. NURSE SERVICE CONTRACT & METHOD SIGNATURES
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 4: Nurse Service Contract & Method Signatures ---");
  {
    const requiredMethods = [
      "evaluateVitalsRanges",
      "getShiftSummary",
      "getShiftAppointments",
      "updateEncounterStatus",
      "getAssignedPatients",
      "getPatientDetails",
      "getLabOrders",
      "getPrescriptions",
      "getClinicalTimeline",
      "getClinicalAlerts",
      "recordVitalsSafe",
      "deriveShiftTasks",
    ];

    for (const method of requiredMethods) {
      assert.strictEqual(
        typeof (nurseService as any)[method],
        "function",
        `nurseService must define method ${method}`
      );
    }

    passed++;
    console.log(`[PASS] Test 4: All ${requiredMethods.length} nurseService contract methods verified.`);
  }

  // ---------------------------------------------------------------------------
  // 5. PHYSIOLOGICAL VITALS RANGE EVALUATION LOGIC
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 5: Physiological Vitals Range Evaluation Logic ---");
  {
    // Normal baseline values
    const normalResult = nurseService.evaluateVitalsRanges({
      systolicBp: 120,
      diastolicBp: 80,
      heartRate: 72,
      temperature: 37.0,
      temperatureUnit: "C",
      respiratoryRate: 16,
      oxygenSaturation: 98,
    });
    assert.strictEqual(normalResult.isAbnormal, false);
    assert.strictEqual(normalResult.flags.length, 0);

    // Systolic Hypertension
    const sysHighResult = nurseService.evaluateVitalsRanges({ systolicBp: 155 });
    assert.strictEqual(sysHighResult.isAbnormal, true);
    assert.ok(sysHighResult.flags.some((f) => f.includes("Systolic Hypertension")));

    // Systolic Hypotension
    const sysLowResult = nurseService.evaluateVitalsRanges({ systolicBp: 82 });
    assert.strictEqual(sysLowResult.isAbnormal, true);
    assert.ok(sysLowResult.flags.some((f) => f.includes("Systolic Hypotension")));

    // Diastolic Hypertension
    const diaHighResult = nurseService.evaluateVitalsRanges({ diastolicBp: 98 });
    assert.strictEqual(diaHighResult.isAbnormal, true);
    assert.ok(diaHighResult.flags.some((f) => f.includes("Diastolic Hypertension")));

    // Diastolic Hypotension
    const diaLowResult = nurseService.evaluateVitalsRanges({ diastolicBp: 52 });
    assert.strictEqual(diaLowResult.isAbnormal, true);
    assert.ok(diaLowResult.flags.some((f) => f.includes("Diastolic Hypotension")));

    // Tachycardia
    const tachyResult = nurseService.evaluateVitalsRanges({ heartRate: 115 });
    assert.strictEqual(tachyResult.isAbnormal, true);
    assert.ok(tachyResult.flags.some((f) => f.includes("Tachycardia")));

    // Bradycardia
    const bradyResult = nurseService.evaluateVitalsRanges({ heartRate: 48 });
    assert.strictEqual(bradyResult.isAbnormal, true);
    assert.ok(bradyResult.flags.some((f) => f.includes("Bradycardia")));

    // Hypoxia / Low SpO2
    const hypoxiaResult = nurseService.evaluateVitalsRanges({ oxygenSaturation: 91 });
    assert.strictEqual(hypoxiaResult.isAbnormal, true);
    assert.ok(hypoxiaResult.flags.some((f) => f.includes("Hypoxia")));

    // Febrile (Celsius)
    const febrileResult = nurseService.evaluateVitalsRanges({ temperature: 38.6, temperatureUnit: "C" });
    assert.strictEqual(febrileResult.isAbnormal, true);
    assert.ok(febrileResult.flags.some((f) => f.includes("Febrile")));

    // Hypothermia
    const hypothermiaResult = nurseService.evaluateVitalsRanges({ temperature: 34.8, temperatureUnit: "C" });
    assert.strictEqual(hypothermiaResult.isAbnormal, true);
    assert.ok(hypothermiaResult.flags.some((f) => f.includes("Hypothermia")));

    // Tachypnea
    const tachypneaResult = nurseService.evaluateVitalsRanges({ respiratoryRate: 26 });
    assert.strictEqual(tachypneaResult.isAbnormal, true);
    assert.ok(tachypneaResult.flags.some((f) => f.includes("Tachypnea")));

    // Bradypnea
    const bradypneaResult = nurseService.evaluateVitalsRanges({ respiratoryRate: 8 });
    assert.strictEqual(bradypneaResult.isAbnormal, true);
    assert.ok(bradypneaResult.flags.some((f) => f.includes("Bradypnea")));

    passed++;
    console.log("[PASS] Test 5: Physiological range evaluation verified across normal and 11 distinct abnormal scenarios.");
  }

  // ---------------------------------------------------------------------------
  // 6. SHIFT TASK DERIVATION LOGIC
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 6: Shift Task Derivation Logic ---");
  {
    const mockAppointments = [
      {
        id: "appt-001",
        patientId: "patient-111",
        patientName: "Jane Doe",
        status: "PENDING",
        time: "09:30 AM",
        reason: "Pre-operative evaluation",
      },
      {
        id: "appt-002",
        patientId: "patient-222",
        patientName: "John Smith",
        status: "COMPLETED", // Should not generate pending vitals intake task
        time: "08:00 AM",
        reason: "Routine follow-up",
      },
    ] as any[];

    const mockLabOrders = [
      {
        id: "order-999",
        patient_id: "patient-111",
        status: "ORDERED",
        tests: [{ code: "CBC", name: "Complete Blood Count" }],
      },
      {
        id: "order-888",
        patient_id: "patient-333",
        status: "COMPLETED", // Should not generate pending specimen intake task
        tests: [],
      },
    ] as any[];

    const tasks = nurseService.deriveShiftTasks(mockAppointments, mockLabOrders);

    // Exactly 2 tasks derived (1 from pending appt, 1 from ordered lab)
    assert.strictEqual(tasks.length, 2);

    const vitalsTask = tasks.find((t) => t.category === "VITALS");
    assert.ok(vitalsTask);
    assert.strictEqual(vitalsTask?.patientId, "patient-111");
    assert.strictEqual(vitalsTask?.status, "PENDING");
    assert.ok(vitalsTask?.title.includes("Jane Doe"));

    const specimenTask = tasks.find((t) => t.category === "SPECIMEN");
    assert.ok(specimenTask);
    assert.strictEqual(specimenTask?.patientId, "patient-111");
    assert.strictEqual(specimenTask?.priority, "URGENT");
    assert.strictEqual(specimenTask?.status, "PENDING");

    passed++;
    console.log("[PASS] Test 6: Shift care tasks derived deterministically from appointments and lab orders.");
  }

  // ---------------------------------------------------------------------------
  // 7. SAFE VITALS RECORDING CAPABILITY GATE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 7: Safe Vitals Recording Capability Gate ---");
  {
    const input = {
      patientId: "patient-123",
      systolicBp: 130,
      diastolicBp: 85,
      heartRate: 75,
      temperature: 36.8,
      respiratoryRate: 14,
      oxygenSaturation: 99,
    };

    const { vitalsService } = await import("../src/services/vitals.service");
    const origRecordVitals = vitalsService.recordVitals;
    vitalsService.recordVitals = async (payload: any) => ({
      id: "vit-test-001",
      patientId: payload.patientId,
      recordedAt: new Date().toISOString(),
    } as any);
    try {
      const okResult = await nurseService.recordVitalsSafe(input);
      assert.strictEqual(okResult.success, true);
      assert.strictEqual(okResult.evaluation.isAbnormal, false);
      assert.ok(okResult.persistedVitals?.id === "vit-test-001");
    } finally {
      vitalsService.recordVitals = origRecordVitals;
    }

    vitalsService.recordVitals = async () => {
      const err: any = new Error("Backend persistence unavailable");
      err.status = 503;
      throw err;
    };
    try {
      const failResult = await nurseService.recordVitalsSafe(input);
      assert.strictEqual(failResult.success, false, "recordVitalsSafe must fail loudly when API fails");
      assert.strictEqual(failResult.errorStatus, 503);
    } finally {
      vitalsService.recordVitals = origRecordVitals;
    }
    const nurseServiceSrc = fs.readFileSync(
      path.join(__dirname, "../src/services/nurse.service.ts"),
      "utf-8"
    );
    assert.ok(nurseServiceSrc.includes("vitalsService.recordVitals"));
    assert.ok(!nurseServiceSrc.includes("shift memory"));

    passed++;
    console.log("[PASS] Test 7: recordVitalsSafe preserves clinical safety and propagates real API errors.");
  }

  // ---------------------------------------------------------------------------
  // 8. ZERO FAKE DATA / MATH.RANDOM() AUDIT
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 8: Zero Fake Data / Math.random() Audit in Nurse Workspace ---");
  {
    const scanDirectory = (dir: string) => {
      const entries = fs.readdirSync(dir, { withFileTypes: true });
      for (const entry of entries) {
        const fullPath = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          scanDirectory(fullPath);
        } else if (entry.isFile() && (entry.name.endsWith(".tsx") || entry.name.endsWith(".ts"))) {
          const content = fs.readFileSync(fullPath, "utf-8");
          assert.strictEqual(
            content.includes("Math.random()"),
            false,
            `Forbidden Math.random() found in ${fullPath}`
          );
        }
      }
    };

    scanDirectory(nurseAppDir);

    const servicePath = path.resolve(__dirname, "../src/services/nurse.service.ts");
    const serviceContent = fs.readFileSync(servicePath, "utf-8");
    assert.strictEqual(
      serviceContent.includes("Math.random()"),
      false,
      `Forbidden Math.random() found in ${servicePath}`
    );

    passed++;
    console.log("[PASS] Test 8: Zero Math.random() verified across all nurse workspace files and services.");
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

    scanDir(nurseAppDir);

    passed++;
    console.log("[PASS] Test 9: Zero credential secrets or token leakage in Nurse workspace.");
  }

  // ---------------------------------------------------------------------------
  // 10. PRESCRIBING & DISPENSING BOUNDARY DISCLOSURES
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 10: Prescribing & Dispensing Boundary Disclosures ---");
  {
    const medPagePath = path.join(nurseAppDir, "medications", "page.tsx");
    const content = fs.readFileSync(medPagePath, "utf-8");

    assert.ok(
      content.includes("Prescribing & Dispensing Boundary Policy"),
      "Medications page must clearly state Prescribing & Dispensing Boundary Policy"
    );
    assert.ok(
      content.includes("licensed physician") || content.includes("attending physician"),
      "Medications page must affirm prescriptions originate from licensed physician"
    );
    assert.ok(
      content.includes("Pharmacy") || content.includes("pharmacist"),
      "Medications page must affirm dispensing is executed by licensed pharmacy staff"
    );

    passed++;
    console.log("[PASS] Test 10: Prescribing and dispensing boundary disclosures verified in code.");
  }

  // ---------------------------------------------------------------------------
  // 11. LABORATORY DIAGNOSTIC VERIFICATION BOUNDARY DISCLOSURE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 11: Laboratory Verification Boundary Disclosure ---");
  {
    const labPagePath = path.join(nurseAppDir, "lab-results", "page.tsx");
    const content = fs.readFileSync(labPagePath, "utf-8");

    assert.ok(
      content.includes("Diagnostic Authority & Verification Boundary Policy"),
      "Lab results page must define diagnostic verification boundary policy"
    );
    assert.ok(
      content.includes("pathologist") || content.includes("laboratory technician") || content.includes("pathology"),
      "Lab results page must cite pathology/laboratory verification authority"
    );

    passed++;
    console.log("[PASS] Test 11: Laboratory diagnostic verification boundary disclosure verified in code.");
  }

  // ---------------------------------------------------------------------------
  // 12. CLINICAL DOCUMENTATION WRITE BOUNDARY DISCLOSURE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 12: Clinical Documentation Write Boundary Disclosure ---");
  {
    const notesPagePath = path.join(nurseAppDir, "clinical-notes", "page.tsx");
    const content = fs.readFileSync(notesPagePath, "utf-8");

    assert.ok(
      content.includes("Clinical Documentation & Write Boundary Policy"),
      "Clinical notes page must state documentation boundary policy"
    );
    assert.ok(
      content.includes("DOCTOR") || content.includes("physician") || content.includes("attending"),
      "Clinical notes page must state formal signing requires doctor or system admin"
    );

    passed++;
    console.log("[PASS] Test 12: Clinical documentation write boundary disclosure verified in code.");
  }

  // ---------------------------------------------------------------------------
  // 13. REAL-TIME TELEMETRY WEBSOCKET NOTICE
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 13: Real-Time Telemetry WebSocket Notice ---");
  {
    const alertsPagePath = path.join(nurseAppDir, "alerts", "page.tsx");
    const content = fs.readFileSync(alertsPagePath, "utf-8");

    assert.ok(
      content.includes("Real-Time Telemetry Notice"),
      "Alerts page must include real-time telemetry notice"
    );
    assert.ok(
      content.includes("WebSocket") || content.includes("streaming"),
      "Alerts page must truthfully disclose WebSocket status"
    );

    passed++;
    console.log("[PASS] Test 13: Real-time telemetry WebSocket notice verified in code.");
  }

  // ---------------------------------------------------------------------------
  // 14. TRUTHFUL EMPTY STATE VERIFICATION
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 14: Truthful Empty State Verification ---");
  {
    const filesToCheck = [
      path.join(nurseAppDir, "patients", "page.tsx"),
      path.join(nurseAppDir, "appointments", "page.tsx"),
      path.join(nurseAppDir, "medications", "page.tsx"),
      path.join(nurseAppDir, "lab-results", "page.tsx"),
      path.join(nurseAppDir, "clinical-notes", "page.tsx"),
      path.join(nurseAppDir, "alerts", "page.tsx"),
    ];

    for (const filePath of filesToCheck) {
      const content = fs.readFileSync(filePath, "utf-8");
      assert.ok(
        content.includes("No assigned clinical data available.") ||
          content.includes("No active clinical safety alerts") ||
          content.includes("No clinical encounters found"),
        `File ${filePath} must contain a truthful empty state message`
      );
    }

    passed++;
    console.log("[PASS] Test 14: Truthful empty states verified across all nurse workspace data views.");
  }

  // ---------------------------------------------------------------------------
  // 15. NURSE ROOT LAYOUT AUTH, CENTRALIZED RBAC & DIRECT-URL MIDDLEWARE CHECKS
  // ---------------------------------------------------------------------------
  console.log("\n--- Test 15: Nurse Root Layout Auth & RBAC Enforcement ---");
  {
    const layoutPath = path.join(nurseAppDir, "layout.tsx");
    const content = fs.readFileSync(layoutPath, "utf-8");

    assert.ok(
      content.includes('isRolesAuthorizedForRoute(session.user.roles, session.user.role, "/nurse"'),
      "Nurse layout must enforce centralized multi-role RBAC via isRolesAuthorizedForRoute"
    );
    assert.ok(
      content.includes("/login"),
      "Unauthenticated users must be redirected to /login"
    );
    assert.ok(
      content.includes("/unauthorized"),
      "Unauthorized roles must be redirected to /unauthorized"
    );

    const requiredRoles = getRequiredRolesForRoute("/nurse");
    assert.ok(requiredRoles?.includes("NURSE"), "Centralized /nurse policy must include NURSE");
    assert.ok(requiredRoles?.includes("SYSTEM_ADMIN"), "Centralized /nurse policy must include SYSTEM_ADMIN");

    for (const directUrl of ["/nurse", "/nurse/dashboard", "/nurse/vitals", "/nurse/tasks"]) {
      const anonRes = await middleware(new NextRequest(`http://localhost:3000${directUrl}`));
      assert.strictEqual(anonRes.status, 307);
      assert.ok(anonRes.headers.get("location")?.includes("/login"));

      const docCookie = await signSessionCookie({
        sub: "doc-n-1",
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
        sub: "adm-n-1",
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
    console.log("[PASS] Test 15: Nurse layout RBAC, middleware direct-URL protection, and authentication guards verified.");
  }

  console.log("\n=================================================================");
  console.log(`ALL ${passed}/${passed} NURSE CLINICAL STAFF INTEGRATION TESTS PASSED`);
  console.log("=================================================================\n");
}

runTests().catch((err) => {
  console.error("Test failure:", err);
  process.exit(1);
});
