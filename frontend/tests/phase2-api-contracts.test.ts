import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

const frontendRoot = path.resolve(__dirname, "..");
const apiV1Dir = path.resolve(frontendRoot, "..", "backend", "api_v2", "app", "api", "v1");

function read(relPath: string): string {
  return fs.readFileSync(path.join(frontendRoot, relPath), "utf-8");
}

function runTests() {
  let passed = 0;

  // 1. Telemedicine conversations routes aligned to /api/v1/telemedicine/conversations*
  {
    const teleService = read("src/services/telemedicine.service.ts");
    assert.strictEqual(
      teleService.includes('"/api/v1/conversations'),
      false,
      "telemedicine.service.ts must not call non-existent /api/v1/conversations"
    );
    assert.strictEqual(
      teleService.includes("`/api/v1/conversations"),
      false,
      "telemedicine.service.ts must not call non-existent template /api/v1/conversations"
    );
    assert.ok(
      teleService.includes("/api/v1/telemedicine/conversations"),
      "telemedicine.service.ts must call /api/v1/telemedicine/conversations"
    );

    const teleRouter = fs.readFileSync(path.join(apiV1Dir, "telemedicine.py"), "utf-8");
    assert.ok(teleRouter.includes('"/conversations"'), "telemedicine.py must expose /conversations");
    passed++;
    console.log("[PASS] 1. Telemedicine conversation paths aligned with API v2 router.");
  }

  // 2. Schedule service no longer targets nonexistent /api/v1/schedule endpoints
  {
    const scheduleService = read("src/services/schedule.service.ts");
    assert.strictEqual(
      scheduleService.includes("/api/v1/schedule"),
      false,
      "schedule.service.ts must not reference unmounted /api/v1/schedule routes"
    );
    assert.ok(
      scheduleService.includes("/api/v1/appointments/doctors/"),
      "schedule.service.ts must map to mounted /api/v1/appointments/doctors/* endpoints"
    );
    passed++;
    console.log("[PASS] 2. Schedule service aligned to mounted appointment doctor endpoints.");
  }

  // 3. Appointments lifecycle endpoints present in backend API v2
  {
    const apptRouter = fs.readFileSync(path.join(apiV1Dir, "appointments.py"), "utf-8");
    assert.ok(apptRouter.includes('"/{appointment_id}/check-in"'), "appointments.py must expose /{appointment_id}/check-in");
    assert.ok(apptRouter.includes('"/{appointment_id}/complete"'), "appointments.py must expose /{appointment_id}/complete");
    assert.ok(apptRouter.includes('@router.patch(\n    "/{appointment_id}"'), "appointments.py must expose PATCH /{appointment_id}");
    passed++;
    console.log("[PASS] 3. Appointment check-in, complete, and PATCH status endpoints present.");
  }

  // 4. Patients collection endpoint present in backend API v2 & patient service
  {
    const patientsRouter = fs.readFileSync(path.join(apiV1Dir, "patients.py"), "utf-8");
    assert.ok(patientsRouter.includes('@router.get(\n    ""'), "patients.py must expose GET /api/v1/patients");
    const patientService = read("src/services/patient.service.ts");
    assert.ok(patientService.includes('"/api/v1/patients"'), "patient.service.ts must call /api/v1/patients");
    passed++;
    console.log("[PASS] 4. GET /api/v1/patients contract aligned.");
  }

  // 5. Read-only Digital Twin endpoints mounted in API v2 router
  {
    const routerFile = fs.readFileSync(path.join(apiV1Dir, "router.py"), "utf-8");
    assert.ok(routerFile.includes('prefix="/digital-twin"'), "router.py must mount /digital-twin");
    const twinRouter = fs.readFileSync(path.join(apiV1Dir, "digital_twin.py"), "utf-8");
    assert.ok(twinRouter.includes('"/patient/me/summary"'), "digital_twin.py must expose /patient/me/summary");
    assert.ok(twinRouter.includes('"/patient/me/scenarios"'), "digital_twin.py must expose /patient/me/scenarios");
    passed++;
    console.log("[PASS] 5. Digital Twin API v2 read-only routes aligned.");
  }

  // 6. Hardcoded fake nursing roster and fabricated 100% quality KPIs removed
  {
    const hrNursesPage = read("src/app/hr/nurses/page.tsx");
    for (const fakeName of ["Priya Nair", "Nurse Rajesh", "Deepa Menon", "Nurse Anjali"]) {
      assert.strictEqual(
        hrNursesPage.includes(fakeName),
        false,
        `hr/nurses/page.tsx must not contain hardcoded fake staff member '${fakeName}'`
      );
    }

    const qualityService = read("src/services/quality.service.ts");
    assert.strictEqual(
      qualityService.includes('currentValue: "100%"'),
      false,
      "quality.service.ts must not hardcode fabricated currentValue: 100% metrics"
    );

    const safetyPage = read("src/app/quality/patient-safety/page.tsx");
    assert.strictEqual(
      safetyPage.includes(">100%<"),
      false,
      "quality/patient-safety/page.tsx must not display fabricated 100% metrics"
    );

    passed++;
    console.log("[PASS] 6. Hardcoded nursing staff roster and fabricated 100% quality rates removed.");
  }

  console.log(`\nALL ${passed}/${passed} PHASE 2 API CONTRACT TESTS PASSED`);
}

runTests();
