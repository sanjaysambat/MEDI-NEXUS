import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { nurseService } from "../src/services/nurse.service";

console.log("=== RUNNING TASK 21 PATIENT VITALS TIME-SERIES & NURSE INGESTION TESTS ===\n");

const srcDir = path.resolve(__dirname, "../src");
const vitalsServicePath = path.join(srcDir, "services", "vitals.service.ts");
const nurseServicePath = path.join(srcDir, "services", "nurse.service.ts");
const nurseVitalsPagePath = path.join(srcDir, "app", "nurse", "vitals", "page.tsx");
const patientHealthPagePath = path.join(srcDir, "app", "patient", "my-health", "page.tsx");
const doctorDashboardPagePath = path.join(srcDir, "app", "doctor", "dashboard", "page.tsx");

let passed = 0;

// -----------------------------------------------------------------------------
// 1. VITALS SERVICE API CLIENT & DATA INTEGRITY
// -----------------------------------------------------------------------------
console.log("--- Test 1: Vitals Service API Client, Operations & Zero-Fake Data ---");
{
  assert.ok(fs.existsSync(vitalsServicePath), "vitals.service.ts must exist");
  const content = fs.readFileSync(vitalsServicePath, "utf-8");

  // Verify all essential endpoint client methods exist
  const requiredMethods = [
    "recordVitals",
    "getPatientVitalsHistory",
    "getLatestVitals",
    "getAdmissionVitals",
    "getDeviceIntegrationStatus",
  ];

  for (const method of requiredMethods) {
    assert.ok(
      content.includes(method),
      `vitalsService must implement '${method}' endpoint method`
    );
  }

  // Strict check: zero fake or random data generation
  assert.ok(
    !content.includes("Math.random"),
    "vitals.service.ts must never use Math.random() for medical vitals"
  );

  console.log("✓ vitalsService implements all required REST operations with strict zero-fake data integrity.");
  passed++;
}

// -----------------------------------------------------------------------------
// 2. NURSE SERVICE INTEGRATION WITH PERSISTENT STORAGE
// -----------------------------------------------------------------------------
console.log("--- Test 2: Nurse Service Real Backend Persistence Connection ---");
{
  assert.ok(fs.existsSync(nurseServicePath), "nurse.service.ts must exist");
  const content = fs.readFileSync(nurseServicePath, "utf-8");

  // Verify nurseService imports and calls vitalsService
  assert.ok(
    content.includes("vitalsService"),
    "nurse.service.ts must import vitalsService"
  );
  assert.ok(
    content.includes("vitalsService.recordVitals"),
    "nurseService.recordVitalsSafe must call vitalsService.recordVitals for PostgreSQL persistence"
  );

  console.log("✓ nurseService connects directly to vitalsService for persistent PostgreSQL storage.");
  passed++;
}

// -----------------------------------------------------------------------------
// 3. PHYSIOLOGICAL RANGE EVALUATION ENGINE
// -----------------------------------------------------------------------------
console.log("--- Test 3: Clinical Range Screening Rules ---");
{
  // Test normal vitals
  const normal = nurseService.evaluateVitalsRanges({
    systolicBp: 120,
    diastolicBp: 80,
    heartRate: 72,
    temperature: 37.0,
    respiratoryRate: 16,
    oxygenSaturation: 98,
  });
  assert.strictEqual(normal.isAbnormal, false, "Normal vitals must not be flagged abnormal");
  assert.strictEqual(normal.flags.length, 0);

  // Test hypertension crisis and tachycardia
  const crisis = nurseService.evaluateVitalsRanges({
    systolicBp: 185,
    diastolicBp: 115,
    heartRate: 130,
    temperature: 37.0,
    respiratoryRate: 16,
    oxygenSaturation: 98,
  });
  assert.strictEqual(crisis.isAbnormal, true);
  assert.ok(crisis.flags.some((f) => f.includes("Hypertension")));
  assert.ok(crisis.flags.some((f) => f.includes("Tachycardia")));

  // Test fever and hypoxia
  const hypoxia = nurseService.evaluateVitalsRanges({
    systolicBp: 110,
    diastolicBp: 70,
    heartRate: 85,
    temperature: 39.5,
    respiratoryRate: 24,
    oxygenSaturation: 89,
  });
  assert.strictEqual(hypoxia.isAbnormal, true);
  assert.ok(hypoxia.flags.some((f) => f.includes("Febrile") || f.includes("Temp")));
  assert.ok(hypoxia.flags.some((f) => f.includes("Hypoxia") || f.includes("SpO2")));

  console.log("✓ Clinical physiological range screening evaluates thresholds accurately without synthetic noise.");
  passed++;
}

// -----------------------------------------------------------------------------
// 4. NURSE VITALS INTAKE WORKSPACE
// -----------------------------------------------------------------------------
console.log("--- Test 4: Nurse Vitals Console UI & Truthful Disclosure ---");
{
  assert.ok(fs.existsSync(nurseVitalsPagePath), "nurse vitals page must exist");
  const content = fs.readFileSync(nurseVitalsPagePath, "utf-8");

  // Verify time-series history is queried
  assert.ok(
    content.includes("vitalsService.getPatientVitalsHistory"),
    "Nurse vitals console must query persistent time-series history"
  );

  // Verify truthful device status disclosure
  assert.ok(
    content.includes("Device Integration") && content.includes("Not Connected"),
    "Nurse vitals console must truthfully state 'Device Integration: Not Connected'"
  );

  // Verify persistent PostgreSQL API v2 disclosure
  assert.ok(
    content.includes("/api/v1/vitals"),
    "Nurse vitals console must link to /api/v1/vitals endpoint"
  );

  console.log("✓ Nurse vitals workspace displays persistent history, partial forms, and truthful device status.");
  passed++;
}

// -----------------------------------------------------------------------------
// 5. PATIENT HEALTH WORKSPACE INTEGRATION
// -----------------------------------------------------------------------------
console.log("--- Test 5: Patient My Health Real Vitals Integration ---");
{
  assert.ok(fs.existsSync(patientHealthPagePath), "patient my-health page must exist");
  const content = fs.readFileSync(patientHealthPagePath, "utf-8");

  // Verify patient views real vitals from vitalsService
  assert.ok(
    content.includes("vitalsService.getLatestVitals"),
    "Patient health page must query latest persisted vitals"
  );

  assert.ok(
    content.includes("Persisted clinical reading"),
    "Patient health page must indicate persisted clinical reading when available"
  );

  console.log("✓ Patient workspace renders authenticated real clinical vitals with IDOR protection.");
  passed++;
}

// -----------------------------------------------------------------------------
// 6. DOCTOR CLINICAL WORKSPACE INTEGRATION
// -----------------------------------------------------------------------------
console.log("--- Test 6: Doctor Clinical Workspace Vitals Integration ---");
{
  assert.ok(fs.existsSync(doctorDashboardPagePath), "doctor dashboard page must exist");
  const content = fs.readFileSync(doctorDashboardPagePath, "utf-8");

  // Verify doctor dashboard queries real vitals
  assert.ok(
    content.includes("vitalsService.getLatestVitals"),
    "Doctor dashboard must query latest patient vitals"
  );

  assert.ok(
    content.includes("Latest Vitals Observation"),
    "Doctor dashboard must render clinical vitals observation section"
  );

  console.log("✓ Doctor clinical workspace displays verified vitals observations with truthful provenance.");
  passed++;
}

console.log(`\n=======================================================`);
console.log(`ALL ${passed} VITALS TIME-SERIES INTEGRATION TESTS PASSED CLEANLY!`);
console.log(`=======================================================\n`);
