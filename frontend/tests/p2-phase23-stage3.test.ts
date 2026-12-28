import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import {
  isLabOrderCompleted,
  isLabOrderPending,
  normalizeLabOrderStatus,
} from "../src/services/laboratory.service";
import { inferQaWorkspaceRoleFromPath } from "../src/lib/api";

const frontendDir = path.resolve(__dirname, "..");

function readFile(relPath: string): string {
  return fs.readFileSync(path.join(frontendDir, relPath), "utf-8");
}

async function runTests() {
  console.log("=== RUNNING PHASE 23 STAGE 3 FRONTEND WORKFLOW TESTS (3A-3G) ===\n");
  let passed = 0;

  // 3A. Procurement UI contract
  {
    const src = readFile("src/app/hospital/procurement/page.tsx");
    assert.ok(src.includes('"SUBMITTED"'), "Procurement must check SUBMITTED status");
    assert.ok(!src.includes('"PENDING_APPROVAL"'), "Stale PENDING_APPROVAL must be removed");
    assert.ok(src.includes("createReturn"), "Procurement must wire purchase returns");
    assert.ok(src.includes("listGrns"), "Procurement must display GRN ledger");
    passed++;
    console.log("[PASS] 3A. Procurement workflow contracts verified.");
  }

  // 3B. Inpatient discharge -> Draft Bill link & Billing actions
  {
    const inp = readFile("src/app/hospital/inpatient/page.tsx");
    const bill = readFile("src/app/hospital/billing/page.tsx");
    assert.ok(inp.includes("/hospital/billing?invoiceId="), "Inpatient row must link to draft invoice");
    assert.ok(bill.includes("issueInvoice"), "Billing page must support issuing draft invoices");
    assert.ok(bill.includes("addCharge"), "Billing page must support adding charges");
    passed++;
    console.log("[PASS] 3B. Inpatient discharge & billing workflow contracts verified.");
  }

  // 3C. Radiology upload, quality validation & ?studyId= propagation
  {
    const radStudies = readFile("src/app/radiology/studies/page.tsx");
    const radReports = readFile("src/app/radiology/reports/page.tsx");
    const radDash = readFile("src/app/radiology/dashboard/page.tsx");
    const docWorklist = readFile("src/app/doctor/worklist/page.tsx");
    const modal = readFile("src/components/doctor/patient-workspace-modal.tsx");
    assert.ok(radStudies.includes("createStudy"), "Radiology studies page must support upload");
    assert.ok(radStudies.includes("runQualityCheck"), "Radiology studies page must support quality validation");
    assert.ok(radReports.includes('get("studyId")'), "Radiology reports page must honor ?studyId=");
    assert.ok(radDash.includes("/radiology/viewer?studyId="), "Radiology dashboard must pass ?studyId= to viewer");
    assert.ok(docWorklist.includes("radiologyService.getStudyReport"), "Doctor worklist must display signed imaging reports");
    assert.ok(modal.includes("IMAGING"), "PatientWorkspaceModal must expose IMAGING tab");
    passed++;
    console.log("[PASS] 3C. Radiology workflow & doctor report visibility verified.");
  }

  // 3D. Insurance patient lookup & denials dropdown
  {
    const pol = readFile("src/app/insurance/policies/page.tsx");
    const den = readFile("src/app/insurance/denials/page.tsx");
    assert.ok(pol.includes("insuranceService.patients"), "Insurance policy form must use scoped patient lookup");
    assert.ok(den.includes("insuranceService.claims"), "Insurance denials form must use claim dropdown");
    assert.ok(den.includes("documentsService.list"), "Insurance denials form must support vault document attachment");
    passed++;
    console.log("[PASS] 3D. Insurance workflow contracts verified.");
  }

  // 3E. HR payroll hospitalId selector & no DOCTOR substitution on /employee
  {
    const pay = readFile("src/app/hr/payroll/page.tsx");
    assert.ok(pay.includes("hospitalService.list"), "HR payroll must support hospital selection for SYSTEM_ADMIN");
    const prevWindow = (globalThis as any).window;
    try {
      (globalThis as any).window = { location: { pathname: "/employee/workforce" } };
      assert.strictEqual(inferQaWorkspaceRoleFromPath(), null, "/employee must not substitute DOCTOR");
    } finally {
      (globalThis as any).window = prevWindow;
    }
    passed++;
    console.log("[PASS] 3E. HR payroll & employee identity integrity verified.");
  }

  // 3F. Emergency handover cards & paramedic audited lookup
  {
    const triage = readFile("src/app/emergency-clinician/triage/page.tsx");
    const paraSvc = readFile("src/services/paramedic.service.ts");
    assert.ok(triage.includes("acknowledgeIncomingHandover"), "ED triage must wire handover acknowledge");
    assert.ok(triage.includes("rejectIncomingHandover"), "ED triage must wire handover reject");
    assert.ok(paraSvc.includes("/lookup"), "Paramedic service must use audited emergency patient lookup");
    passed++;
    console.log("[PASS] 3F. Emergency handover & paramedic lookup verified.");
  }

  // 3G. Lab order status normalization (lowercase backend contract)
  {
    assert.strictEqual(normalizeLabOrderStatus("ordered"), "ORDERED");
    assert.strictEqual(normalizeLabOrderStatus("in_progress"), "IN_PROGRESS");
    assert.strictEqual(normalizeLabOrderStatus("completed"), "COMPLETED");
    assert.strictEqual(isLabOrderPending("ordered"), true);
    assert.strictEqual(isLabOrderPending("in_progress"), true);
    assert.strictEqual(isLabOrderPending("completed"), false);
    assert.strictEqual(isLabOrderPending("cancelled"), false);
    assert.strictEqual(isLabOrderCompleted("completed"), true);
    assert.strictEqual(isLabOrderCompleted("VERIFIED"), true);
    assert.strictEqual(isLabOrderCompleted("in_progress"), false);

    const docDash = readFile("src/app/doctor/dashboard/page.tsx");
    const nurseLabs = readFile("src/app/nurse/lab-results/page.tsx");
    assert.ok(docDash.includes("isLabOrderPending("), "Doctor dashboard must normalize lab order status");
    assert.ok(nurseLabs.includes("isLabOrderCompleted("), "Nurse lab results must normalize lab order status");
    passed++;
    console.log("[PASS] 3G. Lab status casing normalization verified.");
  }

  console.log(`\nALL ${passed}/${passed} STAGE 3 FRONTEND WORKFLOW TESTS PASSED`);
}

runTests().catch((err) => {
  console.error("STAGE 3 FRONTEND TEST FAILED:", err);
  process.exit(1);
});
