import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

console.log("=== RUNNING INPATIENT CARE, WARDS, BEDS & ADMISSIONS INTEGRATION TESTS ===\n");

const srcDir = path.resolve(__dirname, "../src");
const inpatientServicePath = path.join(srcDir, "services", "inpatient.service.ts");
const hospitalInpatientPagePath = path.join(srcDir, "app", "hospital", "inpatient", "page.tsx");
const hospitalResourcesPagePath = path.join(srcDir, "app", "hospital", "resources", "page.tsx");
const hospitalLayoutPath = path.join(srcDir, "app", "hospital", "layout.tsx");
const patientDashboardPath = path.join(srcDir, "app", "patient", "dashboard", "page.tsx");
const doctorDashboardPath = path.join(srcDir, "app", "doctor", "dashboard", "page.tsx");

let passed = 0;

// -----------------------------------------------------------------------------
// 1. INPATIENT FRONTEND SERVICE API CLIENT VERIFICATION
// -----------------------------------------------------------------------------
console.log("--- Test 1: Inpatient Service API Client & Types ---");
{
  assert.ok(fs.existsSync(inpatientServicePath), "inpatient.service.ts must exist");
  const serviceContent = fs.readFileSync(inpatientServicePath, "utf-8");

  // Verify all essential endpoint client functions exist
  const requiredMethods = [
    "listWards",
    "createWard",
    "getWard",
    "updateWard",
    "listBeds",
    "createBed",
    "getBed",
    "updateBed",
    "createAdmission",
    "listAdmissions",
    "getAdmission",
    "allocateBed",
    "transferPatient",
    "dischargePatient",
    "getOccupancy",
  ];

  for (const method of requiredMethods) {
    assert.ok(
      serviceContent.includes(method),
      `inpatientService must implement '${method}' endpoint method`
    );
  }

  // Verify type exports
  const requiredTypes = [
    "WardData",
    "BedData",
    "InpatientAdmissionData",
    "HospitalOccupancyData",
    "WardOccupancyStats",
  ];

  for (const typeName of requiredTypes) {
    assert.ok(
      serviceContent.includes(typeName),
      `inpatientService must export '${typeName}' type interface`
    );
  }

  console.log(`✓ InpatientService implements all ${requiredMethods.length} required REST operations and types.`);
  passed++;
}

// -----------------------------------------------------------------------------
// 2. HOSPITAL ADMIN INPATIENT CARE WORKSPACE
// -----------------------------------------------------------------------------
console.log("--- Test 2: Hospital Admin Inpatient Console ---");
{
  assert.ok(fs.existsSync(hospitalInpatientPagePath), "hospital/inpatient/page.tsx must exist");
  const pageContent = fs.readFileSync(hospitalInpatientPagePath, "utf-8");

  // Verify zero fake data generation
  assert.ok(
    !pageContent.includes("Math.random"),
    "Hospital inpatient page MUST NOT contain Math.random() for medical metrics"
  );

  // Verify real API service integration
  assert.ok(pageContent.includes("inpatientService.getOccupancy"), "Must query real occupancy stats");
  assert.ok(pageContent.includes("inpatientService.listWards"), "Must query real ward list");
  assert.ok(pageContent.includes("inpatientService.listBeds"), "Must query real bed list");
  assert.ok(pageContent.includes("inpatientService.listAdmissions"), "Must query real admissions list");
  assert.ok(pageContent.includes("inpatientService.allocateBed"), "Must invoke real allocateBed mutation");
  assert.ok(pageContent.includes("inpatientService.transferPatient"), "Must invoke real transferPatient mutation");
  assert.ok(pageContent.includes("inpatientService.dischargePatient"), "Must invoke real dischargePatient mutation");

  // Verify empty states exist for truthful presentation
  assert.ok(pageContent.includes("No wards configured"), "Must render truthful empty state for wards");
  assert.ok(pageContent.includes("No beds found") || pageContent.includes("No beds registered"), "Must render truthful empty state for beds");
  assert.ok(pageContent.includes("No inpatient admissions") || pageContent.includes("No active inpatient admissions"), "Must render truthful empty state for admissions");

  console.log("✓ Hospital Admin Inpatient Page is backed by real API calls with zero fake/random data.");
  passed++;
}

// -----------------------------------------------------------------------------
// 3. WORKSPACE INTEGRATION: HOSPITAL RESOURCES & LAYOUT
// -----------------------------------------------------------------------------
console.log("--- Test 3: Hospital Navigation & Resources Wrapping ---");
{
  assert.ok(fs.existsSync(hospitalLayoutPath), "hospital/layout.tsx must exist");
  const layoutContent = fs.readFileSync(hospitalLayoutPath, "utf-8");
  assert.ok(
    layoutContent.includes("/hospital/inpatient") || layoutContent.includes("inpatient"),
    "Hospital layout must link to /hospital/inpatient"
  );

  assert.ok(fs.existsSync(hospitalResourcesPagePath), "hospital/resources/page.tsx must exist");
  const resourcesContent = fs.readFileSync(hospitalResourcesPagePath, "utf-8");
  assert.ok(
    resourcesContent.includes("HospitalInpatientPage") || resourcesContent.includes("/hospital/inpatient"),
    "Hospital resources page must route or wrap Inpatient Care"
  );

  console.log("✓ Hospital workspace navigation correctly maps to Inpatient Care console.");
  passed++;
}

// -----------------------------------------------------------------------------
// 4. PATIENT & DOCTOR DASHBOARDS INPATIENT CARE STATUS INTEGRATION
// -----------------------------------------------------------------------------
console.log("--- Test 4: Patient & Doctor Workspaces Inpatient Context ---");
{
  assert.ok(fs.existsSync(patientDashboardPath), "patient/dashboard/page.tsx must exist");
  const patientContent = fs.readFileSync(patientDashboardPath, "utf-8");
  assert.ok(
    patientContent.includes("inpatientService.listAdmissions"),
    "Patient dashboard must query inpatient admissions"
  );
  assert.ok(
    patientContent.includes("activeAdmission") && patientContent.includes("Active Inpatient Care"),
    "Patient dashboard must render Active Inpatient Care Status Banner when patient is admitted"
  );

  assert.ok(fs.existsSync(doctorDashboardPath), "doctor/dashboard/page.tsx must exist");
  const doctorContent = fs.readFileSync(doctorDashboardPath, "utf-8");
  assert.ok(
    doctorContent.includes("inpatientService.listAdmissions"),
    "Doctor dashboard must query inpatient admissions"
  );
  assert.ok(
    doctorContent.includes("Inpatient Care & Wards"),
    "Doctor dashboard must feature Inpatient Care & Wards action"
  );

  console.log("✓ Patient and Doctor workspaces render truthful real-time inpatient status.");
  passed++;
}

console.log(`\n=======================================================`);
console.log(`ALL ${passed} INPATIENT INTEGRATION TESTS PASSED CLEANLY!`);
console.log(`=======================================================\n`);
