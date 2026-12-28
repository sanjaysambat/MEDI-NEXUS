import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import {
  otService,
  opdQueueService,
  procurementService,
  workforceService,
  denialService,
  surveillanceService,
} from "../src/services/phase20-ops.service";
import { DASHBOARD_ROUTE_PERMISSIONS, isRolesAuthorizedForRoute } from "../src/constants/roles";

const frontendDir = path.resolve(__dirname, "..");

function readFile(relPath: string): string {
  return fs.readFileSync(path.join(frontendDir, relPath), "utf-8");
}

async function runTests() {
  console.log("=== RUNNING P2 PHASE 20 OPERATIONS & WORKFORCE CONTRACT TESTS ===\n");
  let passed = 0;

  // 1. OT Management
  {
    assert.strictEqual(typeof otService.listTheatres, "function");
    assert.strictEqual(typeof otService.scheduleSurgery, "function");
    assert.strictEqual(typeof otService.transitionSurgery, "function");
    const pageSrc = readFile("src/app/hospital/ot/page.tsx");
    assert.ok(pageSrc.includes("otService.createTheatre"));
    assert.ok(pageSrc.includes("otService.scheduleSurgery"));
    assert.ok(pageSrc.includes("otService.transitionSurgery"));
    const layoutSrc = readFile("src/app/hospital/layout.tsx");
    assert.ok(layoutSrc.includes("/hospital/ot"));
    passed++;
  }

  // 2. OPD Queue Management
  {
    assert.strictEqual(typeof opdQueueService.checkInAppointment, "function");
    assert.strictEqual(typeof opdQueueService.callNext, "function");
    assert.strictEqual(typeof opdQueueService.completeConsultation, "function");
    const hospOpd = readFile("src/app/hospital/opd-queue/page.tsx");
    const docOpd = readFile("src/app/doctor/opd-queue/page.tsx");
    assert.ok(hospOpd.includes("opdQueueService.checkInAppointment"));
    assert.ok(docOpd.includes("opdQueueService.callNext"));
    assert.ok(readFile("src/app/hospital/layout.tsx").includes("/hospital/opd-queue"));
    assert.ok(readFile("src/app/doctor/layout.tsx").includes("/doctor/opd-queue"));
    passed++;
  }

  // 3. Central Procurement
  {
    assert.strictEqual(typeof procurementService.createVendor, "function");
    assert.strictEqual(typeof procurementService.createRequisition, "function");
    assert.strictEqual(typeof procurementService.receiveGrn, "function");
    const pageSrc = readFile("src/app/hospital/procurement/page.tsx");
    assert.ok(pageSrc.includes("procurementService.createVendor"));
    assert.ok(pageSrc.includes("procurementService.approveRequisition"));
    assert.ok(pageSrc.includes("procurementService.receiveGrn"));
    assert.ok(readFile("src/app/hospital/layout.tsx").includes("/hospital/procurement"));
    passed++;
  }

  // 4 & 5. HR Workforce, Payroll & Employee Self-Service
  {
    assert.strictEqual(typeof workforceService.createRoster, "function");
    assert.strictEqual(typeof workforceService.generatePayrollRun, "function");
    assert.strictEqual(typeof workforceService.approvePayrollRun, "function");
    const hrWf = readFile("src/app/hr/workforce/page.tsx");
    const hrPay = readFile("src/app/hr/payroll/page.tsx");
    const empWf = readFile("src/app/employee/workforce/page.tsx");
    assert.ok(hrWf.includes("workforceService.createRoster") && hrWf.includes("workforceService.advanceApplicantStage"));
    assert.ok(hrPay.includes("workforceService.generatePayrollRun") && hrPay.includes("Statutory Tax & Labour-Law Boundary"));
    assert.ok(empWf.includes("workforceService.applyLeave") && empWf.includes("workforceService.listPayslips(true)"));
    assert.ok(readFile("src/app/hr/layout.tsx").includes("/hr/workforce") && readFile("src/app/hr/layout.tsx").includes("/hr/payroll"));
    assert.ok(readFile("src/app/employee/layout.tsx").includes("/employee/workforce"));
    passed++;
  }

  // 6 & 7. Insurance Denials & Disease Surveillance + RBAC route guards
  {
    assert.strictEqual(typeof denialService.appealDenial, "function");
    assert.strictEqual(typeof denialService.analytics, "function");
    assert.strictEqual(typeof surveillanceService.submitAggregate, "function");
    assert.strictEqual(typeof surveillanceService.exportSummary, "function");

    const denPage = readFile("src/app/insurance/denials/page.tsx");
    const survPage = readFile("src/app/government/surveillance/page.tsx");
    assert.ok(denPage.includes("denialService.appealDenial") && denPage.includes("denialService.analytics"));
    assert.ok(survPage.includes("surveillanceService.exportSummary") && survPage.includes("DEIDENTIFIED_AGGREGATE_ONLY"));

    // Route RBAC guard checks: PATIENT cannot access /government/surveillance or /insurance/denials
    assert.strictEqual(
      isRolesAuthorizedForRoute(["PATIENT"], "PATIENT", "/government/surveillance"),
      false,
    );
    assert.strictEqual(
      isRolesAuthorizedForRoute(["PATIENT"], "PATIENT", "/insurance/denials"),
      false,
    );
    assert.strictEqual(
      isRolesAuthorizedForRoute(["INSURANCE_AGENT"], "INSURANCE_AGENT", "/insurance/denials"),
      true,
    );
    assert.strictEqual(
      isRolesAuthorizedForRoute(["HOSPITAL_ADMIN"], "HOSPITAL_ADMIN", "/government/surveillance"),
      true,
    );
    assert.ok(DASHBOARD_ROUTE_PERMISSIONS.some((r) => r.prefix === "/government/surveillance"));
    passed++;
  }

  console.log(`\nALL ${passed}/${passed} P2 PHASE 20 CONTRACT TESTS PASSED`);
}

runTests().catch((err) => {
  console.error("Phase 20 contract test failed:", err);
  process.exit(1);
});
